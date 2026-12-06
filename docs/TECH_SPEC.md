# 기술 명세서 (`docs/TECH_SPEC.md`)

> 시스템 아키텍처, 앱별 모델 배치, Elasticsearch 인덱스, REST API, LLM 입출력, Dreaming 정책의 기준 문서입니다.
> 테이블 컬럼·타입·제약조건은 `docs/DB_SPEC.md`, 요구사항·기능 매핑·테스트는 `docs/SPEC.md`가 기준입니다.
> 여기에 없는 엔드포인트·필드가 필요하면 코드보다 이 문서를 먼저 고칩니다(`AGENTS.md` §2).

---

## 1. 시스템 아키텍처

```text
[Vue.js 3단 UI (김혜현)]
        │  HTTPS REST API (snake_case, JWT / DEV_BYPASS_AUTH)
        ▼
[DRF 단일 백엔드 서버 — Gunicorn 2w/4t]
   ├── collector/  (최수빈): OAuth, Notion/URL/PDF/토픽 수집, 원문 조회
   ├── wiki/       (홍석진): 스키마, LLM 컴파일·출처 검증, Dreaming, Diff/Proposal
   └── search_rag/ (김혜현): ES 섹션 색인, 하이브리드 검색, RAG 챗봇 API
        │                              │
        ▼                              ▼
[PostgreSQL (11개 테이블)]     [Elasticsearch 단일 노드]
   (단일 진실 공급원 SoT)        (JVM 1~2GB, Nori + dense_vector)
        ▲
        │  내부 HTTP 호출 (POST /api/internal/..., X-Internal-Token)
[Airflow LocalExecutor] ── 야간 Dreaming DAG / 토픽 정기 수집 DAG
```

### 외부 연동 및 파싱 범위
- **Notion 연동**: Internal Integration Token(`ntn_...`) 방식. 제목·문단·리스트·코드블록·토글·이미지만 정식 Markdown 변환, 특수 블록(표·콜아웃·동기화 블록)은 평문 폴백. 만료 이미지 URL은 로컬 스토리지(`LOCAL_MEDIA_ROOT`)에 다운로드 후 영구 경로로 치환.
- **모델 설정** (`.env.example`에 고정, 코드에 모델명을 하드코딩하지 않음):
  - 메인 LLM (컴파일·Dreaming·RAG 답변): `LLM_MODEL` 1종
  - 경량 LLM (토픽 신규성 필터·개발 테스트): `LLM_LIGHT_MODEL` 1종
  - 임베딩 모델: `EMBEDDING_MODEL` 1종 + 벡터 차원수 `EMBEDDING_DIM` (예: `text-embedding-3-small`, `1536`차원). 차원수는 ES 매핑과 일치해야 하므로 모델을 바꾸면 인덱스를 다시 만듭니다.
- **내부 엔드포인트 인증**: Airflow는 `X-Internal-Token` 헤더에 `INTERNAL_API_TOKEN` 값을 실어 호출하고, 백엔드는 값이 다르면 `401`을 반환합니다.

---

## 2. 데이터 모델 (PostgreSQL 11개 테이블 + ES 1개 인덱스)

### 2.1 앱별 모델 배치

컬럼·타입·제약조건은 `docs/DB_SPEC.md`가 기준이며 여기서는 어느 앱에 두는지만 정합니다.

| 앱 (소유) | 모델 → 테이블 |
| --- | --- |
| `collector` (최수빈) | `Topic` → `topic`, `SourceDocument` → `source_document`, `SourceVersion` → `source_version` *(불변)*, `SourceChunk` → `source_chunk` |
| `wiki` (홍석진) | `WikiSchema` → `wiki_schema`, `WikiPage` → `wiki_page`, `WikiVersion` → `wiki_version` *(불변)*, `WikiCitation` → `wiki_citation`, `Proposal` → `proposal`, `Job` → `job` |
| `search_rag` (김혜현) | `ChatLog` → `chat_log` |

- 테이블명은 Django 기본값(`<app>_<model>`)이 아니라 위 이름을 `Meta.db_table`로 지정합니다.
- 앱 사이 FK(`wiki_citation.source_chunk_id` → `collector.SourceChunk` 등)는 문자열 참조(`"collector.SourceChunk"`)로 선언해 순환 import를 피합니다.

### 2.2 Elasticsearch 인덱스: `wiki_sections`
- 문서 단위: 최신 `WikiPage`의 소제목(H2/H3) 섹션 1개 = ES 문서 1건
- 매핑 필드:
  - `wiki_page_id` (`keyword`)
  - `version_id` (`keyword`)
  - `section_title` (`text`, Nori 분석기)
  - `content` (`text`, Nori 분석기)
  - `embedding` (`dense_vector`, dims=`EMBEDDING_DIM`, similarity=`cosine`)
  - `citations` (`object` 배열: `source_chunk_id`, `quote_text`, `original_url`, `collected_at`)
- `search_wiki`의 반환 항목은 이 필드명을 그대로 씁니다(`backend/search_rag/contracts.py`).

---

## 3. 핵심 REST API 명세 (`snake_case`)

경로·메서드는 이 표가 기준입니다. 에러 응답 포맷과 에러 코드는 `docs/CONVENTIONS.md` §3, 요청/응답 예시 JSON은 `docs/contracts/`에 둡니다.

### 3.1 인증 및 수집 (`collector/`)
| Method | Endpoint | 설명 | 비고 |
| --- | --- | --- | --- |
| `POST` | `/api/auth/google/` | Google OAuth 코드 검증 및 JWT 발급 | MVP 2 (MVP 1은 `DEV_BYPASS_AUTH`) |
| `POST` | `/api/sources/notion/` | Notion 토큰·페이지 등록 및 수집 시작 | `202` + `job_id` |
| `POST` | `/api/sources/upload/` | URL·PDF·텍스트 단건 입력 | `content_hash` 중복 시 `409` |
| `GET` | `/api/sources/` | 수집된 원문 목록 조회 | |
| `GET` | `/api/chunks/{chunk_id}/` | 출처 `[1]` 팝오버용 원문 스니펫·원본 URL 조회 | |
| `GET/POST/DELETE` | `/api/topics/` | 관심 토픽 등록·목록·삭제 | MVP 3 |

### 3.2 스키마 · 컴파일 · 위키 · Dreaming (`wiki/`)
| Method | Endpoint | 설명 | 비고 |
| --- | --- | --- | --- |
| `GET/POST` | `/api/schemas/` | 프리셋 스키마 조회 및 선택 | |
| `POST` | `/api/schemas/chat/` | LLM 대화형 커스텀 스키마 생성·수정 | MVP 2 |
| `POST` | `/api/wiki/compile/` | 선택 원문 + 스키마 기반 비동기 컴파일 시작 | `202` + `job_id` |
| `GET` | `/api/jobs/{job_id}/` | 비동기 작업 상태 및 `result_summary` 폴링 | 2~3초 간격 |
| `GET` | `/api/wiki/pages/` | 위키 문서 목록 및 승인 대기 `proposal` 건수 | |
| `GET/PUT` | `/api/wiki/pages/{page_id}/` | 위키 상세 조회(출처 포함) / 직접 편집 저장 | `base_version_no` 불일치 시 `409`, 저장 시 `user_edited=True` + 재색인 |
| `GET` | `/api/wiki/pages/{page_id}/versions/` | 버전 목록, Diff 비교, 이슈 변천사 타임라인 | MVP 2~3 |
| `POST` | `/api/wiki/pages/{page_id}/rollback/` | 특정 `version_no`로 되돌리기 | 새 버전 생성 + 재색인 |
| `GET` | `/api/proposals/` | 승인 대기 제안 목록 | |
| `POST` | `/api/proposals/{proposal_id}/decision/` | 제안 `accept` 또는 `reject` | `accept` 시 새 버전 + 재색인 |
| `GET` | `/api/briefing/latest/` | 최근 야간 Dreaming 모닝 브리핑 요약 | `Job.result_summary` 기반 |
| `POST` | `/api/internal/dreaming/run/` | Airflow 전용 Dreaming 실행 트리거 | `X-Internal-Token` 필수 |
| `POST` | `/api/internal/topics/collect/` | Airflow 전용 토픽 자율 수집 트리거 | `X-Internal-Token` 필수 |

### 3.3 검색 및 RAG 챗봇 (`search_rag/`)
| Method | Endpoint | 설명 | 비고 |
| --- | --- | --- | --- |
| `POST` | `/api/chat/` | 하이브리드 검색 기반 RAG 질문·답변 생성 | `retrieval_mode` 파라미터 지원(평가용) |
| `GET` | `/api/chat/logs/` | 최근 대화 이력 조회 | |

---

## 4. AI 입출력 및 Dreaming 정책

### 4.1 컴파일 출력 포맷 (Pydantic v2 검증)
```json
{
  "title": "SQL JOIN 정리",
  "slug": "sql-join",
  "change_summary": "LEFT JOIN 개념과 NULL 처리 예제 추가",
  "body_md": "## LEFT JOIN\n왼쪽 테이블의 모든 행을 유지합니다.[1]",
  "sentences": [
    {
      "sentence_id": "s1",
      "text": "왼쪽 테이블의 모든 행을 유지합니다.",
      "citations": [
        {
          "source_chunk_id": "uuid-of-source-chunk",
          "quote_text": "LEFT JOIN은 왼쪽 테이블 기준으로 매칭되지 않으면 NULL"
        }
      ]
    }
  ]
}
```

### 4.2 Dreaming 자동 반영 vs Proposal 분기 기준
- **자동 반영 (새 `WikiVersion` 생성 + `reindex_wiki_page`)**:
  - 기존 위키에 없던 새 개념 페이지 생성
  - 기존 설명과 모순되지 않는 단순 보강·예제·최신 사실 추가 (`user_edited=False`인 경우)
- **`Proposal` 생성 (사람 검수 대기)**:
  - 기존 위키의 핵심 정의·수치·결론과 **충돌(conflict)**하는 새 원문 발견
  - 기존 섹션이나 문장의 **삭제(delete)**가 필요한 경우
  - 사용자가 직접 수정해 보호 표시된 **`user_edited=True`** 문서를 변경하려는 경우
