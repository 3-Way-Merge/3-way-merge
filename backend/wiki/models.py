"""wiki 앱 DB 모델 정의 예정 위치 (Day 1 T02 확정).

11개 테이블 중 아래 6개를 이 앱에 둔다. 컬럼·제약조건은 `docs/DB_SPEC.md`,
앱별 배치는 `docs/TECH_SPEC.md` §2.1 기준 (전 테이블 PK: UUID, 시간: UTC TIMESTAMPTZ).

5.  wiki_schema      - 정리 규칙 (preset | chat)
6.  wiki_page        - 개념별 위키 문서 (user_edited 보호 플래그)
7.  wiki_version     - 불변 위키 버전 이력 (body_md, sentences_json, change_summary)
8.  wiki_citation    - 문장-원문 출처 매핑 (source_chunk_id + quote_text 검증)
9.  proposal         - Dreaming 변경 제안 (conflict | delete | user_edited)
10. job              - 비동기 작업 상태 (queued | running | succeeded | failed)

1~4번(topic, source_*)은 `collector/models.py`, 11번(chat_log)은 `search_rag/models.py`.
"""
