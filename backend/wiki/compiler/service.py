"""F06 컴파일 서비스: 원문 → LLM(또는 Mock) → 출처 검증 → 위키 버전 저장 (docs/SPEC.md §8.1)."""

import hashlib
import json

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from pydantic import ValidationError

from collector.models import SourceChunk, SourceDocument, SourceVersion
from wiki import llm
from wiki.compiler import mock, prompt
from wiki.compiler.links import link_titles, title_terms
from wiki.compiler.output import CompileOutput, LlmCompileResult, LlmPage
from wiki.errors import CitationVerificationFailed, LlmOutputInvalid
from wiki.jobs import find_active_job, start_job
from wiki.models import Job, WikiPage, WikiSchema, WikiVersion
from wiki.sentences import build_sentences
from wiki.validator.citations import verify_page
from wiki.versions import create_version, current_version

# shortcut: 프롬프트에 넣는 기존 문서 본문 수 상한,
# 위키가 커져 토큰이 넘치면 search_wiki 상위 문서로 고른다
MAX_RELATED_BODIES = 10


def start_compile(source_document_ids, schema_id) -> Job:
    """컴파일 Job을 시작한다. 같은 입력의 Job이 대기·실행 중이면 그 Job을 돌려준다."""
    document_ids = [str(i) for i in source_document_ids]
    schema_id = str(schema_id)
    latest = SourceVersion.objects.filter(document_id__in=document_ids).values_list("document_id")
    versions = sorted(f"{d}:{n}" for d, n in latest.annotate(n=Max("version_no")))
    key = [schema_id, versions, settings.LLM_PROVIDER, settings.LLM_MODEL, settings.USE_MOCK_LLM]
    input_hash = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    return find_active_job(Job.JobType.COMPILE, input_hash) or start_job(
        Job.JobType.COMPILE, input_hash, lambda: compile_sources(document_ids, schema_id)
    )


def compile_sources(source_document_ids: list[str], schema_id: str) -> dict:
    """선택한 원문의 최신 버전을 스키마 규칙대로 컴파일해 위키 문서를 만들거나 갱신한다.

    문서 단위로 출처를 검증하고, 실패한 문서만 1회 다시 쓰게 한다. 통과한 문서가 없으면
    `CitationVerificationFailed`를 내고 위키는 그대로 둔다.
    """
    schema = WikiSchema.objects.get(pk=schema_id)
    rules = schema.rules_json
    sources = load_sources(source_document_ids)
    chunk_texts = {str(c.id): c.body_text for _, chunks in sources for c in chunks}
    pages = list(WikiPage.objects.order_by("title", "id"))
    # LLM을 기다리는 동안 들어온 직접 편집을 덮어쓰지 않도록 호출 전 버전을 기억한다
    snapshot = {p.slug: p.current_version_no for p in pages}
    messages = prompt.build_messages(rules, sources, pages, _related_bodies(pages, chunk_texts))

    passed: dict[str, CompileOutput] = {}
    failed = check_pages(_generate(messages, sources, rules).pages, chunk_texts, passed)
    retry = {raw.slug: (raw, errors) for raw, errors, _ in failed if raw.slug not in passed}
    if retry:
        repair = prompt.build_repair_messages(
            messages, [(raw.model_dump(), errors) for raw, errors in retry.values()]
        )
        repaired = [raw for raw in _generate(repair, sources, rules).pages if raw.slug in retry]
        failed += check_pages(repaired, chunk_texts, passed)
    if not passed:
        raise CitationVerificationFailed()
    codes = {raw.slug: code for raw, _, code in failed if raw.slug not in passed}
    return {"sources_read": len(sources), **save_pages(passed, snapshot, schema, codes)}


def load_sources(document_ids) -> list[tuple[SourceDocument, list[SourceChunk]]]:
    """원문 문서마다 최신 SourceVersion의 청크. 버전이 없는 문서는 뺀다."""
    result = []
    for document in SourceDocument.objects.filter(pk__in=document_ids).order_by(
        "collected_at", "id"
    ):
        version = SourceVersion.objects.filter(document=document).order_by("-version_no").first()
        if version is not None:
            chunks = SourceChunk.objects.filter(source_version=version).order_by("ordinal")
            result.append((document, list(chunks)))
    return result


def _related_bodies(pages: list[WikiPage], chunk_texts: dict[str, str]) -> dict[str, str]:
    text = "\n".join(chunk_texts.values())
    related = {}
    for page in pages:
        if len(related) >= MAX_RELATED_BODIES:
            break
        if any(term in text for term in title_terms(page.title)):
            related[page.slug] = current_version(page).body_md
    return related


def _generate(messages, sources, rules: dict) -> LlmCompileResult:
    if settings.USE_MOCK_LLM:
        return mock.compile_result(sources, rules)
    try:
        return llm.invoke_structured(messages, LlmCompileResult)
    except LlmOutputInvalid:
        return llm.invoke_structured(messages, LlmCompileResult)


def check_pages(
    raw_pages: list[LlmPage], chunk_texts, passed
) -> list[tuple[LlmPage, list[str], str]]:
    """통과한 문서는 `passed`에 넣고, 실패한 문서는 (원본, 오류 목록, 에러 코드)로 돌려준다."""
    failed = []
    for raw in raw_pages:
        if raw.slug in passed:
            failed.append((raw, ["같은 응답 안에서 slug가 중복됩니다."], "LLM_OUTPUT_INVALID"))
            continue
        try:
            page = CompileOutput.model_validate(raw.model_dump())
        except ValidationError as exc:
            errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
            failed.append((raw, errors, "LLM_OUTPUT_INVALID"))
            continue
        errors = verify_page(page, chunk_texts)
        if errors:
            failed.append((raw, errors, "CITATION_VERIFICATION_FAILED"))
        else:
            passed[page.slug] = page
    return failed


def save_pages(passed: dict[str, CompileOutput], snapshot, schema: WikiSchema, codes) -> dict:
    rules = schema.rules_json
    category_names = {c["name"] for c in rules.get("categories", [])}
    relation_types = {r["type"] for r in rules.get("relation_types", [])}
    created, updated = 0, 0
    with transaction.atomic():
        # 같은 Job에서 만드는 문서도 관계·링크 대상이 되도록 페이지 행을 먼저 모두 만든다
        locked, new_slugs = {}, set()
        for slug, out in passed.items():
            page = WikiPage.objects.select_for_update().filter(slug=slug).first()
            if page is None and slug not in snapshot:
                page = WikiPage.objects.create(slug=slug, title=out.title, current_version_no=0)
                new_slugs.add(slug)
            elif page is None or page.current_version_no != snapshot.get(slug):
                codes[slug] = "VERSION_CONFLICT"
                continue
            locked[slug] = page
        titles = dict(WikiPage.objects.values_list("slug", "title"))
        page_ids = {slug: str(pk) for slug, pk in WikiPage.objects.values_list("slug", "id")}
        for slug, page in locked.items():
            out = passed[slug]
            body = link_titles(out.body_md, titles, slug)
            sentences = build_sentences(body)
            cited = {s.sentence_id: s.citations for s in out.sentences}
            version = create_version(
                page,
                schema_id=schema.id,
                body_md=body,
                sentences=sentences,
                citations=[
                    (s["sentence_id"], str(c.source_chunk_id), c.quote_text)
                    for s in sentences
                    for c in cited.get(s["sentence_id"], ())
                ],
                relations={
                    (page_ids[r.target_slug], r.relation_type)
                    for r in out.relations
                    if r.relation_type in relation_types
                    and r.target_slug in page_ids
                    and r.target_slug != slug
                },
                metadata={"category": out.category} if out.category in category_names else {},
                change_summary=out.change_summary,
                author_type=WikiVersion.AuthorType.LLM,
            )
            if slug in new_slugs:
                created += 1
            elif version is not None:
                updated += 1
    return {
        "pages_created": created,
        "pages_updated": updated,
        "wiki_page_ids": [str(page.id) for page in locked.values()],
        "failed_pages": [{"slug": slug, "error_code": code} for slug, code in codes.items()],
        "schema_id": str(schema.id),
    }
