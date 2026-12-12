#!/bin/bash
# WEB-0b C1 (WEB.md X6, X9): every run the label comparison reads, one after another (spec: sample layout workers [hash])
set -u
cd "$(dirname "$0")/../.."
PY=${PY:-$HOME/zugzwang/.venv/bin/python}
SPECS=${SPECS:-"his desktop 8|lichess desktop 8|his a 8|lichess a 8|his shared2 4|lichess shared2 4|his shared4 2|lichess shared4 2|his threads2 4|lichess threads2 4|his threads4 2|lichess threads4 2|his a 8 1|lichess a 8 1"}
IFS='|' read -ra ALL <<< "$SPECS"
for spec in "${ALL[@]}"; do
  set -- $spec
  echo "== $(date -u +%FT%TZ) start $spec"
  $PY tools/web0b/labels_run.py "$@" 2>&1 | grep -v "leaked semaphore\|warnings.warn"
  echo "== $(date -u +%FT%TZ) end $spec"
done
echo "== all done"
