"""F04: 관심 토픽 자율 수집 DAG.

수집·신규성 필터 로직은 `collector`(최수빈)의 `POST /api/internal/topics/collect/`에 있다.
이 DAG는 Django ORM·LangChain을 import하지 않고 그 엔드포인트(`X-Internal-Token`)만 호출한다.
"""

from datetime import datetime

from airflow.decorators import dag, task
from internal_api import notify_failure, run_job


# UTC 17:00 = KST 02:00. 새 원문은 한 시간 뒤 wiki_dreaming(KST 03:00)이 위키에 반영한다
@dag(
    dag_id="topic_collect",
    schedule="0 17 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    default_args={"retries": 1, "on_failure_callback": notify_failure},
    tags=["collector"],
)
def topic_collect():
    @task
    def collect_topics():
        return run_job("/api/internal/topics/collect/")

    collect_topics()


topic_collect()
