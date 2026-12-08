# LLM Wiki & Dreaming (`3-way-merge`)

Notion 필기와 관심 토픽 문서(뉴스·이슈·논문)를 스키마 기반으로 개념별 위키로 자동 컴파일·갱신(Dreaming)하고, 출처 기반 하이브리드 RAG 챗봇을 제공하는 웹 서비스입니다.

---

## 주요 기능 흐름 (6단계)
1. **진입**: Google OAuth 로그인 (Plan B: 데모 계정)
2. **수집**: Notion API · 단건 URL/PDF/텍스트 입력 · 관심 토픽 자동 수집(뉴스·RSS·arXiv) → 불변 원문(`SourceVersion`) 적재
3. **스키마 & 컴파일**: 프리셋 3종 / LLM 대화형 스키마 기반 위키 컴파일 + 출처 코드 검증 + `job_id` 폴링
4. **위키 워크스페이스**: 3단 UI(목록 · 마크다운 뷰어/에디터 · 출처 스니펫/챗봇), `user_edited` 보호
5. **Dreaming & 검수**: 야간 증분 대조(보강 자동 반영 vs 충돌/보호 구간 Proposal), 모닝 브리핑, Diff/롤백, 이슈 변천사 타임라인
6. **RAG 챗봇**: Elasticsearch(Nori + `dense_vector`) 하이브리드 검색 기반 출처 답변 및 10문항 검색 비교 평가

---

## 기술 스택
- **Frontend**: Vue 3, Vite, Pinia, Vue Router
- **Backend**: Python 3.11~3.14, Django, Django REST Framework
- **Database (SoT)**: PostgreSQL 16
- **Search / Vector**: Elasticsearch 8 (단일 노드, Nori + `dense_vector`, JVM 1~2GB)
- **Batch / Scheduler**: Apache Airflow (`LocalExecutor`)
- **Infra**: Docker Compose, Nginx (단일 8GB RAM 서버 기준)

---

## 팀원별 사용 폴더 & 소유권

병렬 개발 시 충돌을 막기 위해 **각 담당자는 본인 소유 폴더만 수정**하는 것을 원칙으로 합니다. 공용 폴더 수정이 필요할 때는 팀 합의 후 반영합니다.

| 담당자 | 역할 | 주 사용 폴더 (소유권) | 세부 작업 내용 |
| --- | --- | --- | --- |
| **최수빈 (팀원 1)** | 문서 수집 · 인프라 · 인증 | `backend/collector/`<br>`infra/` | - `backend/collector/auth/`: Google OAuth 로그인 · JWT (Plan B: 데모 계정)<br>- `backend/collector/ingest/`: Notion API · 단건 URL/PDF 수집 · 중복 차단<br>- `backend/collector/topic/`: 관심 토픽 자율 수집(뉴스·RSS·arXiv) · LLM 필터<br>- `backend/collector/models.py`: `Topic`, `SourceDocument`, `SourceVersion`, `SourceChunk`<br>- `backend/collector/views.py`: 원문 목록 · 스냅샷 조회 API<br>- `infra/`: Docker Compose(로컬/8GB 운영), Nginx HTTPS, DB 백업 |
| **홍석진 (팀원 2)** | 핵심 백엔드 · 컴파일 · Dreaming | `backend/wiki/`<br>`backend/dags/`<br>`backend/seeds/`<br>`backend/config/` | - `backend/wiki/models.py`: `WikiSchema`, `WikiPage`, `WikiVersion`, `WikiCitation`, `WikiRelation`, `Proposal`, `Job` (Day 1 11개 모델 통합 마이그레이션 담당)<br>- `backend/wiki/schema/`: 프리셋 3종 · LLM 대화형 스키마<br>- `backend/wiki/compiler/`: 스키마 기반 LLM 컴파일 · 내부 링크<br>- `backend/wiki/validator/`: 출처 코드 검증 · `job_id` 폴링<br>- `backend/wiki/review/`: Proposal 수락/거절, Diff/롤백, 브리핑, 타임라인 API<br>- `backend/wiki/views.py`: 위키 CRUD · 직접 편집(`user_edited`) 보호<br>- `backend/dags/`: Dreaming · 토픽 수집 Airflow DAG (내부 HTTP 엔드포인트 호출 래퍼)<br>- `backend/seeds/`: 가상 원문·위키 시드 5건, 프리셋 스키마 3종<br>- `backend/config/`: Django `settings.py` · `urls.py` 머지 전담 |
| **김혜현 (팀원 3)** | 프론트엔드 · ES · RAG 챗봇 | `frontend/`<br>`backend/search_rag/` | - `frontend/src/views/`: 3단 위키 워크스페이스(`WikiWorkspace.vue`), 타임라인(`Timeline.vue`)<br>- `frontend/src/components/`: 에디터, 출처 팝오버, 브리핑, Diff, Proposal, 챗봇 패널<br>- `frontend/src/mocks/`, `src/api/`: Day 1 예시 JSON Mock 및 API 연동<br>- `backend/search_rag/contracts.py`: `search_wiki`, `reindex_wiki_page` 공용 계약<br>- `backend/search_rag/models.py`: `ChatLog`<br>- `backend/search_rag/es_client.py`: ES Nori + `dense_vector` 섹션 색인/검색<br>- `backend/search_rag/chatbot.py`: 출처 기반 RAG 챗봇 API · 10문항 평가 |
| **공동** | 계약 · 프로젝트 공용 설정 | `AGENTS.md`(`CLAUDE.md`), `README.md`<br>`docs/` (`docs/contracts/`)<br>`.env.example`, `.github/`<br>`backend/requirements.txt` | - Day 1 계약(API 예시 JSON, ES 매핑, 함수 시그니처)<br>- 기술·DB·요구사항 명세, 일정, 팀 컨벤션 문서 |

---

## Monorepo 폴더 구조

```text
3-way-merge/
├── AGENTS.md                   # [공동] AI 에이전트 · 팀 병렬 개발 규칙 (필독)
├── CLAUDE.md                   # AGENTS.md symlink (Claude Code용)
├── README.md                   # [공동] 프로젝트 안내 및 폴더 소유권
├── .env.example                # [공동] 환경변수 템플릿
├── orca.yaml                   # [공동] Orca 워크스페이스 설정 스크립트 · 공용 명령
├── .githooks/                  # [공동] 브랜치 · 커밋 명명 규칙 검사 훅
├── docs/
│   ├── PLAN.md                 # [공동] 마일스톤 · 역할별 MVP 계획 · 통합 체크포인트 · Plan B
│   ├── WBS.md                  # [공동] T01~T27 · O01~O05 작업 목록 및 완료 기준
│   ├── SPEC.md                 # [공동] 요구사항 · 기능 · 테스트 + 아키텍처 · REST API · LLM 출력 · Dreaming 정책
│   ├── DB_SPEC.md              # [공동] PostgreSQL 12개 테이블 스키마 명세
│   ├── CONVENTIONS.md          # [공동] Git, 코드 스타일, API, DB 컨벤션
│   └── contracts/              # [공동] Day 1 계약 (API 예시 JSON, ES 매핑 JSON 등)
├── backend/
│   ├── config/                 # [홍석진] Django 프로젝트 공용 설정 (settings · urls 머지 전담)
│   ├── collector/              # [최수빈] 원문 모델, 인증(auth), Notion/URL 수집(ingest), 토픽(topic)
│   ├── wiki/                   # [홍석진] 위키·Job 모델, 스키마, 컴파일, 출처검증, 검수/타임라인
│   ├── dags/                   # [홍석진] Airflow DAG (내부 HTTP 엔드포인트만 호출하는 얇은 래퍼)
│   ├── search_rag/             # [김혜현] ES 색인, search_wiki/reindex_wiki_page, RAG 챗봇
│   └── seeds/                  # [홍석진] 가상 원문·위키 시드 5건 & 프리셋 스키마 3종
├── frontend/                   # [김혜현] Vue 3 3단 워크스페이스 · 검수 · 타임라인 · 챗봇 UI
└── infra/                      # [최수빈 / 공동] Docker Compose(로컬/운영), Nginx, 백업 스크립트
```

---

## Orca로 작업하기

팀원 모두 Orca로 작업합니다. 아래 두 설정은 저장소 파일로 공유되지 않으므로 각자 한 번씩 맞춥니다.

1. Orca 설정 → Git에서 두 항목을 바꿉니다.
   - **브랜치 접두사**: `접두사 없음` (기본값은 Git 사용자 이름을 붙여 `<type>/<WBS-ID>-<slug>` 형식을 깨뜨립니다)
   - **브랜치 및 워크트리 자동 이름 바꾸기**: 끔
2. 이 저장소를 Orca에 추가하고 워크스페이스를 만듭니다. 이름은 브랜치 이름에서 `/`를 `-`로 바꿔 짓습니다.
   ```bash
   orca worktree create --name feat-T05-notion-ingest --branch feat/T05-notion-ingest
   ```
3. 처음 만들 때 Orca가 `orca.yaml` 실행을 승인할지 묻습니다. 승인하면 아래가 자동으로 실행됩니다.
   - 명명 규칙 훅 켜기 (`git config core.hooksPath .githooks`)
   - `.env` 준비 (기본 체크아웃의 `.env`를 복사, 없으면 `.env.example`에서 생성)
   - `backend/.venv` 생성과 `backend/requirements.txt` 설치 (Python 3.11~3.14 필요. `python3`가 범위 밖이면 설치된 `python3.11`~`python3.14`를 찾아 씁니다)
   - `frontend/` 의존성 설치
4. `orca.yaml`의 공용 명령(`infra up`, `infra down`, `lint`, `test`, `frontend dev`)으로 같은 방식으로 실행합니다.

Orca 워크스페이스 밖(기본 체크아웃)에서 커밋한다면 훅을 직접 켭니다: `git config core.hooksPath .githooks`

---

## 초기 설정 가이드 (로컬)

1. 환경변수 파일 생성
   ```bash
   cp .env.example .env
   ```
2. 컨벤션 및 병렬 개발 계약 확인
   - [AGENTS.md](./AGENTS.md)
   - [docs/SPEC.md](./docs/SPEC.md) · [docs/DB_SPEC.md](./docs/DB_SPEC.md) · [docs/PLAN.md](./docs/PLAN.md)
   - [docs/CONVENTIONS.md](./docs/CONVENTIONS.md)
3. Docker Compose 로컬 인프라 실행 (골격 구성 후 서비스별 구현 진행)
   ```bash
   docker compose -f infra/docker-compose.yml up -d
   ```
