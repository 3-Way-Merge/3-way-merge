# 시드 데이터 (`backend/seeds/`)

Day 1 ~ MVP 1 병렬 개발 및 시연용 고정 데이터 위치입니다.

- **가상 원문 시드 5건 + 가상 위키 5건 (Day 1, 홍석진)**: 초기 2 · 보강 1 · 충돌 1 · 노이즈 1 구성의 가상 Notion 필기/기사와 그에 대응하는 위키. 최수빈이 T04에서 수집 입력으로 검수
- **프리셋 WikiSchema 3종 (T08, 홍석진)**: `이슈 브리핑`, `논문 리서치`, `개념 위키`

## 가상 원문 5건 (`sources/`)

| 파일 | 역할 | 제목 |
| --- | --- | --- |
| `01-initial-rag-notes.md` | 초기 | RAG 스터디 노트 |
| `02-initial-search-notes.md` | 초기 | 검색 기법 정리: BM25와 벡터 검색 |
| `03-reinforce-hybrid-rrf.md` | 보강 | 하이브리드 검색에서 RRF를 쓰는 이유 |
| `04-conflict-chunk-size.md` | 충돌 | 청크 크기 권장값을 다시 본다 |
| `05-noise-cafe-review.md` | 노이즈 | 성수동 카페 방문 후기 |

## 가상 위키 5건 (`wiki/`)

1. `rag` — RAG (검색 증강 생성) (`wiki/rag.json`)
2. `embedding` — 임베딩 (`wiki/embedding.json`)
3. `bm25` — BM25 (`wiki/bm25.json`)
4. `hybrid-search` — 하이브리드 검색 (`wiki/hybrid-search.json`)
5. `chunking` — 청킹 (`wiki/chunking.json`)

## DB 적재 방법

`backend/`에서 마이그레이션을 적용한 뒤 `demo` fixture를 적재합니다.

```bash
python manage.py migrate
python manage.py loaddata demo
```

- `demo.json`에는 `demo@local` 사용자 1명, 프리셋 스키마 3건(`schemas.json`), **초기 원문 2건**(`01-initial-rag-notes.md`, `02-initial-search-notes.md`)과 그 청크, 그리고 **위키 5건**과 출처 인용만 들어갑니다.
- 나머지 원문 3건(보강·충돌·노이즈)은 Dreaming 시연 시 수집할 입력이므로 `demo.json`에 포함하지 않습니다.

## Fixture 재생성 방법

원문(`sources/`), 위키(`wiki/`), 메타데이터(`manifest.json`)를 수정한 뒤 `backend/`에서 아래 명령으로 `demo.json`을 다시 생성합니다.

```bash
python seeds/build_fixture.py
```

출력 경로를 지정하려면 인자로 넘깁니다(`python seeds/build_fixture.py /path/to/out.json`). 같은 입력에 대해 항상 바이트 단위로 동일한 JSON을 출력하며, 인용된 `source_chunk_id`와 `quote_text`가 생성된 청크와 일치하는지 검사합니다.

## 프리셋 스키마 (`schemas.json`)

`[{"order", "name", "rules_json"}]` 형식의 배열이며 `build_fixture.py`가 `demo.json`에 `wiki_schema` 3건(`mode=preset`, `revision=1`)으로 옮깁니다. `order`가 시드 ID의 `wiki_schema` 순번입니다. 시드 위키 5건의 `wiki_version.schema_id`는 `order` 1인 `개념 위키`입니다.

## `content_hash` 계산 기준

- `SourceVersion.content_hash`는 `sources/` 원본 파일 바이트의 SHA-256 16진수 해시입니다.
- 향후 수집기가 본문을 정규화한 뒤 해시를 계산하게 되면 이 값과 달라질 수 있습니다.

## 시드 ID 규칙

모든 UUID 기본키는 아래 형식으로 결정론적으로 부여합니다.

```text
{테이블번호:08d}-0000-4000-8000-{순번:012d}
```

- 테이블 번호: `source_document` = `2`, `source_version` = `3`, `source_chunk` = `4`, `wiki_schema` = `5`, `wiki_page` = `6`, `wiki_version` = `7`, `wiki_citation` = `8`
- 순번:
  - `source_document`, `source_version`: 원문 순번(`1`부터)
  - `source_chunk`: `{문서순번:06d}{ordinal:06d}` (예: 1번 문서 2번째 문단 → `00000004-0000-4000-8000-000001000002`)
  - `wiki_schema`: `schemas.json`의 `order`
  - `wiki_page`, `wiki_version`: `manifest.json`의 위키 순번(`1`~`5`)
  - `wiki_citation`: 위키 순서·문장 순서·인용 순서대로 `1`부터 증가
