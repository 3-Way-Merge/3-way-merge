"""F09: 야간 Dreaming 배치 DAG.

증분 대조·보강·Proposal 분기 로직은 `wiki.services.run_dreaming`에 있다. 이 DAG는 Django ORM·
LangChain을 import하지 않고 `POST /api/internal/dreaming/run/`(`X-Internal-Token`)만 호출한다.
"""

from datetime import datetime

from airflow.decorators import dag, task
from internal_api import notify_failure, run_job


# UTC 18:00 = KST 03:00. 토픽 수집(KST 02:00)이 끝난 뒤 돈다
@dag(
    dag_id="wiki_dreaming",
    schedule="0 18 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    default_args={"retries": 1, "on_failure_callback": notify_failure},
    tags=["wiki"],
)
def wiki_dreaming():
    @task
    def run_dreaming():
        return run_job("/api/internal/dreaming/run/")

    run_dreaming()


wiki_dreaming()
