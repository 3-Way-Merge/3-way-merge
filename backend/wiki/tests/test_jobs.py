import time

import pytest
from rest_framework.test import APIClient

from wiki.errors import CitationVerificationFailed
from wiki.jobs import start_job
from wiki.models import Job

JOB_KEYS = {
    "job_id",
    "job_type",
    "status",
    "result_summary",
    "error_message",
    "started_at",
    "finished_at",
}


def _wait_until_finished(job_id):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = Job.objects.get(pk=job_id)
        if job.status in (Job.Status.SUCCEEDED, Job.Status.FAILED):
            return job
        time.sleep(0.05)
    pytest.fail(f"Job {job_id}이 5초 안에 끝나지 않았다")


@pytest.mark.django_db(transaction=True)
def test_succeeded_job_is_returned_by_jobs_endpoint(settings):
    settings.DEV_BYPASS_AUTH = True
    summary = {"documents_collected": 1, "versions_created": 1, "source_document_ids": []}

    job = start_job("collect", "a" * 64, lambda: summary)
    finished = _wait_until_finished(job.pk)
    response = APIClient().get(f"/api/jobs/{job.pk}/")

    assert finished.status == Job.Status.SUCCEEDED
    assert response.status_code == 200
    assert set(response.json()) == JOB_KEYS
    assert response.json()["result_summary"] == summary


@pytest.mark.django_db(transaction=True)
def test_failed_job_records_generic_error_without_exception_text(caplog):
    def boom():
        raise RuntimeError("secret-xyz")

    job = start_job("collect", "b" * 64, boom)
    finished = _wait_until_finished(job.pk)

    assert finished.status == Job.Status.FAILED
    assert finished.error_message == "INTERNAL_ERROR: 작업 중 오류가 발생했습니다."
    assert "secret-xyz" not in finished.error_message
    assert "RuntimeError" in caplog.text
    assert "secret-xyz" not in caplog.text


@pytest.mark.django_db(transaction=True)
def test_failed_job_records_domain_error_code_and_fixed_text():
    def fail():
        raise CitationVerificationFailed({"secret": "secret-xyz"})

    job = start_job("compile", "c" * 64, fail)
    finished = _wait_until_finished(job.pk)

    assert finished.status == Job.Status.FAILED
    assert finished.error_message == (
        "CITATION_VERIFICATION_FAILED: 인용문이 원문 구간과 일치하지 않아 위키 반영을 중단했습니다."
    )
