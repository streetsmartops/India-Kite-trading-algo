#!/bin/zsh
# Release helper: bumps VERSION, adds a changelog entry, commits and tags.
#   ./scripts/release.sh patch "Fix typo in runbook"
#   ./scripts/release.sh minor "Add stop-loss option"
#   ./scripts/release.sh major "Rename settings keys"
# Then edit docs/changelog/CHANGELOG.md if you want more detail, and run: git push --follow-tags
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PART="$1"; SUMMARY="$2"
[[ "$PART" == (major|minor|patch) && -n "$SUMMARY" ]] || { echo "Usage: $0 major|minor|patch \"summary\""; exit 1; }
[[ -z "$(git status --porcelain --untracked-files=no -- . ':!VERSION' ':!docs/changelog/CHANGELOG.md')" ]] || \
  echo "Note: uncommitted changes will be included in this release commit."
IFS=. read -r MA MI PA < VERSION
case $PART in major) MA=$((MA+1)); MI=0; PA=0;; minor) MI=$((MI+1)); PA=0;; patch) PA=$((PA+1));; esac
NEW="$MA.$MI.$PA"; TODAY=$(date +%Y-%m-%d)
echo "$NEW" > VERSION
python3 - "$NEW" "$TODAY" "$SUMMARY" <<'PY'
import sys
new, today, summary = sys.argv[1:4]
p = "docs/changelog/CHANGELOG.md"; s = open(p).read()
marker = "\n---\n\n"
i = s.index(marker) + len(marker)
entry = f"## [{new}] - {today}\n### Changed\n- {summary}\n\n"
open(p, "w").write(s[:i] + entry + s[i:])
PY
git add -A
git commit -q -m "v$NEW: $SUMMARY"
git tag -a "v$NEW" -m "v$NEW: $SUMMARY"
echo "Released v$NEW. Push with: git push --follow-tags"
