#!/bin/bash
# WEB-0 C3: every run the label comparison reads, one after another, 8 workers each (WEB.md W9)
set -u
cd "$(dirname "$0")/../.."
PY=${PY:-$HOME/zugzwang/.venv/bin/python}
for spec in "his full 14" "lichess full 14" "his lite 14" "lichess lite 14" "his lite 16" "lichess lite 16" "his lite 18" "lichess lite 18"; do
  set -- $spec
  echo "== $(date -u +%FT%TZ) start $spec"
  $PY tools/web0/labels_run.py "$1" "$2" "$3" 8 2>&1 | grep -v "leaked semaphore\|warnings.warn"
  echo "== $(date -u +%FT%TZ) end $spec"
done
echo "== all done"
