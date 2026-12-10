import json

import pytest

from dags import internal_api


def _calls(monkeypatch, responses):
    seen = []

    def call(method, path):
        seen.append((method, path))
        return responses.pop(0)

    monkeypatch.setattr(internal_api, "_call", call)
    return seen


def test_run_job_polls_until_succeeded(monkeypatch):
    seen = _calls(
        monkeypatch,
        [
            {"job_id": "j1", "status": "queued"},
            {"job_id": "j1", "status": "running"},
            {"job_id": "j1", "status": "succeeded", "result_summary": {"sources_read": 1}},
        ],
    )

    summary = internal_api.run_job("/api/internal/dreaming/run/", poll_seconds=0)

    assert summary == {"sources_read": 1}
    assert seen == [
        ("POST", "/api/internal/dreaming/run/"),
        ("GET", "/api/jobs/j1/"),
        ("GET", "/api/jobs/j1/"),
    ]


def test_run_job_raises_on_failed_job(monkeypatch):
    _calls(
        monkeypatch,
        [
            {"job_id": "j1", "status": "queued"},
            {"job_id": "j1", "status": "failed", "error_message": "INTERNAL_ERROR: x"},
        ],
    )

    with pytest.raises(RuntimeError, match="INTERNAL_ERROR"):
        internal_api.run_job("/api/internal/dreaming/run/", poll_seconds=0)


class _TaskInstance:
    dag_id, task_id = "wiki_dreaming", "run_dreaming"


def test_failure_alert_posts_to_webhook(monkeypatch):
    sent = []

    class _Response:
        def close(self):
            pass

    def urlopen(request, timeout):
        sent.append((request.full_url, json.loads(request.data)))
        return _Response()

    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://hooks.example.test/x")
    monkeypatch.setattr(internal_api.urllib.request, "urlopen", urlopen)

    internal_api.notify_failure(
        {
            "task_instance": _TaskInstance(),
            "run_id": "r1",
            "exception": RuntimeError("Job j1 failed"),
        }
    )

    url, payload = sent[0]
    assert url == "https://hooks.example.test/x"
    assert payload["text"] == payload["content"]
    assert "wiki_dreaming.run_dreaming" in payload["text"] and "Job j1 failed" in payload["text"]


def test_failure_alert_is_skipped_without_url_and_never_raises(monkeypatch):
    def boom(request, timeout):
        raise OSError("network down")

    monkeypatch.setattr(internal_api.urllib.request, "urlopen", boom)
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    internal_api.notify_failure({"task_instance": _TaskInstance()})

    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://hooks.example.test/x")
    internal_api.notify_failure({"task_instance": _TaskInstance()})

    monkeypatch.setenv("ALERT_WEBHOOK_URL", "hooks.example.test/no-scheme")
    internal_api.notify_failure({"task_instance": _TaskInstance()})
