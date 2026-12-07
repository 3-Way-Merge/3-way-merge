import copy
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SOURCES_DIR = ROOT / "backend" / "seeds" / "sources"
WIKI_DIR = ROOT / "backend" / "seeds" / "wiki"

# 순번은 리스트 위치 + 1이고, source_chunk_id의 문서순번이 된다
SOURCE_FILES = [
    "01-initial-rag-notes.md",
    "02-initial-search-notes.md",
    "03-reinforce-hybrid-rrf.md",
    "04-conflict-chunk-size.md",
    "05-noise-cafe-review.md",
]
SOURCE_KEYWORD_RULES = [
    ("01-initial-rag-notes.md", ["500토큰"], ["RRF"]),
    ("02-initial-search-notes.md", [], ["RRF"]),
    ("03-reinforce-hybrid-rrf.md", ["RRF"], []),
    ("04-conflict-chunk-size.md", ["200토큰"], ["RRF"]),
    ("05-noise-cafe-review.md", [], ["RAG", "검색", "임베딩", "RRF"]),
]
WIKI_TITLES = {
    "rag": "RAG (검색 증강 생성)",
    "embedding": "임베딩",
    "bm25": "BM25",
    "hybrid-search": "하이브리드 검색",
    "chunking": "청킹",
}
CHUNK_ID = re.compile(r"^00000004-0000-4000-8000-(\d{6})(\d{6})$")
CITABLE_DOC_NOS = {1, 2}
# docs/SPEC.md §8.1: [[slug]] 또는 [[slug|표시제목]]
VALID_LINK = re.compile(r"\[\[([a-z0-9]+(?:-[a-z0-9]+)*)(?:\|[^\[\]|\n]+)?\]\]")
ACCEPTED_LINK_TEXTS = ["[[rag]]", "[[hybrid-search|하이브리드 검색]]", "링크가 없는 문장"]
REJECTED_LINK_TEXTS = [
    "[[rag|RAG]] 와 [[|bad]]",
    "[[]]",
    "[[제목]]",
    "[[RAG (검색 증강 생성)]]",
    "[[rag|]]",
    "[[RAG\n검색]]",
    "[[rag]] 와 [[bad|\n]]",
    "[[rag",
    "[[-rag]]",
    "[[rag-]]",
    "[[rag--search]]",
]


def _paragraphs(doc_no):
    text = (SOURCES_DIR / SOURCE_FILES[doc_no - 1]).read_text(encoding="utf-8")
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def _wiki(slug):
    return json.loads((WIKI_DIR / f"{slug}.json").read_text(encoding="utf-8"))


def _citations(wiki):
    for sentence in wiki["sentences"]:
        yield from sentence["citations"]


def _links_are_valid(text):
    # 유효한 링크를 모두 지운 뒤 남은 "[[" 는 잘못된 링크다
    return "[[" not in VALID_LINK.sub("", text)


@pytest.mark.parametrize("text", ACCEPTED_LINK_TEXTS)
def test_link_check_accepts_slug_links(text):
    assert _links_are_valid(text)


@pytest.mark.parametrize("text", REJECTED_LINK_TEXTS)
def test_link_check_rejects_malformed_links(text):
    assert not _links_are_valid(text)


def test_sources_dir_has_exactly_five_seed_files():
    assert sorted(p.name for p in SOURCES_DIR.glob("*.md")) == SOURCE_FILES


@pytest.mark.parametrize("doc_no", range(1, 6))
def test_sources_have_five_to_eight_paragraphs(doc_no):
    assert 5 <= len(_paragraphs(doc_no)) <= 8


@pytest.mark.parametrize(("name", "required", "forbidden"), SOURCE_KEYWORD_RULES)
def test_sources_keyword_rules(name, required, forbidden):
    text = (SOURCES_DIR / name).read_text(encoding="utf-8")
    assert [w for w in required if w not in text] == []
    assert [w for w in forbidden if w in text] == []


def test_wiki_dir_has_exactly_five_seed_files():
    assert sorted(p.name for p in WIKI_DIR.glob("*.json")) == sorted(
        f"{slug}.json" for slug in WIKI_TITLES
    )


@pytest.mark.parametrize("slug", WIKI_TITLES)
def test_wiki_has_contract_keys_title_and_slug(slug):
    wiki = _wiki(slug)
    required = {"title", "slug", "change_summary", "body_md", "sentences"}
    assert required <= set(wiki)
    assert set(wiki) - required <= {"metadata"}
    assert isinstance(wiki.get("metadata", {}), dict)
    assert wiki["title"] == WIKI_TITLES[slug]
    assert wiki["slug"] == slug


@pytest.mark.parametrize("slug", WIKI_TITLES)
def test_wiki_body_has_two_h2_and_links_another_seed_wiki(slug):
    body = _wiki(slug)["body_md"]
    assert sum(line.startswith("## ") for line in body.splitlines()) >= 2
    assert set(VALID_LINK.findall(body)) & (set(WIKI_TITLES) - {slug})


def _string_values(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _string_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _string_values(child)


def _bad_wiki_links(wiki):
    """위키 JSON의 모든 문자열에서 잘못된 링크와 자기·시드 밖 slug 링크를 모은다."""
    texts = list(_string_values(wiki))
    other_slugs = set(WIKI_TITLES) - {wiki["slug"]}
    linked = {link for t in texts for link in VALID_LINK.findall(t)}
    return [t for t in texts if not _links_are_valid(t)] + sorted(linked - other_slugs)


@pytest.mark.parametrize("slug", WIKI_TITLES)
def test_wiki_links_use_slug_of_another_seed_wiki(slug):
    assert _bad_wiki_links(_wiki(slug)) == []


@pytest.mark.parametrize("bad_link", ["[[rag]]", "[[RAG (검색 증강 생성)]]", "[[unknown]]"])
def test_wiki_link_check_rejects_bad_link_in_change_summary(bad_link):
    wiki = copy.deepcopy(_wiki("rag"))
    wiki["change_summary"] += f" {bad_link}"
    assert _bad_wiki_links(wiki)


@pytest.mark.parametrize("slug", WIKI_TITLES)
def test_wiki_every_sentence_is_cited_with_unique_id(slug):
    sentences = _wiki(slug)["sentences"]
    assert sentences
    ids = [s["sentence_id"] for s in sentences]
    assert len(ids) == len(set(ids))
    for sentence in sentences:
        assert set(sentence) == {"sentence_id", "text", "citations"}
        assert sentence["citations"], sentence["sentence_id"]
        for citation in sentence["citations"]:
            assert set(citation) == {"source_chunk_id", "quote_text"}


@pytest.mark.parametrize("slug", WIKI_TITLES)
def test_wiki_quote_text_is_substring_of_cited_paragraph(slug):
    for citation in _citations(_wiki(slug)):
        match = CHUNK_ID.match(citation["source_chunk_id"])
        assert match, citation["source_chunk_id"]
        doc_no, ordinal = int(match[1]), int(match[2])
        assert doc_no in CITABLE_DOC_NOS, citation["source_chunk_id"]
        paragraphs = _paragraphs(doc_no)
        assert 1 <= ordinal <= len(paragraphs), citation["source_chunk_id"]
        assert citation["quote_text"], citation["source_chunk_id"]
        assert citation["quote_text"] in paragraphs[ordinal - 1], citation["source_chunk_id"]


def test_wiki_chunking_cites_500_tokens():
    assert any("500토큰" in c["quote_text"] for c in _citations(_wiki("chunking")))
