"""컴파일 프롬프트. 스키마 규칙(docs/SPEC.md §8.3)과 출처 마커 규약(§8.1)을 LLM에 전달한다."""

import json

SYSTEM = """너는 원문 노트를 개념별 위키 문서로 정리하는 편집자다.
아래 규칙을 지켜 pages 목록으로 답한다.
- 원문을 스키마의 classification_criteria 단위로 나눠 위키 문서를 만든다.
- body_md는 스키마 sections를 순서대로 H2(`## `) 소제목으로 쓴다. 근거가 없는 소제목은 생략한다.
- 모든 문장 끝에 출처 마커 [n]을 붙인다(n은 문서 안에서 1부터).
  소제목이 아닌 줄은 모두 마커로 끝난다. 마커 [n]마다 sentences에
  sentence_id "s{n}"인 항목을 하나 넣고, text에는 그 문장을, citations에는 근거를 넣는다.
- 근거가 여럿이면 citations에 여러 개를 넣는다.
- 마커는 `]` 바로 뒤에 쓰지 않는다([1][2]나 [[slug]][1] 금지).
- source_chunk_id는 아래 청크 id 중 하나만 쓴다. quote_text는 그 청크 본문에서 10자 이상을
  글자 그대로 복사한다. 원문에 없는 내용은 쓰지 않는다.
- slug는 영문 소문자·숫자를 하이픈으로 이은 문자열이다(예: hybrid-search).
  기존 문서와 같은 개념이면 그 slug를 그대로 쓰고, 기존 본문을 바탕으로 새 내용을 더해 다시 쓴다.
- 다른 위키 문서를 언급하면 [[slug|표시제목]]으로 링크한다.
- category는 스키마 categories의 name 중 하나이거나 null이다.
- relations는 스키마 relation_types의 criteria에 맞는 관계만 {target_slug, relation_type}로 넣는다.
- preserve_questions가 true면 원문의 미해소 질문도 출처 마커를 달아 본문에 남긴다."""


def build_messages(rules: dict, sources, pages, related_bodies: dict[str, str]):
    """`sources`는 (원문 문서, 청크 목록) 쌍, `pages`는 기존 WikiPage 목록이다."""
    parts = [
        "## 스키마 규칙\n" + json.dumps(rules, ensure_ascii=False),
        "## 기존 위키 문서 (slug | 제목)\n"
        + ("\n".join(f"{p.slug} | {p.title}" for p in pages) or "(없음)"),
    ]
    for slug, body in related_bodies.items():
        parts.append(f"## 기존 문서 본문: {slug}\n{body}")
    for document, chunks in sources:
        chunk_lines = "\n".join(f"[chunk {c.id}]\n{c.body_text}" for c in chunks)
        parts.append(f"## 원문: {document.title}\n{chunk_lines}")
    return [("system", SYSTEM), ("human", "\n\n".join(parts))]


COMPILE_REPAIR = "아래 문서가 출처 검증에 실패했다. 오류를 고쳐 같은 slug의 문서만 다시 출력하라."
DREAMING_REPAIR = (
    "아래 응답이 검증에 실패했다. 오류를 고친 전체 응답(relevant·updates·new_pages)을 다시 "
    "출력하라. 오류가 없는 항목은 그대로 둔다."
)


def build_repair_messages(
    messages, failed: list[tuple[dict, list[str]]], instruction=COMPILE_REPAIR
):
    """검증에 실패한 출력과 오류를 보여 주고 다시 쓰게 한다."""
    report = "\n\n".join(
        json.dumps(page, ensure_ascii=False) + "\n오류:\n- " + "\n- ".join(errors)
        for page, errors in failed
    )
    return [*messages, ("human", f"{instruction}\n\n{report}")]


DREAMING_SYSTEM = """너는 기존 위키를 새 원문으로 갱신하는 편집자다. 아래 규칙을 지켜 답한다.
- 새 원문이 위키 주제와 관계없으면 relevant=false, updates와 new_pages는 빈 목록으로 답한다.
- updates: 후보 문서마다 바꿀 점을 ops로 낸다. 기존 문장을 바꿔 말하기만 하는 수정은 하지 않는다.
  - add: 기존 내용과 모순되지 않는 새 사실·예시. section_title에 넣을 소제목을 쓴다.
  - replace: 원문과 충돌하는 기존 문장. sentence_id와 바꿀 text를 쓴다.
  - delete: 원문에 비춰 틀렸거나 낡은 기존 문장. sentence_id를 쓴다.
- text는 줄바꿈과 [n] 마커가 없는 한 문장이다. add·replace는 citations가 1개 이상 필요하다.
- source_chunk_id는 아래 청크 id 중 하나만 쓴다. quote_text는 그 청크 본문에서 10자 이상을
  글자 그대로 복사한다.
- new_pages: 어떤 기존 문서에도 맞지 않는 새 개념만 컴파일 형식으로 만든다.
  출처 마커 [n]과 sentences s{n}은 1:1이고, 마커는 `]` 바로 뒤에 쓰지 않는다."""


def build_dreaming_messages(rules: dict, document, chunks, candidates, pages):
    """`candidates`는 (WikiPage, 현재 WikiVersion) 목록, `pages`는 전체 WikiPage 목록이다."""
    parts = [
        "## 새 문서용 스키마 규칙\n" + json.dumps(rules, ensure_ascii=False),
        "## 기존 위키 문서 (slug | 제목)\n"
        + ("\n".join(f"{p.slug} | {p.title}" for p in pages) or "(없음)"),
    ]
    for page, version in candidates:
        lines = "\n".join(f"{s['sentence_id']}: {s['text']}" for s in version.sentences_json)
        parts.append(
            f"## 후보 문서: {page.slug} | {page.title}\n{version.body_md}\n\n문장 목록:\n{lines}"
        )
    chunk_lines = "\n".join(f"[chunk {c.id}]\n{c.body_text}" for c in chunks)
    parts.append(f"## 새 원문: {document.title}\n{chunk_lines}")
    return [("system", DREAMING_SYSTEM), ("human", "\n\n".join(parts))]
