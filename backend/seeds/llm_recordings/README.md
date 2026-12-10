# 실제 LLM 출력 녹화 (`USE_MOCK_LLM=true` 시연용)

`USE_MOCK_LLM=true`일 때 Mock LLM(`backend/wiki/compiler/mock.py`)은 이 폴더의 녹화를 먼저 재생하고, 맞는 녹화가 없으면 기계적 Mock으로 넘어갑니다.

- **파일 이름**: `compile-<이름>.json`(컴파일 출력 `LlmCompileResult`), `dreaming-<이름>.json`(원문 1건의 Dreaming 출력 `LlmDreamingResult`).
- **재생 조건**: 녹화 안의 모든 `quote_text`와 `input_quote`가 지금 입력 청크 본문에서 찾아질 때만 재생합니다. 청크 ID는 환경마다 다르므로, 인용문으로 찾은 청크 ID로 바꿔 씁니다. 파일 이름 순서로 처음 맞는 녹화를 씁니다.
  - `input_quote`: `record_llm`이 넣는 입력 표식(제목 청크를 뺀 첫 청크의 첫 문장)입니다. 인용이 하나도 없는 녹화(노이즈 무시, `relevant=false`)도 이 표식으로 어느 원문의 녹화인지 알아봅니다.
  - 녹화가 지금 DB와 맞지 않아 검증에 실패하면(예: 편집·롤백으로 교체 대상 문장이 사라짐) 수리 단계에서는 같은 녹화를 다시 틀지 않고 기계적 Mock으로 넘어갑니다.
- **Dreaming 후보**: 녹화가 가리키는 문서가 지금 `search_wiki` 결과에 없어도 후보로 넣습니다. 그래서 검색 구현과 상관없이 같은 시나리오(보강 자동 반영·충돌 제안·노이즈 무시)를 재현할 수 있습니다.

## 녹화 방법

실제 LLM을 한 번 호출하므로 `USE_MOCK_LLM=false`와 `LLM_API_KEY`가 필요하고 호출 비용이 듭니다. 출처 검증을 통과한 출력만 저장하고 DB는 바꾸지 않습니다. 시연 DB를 시드 상태로 맞춘 뒤(`backend/seeds/README.md`) `backend/`에서 실행합니다.

```bash
# 초기 컴파일: 원문 01·02 + 프리셋 `개념 위키`
python manage.py record_llm compile --name initial \
  --documents 00000002-0000-4000-8000-000000000001 00000002-0000-4000-8000-000000000002 \
  --schema 00000005-0000-4000-8000-000000000001

# Dreaming: 원문 버전마다 후보 문서 slug를 직접 준다 (예: 보강 원문 03 → hybrid-search)
python manage.py record_llm dreaming --name reinforce \
  --source-version <원문 03의 source_version id> --candidates hybrid-search
```

검증에 실패하면 오류 목록을 출력하고 저장하지 않습니다. 같은 이름으로 다시 실행하면 덮어씁니다.
