"""wiki 서비스 함수: 직접 편집 저장(F08). 뷰·내부 엔드포인트·테스트가 같은 함수를 쓴다."""

from django.db import transaction
from django.shortcuts import get_object_or_404

from wiki.errors import VersionConflict
from wiki.models import WikiCitation, WikiPage, WikiVersion
from wiki.sentences import carry_sentences
from wiki.versions import create_version, current_version, relations_of


def save_user_edit(
    page_id, base_version_no: int, body_md: str, change_summary: str | None = None
) -> WikiPage:
    """웹 에디터 저장. 기준 버전이 현재와 다르면 409, 같은 본문이면 새 버전을 만들지 않는다.

    LLM을 부르지 않는다. 남은 마커의 문장은 출처를 이어받고, 지운 마커의 문장·출처는 버린다.
    관계와 category는 직전 버전에서 이어받는다 (docs/SPEC.md §8.1).
    """
    with transaction.atomic():
        page = get_object_or_404(WikiPage.objects.select_for_update(), pk=page_id)
        current = current_version(page)
        if base_version_no != page.current_version_no:
            raise VersionConflict(
                {
                    "current_version_no": current.version_no,
                    "latest_version_id": str(current.id),
                    "latest_body_md": current.body_md,
                }
            )
        sentences = carry_sentences(current.sentences_json, body_md)
        kept = {s["sentence_id"] for s in sentences}
        citations = [
            (c.sentence_id, str(c.source_chunk_id), c.quote_text)
            for c in WikiCitation.objects.filter(wiki_version=current)
            if c.sentence_id in kept
        ]
        page.user_edited = True
        version = create_version(
            page,
            schema_id=current.schema_id,
            body_md=body_md,
            sentences=sentences,
            citations=citations,
            relations=relations_of(current),
            metadata=current.metadata_json,
            change_summary=change_summary,
            author_type=WikiVersion.AuthorType.USER,
        )
        if version is None:
            page.refresh_from_db()
    return page
