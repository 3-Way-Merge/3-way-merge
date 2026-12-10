import pytest

from search_rag import contracts
from wiki.compiler import mock


@pytest.fixture(autouse=True)
def reindex_calls(settings, monkeypatch, tmp_path):
    """실제 LLM·검색 구현 없이 돌도록 Mock LLM을 켜고 재색인 호출만 기록한다."""
    settings.USE_MOCK_LLM = True
    # 커밋된 녹화가 기계적 Mock을 기대하는 테스트를 바꾸지 않게 기본은 빈 녹화 폴더
    monkeypatch.setattr(mock, "RECORDINGS_DIR", tmp_path / "no-recordings")
    calls = []
    monkeypatch.setattr(contracts, "reindex_wiki_page", calls.append)
    monkeypatch.setattr(contracts, "search_wiki", lambda query, top_k=5, mode="hybrid": [])
    return calls
