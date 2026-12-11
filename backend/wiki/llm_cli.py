"""구독 요금제 연동: 서버에 설치·로그인한 공식 CLI를 서브프로세스로 실행한다 (docs/adr/0003).

토큰을 꺼내 쓰지 않고, 공식 CLI의 비대화형 모드(`claude -p`, `codex exec`)에 프롬프트를 넘겨
결과만 받는다. CLI는 도구를 쓰는 에이전트다. 수집한 웹 문서가 프롬프트에 들어가므로(프롬프트
인젝션), 도구·확장을 모두 끄고 빈 임시 디렉터리에서, 서버 비밀이 없는 환경변수로 실행한다.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel, ValidationError

from config.exceptions import ServiceUnavailable
from wiki.errors import LlmKeyInvalid, LlmOutputInvalid

TIMEOUT_SECONDS = 600
LOGIN_CHECK_SECONDS = 15
# CLI에 넘기는 환경변수. 이것만 넘겨 서버 키(FERNET_KEY, DB 비밀번호 등)가 프롬프트 인젝션으로
# 새지 않게 하고,
# ANTHROPIC_API_KEY·OPENAI_API_KEY가 넘어가 구독 대신 API 과금으로 바뀌는 일도 막는다
ENV_ALLOWLIST = (
    "PATH",
    "HOME",
    "USER",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "CLAUDE_CONFIG_DIR",
    "CODEX_HOME",
)
# Claude: 내장 도구 없음, CLAUDE.md·훅·MCP·플러그인 같은 사용자 설정 끔
# (--safe-mode는 OAuth 로그인은 유지한다).
# --bare는 OAuth를 읽지 않아 구독에 쓸 수 없다
CLAUDE_FLAGS = [
    "-p",
    "--output-format",
    "json",
    "--tools",
    "",
    "--safe-mode",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--no-session-persistence",
]
# Codex: 읽기 전용 샌드박스에 셸·브라우저·앱 도구까지 끄고,
# 사용자 config(MCP 서버 등)와 규칙을 읽지 않는다
CODEX_DISABLED_FEATURES = [
    "shell_tool",
    "unified_exec",
    "apps",
    "browser_use",
    "browser_use_external",
    "in_app_browser",
    "tool_suggest",
]
CODEX_FLAGS = [
    "exec",
    "--skip-git-repo-check",
    "--ephemeral",
    "--ignore-user-config",
    "--ignore-rules",
    "--sandbox",
    "read-only",
    *(f"--disable={feature}" for feature in CODEX_DISABLED_FEATURES),
]
_AUTH_HINTS = ("login", "log in", "authenticat", "unauthorized", "401", "credential")


def invoke(provider: str, model: str, messages: list[tuple[str, str]], schema: type[BaseModel]):
    system = "\n\n".join(text for role, text in messages if role == "system")
    prompt = "\n\n---\n\n".join(text for role, text in messages if role != "system")
    with tempfile.TemporaryDirectory(prefix="wiki-llm-") as workdir:
        if provider == "claude_cli":
            data = _claude(model, system, prompt, schema, workdir)
        else:
            data = _codex(model, f"{system}\n\n---\n\n{prompt}", schema, Path(workdir))
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise LlmOutputInvalid() from exc


def check_login(provider: str) -> None:
    """CLI가 있고 로그인돼 있는지 본다. 모델을 부르지 않으므로 구독 사용량을 쓰지 않는다."""
    if provider == "claude_cli":
        args = [settings.CLAUDE_CLI_PATH, "auth", "status"]
    else:
        args = [settings.CODEX_CLI_PATH, "login", "status"]
    with tempfile.TemporaryDirectory(prefix="wiki-llm-") as workdir:
        result = _run(args, "", workdir, LOGIN_CHECK_SECONDS)
    if result.returncode != 0:
        raise LlmKeyInvalid()


def _claude(model, system, prompt, schema, workdir) -> dict:
    args = [
        settings.CLAUDE_CLI_PATH,
        *CLAUDE_FLAGS,
        "--model",
        model,
        "--system-prompt",
        system,
        "--json-schema",
        json.dumps(schema.model_json_schema()),
    ]
    result = _run(args, prompt, workdir, TIMEOUT_SECONDS)
    try:
        envelope = json.loads(result.stdout)
    except ValueError as exc:
        raise _failure(result) from exc
    if result.returncode != 0 or envelope.get("is_error") or envelope.get("subtype") != "success":
        raise _failure(result, str(envelope.get("result", "")))
    structured = envelope.get("structured_output")
    if isinstance(structured, dict):
        return structured
    return _json_object(envelope.get("result"))


def _codex(model, prompt, schema, workdir: Path) -> dict:
    schema_file, output_file = workdir / "schema.json", workdir / "last-message.txt"
    # Codex 구조화 출력은 OpenAI strict 스키마(모든 키 필수, additionalProperties false)를 요구한다
    schema_file.write_text(json.dumps(to_strict_json_schema(schema)), encoding="utf-8")
    args = [
        settings.CODEX_CLI_PATH,
        *CODEX_FLAGS,
        "-C",
        str(workdir),
        "-m",
        model,
        "--output-schema",
        str(schema_file),
        "-o",
        str(output_file),
        "-",
    ]
    result = _run(args, prompt, str(workdir), TIMEOUT_SECONDS)
    if result.returncode != 0:
        raise _failure(result)
    try:
        text = output_file.read_text(encoding="utf-8")
    except OSError as exc:
        raise LlmOutputInvalid() from exc
    return _json_object(text)


def _run(args, stdin_text, workdir, timeout) -> subprocess.CompletedProcess:
    env = {name: os.environ[name] for name in ENV_ALLOWLIST if name in os.environ}
    try:
        return subprocess.run(
            args,
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=workdir,
            env=env,
            check=False,
        )
    except FileNotFoundError as exc:  # CLI가 설치되지 않았다
        raise LlmKeyInvalid() from exc
    except subprocess.TimeoutExpired as exc:
        raise ServiceUnavailable() from exc


def _failure(result: subprocess.CompletedProcess, message: str = "") -> Exception:
    """로그인 문제면 LLM_KEY_INVALID, 그 밖(사용량 한도·과부하 등)은 503.

    출력 내용은 오류 응답에 싣지 않는다.
    """
    text = f"{message}\n{result.stderr}".lower()
    if any(hint in text for hint in _AUTH_HINTS):
        return LlmKeyInvalid()
    return ServiceUnavailable()


def _json_object(text) -> dict:
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise LlmOutputInvalid() from exc
    if not isinstance(data, dict):
        raise LlmOutputInvalid()
    return data
