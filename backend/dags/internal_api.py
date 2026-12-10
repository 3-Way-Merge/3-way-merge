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
