"""Day 1 공용 함수 계약 스텁 (홍석진 ↔ 김혜현 경계).

규칙:
- `wiki/`와 `dags/`는 Elasticsearch 클라이언트에 직접 접근하지 않고 이 모듈의 함수만 호출한다.
- 8GB 서버 OOM 시 Plan B(`pgvector`)로 전환하더라도 아래 시그니처는 유지한다.
"""

from typing import Any, Literal

RetrievalMode = Literal["keyword", "vector", "hybrid"]


def search_wiki(
    query: str,
    top_k: int = 5,
    mode: RetrievalMode = "hybrid",
) -> list[dict[str, Any]]:
    """위키 소제목(H2/H3) 단위 하이브리드 검색 공용 인터페이스.

    반환 항목 예시(snake_case):
        {
            "wiki_page_id": "uuid",
            "slug": "sql-join",
            "title": "SQL JOIN",
            "section_heading": "## LEFT JOIN 실습",
            "section_text": "...",
            "score": 0.91,
            "citations": [{"source_chunk_id": "uuid", "quote_text": "..."}],
        }
    """
    raise NotImplementedError("Day 1 계약 확정 후 Mock/ES 구현을 연결하세요.")


def reindex_wiki_page(wiki_page_id: str) -> dict[str, Any]:
    """위키 문서 생성·Dreaming·제안 수락·직접 편집 직후 소제목 단위 재색인 공용 인터페이스."""
    raise NotImplementedError("Day 1 계약 확정 후 ES 재색인 구현을 연결하세요.")
