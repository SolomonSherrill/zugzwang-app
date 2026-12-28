#!/usr/bin/env bash
# tools/gate.sh [base-ref] — the merge gate in one command (TOKENS-1 item 5, review/TOKENS.md).
#
# Runs, on the COMMITTED tree of this checkout (a worktree is fine), each as sessions ran it:
#   python   .venv/bin/python -m pytest tests/ -q
#   smoke    .venv/bin/python sidecar/smoke_test.py
#   vitest   (desktop) npm test
#   check    (desktop) npm run check
#   cargo    (desktop/src-tauri) cargo test --lib
#   scan     release/export_public.py, then release/scan_public.py over the published files that
#            changed since base-ref (every published file when no base-ref is given)
#   rpcmap   tools/rpc_map.py --check: RPC_MAP.md is what the script writes (TOKENS-2 B); and tools/gen_api.py
#            --check: desktop/src/lib/rpc.gen.ts, the typed client, is what the script writes (CLEAN-1 E)
#   server   (server) npm test and npm run check: the Friends Worker's tests in the local Workers
#            runtime, and tsc (FRIENDS-1 B); npm ci there first when it has no node_modules
#   e2e      .venv/bin/python sidecar/friends_e2e.py: two app identities (real sidecars) against the
#            Worker under `wrangler dev --local` and a local Chess.com/Lichess stand-in, no network
#            (FRIENDS-1 E; in the gate since FRIENDS-1B E, 14 s measured 2026-11-22)
#   play     .venv/bin/python sidecar/friends_play_e2e.py: games against friends, the same two identities
#            and local servers, the rules' times shortened, and the test opponent sidecar/friends_bot.py
#            (FRIENDS-2 E, F; under the 60 s the run's prompt set: 36 s measured 2026-11-22)
#   render   the website's screens at 360 and 390 px, full page, in Chromium and WebKit (WEB-1c C6, WEB.md V10): the site built from
#            this tree (npm run build:web, tools/web0/build_web.py with the downloads in <main>/.work/web1-dl), tools/web1c/render.mjs
#            once per browser, one after the other, with the made-up libraries in review/scratch/web1c/libraries, judged by
#            tools/web1c/render_verdict.mjs: it fails on sideways scroll, overlapping text, cut text, a target under 44 px, anything
#            under the bottom bar, or a sweep error. Alone, after vitest. SKIP when the diff since the merge base touches none of the
#            site's sources (desktop/ zugzwang/ sidecar/ tools/web*/ tools/realfix/ the libraries); --full, GATE_FULL=1 and --serial run it always.
#            Its shots are deleted after the verdict (GATE_KEEP_SHOTS=1 keeps them); render.json and render.md stay in the logs.
#   reads    every read page under tools/ (DESIGN-1b C): tools/read_pages/build.py builds each with made-up items into the logs' folder (in a
#            copy of tools/ and zugzwang/, HOME there too), tools/read_pages/check.mjs opens it from its file in headless Chromium and WebKit,
#            clicks a yes and a no, types a note, presses "Copy my answers", reloads and copies again; a page error fails it, and so does a
#            generator that is not in the check. Alone, after vitest.
# Full logs go to <main checkout>/.work/gates/<sha>/<check>.log; the summary goes to
# <main checkout>/.work/gates/<sha>.txt and stdout: one line per check (PASS/FAIL, measured counts,
# seconds) and, for a failure, the failing tests with at most 40 lines each. Exit 1 on any failure.
#
# A worktree has no venv, no stockfish/ and no node_modules (all gitignored): the gate uses the main
# checkout's venv, copies stockfish/ in and links desktop/node_modules, as gates have done by hand;
# with no complete node_modules to link it runs npm ci in the worktree's desktop/ (BETA-4 D).
# Environment: GATE_ALLOW_DIRTY=1 runs on a dirty tree (the summary says so); GATE_SCAN_DB=<db>
# picks the database copy the scan draws names and ids from (default: the newest local backup);
# GATE_ONLY="python smoke" runs a subset (the summary says so); GATE_LOCK_POLL=<s> sets the lock's poll (5; 30 before POLISH-1).
# One gate at a time: a second gate waits for the first (GATE-LOCK, below).
#
# POLISH-1 B (2026-12-01; DESIGN.md "POLISH-1"):
#   tools/gate.sh [--full] [--serial] [base-ref]
#   The full gate runs python, check, cargo, scan, rpcmap and server AT THE SAME TIME, the Python tests split across cores
#   (pytest-xdist, GATE_PY_WORKERS, default 6), beside them smoke, e2e and play (the checks that start the app's sidecar and
#   the local servers) as one chain, one after another; then vitest alone (the browser tests, the ones load makes time out).
#   The summary keeps the order above whatever finishes first. Waiting gates queue first come, first served (.queue).
#   THE LIGHT GATE: a branch whose diff against main (git merge-base HEAD main..HEAD) touches only documentation runs only
#   scan and rpcmap. A path is documentation when it is a *.md outside the app's folders (zugzwang/ desktop/ sidecar/
#   server/ release/ packaging/ tests/ tools/ legal/ scripts/ stockfish/), or a *.md or an image under review/. Every other
#   diff, an empty diff, a release/* branch, --full and GATE_FULL=1 run the full gate. The summary's second line says which
#   ran and why.
#   OPEN-6 F (2026-12-01): THE TESTS THAT READ A CHANGED DOCUMENT RUN WITH THE LIGHT GATE. A test reads a document by its path,
#   by a folder above it (the folder's path in quotes: test_public_scan.py's ROOT / "review" reads every review/**/*.md), or,
#   for a top-level file, by its name or a pattern in quotes ("*.md"), in tests/ or a desktop *.test.ts. Those test files run
#   as the python check (pytest FILES) and the vitest check (vitest run FILES), and the summary names them. (OPEN-5's report
#   broke main's suite unseen: test_public_scan reads review/ by folder, so the light gate took the report for documentation.)
#   GATE_MAIN_REF=<ref> compares with that ref instead of main (to gate an old commit as its branch was).
#   --serial: the gate before POLISH-1, every check one after another (the fallback; also full).
#   Packages: desktop/ and server/ node_modules are one install per lockfile in <main>/.work/npm-store/, reused by every
#   worktree after tools/gate_deps.py checks it against package-lock.json; npm ci runs only when none matches. The main
#   checkout's own node_modules (the owner's dev run's) is never changed. Each worktree has its own Vite caches (desktop/.vite,
#   desktop/.vite-harness; vite.config.ts and vite.harness.config.ts), so no two worktrees, and no two harness servers in one
#   run, write the same cache.
set -u
SERIAL=0; FORCE_FULL=${GATE_FULL:-0}; BASE=""
for a in "$@"; do
  case "$a" in
    --serial) SERIAL=1 ;;
    --full) FORCE_FULL=1 ;;
    -h|--help) sed -n '2,50p' "$0"; exit 0 ;;
    *) BASE=$a ;;
  esac
done
ROOT=$(git rev-parse --show-toplevel) || exit 2
# the gate's own helpers (gate_deps.py) come from beside this script, so it can gate a commit older than them
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 2
MAIN=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
SHA=$(git rev-parse --short=12 HEAD)
GATES="$MAIN/.work/gates"
LOGS="$GATES/$SHA"
SUMMARY="$GATES/$SHA.txt"
PY="$MAIN/.venv/bin/python"
ALL="python smoke vitest check cargo scan rpcmap server e2e play render reads"
ONLY=${GATE_ONLY:-$ALL}
mkdir -p "$LOGS"
# GATE-LOCK (TIMELINE-1 A, 2026-11-29): one gate at a time across every checkout and worktree, so that
# runs in parallel never gate at once (the gates share the venv, the cargo target and the local servers'
# ports, and load each other's timings). The lock is a directory holding the holder's pid; mkdir is atomic.
# While another gate holds it, wait, polling every GATE_LOCK_POLL seconds (5); a lock whose pid is dead
# is cleared (a lock with no pid file is cleared after 2 minutes: its holder died between mkdir and write).
# Released on exit, on failure and on Ctrl-C (the EXIT trap; INT, TERM and HUP exit through it).
LOCK="$GATES/.lock"
POLL=${GATE_LOCK_POLL:-5}   # POLISH-1 B: 5 s (it was 30): a gate polling every 30 s lost the lock to every other gate that came by
WAITED=0
STALE=""
T_LOCK=$(date +%s)
# POLISH-1 B: first come, first served. Each waiting gate takes a ticket in $GATES/.queue (named by its start time and
# pid); only the oldest live ticket may take the lock, so a gate polling at the wrong moment no longer waits behind gates
# that came after it (a trial gate waited 1,861 s on 2026-12-01). A gate of the old script takes no ticket and takes the
# lock whenever it is free, as before.
QUEUE="$GATES/.queue"
mkdir -p "$QUEUE"
TICKET="$QUEUE/$(date +%s)$(printf '%07d' $$)-$$"
: > "$TICKET"
first_in_queue() { # 0 when no live ticket is older than ours (a dead gate's ticket is removed)
  local t pid
  for t in $(ls "$QUEUE" 2>/dev/null | sort); do
    [ "$QUEUE/$t" = "$TICKET" ] && return 0
    pid=${t##*-}
    if kill -0 "$pid" 2>/dev/null; then return 1; fi
    rm -f "$QUEUE/$t"
  done
  return 0
}
while ! { first_in_queue && mkdir "$LOCK" 2>/dev/null; }; do
  HOLDER=$(cat "$LOCK/pid" 2>/dev/null)
  if [ -n "$HOLDER" ] && ! kill -0 "$HOLDER" 2>/dev/null; then
    rm -rf "$LOCK"; STALE="$STALE $HOLDER"; continue
  fi
  if [ -d "$LOCK" ] && [ -z "$HOLDER" ] && [ -n "$(find "$LOCK" -maxdepth 0 -mmin +2 2>/dev/null)" ]; then
    rm -rf "$LOCK"; STALE="$STALE (no pid)"; continue
  fi
  NPOLL=$(( ${NPOLL:-0} + 1 ))
  if [ $(( (NPOLL - 1) * POLL % 30 )) -ge $POLL ]; then sleep "$POLL"; WAITED=1; continue; fi   # the line every 30 s
  if [ -d "$LOCK" ]; then
    printf 'gate: waiting for another gate (pid %s, %s); polling every %ss\n' "${HOLDER:-?}" \
      "$(cat "$LOCK/what" 2>/dev/null)" "$POLL" >&2
  else
    printf 'gate: waiting for the gates queued before this one (%s)\n' "$(ls "$QUEUE" | sort | head -1)" >&2
  fi
  sleep "$POLL"; WAITED=1
done
rm -f "$TICKET"
[ "$WAITED" -gt 0 ] && WAITED=$(( $(date +%s) - T_LOCK ))
echo $$ > "$LOCK/pid"
printf '%s %s\n' "$ROOT" "$SHA" > "$LOCK/what"
release_lock() { rm -f "$TICKET"; [ "$(cat "$LOCK/pid" 2>/dev/null)" = "$$" ] && rm -rf "$LOCK"; }
trap release_lock EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
: > "$SUMMARY"
FAILED=0

say() { printf '%s\n' "$*" | tee -a "$SUMMARY"; }
cap() { # cap FILE START [STOP]: at most 40 lines of each block (a block begins at a START line)
  awk -v start="$2" -v stop="${3:-__never_matches__}" '
    $0 ~ stop { exit }
    $0 ~ start { n = 0; on = 1 }
    on { n++; if (n <= 40) print "    " $0; else if (n == 41) print "    ... (block cut at 40 lines)" }' "$1"
}
wanted() { case " $ONLY " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# ── Which gate (POLISH-1 B4) ──────────────────────────────────────────────────────────────────────────────────────────
is_doc() { # is_doc PATH: documentation by the light gate's rule (the header); 0 = documentation
  local p=$1
  case "$p" in
    zugzwang/*|desktop/*|sidecar/*|server/*|release/*|packaging/*|tests/*|tools/*|legal/*|scripts/*|stockfish/*) return 1 ;;
    review/*.md|review/*.png|review/*.jpg|review/*.jpeg|review/*.gif|review/*.svg|review/*.webp) return 0 ;;
    review/*) return 1 ;;
    *.md) return 0 ;;
    *) return 1 ;;
  esac
}
test_files() { # the test files: tests/**/*.py and desktop/src/**/*.test.ts, relative to $ROOT
  (cd "$ROOT" && { find tests -name '*.py' 2>/dev/null; find desktop/src -name '*.test.ts' 2>/dev/null; } | sort)
}
readers() { # readers PATH: the test files that read PATH (the header's OPEN-6 F rule), one per line, relative to $ROOT
  local p=$1 d q b pat f ls='(glob|rglob|iterdir|walk|readdir|readdirSync|listdir|scandir)\('
  (cd "$ROOT" && {
    # its path or its file name in quotes ("review/FIXPLAN.md", ROOT / "review" / "FIXPLAN.md", "CLAUDE.md")
    q=$(printf '%s' "$p" | sed 's/[].[*^$\/]/\\&/g'); b=$(basename "$p" | sed 's/[].[*^$\/]/\\&/g')
    test_files | tr '\n' '\0' | xargs -0 grep -lE -- "[\"'](\./)?($q|$b)[\"']" 2>/dev/null
    # a folder above it, listed (ROOT / "review").glob("**/*.md"): the folder in quotes on a line that lists files
    d=$(dirname "$p")
    while [ "$d" != "." ] && [ "$d" != "/" ]; do
      q=$(printf '%s' "$d" | sed 's/[].[*^$\/]/\\&/g')
      test_files | tr '\n' '\0' | xargs -0 grep -lE -- "[\"']$q/?[\"'].*$ls|$ls.*[\"']$q/?[\"']" 2>/dev/null
      d=$(dirname "$d")
    done
    # a top-level file: a pattern in quotes ("*.md") that matches its name, on a line that lists files (ROOT.glob("*.md"))
    case "$p" in
      */*) ;;
      *)
        for f in $(test_files | tr '\n' '\0' | xargs -0 grep -lE -- "$ls[\"'][^\"'/ ]*[*][^\"'/ ]*[\"']" 2>/dev/null); do
          # read one pattern a line, never word-split: an unquoted $(...) would expand "*.md" against the files on disk, and
          # a deleted top-level document (no longer on disk) would then match nothing (checker F, OPEN-6)
          grep -oE -- "$ls[\"'][^\"'/ ]*[*][^\"'/ ]*[\"']" "$f" | sed -E "s/^[a-zA-Z]+\\(//" | tr -d "\"'(" | sort -u |
            while IFS= read -r pat; do
              # shellcheck disable=SC2254
              case "$p" in $pat) echo "$f"; break ;; esac
            done
        done ;;
    esac
  }) | sort -u
}
KIND=full
WHY=""
PY_READERS=""
TS_READERS=""
if [ -n "${GATE_ONLY:-}" ]; then KIND=subset; WHY="GATE_ONLY"
elif [ "$SERIAL" = "1" ]; then KIND=serial; WHY="--serial: every check, one after another (the gate before POLISH-1)"
elif [ "$FORCE_FULL" = "1" ]; then WHY="asked for (--full or GATE_FULL=1)"
else
  BRANCH=$(git rev-parse --abbrev-ref HEAD)
  MB=$(git merge-base HEAD "${GATE_MAIN_REF:-main}" 2>/dev/null)
  case "$BRANCH" in release/*) WHY="a release branch ($BRANCH)" ;; esac
  if [ -z "$WHY" ] && [ -z "$MB" ]; then WHY="no merge base with main"; fi
  if [ -z "$WHY" ]; then
    CHANGED=$(git diff --name-only "$MB" HEAD)
    NCH=$(printf '%s' "$CHANGED" | grep -c . || true)
    if [ "$NCH" = "0" ]; then WHY="no change against main (merge base ${MB:0:12})"
    else
      NOTDOC=""
      while IFS= read -r f; do [ -n "$f" ] && ! is_doc "$f" && { NOTDOC=$f; break; }; done <<< "$CHANGED"
      if [ -z "$NOTDOC" ]; then KIND=light; WHY="$NCH files changed since ${MB:0:12}, all documentation"
        # OPEN-6 F: the tests that read those documents run too
        READERS=$(while IFS= read -r f; do [ -n "$f" ] && readers "$f"; done <<< "$CHANGED" | sort -u)
        PY_READERS=$(printf '%s\n' "$READERS" | grep -E '^tests/.*\.py$' | tr '\n' ' ' | sed 's/ $//')
        TS_READERS=$(printf '%s\n' "$READERS" | grep -E '\.test\.ts$' | sed 's#^desktop/##' | tr '\n' ' ' | sed 's/ $//')
      else WHY="$NOTDOC is not documentation ($NCH files changed since ${MB:0:12})"; fi
    fi
  fi
fi
# POLISH-1 B1: what runs together. Group A at the same time: the Python tests (across cores), the light checks, and the
# checks that start the sidecar and the local servers as one chain (smoke, then e2e, then play: one at a time, as they
# always ran). Then the browser tests (vitest) alone, with the machine to themselves: they are the checks that time out
# under load (part C, review/reports/POLISH-1.md).
ALL_PAR="python check cargo scan rpcmap server"
ALL_SEQ="smoke e2e play"
ALL_LAST="vitest reads render"
case "$KIND" in
  light) ONLY="scan rpcmap${PY_READERS:+ python}${TS_READERS:+ vitest}" ;;
  subset) ONLY=$GATE_ONLY ;;
  *) ONLY=$ALL ;;
esac

say "gate $SHA ($(git log -1 --format=%s HEAD | cut -c1-70))"
say "  $ROOT, branch $(git rev-parse --abbrev-ref HEAD), $(date -u +%Y-%m-%dT%H:%M:%SZ), base ${BASE:-none}"
case "$KIND" in
  light) say "  LIGHT gate ($(echo $ONLY | sed 's/ /, /g')): $WHY"
         [ -n "$PY_READERS$TS_READERS" ] && say "  the tests that read those documents (OPEN-6 F): $(echo $PY_READERS $(for t in $TS_READERS; do echo desktop/$t; done))" ;;
  full) say "  FULL gate (parallel): $WHY" ;;
  serial) say "  FULL gate (serial): $WHY" ;;
  subset) say "  SUBSET: $ONLY" ;;
esac
[ -n "$STALE" ] && say "  lock: cleared a stale gate lock (dead pid$STALE)"
[ "$WAITED" -gt 0 ] && say "  waited ${WAITED}s for another gate"
DIRTY=$(git status --porcelain | wc -l | tr -d ' ')
if [ "$DIRTY" != "0" ]; then
  if [ "${GATE_ALLOW_DIRTY:-}" = "1" ]; then
    say "  WARNING: $DIRTY uncommitted paths; these results are not the committed tree's"
  else
    say "FAIL  tree    $DIRTY uncommitted paths: commit first (or GATE_ALLOW_DIRTY=1)"
    exit 1
  fi
fi
if [ ! -x "$PY" ]; then say "FAIL  setup   no venv at $PY"; exit 1; fi
T_GATE=$(date +%s)

# ── Setup: stockfish/, the packages (POLISH-1 B3) ─────────────────────────────────────────────────────────────────────
needs_app() { wanted python || wanted smoke || wanted vitest || wanted e2e || wanted play || wanted cargo; }
if needs_app && [ ! -e "$ROOT/stockfish" ] && [ -d "$MAIN/stockfish" ]; then
  cp -R "$MAIN/stockfish" "$ROOT/stockfish" && say "  setup: copied stockfish/ from $MAIN"
fi
STORE="$MAIN/.work/npm-store"
lock_ok() { "$PY" "$HERE/gate_deps.py" "$1/package-lock.json" "$1/node_modules" > "$LOGS/deps-$(basename "$1").log" 2>&1; }
packages() { # packages DIR (desktop or server): DIR/node_modules matching DIR/package-lock.json, reused from the store
  local dir=$ROOT/$1 nm=$ROOT/$1/node_modules h st
  [ -f "$dir/package-lock.json" ] || return 0
  if lock_ok "$dir"; then
    [ -L "$nm" ] && say "  setup: $1/node_modules -> $(readlink "$nm") (matches the lockfile)"
    return 0
  fi
  if [ "$ROOT" = "$MAIN" ]; then
    say "  setup: $1/node_modules does not match $1/package-lock.json (log $LOGS/deps-$1.log); not changed in the main checkout"
    return 0
  fi
  h=$(shasum -a 256 "$dir/package-lock.json" | cut -c1-12)
  st="$STORE/$1-$h"
  # one install per lockfile (no two gates install at once: the gate lock is held)
  if ! "$PY" "$HERE/gate_deps.py" "$dir/package-lock.json" "$st/node_modules" > /dev/null 2>&1; then
    rm -rf "$st" && mkdir -p "$st" && cp "$dir/package.json" "$dir/package-lock.json" "$st/"
    if (cd "$st" && npm ci --no-audit --no-fund) > "$LOGS/npm-ci-$1.log" 2>&1 \
       && "$PY" "$HERE/gate_deps.py" "$dir/package-lock.json" "$st/node_modules" >> "$LOGS/npm-ci-$1.log" 2>&1; then
      say "  setup: ran npm ci for $1/package-lock.json into $st (log $LOGS/npm-ci-$1.log)"
    else
      say "  setup: npm ci for $1/ FAILED (log $LOGS/npm-ci-$1.log)"; rm -rf "$st"; return 0
    fi
  fi
  if [ -L "$nm" ]; then rm "$nm"; elif [ -e "$nm" ]; then rm -rf "$nm"; fi
  ln -s "$st/node_modules" "$nm" && say "  setup: $1/node_modules -> $st/node_modules"
}
if [ "$KIND" != "light" ] || [ -n "$TS_READERS" ]; then
  if wanted vitest || wanted check || wanted reads; then packages desktop; fi
  if [ -d "$ROOT/server" ] && { wanted server || wanted e2e || wanted play; }; then packages server; fi
fi
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$MAIN/.work/cargo-target}

# ── The checks. Each prints its summary lines; one() keeps them in $LOGS/NAME.sum, its result in $LOGS/NAME.rc ────────
run() { # run NAME DIR CMD...: CMD in DIR, output to $LOGS/NAME.log; sets RC and SECS
  local name=$1 dir=$2 t0
  shift 2
  t0=$(date +%s)
  ( cd "$dir" && "$@" ) > "$LOGS/$name.log" 2>&1
  RC=$?
  SECS=$(( $(date +%s) - t0 ))
}
strip() { sed -E 's/\x1b\[[0-9;]*m//g; s/ +/ /g; s/^ //'; }
line() { printf '%-4s  %-6s  %-66s %5ss\n' "$1" "$2" "$3" "$4"; }

check_python() {
  if [ "$KIND" = "serial" ]; then run python "$ROOT" "$PY" -m pytest tests/ -q
  # shellcheck disable=SC2086
  elif [ "$KIND" = "light" ]; then run python "$ROOT" "$PY" -m pytest $PY_READERS -q
  else run python "$ROOT" "$PY" -m pytest tests/ -q -n "${GATE_PY_WORKERS:-6}"; fi
  L=$LOGS/python.log
  COUNTS=$(grep -E '^(=+ )?[0-9]+ (passed|failed|error)|^(=+ )?no tests ran' "$L" | tail -1 | sed -E 's/^=+ //; s/ =+$//; s/ in [0-9.]+s.*//')
  if [ $RC -eq 0 ]; then line PASS python "${COUNTS:-?}" "$SECS"; else
    line FAIL python "${COUNTS:-exit $RC}" "$SECS"
    grep -E '^(FAILED|ERROR) ' "$L" | head -50 | sed 's/^/  /'
    cap "$L" '^_{3,} .+ _{3,}$' '(warnings summary|short test summary info) ={3,}$'
  fi
}

check_smoke() {
  run smoke "$ROOT" "$PY" sidecar/smoke_test.py
  L=$LOGS/smoke.log
  OK=$(grep -c '^✓' "$L"); BAD=$(grep -c '^✗' "$L")
  if [ $RC -eq 0 ]; then line PASS smoke "$OK checks passed, $BAD failed" "$SECS"; else
    line FAIL smoke "$OK checks passed, $BAD failed (exit $RC)" "$SECS"
    cap "$L" '^✗' '^(All checks passed|FAILED \()'
    grep -E '^FAILED \(' "$L" | sed 's/^/  /'
    [ "$BAD" = "0" ] && tail -40 "$L" | sed 's/^/    /'
  fi
}

check_vitest() {
  # shellcheck disable=SC2086
  if [ "$KIND" = "light" ]; then run vitest "$ROOT/desktop" npx vitest run $TS_READERS
  else run vitest "$ROOT/desktop" npm test; fi
  L=$LOGS/vitest.log
  F=$(grep -E '^ *Test Files ' "$L" | tail -1 | strip)
  T=$(grep -E '^ *Tests ' "$L" | tail -1 | strip)
  if [ $RC -eq 0 ]; then line PASS vitest "${F:-?}; ${T:-?}" "$SECS"; else
    line FAIL vitest "${F:-exit $RC}; ${T:-}" "$SECS"
    awk '/Failed (Tests|Suites)/ {on=1} on' "$L" | strip > "$LOGS/vitest.failures"
    if [ -s "$LOGS/vitest.failures" ]; then cap "$LOGS/vitest.failures" '^FAIL ' '^Test Files '
    else tail -40 "$L" | sed 's/^/    /'; fi
  fi
}

check_check() {
  run check "$ROOT/desktop" npm run check
  L=$LOGS/check.log
  C=$(grep -E 'svelte-check found|COMPLETED [0-9]+ FILES' "$L" | tail -1 | strip | sed -E 's/.*svelte-check found //; s/^[0-9]+ COMPLETED ([0-9]+) FILES ([0-9]+) ERRORS ([0-9]+) WARNINGS.*/\2 errors and \3 warnings in \1 files/')
  if [ $RC -eq 0 ]; then line PASS check "svelte-check: ${C:-?}; tsc: ok" "$SECS"; else
    line FAIL check "svelte-check: ${C:-?} (exit $RC)" "$SECS"
    grep -E '(^| )(Error|ERROR|error TS[0-9]+)' "$L" | head -200 | sed 's/^/    /'
  fi
}

check_cargo() {
  run cargo "$ROOT/desktop/src-tauri" cargo test --lib
  L=$LOGS/cargo.log
  C=$(grep -E '^test result:' "$L" | awk '{for(i=1;i<NF;i++){if($(i+1) ~ /^passed;?$/)p+=$i; if($(i+1) ~ /^failed;?$/)f+=$i}} END{if(NR) printf "%d passed, %d failed", p, f}')
  if [ $RC -eq 0 ]; then line PASS cargo "${C:-?}" "$SECS"; else
    line FAIL cargo "${C:-exit $RC}" "$SECS"
    if grep -q '^---- ' "$L"; then cap "$L" '^---- ' '^failures:$'
    else grep -E '^error' -A8 "$L" | head -40 | sed 's/^/    /'; fi
  fi
}

check_scan() {
  T0=$(date +%s)
  DB=${GATE_SCAN_DB:-$(ls -t "$HOME"/.zugzwang/backups/*.db 2>/dev/null | head -1)}
  EXP=$(mktemp -d "${TMPDIR:-/tmp}/gate_export.XXXXXX") && rmdir "$EXP"
  "$PY" release/export_public.py "$EXP" --ref HEAD > "$LOGS/scan.log" 2>&1
  RC=$?
  SUB="$EXP"
  NOTE="every published file"
  if [ $RC -eq 0 ] && [ -n "$BASE" ]; then
    SUB="$EXP.changed"
    mkdir -p "$SUB"
    git diff --name-only --diff-filter=d "$BASE" HEAD | while IFS= read -r f; do
      if [ -f "$EXP/$f" ]; then mkdir -p "$SUB/$(dirname "$f")" && cp "$EXP/$f" "$SUB/$f"; fi
    done
    NOTE="published, changed since $BASE"
  fi
  if [ $RC -ne 0 ]; then :
  elif [ -z "$DB" ]; then RC=1; echo "no database copy for the scan (set GATE_SCAN_DB, or keep a backup in ~/.zugzwang/backups)" >> "$LOGS/scan.log"
  else "$PY" release/scan_public.py "$SUB" --db "$DB" >> "$LOGS/scan.log" 2>&1; RC=$?; fi
  SECS=$(( $(date +%s) - T0 ))
  L=$LOGS/scan.log
  N=$(grep -E '^scanned [0-9]+ files' "$L" | sed -E 's/^scanned ([0-9]+) files.*/\1/')
  HITS=$(awk '/^[^ ].*: [0-9]+$/ {s += $NF} END {print s+0}' "$L")
  if [ $RC -eq 0 ]; then line PASS scan "${N:-0} files ($NOTE), $HITS findings" "$SECS"; else
    line FAIL scan "${N:-?} files ($NOTE), $HITS findings (exit $RC)" "$SECS"
    awk '/^[^ ].*: [1-9][0-9]*$/ {print "    " $0; n=0; on=1; next} /^[^ ]/ {on=0} on && n++ < 40 {print "    " $0}' "$L"
    grep -vE '^( |$|scanned |exported |[^ ].*: [0-9]+$)' "$L" | head -20 | sed 's/^/    /'
  fi
  rm -rf "$EXP" "$EXP.changed" "$EXP.manifest"
}

check_rpcmap() {
  # shellcheck disable=SC2016
  run rpcmap "$ROOT" sh -c '"$0" tools/rpc_map.py --check && "$0" tools/gen_api.py --check' "$PY"
  L=$LOGS/rpcmap.log
  S=$(grep -E 'RPC_MAP.md|rpc.gen.ts' "$L" | paste -sd ';' - | sed 's/;/; /g')
  if [ $RC -eq 0 ]; then line PASS rpcmap "$S" "$SECS"; else
    line FAIL rpcmap "${S:-$(tail -1 "$L")}" "$SECS"
    tail -40 "$L" | sed 's/^/    /'
  fi
}

check_server() {
  [ -d "$ROOT/server" ] || return 0
  run server "$ROOT/server" sh -c 'npm test && npm run check'
  L=$LOGS/server.log
  F=$(grep -E '^ *Test Files ' "$L" | tail -1 | strip)
  T=$(grep -E '^ *Tests ' "$L" | tail -1 | strip)
  if [ $RC -eq 0 ]; then line PASS server "${F:-?}; ${T:-?}; tsc: ok" "$SECS"; else
    line FAIL server "${F:-exit $RC}; ${T:-}" "$SECS"
    tail -40 "$L" | strip | sed 's/^/    /'
  fi
}

check_friends() { # check_friends NAME SCRIPT: e2e and play
  [ -d "$ROOT/server" ] || return 0
  run "$1" "$ROOT" "$PY" "$2"
  L=$LOGS/$1.log
  OK=$(grep -c '^✓' "$L"); BAD=$(grep -c '^✗' "$L")
  if [ $RC -eq 0 ]; then line PASS "$1" "$OK checks passed, $BAD failed" "$SECS"; else
    line FAIL "$1" "$OK checks passed, $BAD failed (exit $RC)" "$SECS"
    grep '^✗' "$L" | head -40 | sed 's/^/    /'
    [ "$BAD" = "0" ] && tail -40 "$L" | sed 's/^/    /'
  fi
}
check_render() { # WEB-1c C6: the header's render
  local mb ch t0 lib e
  if [ "$FORCE_FULL" != "1" ] && [ "$KIND" != "serial" ]; then
    mb=$(git merge-base HEAD "${GATE_MAIN_REF:-main}" 2>/dev/null)
    if [ -n "$mb" ]; then
      ch=$(git diff --name-only "$mb" HEAD | grep -E '^(desktop/|zugzwang/|sidecar/|tools/web|tools/realfix/|review/scratch/web1c/libraries/)' | head -1)
      if [ -z "$ch" ]; then line SKIP render "no site source changed since ${mb:0:12}" 0; return 0; fi
    fi
  fi
  t0=$(date +%s)
  ( cd "$ROOT/desktop" && npm run build:web && cd "$ROOT" && "$PY" tools/web0/build_web.py --download-dir "$MAIN/.work/web1-dl" ) \
    > "$LOGS/render-build.log" 2>&1
  if [ $? -ne 0 ]; then
    line FAIL render "the site did not build (render-build.log)" $(( $(date +%s) - t0 ))
    tail -30 "$LOGS/render-build.log" | sed 's/^/    /'; return 0
  fi
  lib="$ROOT/review/scratch/web1c/libraries"
  rm -rf "$LOGS/render-chromium" "$LOGS/render-webkit"
  # one browser after the other: side by side, WebKit's first load once took longer than its 180 s (WEB-1c C6) and took as long as both
  for e in chromium webkit; do
    ( cd "$ROOT" && node tools/web1c/render.mjs --root desktop/web/public --out "$LOGS/render-$e" --engines "$e" --views 360,390 \
        --no-review-run --max-seconds 1200 --lib "$lib/library.db" --lib0 "$lib/library-noreviews.db" ) > "$LOGS/render-$e.log" 2>&1
  done
  run render "$ROOT" node tools/web1c/render_verdict.mjs --views 360,390 "$LOGS/render-chromium/render.json" "$LOGS/render-webkit/render.json"
  # REAL-FIX C4 (WEB.md RF6): the decimals test page (/realfix/, tools/realfix/page) on the same build, in both browsers; any failing
  # row fails render. Its summary joins render's line.
  local prc pl
  ( cd "$ROOT" && node tools/realfix/phone_check.mjs --root desktop/web/public --out "$LOGS/realfix-phone" --n 500 ) \
    > "$LOGS/realfix-phone.log" 2>&1
  prc=$?
  pl=$(grep '^realfix phone page:' "$LOGS/realfix-phone.log" | tail -1)
  [ -n "$pl" ] || pl="realfix phone page: no summary (realfix-phone.log)"
  sed -i '' "1s|$|; $pl|" "$LOGS/render.log" 2>/dev/null || sed -i "1s|$|; $pl|" "$LOGS/render.log"
  [ $prc -eq 0 ] || RC=1
  SECS=$(( $(date +%s) - t0 ))
  [ "${GATE_KEEP_SHOTS:-}" = "1" ] || find "$LOGS/render-chromium" "$LOGS/render-webkit" -name '*.png' -delete 2>/dev/null
  L=$LOGS/render.log
  if [ $RC -eq 0 ]; then line PASS render "$(head -1 "$L")" "$SECS"; else
    line FAIL render "$(head -1 "$L")" "$SECS"
    grep -E '^(FAIL|ERROR) ' "$L" | head -40 | sed 's/^/    /'
  fi
}
check_reads() { # DESIGN-1b C: the header's reads
  [ -f "$ROOT/tools/read_pages/build.py" ] || return 0                  # a commit older than the check
  # shellcheck disable=SC2016
  run reads "$ROOT" sh -c '"$0" tools/read_pages/build.py "$1"; node tools/read_pages/check.mjs "$1"' "$PY" "$LOGS/reads"
  L=$LOGS/reads.log
  S=$(grep -E '^[0-9]+ read pages, ' "$L" | tail -1)
  rm -rf "$LOGS/reads/repo" "$LOGS/reads/run"
  if [ $RC -eq 0 ]; then line PASS reads "${S:-?}" "$SECS"; else
    line FAIL reads "${S:-no summary}" "$SECS"
    grep '^✗' "$L" | head -40 | sed 's/^/    /'
    [ -n "$S" ] || tail -20 "$L" | sed 's/^/    /'
  fi
}
check_e2e() { check_friends e2e sidecar/friends_e2e.py; }
check_play() { check_friends play sidecar/friends_play_e2e.py; }

one() { # one NAME: run the check, its summary lines to $LOGS/NAME.sum, PASS/FAIL to $LOGS/NAME.rc
  "check_$1" > "$LOGS/$1.sum" 2>&1
  if grep -q '^FAIL ' "$LOGS/$1.sum"; then echo 1 > "$LOGS/$1.rc"; else echo 0 > "$LOGS/$1.rc"; fi
}
emit() { # emit NAME: its lines into the summary, in the gate's order
  [ -f "$LOGS/$1.sum" ] && tee -a "$SUMMARY" < "$LOGS/$1.sum"
  [ "$(cat "$LOGS/$1.rc" 2>/dev/null)" = "1" ] && FAILED=1
  return 0
}
rm -f "$LOGS"/*.sum "$LOGS"/*.rc

if [ "$KIND" = "serial" ]; then
  for c in $ALL; do wanted "$c" && { one "$c"; emit "$c"; }; done
else
  # group A at the same time; the app chain is one member, its checks one after another
  PIDS=""
  for c in $ALL_PAR; do wanted "$c" && { one "$c" & PIDS="$PIDS $!"; }; done
  ( for c in $ALL_SEQ; do wanted "$c" && one "$c"; done; exit 0 ) & PIDS="$PIDS $!"
  for p in $PIDS; do wait "$p"; done
  # then the browser tests alone
  for c in $ALL_LAST; do wanted "$c" && one "$c"; done
  # the summary in the gate's usual order
  for c in $ALL; do wanted "$c" && emit "$c"; done
fi

say "  wall time: $(( $(date +%s) - T_GATE ))s ($KIND)"
if [ $FAILED -eq 0 ]; then say "gate $SHA: GREEN (full logs: $LOGS/)"; else say "gate $SHA: RED (full logs: $LOGS/)"; fi
exit $FAILED
