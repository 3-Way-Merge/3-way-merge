# AGENTS.md — 범용 LLM Wiki & Dreaming 협업 · 바이브코딩 규칙

이 문서는 3인 팀원과 AI 코딩 에이전트가 병렬 개발(2주 바이브코딩 스프린트) 시 충돌 없이 일관된 코드를 작성하기 위한 최상위 계약 문서입니다.

---

## 1. 프로젝트 핵심 요약
- **주제**: Notion 필기와 관심 토픽 문서(뉴스·이슈·논문)를 개념별 위키로 자동 컴파일·갱신(Dreaming)하고 출처 기반 RAG 챗봇을 제공하는 웹 서비스
- **핵심 스택**: Vue 3 (Vite) · Django REST Framework · PostgreSQL (SoT) · Elasticsearch 단일 노드(Nori + `dense_vector`) · Airflow (`LocalExecutor`) · Docker Compose (단일 8GB RAM 서버)
- **단계 구성**:
  - **Day 1**: 계약 잠금 (DB 모델, `snake_case` API 예시 JSON, 가상 시드 5건, 함수 시그니처, `AGENTS.md`)
  - **MVP 1**: Notion·URL/PDF 수집 → 프리셋 스키마 컴파일·출처 검증 → 3단 마크다운 에디터·스니펫 팝오버
  - **MVP 2**: Google OAuth, 야간 Dreaming DAG·모닝 브리핑·Diff/롤백·Proposal 승인, 대화형 스키마, ES 하이브리드 RAG 챗봇
  - **MVP 3**: 관심 토픽 자율 수집(뉴스·RSS·arXiv)·LLM 필터, 이슈 변천사 타임라인, 10문항 검색 비교 평가, HTTPS 배포

---

## 2. 디렉터리 소유권 (Monorepo 3인 분리)

에이전트와 팀원은 **담당 소유 디렉터리 밖의 코드를 임의로 수정하지 않습니다.** 공용 계약이나 타 영역 변경이 필요하면 먼저 이슈/PR로 합의합니다.

| 역할 | 담당 영역 | 소유 디렉터리 |
| --- | --- | --- |
| **최수빈 (팀원 1)** | 문서 수집 · 인프라 · 인증 | `backend/collector/`, `infra/` |
| **홍석진 (팀원 2)** | 핵심 백엔드 · 컴파일 · Dreaming | `backend/wiki/`, `backend/dags/`, `backend/seeds/` |
| **김혜현 (팀원 3)** | 프론트엔드 · ES · RAG 챗봇 | `frontend/`, `backend/search_rag/` |
| **공동** | 계약·공용 설정 | `AGENTS.md`, `docs/`, `backend/config/` |

---

## 3. 모듈 간 경계 및 Day 1 공용 계약

1. **`wiki/` ↔ `search_rag/` 경계**
   - `wiki/`와 `dags/`는 Elasticsearch 클라이언트를 직접 호출하지 않습니다.
   - 반드시 `backend/search_rag/contracts.py`에 정의된 두 공용 함수만 호출합니다.
     - `search_wiki(query: str, top_k: int = 5, mode: str = "hybrid") -> list[dict]`
     - `reindex_wiki_page(wiki_page_id: str) -> dict`
   - 통합 전 병렬 개발 시 `wiki/`는 DB `icontains` 기반 Mock을 사용하고, 2차 통합일에 실연동합니다.
2. **`frontend/` ↔ `backend/` 경계**
   - 모든 REST API 요청/응답 JSON 키는 **`snake_case`**를 사용합니다.
   - 프론트엔드는 `frontend/src/mocks/`의 예시 JSON(`VITE_USE_MOCK_API=true`)으로 선행 개발 후, 통합일에 실 API로 전환합니다.
3. **비동기 작업 계약**
   - 수집·컴파일·Dreaming·재색인 등 장시간 작업은 `202 Accepted`와 `job_id`를 반환합니다.
   - 프론트엔드는 2~3초 간격으로 `queued → running → succeeded | failed` 상태를 폴링합니다.

---

## 4. 절대 깨지면 안 되는 도메인 불변식 (Invariants)

1. **원문 불변성**: `source_version`은 절대 `UPDATE`하지 않습니다. 원문 수정 시 새 `version_no`를 생성하며, 동일 `(document_id, content_hash)` 재수집은 중복 생성을 차단합니다.
2. **출처 코드 검증**: LLM이 생성한 모든 문장은 `wiki_citation`을 통해 실제 존재하는 `source_chunk_id`와 `source_chunk.body_text`에 일치하는 `quote_text`를 가져야 합니다. 검증 실패 시 반영을 차단하고 이전 승인본을 유지합니다.
3. **직접 편집 보호 (`user_edited`)**: 사용자가 웹 에디터로 수정 저장한 문서는 `user_edited=True`가 되며, 동시 수정 시 `base_version` 불일치에 대해 `409 Conflict`를 반환합니다. Dreaming 배치는 충돌·삭제·보호 구간 변경을 자동 덮어쓰기하지 않고 반드시 `Proposal(status="pending")`으로 생성합니다.
4. **불변 위키 이력**: 롤백이나 제안 수락 시 과거 `wiki_version`을 수정/삭제하지 않고 항상 새로운 `version_no`를 추가합니다.
5. **RAG 할루시네이션 차단**: 검색 유사도가 임계값 미만이면 일반론으로 추측 답변하지 않고 근거 부족 보류 안내를 반환합니다.
6. **보안**: Notion API 토큰, LLM API 키, OAuth 시크릿 등 자격 정보는 DB `metadata_json`, `job.error_message`, 로그, 프론트엔드 응답에 절대 노출하지 않습니다.

---

## 5. 기술 · 운영 제약 및 Plan B 컷라인

- **시간 저장/표시**: DB와 API는 모두 **UTC (`TIMESTAMPTZ`)** 저장/전송, 프론트엔드 화면 표시만 **KST (`Asia/Seoul`)**로 변환합니다.
- **모의 LLM 스위치**: 개발·테스트 시 비용과 지연 방지를 위해 `USE_MOCK_LLM=true` 스위치를 유지합니다.
- **Airflow 작성 원칙**: Dreaming·토픽 수집 핵심 로직은 일반 Python 서비스 함수로 먼저 구현·테스트하고, `backend/dags/`의 DAG 파일은 해당 함수를 얇게 호출하는 래퍼로만 작성합니다.
- **8GB RAM 서버 제한**: Airflow는 `LocalExecutor`, Elasticsearch는 단일 노드(`ES_JAVA_OPTS=-Xms1g -Xmx1g`, 최대 2GB 이하)로 제한합니다.
- **지연 시 Plan B**:
  - D7 지연 시: Google OAuth → 사전 발급 데모 계정(`AUTH_MODE=demo`) 유지
  - D10 지연 시: 토픽 자율 수집 → 1개 채널(뉴스 또는 RSS)로 축소
  - OOM 반복 시: Elasticsearch → `backend/search_rag/` 내부만 PostgreSQL `pgvector`로 전환 (`search_wiki` / `reindex_wiki_page` 시그니처 유지)
- **비목표 (구현 금지)**: 회원가입·다중 사용자 권한, 지식 그래프 UI, PDF 내보내기, 경력기술서 생성.

---

## 6. Git · 커밋 · 코드 컨벤션

상세 규칙은 `docs/CONVENTIONS.md`를 따릅니다. 모든 커밋과 브랜치 작업 시 아래 형식을 지킵니다.

- **브랜치 네이밍**: `<type>/<WBS-ID>-<short-slug>` (예: `feat/T05-notion-ingest`, `fix/T16-es-nori-mapping`)
  - `main` 직접 push 지양, PR(타 파트 팀원 1명 이상 검토) 머지 원칙
- **커밋 메시지 (Conventional Commits)**: `<type>(<scope>): <변경 요약>`
  - `type`은 아래 8종 중 하나를 씁니다.

    | type | 용도 |
    | --- | --- |
    | `feat` | 사용자에게 보이는 새 기능 |
    | `fix` | 버그 수정 |
    | `refactor` | 동작 변화 없는 구조 개선 |
    | `docs` | 문서만 변경 |
    | `test` | 테스트 추가·수정 |
    | `chore` | 의존성·설정 등 잡무 |
    | `style` | 포맷·공백 등 의미 없는 코드 변경 |
    | `infra` | Docker Compose · Nginx · 배포 · CI |

  - `scope`는 변경한 소유 디렉터리 기준으로 하나만 씁니다: `collector`, `wiki`, `dags`, `search_rag`, `frontend`, `infra`, `contracts`, `docs`. 여러 영역에 걸친 저장소 공용 변경만 scope를 생략합니다(`chore: ...`).
  - 변경 요약은 영문 명령형 현재 시제로 쓰고(`add`, `fix` — `added`, `fixes` 아님), 소문자로 시작하며 마침표를 붙이지 않습니다. 제목 줄 전체는 72자 이내로 맞춥니다.
  - 본문은 선택이며, 제목과 빈 줄 하나로 띄우고 *무엇*이 아니라 *왜* 바꿨는지를 적습니다.
  - 공용 계약(API JSON, 함수 시그니처, DB 스키마)을 깨는 변경은 type 뒤에 `!`를 붙이고 본문 끝에 `BREAKING CHANGE: <영향과 대응>`을 적습니다.
  - 커밋 하나에는 논리적 변경 하나만 담습니다. 서로 다른 scope의 변경은 커밋을 나눕니다.
  - 예:
    - `feat(collector): reject duplicate source_version via content_hash`
    - `fix(search_rag): return empty list when score is below threshold`
    - `feat(contracts)!: rename reindex_wiki_page argument to page_id`
- **코드 포맷 · 린트**: Python은 `ruff check` / `ruff format`(`backend/pyproject.toml`), Vue는 `eslint` / `prettier`(`frontend/`) 기준으로 맞춥니다.

---

## 7. 참조 문서 지도 (에이전트 필독)

사용자가 작업 ID(`T01~T27`, `O01~O05`), 요구사항(`FR-01~FR-20`), 기능(`F01~F17`), 통합 시나리오(`IT01~IT09`) 또는 DB 스키마를 언급하면 엑셀을 직접 파싱하지 말고 아래 마크다운 명세를 먼저 읽고 완료 기준에 맞춰 구현합니다.

| 문서 | 언제 읽을 것인가 |
| --- | --- |
| `docs/WBS.md` | `T01~T27`, `O01~O05` 작업의 담당자·선행작업·완료 기준 확인 시 |
| `docs/SPEC.md` | `FR-01~FR-20` 요구사항, `F01~F17` 구현 위치, 단위/종합 테스트 체크포인트 확인 시 |
| `docs/DB_SPEC.md` | PostgreSQL 11개 테이블 컬럼·타입·제약조건(`UNIQUE`, FK, 불변 규칙) 확인 시 |
| `docs/CONVENTIONS.md` | Git 브랜치·커밋·PR 규칙, API 에러 포맷, 코드 스타일 상세 확인 시 |
| `docs/contracts/` | Day 1 계약(API 예시 JSON, ES 매핑 JSON) 확인 시 |
