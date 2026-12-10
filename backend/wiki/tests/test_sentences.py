import json
import pathlib

import pytest

from wiki.sentences import parse_markers

WIKI_DIR = pathlib.Path(__file__).resolve().parents[2] / "seeds" / "wiki"


def _texts(body):
    return [(n, text) for n, text, _, _ in parse_markers(body)]


@pytest.mark.parametrize("path", sorted(WIKI_DIR.glob("*.json")), ids=lambda p: p.stem)
def test_seed_wiki_markers_match_sentences_one_to_one(path):
    wiki = json.loads(path.read_text(encoding="utf-8"))

    parsed = [(f"s{n}", text) for n, text in _texts(wiki["body_md"])]

    assert parsed == [(s["sentence_id"], s["text"]) for s in wiki["sentences"]]


def test_sentence_text_starts_after_previous_marker_and_drops_line_prefix():
    body = "## 개요\n- 첫 문장이다.[1] 둘째 문장이다.[2]\n> 인용 문장이다.[3]"

    assert _texts(body) == [(1, "첫 문장이다."), (2, "둘째 문장이다."), (3, "인용 문장이다.")]


def test_marker_followed_by_spaced_parenthesis_is_recognized():
    assert _texts("값은 500이다.[1] (2024년 기준)") == [(1, "값은 500이다.")]


@pytest.mark.parametrize(
    "body",
    [
        "링크 [1](https://example.com) 이다.",
        "[2]: https://example.com",
        "연도 [[2024]] 표기",
        "참조 [t][1] 링크",
        "이스케이프 \\[1] 표기",
        "코드 `items[0]` 이다.",
        "```\nx = a[3]\n```",
    ],
)
def test_non_marker_brackets_are_ignored(body):
    assert _texts(body) == []


def test_duplicate_marker_keeps_first_only():
    assert _texts("가 문장.[1] 나 문장.[1]") == [(1, "가 문장.")]


def test_indented_code_fence_inside_list_is_masked():
    body = "- 예시 문장이다.[1]\n  ```python\n  a[2]\n  ```"

    assert _texts(body) == [(1, "예시 문장이다.")]
