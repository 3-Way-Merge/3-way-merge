"""F10 서비스: 버전 되돌리기 (Proposal 수락·브리핑은 T18 후속)."""

from django.db import transaction
from django.shortcuts import get_object_or_404

from wiki.models import WikiCitation, WikiPage, WikiVersion
from wiki.versions import create_version, relations_of


def rollback(page_id, version_no: int) -> WikiPage:
    """대상 버전의 내용을 복사한 새 버전을 만든다. 과거 버전은 그대로 둔다 (AGENTS.md §7.2).

    `user_edited`는 대상 버전이 사용자 작성이거나 사용자가 고친 문장을 가지면 true다.
    """
    with transaction.atomic():
        page = get_object_or_404(WikiPage.objects.select_for_update(), pk=page_id)
        target = get_object_or_404(WikiVersion, wiki_page=page, version_no=version_no)
        page.user_edited = target.author_type == WikiVersion.AuthorType.USER or any(
            s.get("user_edited") for s in target.sentences_json
        )
        version = create_version(
            page,
            schema_id=target.schema_id,
            body_md=target.body_md,
            sentences=target.sentences_json,
            citations=[
                (c.sentence_id, str(c.source_chunk_id), c.quote_text)
                for c in WikiCitation.objects.filter(wiki_version=target)
            ],
            relations=relations_of(target),
            metadata=target.metadata_json,
            change_summary=f"버전 {version_no}으로 되돌리기",
            author_type=WikiVersion.AuthorType.ROLLBACK,
        )
        if version is None:
            # 본문이 같아 새 버전이 없어도, 되돌린 버전 기준의 보호 표시는 남긴다
            page.save(update_fields=["user_edited", "updated_at"])
    return page
