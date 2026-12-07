#!/bin/sh
# commit-msg 훅 자체 검사. 실행: sh .githooks/commit-msg.test.sh
hook=$(dirname "$0")/commit-msg
msg=$(mktemp)
failed=0

check() { # check <기대: ok|no> <브랜치> <커밋 제목>
  printf '%s\n' "$3" >"$msg"
  if COMMIT_MSG_HOOK_BRANCH=$2 sh "$hook" "$msg" 2>/dev/null; then got=ok; else got=no; fi
  if [ "$got" != "$1" ]; then
    printf 'FAIL 기대=%s 결과=%s  [%s] %s\n' "$1" "$got" "$2" "$3"
    failed=1
  fi
}

check ok feat/T05-notion-ingest "feat(collector): reject duplicate source_version via content_hash"
check ok docs/T01-apply-team-spec "chore: add orca workspace setup"
check ok fix/O05-pgvector-fallback "feat(contracts)!: rename reindex_wiki_page argument"
check ok main "docs(docs): fix typo"
check ok "" "docs(docs): commit during rebase"
check ok sjinie/whatever "Merge branch 'main' into feat/T05-notion-ingest"

check no sjinie/notion-ingest "feat(collector): add notion ingest"
check no feat/notion-ingest "feat(collector): add notion ingest"
check no feat/T05-Notion_Ingest "feat(collector): add notion ingest"
check no feature/T05-notion-ingest "feat(collector): add notion ingest"
check no feat/T05-notion-ingest "add notion ingest"
check no feat/T05-notion-ingest "feat(backend): add notion ingest"
check no feat/T05-notion-ingest "feat(collector): Add notion ingest"
check no feat/T05-notion-ingest "feat(collector): add notion ingest."
check no feat/T05-notion-ingest "feat(collector): add a very long summary that keeps going past the limit of seventy-two"

rm -f "$msg"
[ "$failed" -eq 0 ] && echo "commit-msg 훅 검사 통과"
exit "$failed"
