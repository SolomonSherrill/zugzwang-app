#!/usr/bin/env bash
# MAIA-0 F: run every measurement of f_bench.py, each under /usr/bin/time -l for its peak memory, and print one line each.
#   tools/maia0/f_ship.sh <c_games.jsonl> <work_dir>
# CPU only. Records the load average before each row (other runs share this Mac).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=$(cd "$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
PY="$MAIN/.work/maia0/venv/bin/python"
GAMES=$1; W=$2; mkdir -p "$W"
cd "$ROOT"
[ -f "$W/positions.pt" ] || "$PY" tools/maia0/f_bench.py positions "$GAMES" "$W/positions.pt" 1000
row() {
  local la; la=$(sysctl -n vm.loadavg)
  local out; out=$( { /usr/bin/time -l "$PY" tools/maia0/f_bench.py "$@" ; } 2>&1 )
  local js; js=$(echo "$out" | grep '^{' | tail -1)
  local rss; rss=$(echo "$out" | awk '/maximum resident set size/ {print $1}')
  echo "$js | peak_rss_bytes=$rss | load_before=$la"
}
for s in 5m 23m 79m; do
  row export "$s" "$W/positions.pt" "$W/onnx"
  for t in 1 4; do
    row torch "$s" "$W/positions.pt" "$t"
    row onnx "$s" "$W/positions.pt" "$t" "$W/onnx/maia3-$s.onnx"
    row onnx "$s" "$W/positions.pt" "$t" "$W/onnx/maia3-$s.int8.onnx"
  done
done
echo "runtime sizes: $(du -sk "$MAIN/.work/maia0/venv/lib/python3.12/site-packages/torch" | cut -f1) KiB torch, $(du -sk "$MAIN/.work/maia0/venv/lib/python3.12/site-packages/onnxruntime" | cut -f1) KiB onnxruntime"
