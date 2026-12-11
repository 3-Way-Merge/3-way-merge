import json
import subprocess
from pathlib import Path

import pytest
from pydantic import BaseModel

from config.exceptions import ServiceUnavailable
from wiki import llm, llm_cli
from wiki.errors import LlmKeyInvalid, LlmOutputInvalid
from wiki.models import LlmCredential

MESSAGES = [("system", "규칙"), ("human", "원문"), ("human", "수리 요청")]


class Answer(BaseModel):
    text: str


@pytest.fixture
def runs(monkeypatch, settings):
    """subprocess.run을 가짜로 바꾸고 인자·환경·입력을 기록한다. 응답은 테스트가 정한다."""
    settings.CLAUDE_CLI_PATH, settings.CODEX_CLI_PATH = "/opt/claude", "/opt/codex"
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "FERNET_KEY", "POSTGRES_PASSWORD"):
        monkeypatch.setenv(name, "server-secret")
    calls, replies = [], []

    def fake_run(args, **kwargs):
        calls.append({"args": args, **kwargs})
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(args, kwargs)
        stdout, returncode, stderr = reply
        return subprocess.CompletedProcess(args, returncode, stdout, stderr)

    monkeypatch.setattr(llm_cli.subprocess, "run", fake_run)
    return calls, replies


def _claude_reply(**envelope):
    body = {"type": "result", "subtype": "success", "is_error": False, "result": ""} | envelope
    return (json.dumps(body), 0, "")


def test_claude_runs_without_tools_or_user_config_and_reads_structured_output(runs):
    calls, replies = runs
    replies.append(_claude_reply(structured_output={"text": "답"}))

    answer = llm_cli.invoke("claude_cli", "claude-sonnet-5-5", MESSAGES, Answer)

    assert answer == Answer(text="답")
    args = calls[0]["args"]
    assert args[0] == "/opt/claude" and "-p" in args
    assert args[args.index("--tools") + 1] == ""  # 내장 도구 없음
    assert {"--safe-mode", "--strict-mcp-config", "--no-session-persistence"} <= set(args)
    assert "--bare" not in args and "--dangerously-skip-permissions" not in args
    assert args[args.index("--model") + 1] == "claude-sonnet-5-5"
    assert args[args.index("--system-prompt") + 1] == "규칙"
    assert json.loads(args[args.index("--json-schema") + 1])["required"] == ["text"]
    assert calls[0]["input"] == "원문\n\n---\n\n수리 요청"


def test_cli_gets_only_allowlisted_env_in_an_empty_temp_dir(runs):
    calls, replies = runs
    replies.append(_claude_reply(structured_output={"text": "답"}))

    llm_cli.invoke("claude_cli", "claude-haiku-5-5", MESSAGES, Answer)

    env, cwd = calls[0]["env"], calls[0]["cwd"]
    assert "server-secret" not in env.values()
    assert set(env) <= set(llm_cli.ENV_ALLOWLIST)
    assert Path(cwd).name.startswith("wiki-llm-") and not Path(cwd).exists()  # 끝나면 지운다


def test_claude_result_text_is_parsed_when_structured_output_is_missing(runs):
    calls, replies = runs
    replies.append(_claude_reply(result='{"text": "글로 온 JSON"}'))
    assert llm_cli.invoke("claude_cli", "m", MESSAGES, Answer).text == "글로 온 JSON"


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (_claude_reply(is_error=True, subtype="error", result="Please run /login"), LlmKeyInvalid),
        (
            _claude_reply(is_error=True, subtype="error", result="usage limit reached"),
            ServiceUnavailable,
        ),
        (("not json", 1, "Invalid API key · Please log in"), LlmKeyInvalid),
        (_claude_reply(result="그냥 글"), LlmOutputInvalid),
        (_claude_reply(structured_output={"wrong": 1}), LlmOutputInvalid),
        (subprocess.TimeoutExpired("claude", 600), ServiceUnavailable),
        (FileNotFoundError("claude"), LlmKeyInvalid),
    ],
)
def test_claude_failures_map_to_fixed_errors(runs, reply, error):
    calls, replies = runs
    replies.append(reply)
    with pytest.raises(error):
        llm_cli.invoke("claude_cli", "m", MESSAGES, Answer)


def test_codex_runs_read_only_without_tools_and_reads_the_last_message(runs):
    calls, replies = runs

    def write_last_message(args, kwargs):
        schema = json.loads(Path(args[args.index("--output-schema") + 1]).read_text())
        assert schema["additionalProperties"] is False  # OpenAI strict 스키마
        Path(args[args.index("-o") + 1]).write_text('{"text": "코덱스"}', encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, "", "")

    replies.append(write_last_message)

    assert llm_cli.invoke("codex_cli", "gpt-6-luna", MESSAGES, Answer).text == "코덱스"
    args = calls[0]["args"]
    assert args[:2] == ["/opt/codex", "exec"] and args[-1] == "-"
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert {"--ignore-user-config", "--ignore-rules", "--ephemeral"} <= set(args)
    assert "--disable=shell_tool" in args and "--disable=unified_exec" in args
    assert not any(a.startswith("--dangerously") for a in args)
    assert args[args.index("-C") + 1] == calls[0]["cwd"]
    assert calls[0]["input"].startswith("규칙\n\n---\n\n원문")


def test_codex_without_last_message_is_invalid_output(runs):
    calls, replies = runs
    replies.append(("", 0, ""))
    with pytest.raises(LlmOutputInvalid):
        llm_cli.invoke("codex_cli", "gpt-6-luna", MESSAGES, Answer)


@pytest.mark.parametrize(("returncode", "ok"), [(0, True), (1, False)])
def test_login_check_uses_status_commands(runs, returncode, ok):
    calls, replies = runs
    replies.extend([("", returncode, ""), ("", returncode, "")])
    for provider, command in (
        ("claude_cli", ["auth", "status"]),
        ("codex_cli", ["login", "status"]),
    ):
        if ok:
            llm_cli.check_login(provider)
        else:
            with pytest.raises(LlmKeyInvalid):
                llm_cli.check_login(provider)
        assert calls[-1]["args"][1:] == command


@pytest.mark.django_db
def test_registered_cli_routes_llm_calls_to_the_wrapper(settings, monkeypatch):
    settings.LLM_SUBSCRIPTION_CLIS = ["claude_cli"]
    LlmCredential.objects.create(
        provider="claude_cli", main_model="claude-sonnet-5-5", light_model="claude-sonnet-5-5"
    )
    seen = []
    monkeypatch.setattr(llm_cli, "invoke", lambda *args: seen.append(args) or Answer(text="ok"))

    assert llm.invoke_structured(MESSAGES, Answer).text == "ok"
    assert seen[0][:2] == ("claude_cli", "claude-sonnet-5-5")

    settings.LLM_SUBSCRIPTION_CLIS = []  # 운영자가 끄면 등록돼 있어도 부르지 않는다
    with pytest.raises(LlmKeyInvalid):
        llm.invoke_structured(MESSAGES, Answer)
