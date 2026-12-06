# 요구사항 · 기능 · 테스트 명세 (`docs/SPEC.md`)

> 원본 산출물: `docs/LLM_Wiki_프로젝트산출물_12월20일계획_v2.xlsx` (`1. 요구사항정의서`, `4. 사용자 인터페이스`, `8. 기능구현`, `9. 단위테스트`, `10. 종합테스트` 기준)

---

## 1. 기능 요구사항 (`FR-01` ~ `FR-20`)

| ID | 단계 | 우선순위 | 명칭 | 핵심 요구사항 & 해결방안 | 검수 기준 |
| --- | --- | --- | --- | --- | --- |
| **FR-01** | MVP 2 | P1 | Google OAuth 로그인 | Google 로그인 → JWT/세션 발급 (D7 지연 시 Plan B: 데모 계정) | 비인가 보호 API 401 차단, 로그인 후 진입 확인 |
| **FR-02** | MVP 1 | P0 | Notion API 연동 및 수집 | 제목·문단·리스트·코드·토글·이미지 Markdown 변환(특수 블록 평문 폴백), 이미지 로컬 영구 저장 | 시연 Notion 5건 수집 및 이미지·링크 누락 없음 |
| **FR-03** | MVP 1 | P0 | 단건 입력 및 중복 방지 | URL·PDF·텍스트 직접 입력, `SourceDocument` + 불변 `SourceVersion`, `UNIQUE(document_id, content_hash)` | 동일 URL/해시 재수집 중복 미생성, 수정본은 새 버전 저장 |
| **FR-04** | MVP 3 | P1 | 관심 토픽 자동 수집 | 토픽 키워드로 뉴스·RSS·arXiv 정기 수집 + 기존 위키 대비 LLM 관련도·신규성 필터 (지연 시 1채널 축소) | 관심 토픽 등록 후 신규 기사만 선별 적재 |
| **FR-05** | MVP 1 | P0 | 프리셋 스키마 선택 | 기본 프리셋 3종(이슈 브리핑, 논문 리서치, 개념 위키) `WikiSchema` 시드 및 선택 API | 선택한 프리셋 목차·분류 규칙대로 위키 생성 |
| **FR-06** | MVP 2 | P1 | 대화형 스키마 설정 | LLM 대화로 분류 기준·목차·질문 보존 규칙을 커스텀 `WikiSchema` JSON으로 생성·수정 (미리보기 후 revision 저장) | 대화 결과 새 `WikiSchema` 저장 및 다음 컴파일 반영 |
| **FR-07** | MVP 1 | P0 | 비동기 LLM 컴파일·출처 검증 | `202 Accepted` + `job_id`(2~3초 폴링), `source_chunk_id`·`quote_text` 코드 검증, 모의 LLM 스위치 | 없는 출처 ID나 틀린 인용문 반영 차단 및 이전 승인본 유지 |
| **FR-08** | MVP 1 | P2 | 내부 링크 자동 연결 | 기존 `WikiPage` 제목 사전 매칭 후 `[[문서명]]` 마크다운 내부 링크 렌더링 | 본문 `[[개념명]]` 클릭 시 해당 위키 문서 이동 |
| **FR-09** | MVP 1 | P0 | 3단 위키 워크스페이스 | 좌측(목록·승인대기 배지), 중앙(뷰어·편집기·Diff), 우측(출처 스니펫·챗봇) 3단 UI | 3단 레이아웃 문서 전환 및 패널 동작 오류 없음 |
| **FR-10** | MVP 1 | P1 | 출처 인라인 스니펫 미리보기 | 위키 문장 `[1]` 클릭 시 수집 당시 불변 `SourceChunk` 2~3줄 발췌문과 `original_url` 팝오버 표시 | 정확한 날짜의 발췌 스니펫과 원본 링크 확인 |
| **FR-11** | MVP 1 | P0 | 웹 마크다운 에디터·수정 보호 | 기성 마크다운 에디터(Toast UI/TipTap) 편집·저장, 새 `WikiVersion` 생성, `user_edited=True`, `base_version_no` 불일치 `409` | 직접 수정 후 `user_edited` 활성화 및 자동 덮어쓰기 차단 |
| **FR-12** | MVP 2 | P0 | 야간 Dreaming 배치 | 독립 Python 서비스 함수 → 내부 HTTP 엔드포인트(`/api/internal/dreaming/run/`) → Airflow(`LocalExecutor`) DAG가 호출, 보강 자동 반영 vs 충돌·삭제·보호 구간 Proposal 분리 | 보강은 자동 새 버전, 충돌·보호 구간은 `Proposal(pending)` 생성 |
| **FR-13** | MVP 2 | P1 | 모닝 브리핑 카드 | `Job.result_summary` JSON 집계 API + 상단 요약 카드(읽은 원문 수, 자동 보강 수, 승인 대기 제안 수) | 배치 완료 후 접속 시 갱신·대기 건수 정확 표시 |
| **FR-14** | MVP 2 | P0 | 변경 제안(Proposal) 수락·거절 | 기존 문장·변경안·근거 원문 3단 비교, `base_version_id` 검증 후 수락 → 새 버전 + `reindex_wiki_page()` | 제안 수락 시 새 버전 반영 및 ES 검색 결과 즉시 갱신 |
| **FR-15** | MVP 2 | P0 | 버전 Diff 비교 및 되돌리기 | `diff2html` 등 기성 Diff 뷰어로 전후 비교, 롤백 시 과거 버전 수정 없이 새 버전 생성(불변 이력) | 어제/오늘 버전 차이 하이라이트 및 이전 버전 복구 |
| **FR-16** | MVP 3 | P1 | 이슈 변천사 타임라인 뷰 | `WikiVersion.change_summary` + 연결 원문 날짜 목록 타임라인 API/UI | 특정 이슈 위키의 날짜별 변화 흐름과 근거 원문 열람 |
| **FR-17** | MVP 2 | P0 | ES 위키 섹션 단위 임베딩·재색인 | 위키 생성·Dreaming·제안 수락·편집 시 소제목(H2/H3) 단위 Nori + `dense_vector` 재색인 (`reindex_wiki_page`) | 위키 갱신 직후 해당 섹션 텍스트·벡터 ES 반영 |
| **FR-18** | MVP 2 | P0 | 하이브리드 검색 모듈 | Nori + kNN 결합 공용 함수 `search_wiki(query, top_k, mode)` (연동 전 DB `icontains` Mock 사용) | Dreaming과 RAG 챗봇이 동일 `search_wiki`로 상위 섹션 조회 |
| **FR-19** | MVP 2 | P0 | 출처 기반 RAG 챗봇 | 우측 패널 질문 답변 + 유사도 임계값 미만 보류 안내 + 위키 섹션/원문 출처 JSON 반환 | 출처 클릭 시 위키 섹션 이동 및 근거 부족 질문 보류 확인 |
| **FR-20** | MVP 3 | P0 | 검색 평가 및 HTTPS 실서버 배포 | 10문항 키워드·벡터·하이브리드 Hit@3/지연 비교 + 8GB HTTPS 배포·메모리 제한·DB 백업 | 실서버 HTTPS 전체 시연 통과 및 10문항 비교표 실측 기록 |

---

## 2. 기능 구현 매핑 (`F01` ~ `F17`)

| ID | 기능명 | 담당 | 예정 경로 | 요구사항 | WBS |
| --- | --- | --- | --- | --- | --- |
| **F01** | Google OAuth 인증 | 최수빈 | `backend/collector/auth/` | FR-01 | T14 |
| **F02** | Notion·단건 수집기 | 최수빈 | `backend/collector/ingest/` | FR-02, FR-03 | T05, T06 |
| **F03** | 원문 조회·증분·이미지 | 최수빈 | `backend/collector/views.py` | FR-02, FR-10 | T07, T19 |
| **F04** | 토픽 자율 수집·필터링 | 최수빈 | `backend/collector/topic/` | FR-04 | T22 |
| **F05** | 스키마 관리(프리셋·대화) | 홍석진 | `backend/wiki/schema/` | FR-05, FR-06 | T08, T18 |
| **F06** | LLM 컴파일·내부 링크 | 홍석진 | `backend/wiki/compiler/` | FR-07, FR-08 | T09 |
| **F07** | 출처 검증·Job 폴링 | 홍석진 | `backend/wiki/validator/` | FR-07 | T10 |
| **F08** | 위키 CRUD·수정 보호 | 홍석진 | `backend/wiki/views.py` | FR-11 | T10 |
| **F09** | Dreaming 배치(Airflow) | 홍석진 | `backend/dags/dreaming_dag.py` | FR-12 | T15 |
| **F10** | Proposal·Diff·브리핑·타임라인 | 홍석진 | `backend/wiki/review/` | FR-13~16 | T18, T23 |
| **F11** | ES 섹션 색인·하이브리드 검색 | 김혜현 | `backend/search_rag/es_client.py` | FR-17, FR-18 | T16 |
| **F12** | 출처 기반 RAG 챗봇 API | 김혜현 | `backend/search_rag/chatbot.py` | FR-19 | T17 |
| **F13** | 3단 위키·마크다운 에디터 UI | 김혜현 | `frontend/src/views/WikiWorkspace.vue` | FR-09~11 | T11, T12 |
| **F14** | 브리핑·Diff·Proposal·챗봇 UI | 김혜현 | `frontend/src/components/` | FR-13~15, FR-19 | T17 |
| **F15** | 토픽·타임라인 UI & 검색 평가 | 김혜현 | `frontend/src/views/Timeline.vue` | FR-04, FR-16, FR-20 | T24 |
| **F16** | 8GB 서버 HTTPS 배포·운영 | 공동 | `infra/docker-compose.prod.yml` | FR-20 | T20, T26 |
| **F17** | 선택 확장·Plan B 폴백 *(보류)* | 공동 | `backend/search_rag/pgvector.py` 등 | O01~O05 | O01~O05 |

---

## 3. 핵심 단위테스트 체크포인트 (16건)

구현 시 각 기능 담당자는 아래 실패 동작(Fail)이 절대 발생하지 않도록 `tests/`에 단위테스트를 작성합니다.

1. **F01 Google OAuth 접근 제어**: 비인가 401 차단, 화면/응답 토큰 노출 금지
2. **F02 Notion·URL 수집 정규화**: 지원 블록 순서 유지, 특수 블록 평문 폴백, 이미지 로컬 경로 보관
3. **F02 `content_hash` 중복 차단**: 동일 `(external_id, content_hash)` 2회 수집 시 `SourceVersion` 중복 미생성
4. **F03 원문 수정 불변 버전·증분**: v1 보존 + v2 신규 생성, `last_edited` 변경 페이지만 수집
5. **F04 토픽 LLM 신규성 필터링**: 관련 신규 기사만 통과, 중복·무관 노이즈 차단
6. **F06 LLM 컴파일 구조화 출력**: 파손 JSON 응답 시 실패 기록 및 기존 승인본 유지
7. **F07 없는 원문 ID 인용 차단**: 미존재 `source_chunk_id` 포함 시 반영 차단(1회 재시도 후 실패)
8. **F07 틀린 인용문(`quote_text`) 차단**: 해당 `source_chunk.body_text`와 불일치 시 반영 차단
9. **F08 직접 편집 보호·409 충돌**: 구버전 저장 요청 `409` 거절, `user_edited=True` 자동 덮어쓰기 차단
10. **F09 Dreaming 자동 보강 vs 제안**: 단순 보강은 자동 새 버전, 충돌·보호 구간은 `Proposal(pending)` 생성
11. **F10 Proposal 수락·롤백·브리핑**: `base_version_id` 일치 시 수락→새 버전+재색인, 구버전 제안 거절, 브리핑 집계 일치
12. **F07 비동기 Job 상태 폴링**: `queued → running → succeeded | failed` 전이 및 실패 사유 정확 표시
13. **F11 ES 섹션 단위 재색인**: `reindex_wiki_page(id)` 호출 시 구버전 섹션 삭제 후 최신 H2/H3(Nori+벡터) 적재
14. **F11 하이브리드 검색(`search_wiki`)**: `keyword` / `vector` / `hybrid` 모드별 상위 섹션 및 `citations` 메타데이터 반환
15. **F12 RAG 답변 인용 검증·근거 부족**: 근거 있는 질문은 유효 위키·원문 출처 반환, 없는 질문은 근거 부족 보류 안내
16. **F13 스니펫 팝오버·출처 이동 UI**: `[1]` 클릭 시 원문 2~3줄·원본 링크 표시, 챗봇 출처 클릭 시 섹션 스크롤

---

## 4. 종합테스트(IT01~IT09) & 10문항 검색 평가 기준

- **IT01**: MVP 1 온보딩·컴파일·에디터 E2E (`FR-02,03,05,07,09~11`)
- **IT02**: 문장 출처 스니펫 & `[[내부 링크]]` 추적 (`FR-08,10`)
- **IT03**: MVP 2 야간 Dreaming·모닝 브리핑·Diff·롤백 (`FR-12,13,15`)
- **IT04**: 직접 편집 보호·Proposal 수락·ES 재색인 (`FR-11,14,17`)
- **IT05**: 대화형 스키마·실패 복구(승인본 보존·중복 없음) (`FR-06,07`)
- **IT06**: ES 하이브리드 RAG 챗봇·10문항 비교 평가 (`FR-17~20`)
- **IT07**: MVP 3 토픽 자율수집·이슈 타임라인 (`FR-04,16`)
- **IT08**: 8GB HTTPS 실서버 E2E 및 메모리(ES 1~2GB, OOM 없음) (`FR-01,20`)
- **IT09**: DB 백업·시연 5건 복구 재현 및 Plan B 점검 (`FR-20, O01~05`)
- **10문항 검색 평가**: 동일 스냅샷·모델 기준 `keyword(Nori)` vs `vector(kNN)` vs `hybrid` 비교 — **Q01~Q08**은 `Hit@3` 측정, **Q09~Q10**(근거 없는 질문)은 할루시네이션 차단(보류 안내) 판정
