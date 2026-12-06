"""collector 앱 DB 모델 정의 예정 위치 (Day 1 T02 확정).

11개 테이블 중 아래 4개를 이 앱에 둔다. 컬럼·제약조건은 `docs/DB_SPEC.md`,
앱별 배치는 `docs/TECH_SPEC.md` §2.1 기준 (전 테이블 PK: UUID, 시간: UTC TIMESTAMPTZ).

1. topic            - 관심 토픽 자동 수집 (MVP 3)
2. source_document  - 원문 문서 (RawDocument)
3. source_version   - 불변 원문 버전 (UPDATE 금지, UNIQUE(document_id, content_hash))
4. source_chunk     - 인용 가능한 원문 구간 (스니펫/출처 코드 검증)
"""
