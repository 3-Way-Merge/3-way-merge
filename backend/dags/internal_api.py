"""DAG가 부르는 백엔드 내부 엔드포인트 헬퍼 (docs/SPEC.md §5).

Django·LangChain 없이 표준 라이브러리만 쓴다. Airflow는 dags 폴더를 import 경로에 넣는다.
"""

import json
import os
import time
import urllib.request

POLL_SECONDS = 3
TIMEOUT_SECONDS = 60 * 60


def _call(method: str, path: str) -> dict:
    request = urllib.request.Request(
        os.environ["BACKEND_INTERNAL_URL"].rstrip("/") + path,
        method=method,
        data=b"{}" if method == "POST" else None,
        headers={
            "X-Internal-Token": os.environ["INTERNAL_API_TOKEN"],
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def run_job(path: str, poll_seconds: float = POLL_SECONDS, timeout: float = TIMEOUT_SECONDS):
    """202로 Job을 시작하고 끝날 때까지 폴링한다.

    실패·시간 초과면 예외를 내서 Airflow가 재시도하게 한다.
    """
    job = _call("POST", path)
    deadline = time.monotonic() + timeout
    while job["status"] in ("queued", "running"):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Job {job['job_id']} did not finish in {timeout}s")
        time.sleep(poll_seconds)
        job = _call("GET", f"/api/jobs/{job['job_id']}/")
    if job["status"] != "succeeded":
        raise RuntimeError(f"Job {job['job_id']} {job['status']}: {job.get('error_message')}")
    return job["result_summary"]


def notify_failure(context) -> None:
    """Airflow `on_failure_callback`. 재시도까지 실패한 task를 `ALERT_WEBHOOK_URL`로 알린다.

    Slack(`text`)·Discord(`content`) 웹훅이 모두 받도록 두 키에 같은 문구를 넣는다.
    URL이 없으면 아무것도 하지 않고, 알림 전송이 실패해도 DAG 결과는 바꾸지 않는다.
    """
    url = os.environ.get("ALERT_WEBHOOK_URL", "")
    if not url:
        return
    ti = context["task_instance"]
    exc = context.get("exception")
    reason = f"{type(exc).__name__}: {str(exc)[:200]}" if exc else "unknown"
    text = f"[wikify] 배치 실패 {ti.dag_id}.{ti.task_id} (run {context.get('run_id')}) — {reason}"
    try:
        request = urllib.request.Request(
            url,
            method="POST",
            data=json.dumps({"text": text, "content": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(request, timeout=10).close()
    except (OSError, ValueError) as error:  # ValueError: 스킴이 빠진 URL
        print(f"failure alert was not sent: {type(error).__name__}")
