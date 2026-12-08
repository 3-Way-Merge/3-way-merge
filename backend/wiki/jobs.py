"""202로 응답하는 엔드포인트가 쓰는 비동기 Job 실행 (docs/SPEC.md §5 공용 백엔드 기반)."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from django.db import connection, transaction
from django.utils import timezone

from wiki.models import Job

logger = logging.getLogger(__name__)

FAILURE_MESSAGE = "INTERNAL_ERROR: 작업 중 오류가 발생했습니다."

_executor = ThreadPoolExecutor()


def start_job(job_type: str, input_hash: str, func: Callable[[], dict | None]) -> Job:
    job = Job.objects.create(job_type=job_type, input_hash=input_hash)
    # 커밋 전에 스레드가 돌면 아직 보이지 않는 Job 행을 읽게 된다
    transaction.on_commit(lambda: _executor.submit(_run, job.pk, func))
    return job


def _run(job_id, func: Callable[[], dict | None]) -> None:
    jobs = Job.objects.filter(pk=job_id)
    try:
        jobs.update(status=Job.Status.RUNNING, started_at=timezone.now())
        try:
            result = func()
        except Exception:
            # 예외 문구에 자격 정보가 섞일 수 있어 DB에는 고정 문구만 남긴다
            logger.exception("Job %s failed", job_id)
            jobs.update(
                status=Job.Status.FAILED,
                error_message=FAILURE_MESSAGE,
                finished_at=timezone.now(),
            )
        else:
            jobs.update(
                status=Job.Status.SUCCEEDED,
                result_summary=result,
                finished_at=timezone.now(),
            )
    finally:
        connection.close()
