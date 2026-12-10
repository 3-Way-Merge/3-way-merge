"""본문의 출처 마커 `[n]`과 문장 `s{n}`을 잇는 파서 (docs/SPEC.md §8.1 출처 마커 규약)."""

import re

# [[2024]]·[t][1]·\[1] 은 앞 글자로, [1](url)·[1]: url·[[1]] 은 뒤 글자로 제외한다
MARKER = re.compile(r"(?<![\[\]\\])\[(\d+)\](?![(\]:])")
# 목록 안의 코드 블록처럼 들여쓴 펜스도 가린다
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[^\n]*$", re.M | re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINE_PREFIX = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s*)+")


def mask_code(body: str) -> str:
    """코드 블록·인라인 코드를 같은 길이의 공백으로 바꾼다. 오프셋은 원문과 같다."""

    def blank(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m.group())

    return INLINE_CODE.sub(blank, FENCE.sub(blank, body))


def parse_markers(body: str) -> list[tuple[int, str, int, int]]:
    """`(n, 문장 텍스트, 문장 시작, 마커 끝)` 목록. 같은 번호가 다시 나오면 첫 번째만 쓴다.

    문장은 같은 줄의 직전 마커 끝(없으면 줄 시작)부터 마커 앞까지다.
    """
    masked = mask_code(body)
    result, seen, segment_start = [], set(), 0
    for m in MARKER.finditer(masked):
        line_start = masked.rfind("\n", 0, m.start()) + 1
        start = max(segment_start, line_start)
        text = body[start : m.start()]
        if start == line_start:
            text = LINE_PREFIX.sub("", text)
        n = int(m.group(1))
        if n not in seen:
            seen.add(n)
            result.append((n, text.strip(), start, m.end()))
        segment_start = m.end()
    return result


def build_sentences(body: str) -> list[dict]:
    """`sentences_json` 형식. 사용자 편집 여부는 호출한 쪽이 정한다."""
    return [
        {"sentence_id": f"s{n}", "text": text, "user_edited": False}
        for n, text, _, _ in parse_markers(body)
    ]


def carry_sentences(old_sentences: list[dict], body: str) -> list[dict]:
    """직접 편집한 본문의 문장 목록. 기존 `s{n}`이 있는 마커만 남기고 번호는 다시 매기지 않는다.

    텍스트가 바뀐 문장은 `user_edited=True`가 되고, 출처는 호출한 쪽이 문장 ID로 이어받는다.
    """
    old = {s["sentence_id"]: s for s in old_sentences}
    sentences = []
    for n, text, _, _ in parse_markers(body):
        prev = old.get(f"s{n}")
        if prev is not None:
            edited = prev.get("user_edited", False) or text != prev["text"]
            sentences.append({"sentence_id": f"s{n}", "text": text, "user_edited": edited})
    return sentences
