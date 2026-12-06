# Day 1 계약 잠금 (`docs/contracts/`)

Day 1 (T02)에 3인 병렬 개발을 위해 잠그는 공용 계약 산출물 위치입니다.

## 확정 예정 파일
- `api_examples.json`: `snake_case` 기준 핵심 REST API 요청/응답 예시 JSON (프론트엔드 Mock 선행 개발 기준)
- `es_wiki_sections_mapping.json`: Elasticsearch 위키 소제목 단위 인덱스 매핑 (Nori + `dense_vector`)
- `function_signatures.md`: `search_wiki(query, top_k, mode)` 및 `reindex_wiki_page(wiki_page_id)` 입출력 스키마
  - 실제 파이썬 스텁 위치: `backend/search_rag/contracts.py`
