"""F09: 야간 Dreaming 배치 Airflow DAG (MVP 2 구현 예정).

원칙:
- 증분 대조·보강·Proposal 분기 핵심 로직은 `wiki` 서비스 함수로 먼저 구현하고 테스트한다.
- 이 DAG 파일은 Airflow(LocalExecutor) 스케줄링만 담당하며, Django ORM·LangChain을 import하지 않고
  `POST /api/internal/dreaming/run/`(`X-Internal-Token` 헤더)만 호출한다.
"""
