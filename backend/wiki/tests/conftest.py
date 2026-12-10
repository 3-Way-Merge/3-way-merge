import pytest

from search_rag import contracts


@pytest.fixture(autouse=True)
def reindex_calls(settings, monkeypatch):
    """실제 LLM·검색 구현 없이 돌도록 Mock LLM을 켜고 재색인 호출만 기록한다."""
    settings.USE_MOCK_LLM = True
    calls = []
    monkeypatch.setattr(contracts, "reindex_wiki_page", calls.append)
    monkeypatch.setattr(contracts, "search_wiki", lambda query, top_k=5, mode="hybrid": [])
    return calls
