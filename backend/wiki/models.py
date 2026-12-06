"""PostgreSQL 단일 진실 공급원(SoT) DB 모델 정의 예정 위치 (Day 1 T02 확정).

설계 명세 기준 11개 테이블 (전 테이블 PK: UUID, 시간: UTC TIMESTAMPTZ):
1.  topic            - 관심 토픽 자동 수집 (MVP 3)
2.  source_document  - 원문 문서 (RawDocument)
3.  source_version   - 불변 원문 버전 (UPDATE 금지, UNIQUE(document_id, content_hash))
4.  source_chunk     - 인용 가능한 원문 구간 (스니펫/출처 코드 검증)
5.  wiki_schema      - 정리 규칙 (preset | chat)
6.  wiki_page        - 개념별 위키 문서 (user_edited 보호 플래그)
7.  wiki_version     - 불변 위키 버전 이력 (body_md, sentences_json, change_summary)
8.  wiki_citation    - 문장-원문 출처 매핑 (source_chunk_id + quote_text 검증)
9.  proposal         - Dreaming 변경 제안 (conflict | delete | user_edited)
10. job              - 비동기 작업 상태 (queued | running | succeeded | failed)
11. chat_log         - RAG 챗봇 질문/답변 기록 (keyword | vector | hybrid)
"""
