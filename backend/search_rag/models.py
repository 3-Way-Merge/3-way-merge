"""search_rag 앱 DB 모델 정의 예정 위치 (Day 1 T02 확정).

11개 테이블 중 아래 1개를 이 앱에 둔다. 컬럼·제약조건은 `docs/DB_SPEC.md`,
앱별 배치는 `docs/TECH_SPEC.md` §2.1 기준 (PK: UUID, 시간: UTC TIMESTAMPTZ).

11. chat_log - RAG 챗봇 질문/답변 기록 (keyword | vector | hybrid)
"""
