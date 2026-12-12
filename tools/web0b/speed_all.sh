#!/bin/bash
# WEB-0b C2, C4, C5 (WEB.md X7, X9, X10): every timed browser run on this Mac, one after another, alone (nothing else running).
#   tools/web0b/speed_all.sh <playwright index.js> <c5 games.json>
# Writes review/scratch/web0b/c2/<name>.json. The games: WEB-0's c2_games.json (public Lichess games, the typical and the longest);
# C5's: three public Lichess games of the Lichess sample whose review makes deep checks (their keys only are in the results).
set -u
cd "$(dirname "$0")/../.."
PWJS="$1"; C5="$2"
OUT=review/scratch/web0b/c2
mkdir -p "$OUT"
G=review/scratch/web0/c2_games.json
ALL=one,shared:2,shared:4,threads:2,threads:4
run() { echo "== $(date -u +%FT%TZ) start $*"; node tools/web0b/browser_measure.mjs --playwright "$PWJS" "$@" 2>&1 | grep -v "^\[page\]"; echo "== $(date -u +%FT%TZ) end"; }
run --browser chromium --games $G --layouts $ALL --out $OUT/chromium.json
run --browser webkit --games $G --layouts $ALL --out $OUT/webkit.json
run --browser firefox --games $G --layouts $ALL --out $OUT/firefox.json
run --browser chromium --throttle 4 --games $G --layouts $ALL --out $OUT/chromium_x4.json
run --browser chromium --games "$C5" --layouts one,shared:4 --out $OUT/c5_chromium.json
run --browser chromium --throttle 4 --games "$C5" --layouts one --out $OUT/c5_chromium_x4.json
# C4: the engine's memory at the smallest hash tried in C1 (1 MB) beside the app's 16 MB (the typical game only)
node -e "const fs=require('fs');fs.writeFileSync(process.argv[2],JSON.stringify(JSON.parse(fs.readFileSync(process.argv[1],'utf8')).slice(0,1)))" $G $OUT/typical.tmp.json
run --browser chromium --games $OUT/typical.tmp.json --layouts one,shared:4 --query hash=1 --out $OUT/chromium_hash1.json
rm -f $OUT/typical.tmp.json
echo "== all done"
