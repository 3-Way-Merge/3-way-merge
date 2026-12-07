"""Day 1 공용 함수 계약 스텁 (홍석진 ↔ 김혜현 경계).

규칙:
- `wiki/`는 Elasticsearch 클라이언트에 직접 접근하지 않고 이 모듈의 함수만 호출한다.
- `dags/`는 내부 HTTP 엔드포인트만 호출하므로 이 모듈을 import하지 않는다.
- 8GB 서버 OOM 시 Plan B(`pgvector`)로 전환하더라도 아래 시그니처는 유지한다.
- 반환 필드명은 ES `wiki_sections` 인덱스 매핑(`docs/SPEC.md` §6.2)과 같다.
"""

from typing import Any, Literal

RetrievalMode = Literal["keyword", "vector", "hybrid"]


def search_wiki(
    query: str,
    top_k: int = 5,
    mode: RetrievalMode = "hybrid",
) -> list[dict[str, Any]]:
    """위키 소제목(H2/H3) 단위 하이브리드 검색 공용 인터페이스.

    점수 내림차순으로 최대 `top_k`건을 반환하고, 결과가 없으면 빈 리스트를 반환한다.

    반환 항목 예시(snake_case):
        {
            "wiki_page_id": "uuid-str",
            "version_id": "uuid-str",
            "section_title": "LEFT JOIN 개념",
            "content": "...",
            "score": 0.87,
            "citations": [
                {
                    "source_chunk_id": "uuid-str",
                    "quote_text": "...",
                    "original_url": "...",
                }
            ],
        }
    """
    raise NotImplementedError("Day 1 계약 확정 후 Mock/ES 구현을 연결하세요.")


def reindex_wiki_page(wiki_page_id: str) -> None:
    """해당 WikiPage 최신 버전의 H2/H3 소제목 단위로 ES `wiki_sections` 인덱스를 갱신한다.

    호출 시점: 첫 컴파일 완료, Dreaming 자동 반영, Proposal 수락, 사용자 직접 편집 저장 직후.
    """
    raise NotImplementedError("Day 1 계약 확정 후 ES 재색인 구현을 연결하세요.")
