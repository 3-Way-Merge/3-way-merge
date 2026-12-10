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
