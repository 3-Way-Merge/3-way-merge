# 3-way-merge

Notion 개인 필기와 관심 토픽의 외부 문서(뉴스·이슈·논문)를 수집해, 출처가 추적되는 개념별 위키로 자동 컴파일·갱신(Dreaming)하고 RAG 챗봇으로 탐색하는 웹 서비스입니다.

## 주요 기능

- **문서 수집**: Notion 연동, URL·PDF·텍스트 단건 입력, 관심 토픽 자동 수집(뉴스·RSS·arXiv)
- **위키 컴파일**: 프리셋 또는 대화형 스키마에 맞춰 원문을 위키로 컴파일하고 인용 출처를 코드로 검증
- **Dreaming**: 야간 배치가 새 원문을 기존 위키와 대조해 자동 보강하고, 충돌·삭제는 변경 제안으로 검수
- **위키 워크스페이스**: 3단 레이아웃, 출처 스니펫 미리보기, 마크다운 편집, 버전 Diff·되돌리기
- **RAG 챗봇**: 키워드(Nori) + 벡터(kNN) 하이브리드 검색에 근거한 출처 기반 답변

## 기술 스택

Vue.js · Django REST Framework · PostgreSQL · Airflow · LangChain · Elasticsearch
