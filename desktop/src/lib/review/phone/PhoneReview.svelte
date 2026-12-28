<script lang="ts">
  /**
   * WEB-1c C1 (WEB.md V5; boards WB6PhoneReview, WB7PhoneCard, WB8PhoneLandscape, WB9PhoneCardSizes): the Review on a phone,
   * its own layout over GameReview's state and logic (the view \`v\`; nothing here judges, labels or explains a move).
   * - While a review runs: the board plays the game in step with it, no labels; the screen kept on (that review only).
   * - Then the summary: both accuracies, the rating change as WEB-1 rules it (none for unrated games), the graph, label
   *   counts per side, Start review. No game rating (RATING-0 measures it first).
   * - A move: three stored engine lines above a full-width board with a thin eval bar on its left (Settings' switch), the
   *   verdict line under it (label, score change, for a mistake the better move as the green arrow), the card's three
   *   heights by content (one line; partway when the move has a sentence; the whole card on a tap or drag up, the card's own
   *   line in the engine lines' place), the graph as a scrubber and a sideways move strip, and the bottom bar: ‹ and › step
   *   moves (hold for the start or the end), Next moment between them naming the moment it goes to.
   * - Exploring is "Your line" with Back to game in one place; Try it hides the lines and the bar.
   * - The board and the bottom bar never move: the lines' slot keeps its height in every state, the card grows below the
   *   board. DESIGN-1 (DS-G 1): except on a move with a sentence, where the slot is one row (the board rises by two rows) until
   *   the next quiet move, and (SHIP-3 D) before a game's review or in its lite form, whose rows are counted by the notice's height. Landscape: the board on the left, the rest on the right (WB8).
   */
  import { onDestroy, untrack } from 'svelte'
  import Board from '../../Board.svelte'
  import EvalBar from '../../board/EvalBar.svelte'
  import PlayerStrip from '../../ui/PlayerStrip.svelte'
  import CopiedCheck from '../../ui/CopiedCheck.svelte'
  import MoveQualityIcon from '../../ui/MoveQualityIcon.svelte'
  import MoveCard from '../MoveCard.svelte'
  import MovesGraph from '../MovesGraph.svelte'
  import { QUALITY, isQualityClass } from '../../ui/moveQuality'
  import { api, describeTermination } from '../../api'
  import { accuracyText, reportRunFaults } from '../../accuracy'
  import { prefs } from '../../prefs.svelte'
  import { clockText, verdictText } from '../../report'
  import { stripOf } from '../../board/captured'
  import { uciArrow, type Mark } from '../../board/marks'
  import { moveLabel, numberedLine, lineEval, formatEval } from '../reviewModel'
  import { WEB_DEPTH_LINE } from '../../settings/settingsModel'
  import { FALLBACK_LINE } from '../../web/webEngineModel'
  import { HOLD_MS, DRAG_PX, phoneCss, phoneMs } from '../../web/phoneMotion'
  import { ReviewWakeLock } from '../../web/wakeLock'
  import { clearRun, markRun, stoppedEngine, stoppedRun } from '../../web/reviewResume'
  import { answerNextReview, webEngine } from '../../web/webEngine.svelte'
  import { SHOW_COST } from '../../build'
  import { reviewCostKey, sameTwo } from '../costModel'
  import { moveCosts } from '../moveCost.svelte'
  import { cardHeight, countsOf, LINE_ROW_PX, lineRowPx, nextMomentOf, partFits, phoneBoard, replayPosition, restParts, signedChange, verdictOf, type CardHeight } from './phoneReviewModel'
  import type { PhoneReviewView } from './phoneView'
  import type { Key } from 'chessground/types'
  import { Chess } from 'chess.js'

  let { v }: { v: PhoneReviewView } = $props()

  // ── the screen's own state ──
  /** Start review pressed (or Review opened at a move): the moves; else the summary first */
  let started = $state(untrack(() => v.initialPly != null))
  /** the whole card (a tap or a drag up on its head) */
  let opened = $state(false)
  const LINES_KEY = 'zugzwang.phoneLines'
  let linesOn = $state((() => { try { return globalThis.localStorage?.getItem(LINES_KEY) !== 'off' } catch { return true } })())
  function setLines(on: boolean) {
    linesOn = on
    try { globalThis.localStorage?.setItem(LINES_KEY, on ? 'on' : 'off') } catch { /* storage blocked */ }
  }
  let menu = $state(false)
  let W = $state(390)
  let H = $state(844)
  const land = $derived(W > H && H <= 500)

  const g = $derived(v.game)
  // a review that ends here: its last move done, the reviewed game not yet read back ("finishing", shown as the review's end,
  // never as "not reviewed"); then the summary first (the prompt: after a review, the summary first)
  let sawRun = $state(false)
  let finishing = $state(false)
  let wasRunning = false
  $effect(() => {
    const running = !!v.reviewRun
    const done = !!v.analysed
    const failed = v.runError !== null
    untrack(() => {
      if (running) sawRun = true
      if (done && (finishing || wasRunning)) started = false
      if (running || done || failed) finishing = false
      else if (wasRunning) finishing = true
      wasRunning = running
    })
  })
  // a reviewed game that never comes back (an error reading it) stops looking finished after 20 s
  $effect(() => {
    if (!finishing) return
    const t = setTimeout(() => (finishing = false), 20000)
    return () => clearTimeout(t)
  })
  const lite = $derived(!!v.report && !v.report.analysed && v.report.lite)
  const stage = $derived<'error' | 'loading' | 'reviewing' | 'unreviewed' | 'summary' | 'moves'>(
    v.loadError ? 'error' : !g || !v.report ? 'loading' : (v.reviewRun || finishing) && !v.analysed ? 'reviewing'
      : !v.analysed && !lite ? 'unreviewed' : v.analysed && !started ? 'summary' : 'moves',
  )
  /** the move-by-move layout: a reviewed game, a lite review, and a game not reviewed yet (stepped through, no labels) */
  const movesLike = $derived(stage === 'moves' || stage === 'unreviewed')
  const runShown = $derived(v.reviewRun ?? { done: v.n, total: v.n })
  // every new move closes the whole card (its height comes from the next move's content)
  $effect(() => {
    void v.cur
    void v.onVar
    untrack(() => (opened = false))
  })

  // ── a review stopped by a reload (a phone that dropped the tab in the background) starts again when the same game opens
  //    (this tab's session only); the stored plies are not reused yet, so it starts from the first move ──
  let restarted = false
  $effect(() => {
    const id = g?.id
    if (id == null) return
    if (stage === 'reviewing') markRun(id, webEngine.kind)
    else if (stage === 'summary' || stage === 'moves' || stage === 'error' || v.runError !== null) clearRun(id)
    // only a run this screen did not see (a reload's): a run seen here that ends shows "finishing", never "unreviewed"
    else if (stage === 'unreviewed' && !restarted && !sawRun && v.canReview && stoppedRun() === id) {
      restarted = true
      const e = stoppedEngine()
      if (e) answerNextReview(e)
      untrack(() => v.review())
    }
  })

  // ── the screen kept on while a review runs (WB6 (1)), and only then ──
  const wake = new ReviewWakeLock()
  $effect(() => wake.set(stage === 'reviewing'))
  onDestroy(() => wake.set(false))

  // ── sizes: the fixed parts (top bar, two strips, the verdict line, the bottom bar), then the board and the lines ──
  const TOP = 48, STRIP = 28, VERDICT = 58, BOTTOM = 68, BOTTOM_LAND = 58
  const sizes = $derived({ landscape: land, fixedPx: TOP + STRIP * 2 + VERDICT + (land ? BOTTOM_LAND : BOTTOM), linesOn, minRest: 44 })
  const fit = $derived(phoneBoard(W, H, sizes))
  const boardPx = $derived(fit.board)

  // ── what the move says ──
  const sideName = (s: 'white' | 'black') => (s === v.you ? 'You' : v.names[s])
  const opp = $derived(v.you ? (v.you === 'white' ? 'black' : 'white') : null)
  const title = $derived(g ? (opp ? 'vs ' + v.names[opp] : v.names.white + ' vs ' + v.names.black) : '')
  const resultWord = $derived.by(() => {
    if (!g) return ''
    const r = g.result
    if (!v.you || !['1-0', '0-1', '1/2-1/2'].includes(r)) return r === '*' ? '' : r.replace('1/2-1/2', '½–½').replace('-', '–')
    if (r === '1/2-1/2') return 'Draw'
    return (r === '1-0') === (v.you === 'white') ? 'You won' : 'You lost'
  })
  // the time control and date (the meta item that is neither the opening nor the depth)
  // the desktop's "Rapid, 11 Dec" written as the phone boards write it: "Rapid · 11 Dec" (WB6)
  const timeDate = $derived(v.meta.find((m) => !m.startsWith('Depth') && !(g?.openingName && m.startsWith(g.openingName)))?.replace(', ', ' · ') ?? null)
  const gameSub = $derived([resultWord, timeDate].filter(Boolean).join(' · '))
  const moveNo = (ply: number) => Math.floor((ply + (v.startsWhite ? 0 : 1)) / 2) + 1
  // the top bar's second line says where you are (WB6-WB7): the game, Try it, or exploring
  const sub = $derived(v.trying ? 'Try it · move ' + moveNo(v.trying.ply) : v.onVar ? 'Exploring from move ' + moveNo(v.cur - 1 >= 0 ? v.cur - 1 : 0) : gameSub)
  const sanOf = (fen: string | null, uci: string): string | null => {
    if (!fen) return null
    try { return new Chess(fen).move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci.slice(4) || undefined }).san } catch { return null }
  }
  const verdict = $derived(g && v.cur > 0 ? verdictOf(g, v.byPly, v.cur - 1, (u) => sanOf(v.fenAt(v.cur - 1), u)) : null)
  // SHIP-2 C: the card asks for the move's cost, but a move with no card yet has none on the phone (it opens on a sentence): asked here too, once
  // by its key, so a mistake the cost speaks on opens partway by itself
  $effect(() => {
    if (!SHOW_COST || !g || stage !== 'moves' || v.onVar || v.trying || v.cur < 1 || v.ex?.ply !== v.cur - 1) return
    const [id, ply, run] = [g.id, v.cur - 1, v.runId]
    const k = reviewCostKey(id, run, ply)
    moveCosts.ask(k, () => api.moveCost(k, id, ply, run))
  })
  const hasSentence = $derived(!!v.card?.sentence || v.guessing)
  // DESIGN-1 (DS-G 1, his answer 2026-12-13): on a move with a sentence the engine lines shrink to one row, so the card partway fits
  // (ACC-FIX measured it whole at 6 of its 16 heights); the three lines come back on the next quiet move. Portrait only (landscape's
  // lines sit beside the board, and phoneBoard counts the room under them). At once, not eased: the card's fit (partFits) is decided on its final room.
  const lineRows = $derived(linesOn ? (hasSentence && !v.trying && !land ? Math.min(1, fit.rows) : fit.rows) : 0)
  const wanted = $derived<CardHeight>(cardHeight(hasSentence, opened))
  // ACC-FIX C5: the card partway shows only whole. Its verdict line and its body's content (.cin's offsetHeight, read in an effect
  // after each update, on each move and on each ResizeObserver report as it loads) must fit the room above the bottom bar (.cardarea); where they do not, the card gives way to its one-line verdict (the whole
  // card a tap away), and the graph and the strip take the room (restParts). The content is read only while the card is drawn partway
  // (the whole card's body fills its room), and kept for its move: closing the whole card, or a turn of the phone, decides again from it
  let cardRoom = $state(0)
  /** the notice of a game not reviewed yet with its button under two lines of text: less room than this and the button goes beside them */
  const NOTE_ROOM = 150
  let vlineH = $state(0)
  let cinEl: HTMLElement | undefined = $state()
  let cinTick = $state(0)
  let partSeen = $state<{ at: number; need: number }>({ at: -1, need: 0 })
  const shown = $derived<CardHeight>(partFits(wanted, partSeen.at === v.cur ? partSeen.need : 0, vlineH, cardRoom) ? wanted : 'line')
  $effect(() => {
    if (!cinEl) return
    const ro = new ResizeObserver(() => cinTick++)
    ro.observe(cinEl)
    return () => ro.disconnect()
  })
  // read after the DOM is updated, so the size is the card's as it is drawn now (a size bound earlier can be the whole card's)
  $effect(() => {
    void cinTick
    const at = v.cur
    if (!cinEl || shown !== 'part') return
    const need = cinEl.offsetHeight
    if (need > 0 && (partSeen.at !== at || partSeen.need !== need)) partSeen = { at, need }
  })
  const height = $derived<CardHeight>(shown)
  const next = $derived(nextMomentOf(v.momentPlies, v.cur))
  // the better move as the green arrow, where nothing else is drawn
  const marks = $derived.by((): Mark[] => {
    const m = (v.board.marks ?? []) as Mark[]
    // SHIP-2 D: the card partway shows its sentence, so the board shows its marks (the reply's red arrow, the pieces hit) with the better move's
    if (v.onVar || v.trying || v.guessing || v.lineActive || height === 'full' || (height === 'part' && m.length)) {
      // SHIP-2 D: no two arrows on the same squares (the cost's text draws the missed move's itself)
      const u = verdict?.better && !v.onVar && !v.trying && !v.guessing ? verdict.better.uci : null
      return u && !m.some((k) => k.kind === 'arrow' && sameTwo(`${k.from}${k.to}`, u.slice(0, 4))) ? [...m, uciArrow(u, 'green')] : m
    }
    return verdict?.better ? [uciArrow(verdict.better.uci, 'green')] : []
  })
  const showBar = $derived(!!v.analysed && prefs.evalBar && !v.trying)

  // ── exploring: the move tried, against the review's stored lines at the move it leaves from ──
  // a stored line and score only for the first move off the game, where the review looked (the board only past it, until WEB-2)
  const yourLine = $derived.by(() => {
    if (!v.onVar || !g || !v.firstVarUci) return null
    const at = v.varAt === 1 ? v.byPly.get(v.cur) : undefined
    const k = at ? at.lines.findIndex((l) => l.uci[0] === v.firstVarUci) : -1
    const l = k >= 0 ? at!.lines[k] : null
    return {
      label: v.curMove?.label ?? '',
      line: l ? { eval: formatEval(lineEval(v.cur, l, v.startsWhite)), text: numberedLine(v.cur + 1, l.san.slice(1, 10), v.startsWhite), k } : null,
      tried: v.firstVarSan ? moveLabel(v.cur, v.firstVarSan, v.startsWhite) : '',
    }
  })
  const ORD = ['first', '2nd', '3rd', '4th', '5th']
  /** a numbered line in parts, so the move numbers can be dimmer than the moves (WB6) */
  const parts = (s: string) =>
    s
      .split(/(\d+(?:\.\.\.|…|\.))/)
      .flatMap((x) => (/^\d+(?:\.\.\.|…|\.)$/.test(x) ? [x] : x.trim().split(/\s+/)))
      .filter((x) => x.trim())
      .map((x) => ({ num: /^\d+(?:\.\.\.|…|\.)$/.test(x), t: x.trim() }))
  /** the card's line (WB7, WB9: "The line" in the whole card; in the lines' place while the card is whole): the card's own, else
   *  the review's best stored line from this position */
  const cardLine = $derived.by((): { label: string; ucis: string[]; text: string } | null => {
    if (v.card?.line?.ucis?.length) {
      const from = v.cardPly + (v.card.line.root === 'before' ? 0 : 1)
      return { label: v.card.line.label, ucis: v.card.line.ucis, text: numberedLine(from, v.card.line.sans ?? [], v.startsWhite) }
    }
    const r = v.engine.rows[0]
    return r ? { label: 'The best line', ucis: r.ucis, text: numberedLine(v.engine.ply, r.sans.slice(0, 9), v.startsWhite) } : null
  })
  const gameMove = $derived(g && v.onVar && v.cur < g.plies.length ? moveLabel(v.cur, g.plies[v.cur].san, v.startsWhite) : null)

  // ── the reviewing animation (WB6 (1)): the board plays the game in step with the review ──
  // B4 (WEB.md V4): the animation's cost is measured against a run with it off (this key, set only by tools/web1c/phone_review.mjs)
  const replayOff = (() => { try { return globalThis.localStorage?.getItem('zugzwang.phoneReplay') === 'off' } catch { return false } })()
  const replay = $derived(stage === 'reviewing' && !replayOff ? replayPosition(runShown.done, v.n) : 0)
  const replayFen = $derived(stage === 'reviewing' ? (v.fenAt(replay) ?? '') : '')
  const replayLast = $derived.by((): [Key, Key] | null => {
    if (!g || replay < 1) return null
    const u = g.plies[replay - 1].uci
    return [u.slice(0, 2) as Key, u.slice(2, 4) as Key]
  })
  const noDests = new Map<Key, Key[]>()

  // ── the summary's rating change (WEB-1 E's rule), asked once per game ──
  let change = $state<{ white: number | null; black: number | null } | null>(null)
  $effect(() => {
    const id = v.analysed && g ? g.id : null
    if (id === null) return
    let alive = true
    api.gameRatingChange(id).then((c) => { if (alive) change = c }).catch(() => {})
    return () => { alive = false }
  })
  // the table's rows in the summary's order (WB6), and its columns: you, and the other side by its colour
  const ORDER = ['brilliant', 'great', 'best', 'excellent', 'good', 'book', 'inaccuracy', 'mistake', 'miss', 'blunder'].map((c) => QUALITY[c as keyof typeof QUALITY])
  const colName = (s: 'white' | 'black') => (s === v.you ? 'You' : s === 'white' ? 'White' : 'Black')
  const acc = (s: 'white' | 'black') => (s === 'white' ? g?.analysis?.whiteAccuracy : g?.analysis?.blackAccuracy) ?? null
  // ACC-FIX C2: what the core's guard caught (or the start repaired) for this run is reported (accuracy.ts)
  $effect(() => reportRunFaults(g?.analysis))
  const cols = $derived<('white' | 'black')[]>(v.you === 'black' ? ['white', 'black'] : v.you === 'white' ? ['black', 'white'] : ['white', 'black'])
  const series = $derived(v.analysed?.series ?? [])
  const graphLabel = $derived('Evaluation through the game. Drag along it to move through the game.')

  function startReview() {
    started = true
    v.jump(1)
  }

  // ── the bottom bar: a tap steps one move, a hold goes to the start or the end ──
  let holdTimer: ReturnType<typeof setTimeout> | null = null
  let held = false
  // DESIGN-1b (his yes, hold-fill): the held button fills as the hold runs
  let holding = $state<'start' | 'end' | null>(null)
  function press(far: 'start' | 'end') {
    held = false
    holding = far
    holdTimer = setTimeout(() => { held = true; holding = null; v.go(far) }, HOLD_MS)
  }
  function release() {
    if (holdTimer) clearTimeout(holdTimer)
    holdTimer = null
    holding = null
  }
  function tapStep(step: 'back' | 'forward') {
    if (held) { held = false; return }
    v.go(step)
  }

  // ── the card's head: a tap or a drag up opens the whole card, a drag down closes it ──
  let dragY: number | null = null
  function headDown(e: PointerEvent) { dragY = e.clientY }
  function headUp(e: PointerEvent) {
    if (dragY === null) return
    const dy = e.clientY - dragY
    dragY = null
    if (dy < -DRAG_PX) opened = true
    else if (dy > DRAG_PX) opened = false
  }

  // ── the graph as a scrubber ──
  let scrubbing = false
  function scrubAt(e: PointerEvent) {
    const el = e.currentTarget as HTMLElement
    const r = el.getBoundingClientRect()
    const n = Math.max(2, series.length)
    v.jump(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1)))))
  }
  function scrubDown(e: PointerEvent) {
    scrubbing = true
    ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
    scrubAt(e)
  }
  function scrubMove(e: PointerEvent) { if (scrubbing) scrubAt(e) }
  function scrubUp() { scrubbing = false }

  // ── ACC-FIX C5: under the verdict line, the graph and the move strip each shown only whole (restParts) ──
  let restH = $state(0)
  const restWant = $derived({ graph: series.some((x) => x !== null), strip: !!g && !land })
  const restShown = $derived(restParts(restH, restWant))
  // SHIP-3 D: 44 px rows where they hide neither, elsewhere the tallest that keeps what 30 px rows leave. A game not reviewed yet or in lite form has its
  // notice in the verdict line's place: counted by its own height where 44 px rows leave room for the whole of it and shorter rows keep its shape (tight or not), else 44
  let noteH = $state(0)
  const noteRoom = $derived(H - sizes.fixedPx + VERDICT - (land ? 0 : boardPx) - lineRows * LINE_ROW_PX - 8)
  const noteRow = $derived(lineRowPx(H, { ...sizes, fixedPx: sizes.fixedPx - VERDICT + noteH }, boardPx, lineRows, restWant))
  const rowPx = $derived(stage === 'moves' && !lite ? lineRowPx(H, sizes, boardPx, lineRows, restWant)
    : noteH > 0 && noteH < noteRoom && noteRoom < NOTE_ROOM === noteRoom + lineRows * (LINE_ROW_PX - noteRow) < NOTE_ROOM ? noteRow : LINE_ROW_PX)
  // ── the move strip keeps the current move in view ──
  let strip: HTMLElement | undefined = $state()
  $effect(() => {
    void v.cur
    const el = strip?.querySelector<HTMLElement>('[aria-current="true"]')
    if (el) el.scrollIntoView({ inline: 'center', block: 'nearest', behavior: phoneMs('strip') ? 'smooth' : 'auto' })
  })

  let boardRef: Board | undefined = $state()
  $effect(() => v.bindBoard(boardRef))

  function menuDo(f: () => void) { menu = false; f() }
  /** DESIGN-1 (DS-D): Esc closes the ⋯ menu (a tap outside already does) and gives focus back to ⋯; first, so the Review's own Esc waits */
  function menuEsc(e: KeyboardEvent) {
    if (!menu || e.key !== 'Escape') return
    e.preventDefault()
    e.stopImmediatePropagation()
    menu = false
    queueMicrotask(() => document.querySelector<HTMLElement>('[data-testid="phone-review"] button[aria-label="More"]')?.focus())
  }
</script>

<svelte:window onkeydowncapture={menuEsc} />

{#snippet topbar(subline: string)}
  <div class="top">
    <button type="button" class="icon" aria-label="Back to Games" onclick={() => v.back()}>‹</button>
    <div class="ttl"><div class="t1">{title}</div>{#if subline}<div class="t2">{subline}</div>{/if}</div>
    {#if stage !== 'error' && stage !== 'loading'}
      <button type="button" class="icon" aria-label="More" aria-haspopup="menu" aria-expanded={menu} onclick={() => (menu = !menu)}>⋯</button>
    {:else}<span class="icon" aria-hidden="true"></span>{/if}
    {#if menu}
      <button type="button" class="veil" aria-label="Close the menu" tabindex="-1" onclick={() => (menu = false)}></button>
      <div class="menu" role="menu">
        <button type="button" role="menuitem" onclick={() => menuDo(() => v.flip())}>Flip the board</button>
        {#if stage === 'moves'}
          <button type="button" role="menuitem" onclick={() => menuDo(() => setLines(!linesOn))}>{linesOn ? 'Hide the engine lines' : 'Show the engine lines'}</button>
          <button type="button" role="menuitem" onclick={() => menuDo(() => (started = false))} disabled={!v.analysed}>The game's summary</button>
        {/if}
        {#if v.report && !v.report.analysed && v.report.lite}<button type="button" role="menuitem" onclick={() => menuDo(() => v.tryFull())}>Try the full review</button>{/if}
        {#if stage !== 'reviewing'}<button type="button" role="menuitem" onclick={() => v.copyFen()}>{#if v.menuCopy === 'copied'}<CopiedCheck />Copied{:else}{v.menuCopy === 'failed' ? "Couldn't copy" : 'Copy the position as FEN'}{/if}</button>{/if}
        {#if v.hasVariations}<button type="button" role="menuitem" onclick={() => menuDo(() => v.clearVariations())}>Clear your lines</button>{/if}
      </div>
    {/if}
  </div>
{/snippet}

{#snippet strips(side: 'white' | 'black')}
  {#if v.ppl}
    <div class="strip">
      <PlayerStrip
        name={v.ppl[side].name}
        rating={v.ppl[side].rating}
        you={v.ppl[side].you}
        clock={v.clocks?.[side] != null ? clockText(v.clocks[side]!) : null}
        active={!!v.clocks && v.toMove === side}
        captured={v.caps ? stripOf(v.caps as never, side) : null}
      />
    </div>
  {/if}
{/snippet}

{#snippet boardRow()}
  <div class="brow" style:--bpx="{boardPx}px">
    <div class="barslot">{#if showBar}<EvalBar thin value={v.barValue} orientation={v.orientation} />{/if}</div>
    <div class="board" style:width="{boardPx}px" style:height="{boardPx}px" data-testid="phone-board">
      {#if stage === 'reviewing'}
        <Board fen={replayFen} lastMove={replayLast} turnColor={replay % 2 === (v.startsWhite ? 0 : 1) ? 'white' : 'black'} movableColor={null} dests={noDests} check={false} orientation={v.orientation} animationMs={phoneMs('replay')} drawable={false} />
      {:else if movesLike}
        <Board bind:this={boardRef} {...v.board} {marks} />
      {:else}
        <Board fen={v.fenAt(0) ?? ''} lastMove={null} turnColor="white" movableColor={null} dests={noDests} check={false} orientation={v.orientation} drawable={false} />
      {/if}
    </div>
  </div>
{/snippet}

{#snippet linesSlot()}
  <div class="lines" style:height="{lineRows ? lineRows * rowPx + 8 : 0}px" style:--line-row="{rowPx}px" aria-label="Engine lines" data-testid="phone-lines">
    <!-- while a review runs the slot stays, empty, so the board moves by no more than a row height's change when it ends -->
    {#if lineRows && stage !== 'reviewing'}
      {#if v.trying}
        <p class="lnote centre">Lines and the eval bar are hidden while you try</p>
      {:else if height === 'full'}
        {#if cardLine}
          <div class="tline" class:one={lineRows === 1} data-testid="phone-card-line"><span class="tl">The line</span><span class="chips">{#each parts(cardLine.text) as x, k (k)}{#if x.num}<span class="cn2">{x.t}</span>{:else}<span class="chip" class:first={k <= 1}>{x.t}</span>{/if}{/each}</span></div>
        {/if}
      {:else if yourLine}
        {#if yourLine.line}
          <div class="lrow best static"><span class="lv">{yourLine.line.eval}</span><span class="lt">{#each parts(yourLine.line.text) as x, k (k)}<span class:num={x.num}>{x.t}</span>{' '}{/each}</span></div>
          {#if lineRows > 1}<p class="lnote">The review's stored line for this move. A move it did not look at shows the board only, until the live engine comes.</p>{/if}
        {:else}
          <p class="lnote">{v.varAt === 1 ? 'The review did not look at this move' : 'The review did not look past your first move'}{lineRows > 1 ? ': the board only, until the live engine comes.' : '.'}</p>
        {/if}
      {:else if v.engine.rows.length}
        {#each v.engine.rows.slice(0, lineRows) as r, i (r.key)}
          <button type="button" class="lrow" class:best={i === 0} onclick={() => v.playUcis(r.ucis)}>
            <span class="lv">{r.eval}</span><span class="lt">{#each parts(numberedLine(v.engine.ply, r.sans.slice(0, 9), v.startsWhite)) as x, k (k)}<span class:num={x.num}>{x.t}</span>{' '}{/each}</span>
          </button>
        {/each}
      {:else}
        <p class="lnote">{v.engine.status.kind === 'note' ? v.engine.status.text : 'No stored lines for this position.'}</p>
      {/if}
    {/if}
  </div>
{/snippet}

{#snippet verdictLine()}
  {#if v.trying}
    {@const m = v.trying}
    <section class="tryp" aria-label="Try it" data-testid="phone-try">
      <div class="tp1">{(m.side === 'white' ? 'White' : 'Black')} to move: find a better move</div>
      {#if v.verdict}
        <div class="tp2" role="status">{verdictText(v.verdict)}</div>
      {:else}
        {@const tv = g ? verdictOf(g, v.byPly, m.ply, () => null) : null}
        <div class="tp2">In the game, {moveLabel(m.ply, m.san ?? '', v.startsWhite)} was {isQualityClass(m.classification) ? 'a ' + QUALITY[m.classification].name.toLowerCase() : 'played'}{tv?.change ? ' (' + tv.change + ')' : ''}. Tap a piece, then a square.</div>
      {/if}
    </section>
  {:else if yourLine}
    <section class="yours" aria-label="Your line" data-testid="phone-your-line">
      <div class="yl">
        <div class="y1">Your line</div>
        <div class="y2"><b>{yourLine.label}</b>{#if yourLine.line}<span>{' · ' + yourLine.line.eval + " · engine's " + (ORD[yourLine.line.k] ?? yourLine.line.k + 1 + 'th') + ' choice'}</span>{/if}</div>
      </div>
      <button type="button" class="pri" onclick={() => v.leaveVariation()}>Back to game</button>
    </section>
    <p class="crumb">{#if gameMove}In the game: <b>{gameMove}</b> · you tried <b>{yourLine.tried}</b> instead.{' '}{/if}Move any piece to keep exploring.</p>
  {:else if stage === 'unreviewed' || lite}
    {@render notice()}
  {:else if v.cur === 0 || !verdict}
    <div class="vline start" data-testid="phone-verdict"><span class="vm">The start</span><span class="vs">Step with ›, or Next moment</span></div>
  {:else}
    <section class="card {height}" data-testid="phone-card" data-height={height} style:--card-ms={phoneCss('card')}>
      <button type="button" class="vline" bind:offsetHeight={vlineH} aria-expanded={height === 'full'} aria-label={height === 'full' ? 'Close the card' : 'Open the card'} data-testid="phone-verdict"
        onclick={() => (opened = !opened)} onpointerdown={headDown} onpointerup={headUp}>
        <span class="vh">
          {#if !v.guessing && verdict.cls && isQualityClass(verdict.cls)}<MoveQualityIcon cls={verdict.cls} size={20} decorative />{/if}
          <span class="vm">{v.guessing ? 'Before ' + verdict.label : verdict.label}</span>
          {#if !v.guessing && verdict.name}<span class="vn" style:color="var(--q-{verdict.cls})">{verdict.name}</span>{/if}
          {#if !v.guessing}<span class="vc">{verdict.change}</span>{/if}
          <span class="chev" aria-hidden="true">{height === 'full' ? '⌄' : '⌃'}</span>
        </span>
        {#if verdict.better && !v.guessing}
          <span class="vb"><svg width="16" height="10" viewBox="0 0 28 20" aria-hidden="true"><path d="M2 10h17" stroke="var(--q-best)" stroke-width="4" stroke-linecap="round"></path><path d="M17 3l8 7-8 7z" fill="var(--q-best)"></path></svg><span><b>{verdict.better.label}</b> was better</span></span>
        {/if}
      </button>
      {#if height !== 'line' && g}
        <div class="cbody"><div class="cin" bind:this={cinEl}>
          <MoveCard
            gameId={g.id}
            ply={v.cardPly}
            label={moveLabel(v.cardPly, g.plies[v.cardPly]?.san ?? '', v.startsWhite)}
            cls={v.byPly.get(v.cardPly)?.classification ?? null}
            ex={v.ex}
            runId={v.runId}
            guessing={v.guessing}
            onreveal={() => v.onGuess()}
            showing={v.lineActive}
            onstep={() => v.showLine()}
            onwhy={(sq) => v.setWhy(sq)}
            ontry={v.cardTry ? () => v.startTry(v.cardTry!) : null}
            onnext={null}
            bind:flagOpen={v.flagOpen}
          />
          {#if !v.guessing}
            {#if cardLine || v.cardTry || (height === 'full' && next)}
              <div class="cacts">
                {#if cardLine}<button type="button" class="cbtn light" aria-pressed={v.lineActive} onclick={() => (v.card?.line ? v.showLine() : v.playUcis(cardLine.ucis))}>Show the line</button>{/if}
                {#if v.cardTry}<button type="button" class="cbtn" onclick={() => v.startTry(v.cardTry!)}>Try it</button>{/if}
                {#if height === 'full' && next}<button type="button" class="cbtn two" onclick={() => v.jump(next.ply + 1)}><span>Next ›</span><span class="m2">moment {next.index} of {next.total}</span></button>{/if}
              </div>
            {/if}
          {/if}
        </div></div>
      {/if}
    </section>
  {/if}
{/snippet}

{#snippet rest()}
  {#if !v.trying && !yourLine && (height === 'line' || v.cur === 0 || !verdict || stage === 'unreviewed' || lite)}
    <div class="rest" bind:clientHeight={restH} data-testid="phone-rest">
      {#if restShown.graph}
        <div class="scrub" onpointerdown={scrubDown} onpointermove={scrubMove} onpointerup={scrubUp} onpointercancel={scrubUp} role="presentation">
          <MovesGraph {series} dots={[]} current={v.cur} label={graphLabel} onjump={(p) => v.jump(p)} height={restShown.graph} />
        </div>
      {/if}
      {#if g && restShown.strip}
        <div class="mstrip" bind:this={strip} aria-label="Moves">
          {#each g.plies as p, i (i)}
            {@const cls = v.byPly.get(i)?.classification ?? null}
            <button type="button" class="mv" aria-current={v.cur === i + 1 && !v.onVar ? 'true' : undefined} onclick={() => v.jump(i + 1)}>
              {#if (i + (v.startsWhite ? 0 : 1)) % 2 === 0}<span class="num">{Math.floor((i + (v.startsWhite ? 0 : 1)) / 2) + 1}.</span>{/if}
              <span class="chip">{#if cls && isQualityClass(cls)}<MoveQualityIcon {cls} size={16} decorative />{/if}{p.san}</span>
            </button>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
{/snippet}

{#snippet bottomBar()}
  <div class="bbar" data-bottom-bar data-testid="phone-bottom-bar">
    {#if v.trying}
      <button type="button" class="wide" onclick={() => v.stopTry(true)}>Back to game</button>
      {#if v.verdict && v.verdict.kind === 'not-it'}
        <button type="button" class="wide soft" onclick={() => v.retryTry()}>Try again</button>
      {:else}
        <button type="button" class="wide soft" onclick={() => v.showBest(v.trying!)}>Show me</button>
      {/if}
    {:else}
      <button type="button" class="big" class:holding={holding === 'start'} style:--hold-ms="{HOLD_MS}ms" aria-label="Previous move (hold for the start)" onpointerdown={() => press('start')} onpointerup={release} onpointerleave={release} onpointercancel={release} onclick={() => tapStep('back')}>‹</button>
      <button type="button" class="mid" disabled={!next} onclick={() => next && v.jump(next.ply + 1)} data-testid="phone-next-moment">
        <span class="m1">Next moment ›</span><span class="m2">{next ? next.index + ' of ' + next.total : !v.analysed ? 'After a review' : v.momentPlies.length ? 'No more moments' : 'No moments in this game'}</span>
      </button>
      <button type="button" class="big" class:holding={holding === 'end'} style:--hold-ms="{HOLD_MS}ms" aria-label="Next move (hold for the end)" onpointerdown={() => press('end')} onpointerup={release} onpointerleave={release} onpointercancel={release} onclick={() => tapStep('forward')}>›</button>
    {/if}
  </div>
{/snippet}

{#snippet below()}
  {#if movesLike}
    <div class="cardarea" bind:clientHeight={cardRoom}>{@render verdictLine()}{@render rest()}</div>
    {@render bottomBar()}
  {:else}
    {@const moves = Math.ceil(Math.min(runShown.done, runShown.total) / 2)}
    {@const total = Math.ceil(runShown.total / 2)}
    <div class="prog" data-testid="phone-reviewing">
      <div class="ph"><span class="pt">Reviewing your game</span><span class="pc">move {moves} of {total}</span></div>
      <div class="pbar" role="progressbar" aria-valuenow={moves} aria-valuemin={0} aria-valuemax={total} aria-label="Review progress"><span style:width="{total ? Math.round((100 * moves) / total) : 0}%"></span></div>
      <p class="pn">The board plays your game as Stockfish works through it. Keep this tab open; the screen stays on until it finishes.</p>
    </div>
  {/if}
{/snippet}

{#snippet notice()}
  <!-- DESIGN-1b (checker round 1): where the room under the board is short the button stands beside the text, over the bottom bar, and the text scrolls -->
  <section class="note" class:tight={cardRoom > 0 && cardRoom < NOTE_ROOM} bind:offsetHeight={noteH} data-testid="phone-notice">
    <div class="nt">
    {#if v.runError !== null}
      <p class="n1">The review stopped.</p>{#if v.runError}<p class="n2">{v.runError}</p>{/if}
    {:else if lite}
      <p class="n1">{FALLBACK_LINE}</p><p class="n2">The graph and the engine's lines are from a quick engine, without move labels.</p>
    {:else}
      <p class="n1">This game is not reviewed yet.</p><p class="n2">{WEB_DEPTH_LINE}</p>
    {/if}
    </div>
    <button type="button" class="cbtn light" disabled={!v.canReview} onclick={() => (lite ? v.tryFull() : v.review())}>{v.runError !== null ? 'Try again' : lite ? 'Try the full review' : 'Review this game'}</button>
  </section>
{/snippet}

<div class="pr" class:land={land && (movesLike || stage === 'reviewing')} bind:clientWidth={W} bind:clientHeight={H} data-testid="phone-review" data-stage={stage}>
  {#if stage === 'error'}
    {@render topbar('')}
    <div class="msg"><p class="m1">This game could not be opened.</p><p class="m2">{v.loadError}</p><button type="button" class="pri" onclick={() => v.back()}>Back to games</button></div>
  {:else if stage === 'loading'}
    {@render topbar('')}
    <div class="msg" role="status" aria-busy="true"><p class="m2">Opening this game…</p></div>
  {:else if stage === 'summary'}
    {@render topbar('Game review')}
    <div class="sum" data-testid="phone-summary">
      <div class="accs">
        {#each cols as s (s)}
          {@const ch = signedChange(change?.[s])}
          <div class="acc">
            <div class="an"><span class="sw" class:black={s === 'black'}></span><span class="nm">{v.names[s]}{s === v.you ? ' · You' : ''}</span></div>
            <div class="ar">{v.ppl?.[s].rating ?? ''}{#if ch}{' '}<span class="chg" class:down={ch.startsWith('−')}>{ch}</span>{/if}</div>
            <div class="al">Accuracy</div>
            <div class="av">{accuracyText(acc(s), 'phone review', g?.analysis?.summary?.[s]?.accuracy)}</div>
          </div>
        {/each}
      </div>
      <p class="res">{[resultWord + (resultWord && g?.termination ? ' by ' + describeTermination(g.termination).toLowerCase() : ''), timeDate, g?.openingName ?? null].filter(Boolean).join(' · ')}</p>
      {#if series.some((x) => x !== null)}
        <div class="sgraph"><MovesGraph {series} dots={[]} current={series.length - 1} label="Evaluation through the game" onjump={(p) => { started = true; v.jump(p) }} /></div>
      {/if}
      <div class="counts" aria-label="Move counts">
        <div class="ch"><span>{colName(cols[0])}</span><span></span><span>{colName(cols[1])}</span></div>
        {#each ORDER as q (q.cls)}
          {@const a = countsOf(g?.analysis?.summary as never, cols[0])[q.cls] ?? 0}
          {@const b = countsOf(g?.analysis?.summary as never, cols[1])[q.cls] ?? 0}
          <div class="crow" class:zero={!a && !b}>
            <span class="cn" class:z={!a}>{a}</span>
            <span class="cq"><MoveQualityIcon cls={q.cls} size={18} decorative /><span style:color={a || b ? `var(--q-${q.cls})` : null}>{q.name}</span></span>
            <span class="cn strong" class:z={!b}>{b}</span>
          </div>
        {/each}
      </div>
    </div>
    <div class="bbar sumbar" data-bottom-bar data-testid="phone-bottom-bar"><button type="button" class="wide fill" onclick={startReview} data-testid="phone-start-review">Start review</button></div>
  {:else if land}
    <div class="lcol">{@render boardRow()}</div>
    <div class="rcol">
      {@render topbar(stage === 'reviewing' ? 'Reviewing · Stockfish 18 in this tab' : sub)}
      {#if movesLike || stage === 'reviewing'}{@render linesSlot()}{/if}
      {@render strips(v.top)}
      {@render strips(v.bottom)}
      {@render below()}
    </div>
  {:else}
    {@render topbar(stage === 'reviewing' ? 'Reviewing · Stockfish 18 in this tab' : sub)}
    {#if movesLike || stage === 'reviewing'}{@render linesSlot()}{/if}
    {@render strips(v.top)}
    {@render boardRow()}
    {@render strips(v.bottom)}
    {@render below()}
  {/if}
</div>

<style>
  .pr {
    position: relative;
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
    overflow: hidden;
    background: var(--bg);
    color: var(--text);
    font: var(--body);
  }
  .pr.land {
    flex-direction: row;
  }
  .lcol {
    flex: none;
    display: flex;
    align-items: center;
    padding: 8px 6px 8px max(8px, env(safe-area-inset-left));
  }
  .rcol {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    border-left: 1px solid var(--border);
    padding-right: env(safe-area-inset-right);
  }
  /* the top bar */
  .top {
    position: relative;
    flex: none;
    display: flex;
    align-items: center;
    gap: var(--space-1);
    height: 48px;
    box-sizing: border-box;
    padding: 0 var(--space-1);
    border-bottom: 1px solid var(--border);
  }
  .icon {
    flex: none;
    width: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: transparent;
    border: 0;
    color: var(--text-2);
    font-size: 22px;
    line-height: 1;
    cursor: pointer;
  }
  .ttl {
    flex: 1;
    min-width: 0;
  }
  .t1 {
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .t2 {
    color: var(--text-3);
    font: var(--secondary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .veil {
    position: fixed;
    inset: 0;
    z-index: 40;
    background: transparent;
    border: 0;
  }
  .menu {
    position: absolute;
    right: 6px;
    top: 46px;
    z-index: 41;
    min-width: 220px;
    padding: var(--space-1);
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
  }
  .menu button {
    min-height: 44px;
    padding: 0 var(--space-4);
    text-align: left;
    background: transparent;
    border: 0;
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    cursor: pointer;
  }
  .menu button:disabled {
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
  }
  /* the engine lines: a fixed slot, so the board never moves */
  .lines {
    flex: none;
    box-sizing: border-box;
    padding: var(--space-1) 0;
    border-bottom: 1px solid var(--border);
    overflow: hidden;
  }
  .lines:empty,
  .lines[style*='height: 0px'] {
    border-bottom: 0;
    padding: 0;
  }
  .lrow {
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr);
    gap: var(--space-3);
    align-items: center;
    width: 100%;
    height: var(--line-row);                     /* lineRowPx: 44 px, a touch target (DESIGN-1b), less only where that hid the graph or the strip (SHIP-3 D) */
    padding: 0 var(--space-4);
    background: none;
    border: 0;
    text-align: left;
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
  }
  .lrow.best {
    color: var(--text);
  }
  .lrow.best .lv {
    font-weight: 600;
  }
  .lv {
    font-variant-numeric: tabular-nums;
  }
  .lt {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  /* your own line's stored line: not a button that plays it, so it scrolls sideways to its end (checker round 1) */
  .lrow.static {
    cursor: default;
  }
  .lrow.static .lt {
    overflow-x: auto;
    text-overflow: clip;
    scrollbar-width: none;
  }
  .lnote {
    margin: 0;
    padding: var(--space-1) var(--space-4);
    color: var(--text-3);
    font: var(--secondary);
  }
  .lnote.centre {
    font-size: 13px;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
  }
  .lt .num {
    color: var(--text-3);
  }
  .lrow .lt {
    color: var(--text);
  }
  .lrow:not(.best) .lv {
    color: var(--text-2);
  }
  .lrow.static {
    cursor: default;
  }
  .strip {
    flex: none;
    height: 28px;
    padding: 0 var(--space-4);
    display: flex;
    align-items: center;
  }
  .strip > :global(*) {
    flex: 1;
    min-width: 0;
  }
  /* the board and its thin bar */
  .brow {
    flex: none;
    display: flex;
    justify-content: center;
    gap: var(--space-1);
    padding: 0 var(--space-1);
  }
  .barslot {
    flex: none;
    width: 10px;
    display: flex;
  }
  .barslot > :global(*) {
    flex: 1;
  }
  .board {
    flex: none;
  }
  /* under the board: the verdict line or the card, then the graph and the moves */
  .cardarea {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }
  .vline {
    flex: none;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 2px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    width: 100%;
    min-height: 44px;
    box-sizing: border-box;
    padding: var(--space-3) var(--space-4);
    background: var(--surface);
    border: 0;
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
    color: var(--text);
    text-align: left;
    font: var(--body);
    cursor: pointer;
    touch-action: none;
  }
  .vline.start {
    cursor: default;
  }
  .vh {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    white-space: nowrap;
    min-width: 0;
  }
  .vm {
    font-weight: 600;
    font-size: 15px;
  }
  .vn {
    font-weight: 500;
  }
  .vc,
  .vs {
    margin-left: auto;
    color: var(--text-2);
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
  }
  .vs {
    margin-left: 0;
  }
  .chev {
    width: 16px;
    text-align: center;
    color: var(--text-3);
  }
  .vb {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    color: var(--text-2);
    font: var(--secondary);
  }
  .vb b {
    color: var(--text);
    font-weight: 500;
  }
  .card {
    flex: none;
    display: flex;
    flex-direction: column;
    min-height: 0;
    background: var(--surface);
    transition: flex-grow var(--card-ms, var(--motion-standard)) var(--ease);
  }
  .card.full {
    flex: 1;
  }
  /* ACC-FIX C5: the card partway never runs under the bottom bar: it shrinks to the room under the board and its body scrolls */
  .card.part {
    flex: 0 1 auto;
  }
  .card.part .cbody {
    overflow-y: auto;
  }
  /* the body's content, measured (partFits); in the whole card it grows to the body so the buttons stay at its foot */
  .card.full .cin {
    display: flex;
    flex-direction: column;
    flex: 1 0 auto;
  }
  /* the card's head runs into its sentence (no rule between them) */
  .card.part .vline,
  .card.full .vline {
    border-bottom: 0;
  }
  .tline {
    padding: 2px 12px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    overflow: hidden;
  }
  .tl {
    display: block;
    margin-bottom: var(--space-1);
    color: var(--text-3);
    font: var(--secondary);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1);
    align-items: center;
  }
  /* DESIGN-1b B4: in a one-row slot its name stands beside the line, which stays on one row and scrolls sideways, so its end can be
     read (it was cut) */
  .tline.one {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    height: 100%;
    box-sizing: border-box;
  }
  .tline.one .tl {
    flex: none;
    margin-bottom: 0;
  }
  .tline.one .chips {
    flex: 1;
    min-width: 0;
    flex-wrap: nowrap;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .tline.one .chips > * {
    flex: none;
  }
  .chips .chip {
    padding: 2px 5px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    border-radius: var(--radius-control);
    border: 1px solid transparent;
    font: var(--secondary);
    font-size: 13.5px;
  }
  .chips .chip.first {
    border-color: var(--border-strong);
    background: var(--selected);
    font-weight: 600;
  }
  .chips .cn2 {
    color: var(--text-3);
    font: var(--secondary);
  }
  .cacts {
    display: flex;
    gap: var(--space-3);
    margin: var(--space-1) var(--space-4) 0;
  }
  /* the whole card: its buttons at its foot, over the bottom bar (WB7) */
  .card.full .cbody {
    display: flex;
    flex-direction: column;
  }
  .card.full .cacts {
    margin: auto 12px 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    padding-top: 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  .cbtn {
    flex: 1;
    min-height: 44px;
    padding: 0 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    border-radius: 10px; /* token-exempt: the sentence card's own buttons stay as SHIP-2 left the card (DESIGN-1b) */
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text);
    font: var(--body);
    font-weight: 500;
    cursor: pointer;
  }
  .cbtn.light {
    flex: 1.2;
    background: var(--primary);
    color: var(--primary-ink);
    border: 0;
    font-weight: 600;
  }
  .cbtn:disabled {
    /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    background: transparent;
    color: var(--disabled-control);
    border-color: var(--border);
  }
  .cbtn.light:disabled {
    background: var(--raised);
    color: var(--disabled-control);
  }
  .cbtn.two {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    line-height: 1.15;
  }
  .cbtn .m2 {
    color: var(--text-3);
    font-size: 11.5px;
    font-weight: 400;
  }
  .cbody {
    min-height: 0;
    overflow: hidden;
  }
  .card.full .cbody {
    flex: 1;
    overflow-y: auto;
  }
  .cbody :global([data-testid='move-card']) {
    margin: 0;
    padding: 0 12px 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    border: 0;
    border-radius: 0;
    max-height: none;
    background: transparent;
  }
  /* the verdict line says the move and its label: the card's own head keeps only its flag, in the whole card */
  .cbody :global([data-testid='move-card'] > .top .mv) {
    display: none;
  }
  .cbody :global([data-testid='move-card'] > .top) {
    justify-content: flex-end;
    min-height: 0;
  }
  .card.part .cbody :global([data-testid='move-card'] > .top) {
    display: none;
  }
  .cbody :global([data-testid='move-card'] .say) {
    margin-top: 0;
  }
  .card.part .cbody :global([data-testid='card-sentence']) {
    display: -webkit-box;
    -webkit-line-clamp: 3;
    line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .card.part .cbody :global(.say ~ .grey),
  .card.part .cbody :global(.whybtn),
  .card.part .cbody :global(.trail),
  .card.part .cbody :global(.cmp) {
    display: none;
  }
  /* the card's small buttons get a phone's target (44 px) */
  .cbody :global(.whybtn) {
    min-width: 44px;
    min-height: 44px;
  }
  /* the card's own buttons are the phone's (above); guessing's "Show the explanation" stays */
  .cbody :global(.say ~ .acts) {
    display: none;
  }
  .cbody :global(.acts) {
    display: flex;
    gap: var(--space-3);
    margin-top: 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  .cbody :global(.acts > *) {
    flex: 1;
    min-height: 44px;
  }
  .rest {
    flex: 1;
    min-height: 0;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    /* ACC-FIX C5: no top padding, so the graph keeps the room under the verdict line (restParts) */
    padding: 0 var(--space-4);
  }
  .scrub {
    flex: none;
    touch-action: none;
  }
  .mstrip {
    flex: none;
    display: flex;
    gap: var(--space-1);
    overflow-x: auto;
    scrollbar-width: none;
    padding-bottom: 2px; /* token-exempt: the strip is 46 px tall with its 44 px targets (restParts, ACC-FIX) */
  }
  .mstrip::-webkit-scrollbar {
    display: none;
  }
  /* a move: a 44 px target around a small chip (WB6: the chip 24 px, the number outside it) */
  .mv {
    flex: none;
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    min-height: 44px;
    min-width: 44px;
    justify-content: center;
    padding: 0 var(--space-1);
    background: transparent;
    border: 0;
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
    cursor: pointer;
  }
  .mv .chip {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    height: 24px;
    padding: 0 var(--space-2);
    border-radius: var(--radius-control);
    border: 1px solid transparent;
  }
  .mv[aria-current='true'] .chip {
    color: var(--text);
    border-color: var(--border-strong);
    background: var(--selected);
  }
  .num {
    color: var(--text-3);
    font-weight: 400;
  }
  /* exploring: your line, Back to game in one place */
  .yours {
    flex: none;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-height: 58px;
    box-sizing: border-box;
    padding: var(--space-3) var(--space-4);
    background: var(--yours-soft);
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
  }
  .yl {
    flex: 1;
    min-width: 0;
  }
  .y1 {
    color: var(--yours);
    font: var(--secondary);
  }
  .y2 {
    font-size: 15px;
    white-space: nowrap;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
  }
  .y2 span {
    color: var(--text-2);
    font-size: 14px;
  }
  .crumb {
    flex: 0 1 auto;                              /* its last line is reached by a scroll where the room is short (checker round 1) */
    min-height: 0;
    overflow-y: auto;
    margin: 0;
    padding: var(--space-3) var(--space-4) 0;
    color: var(--text-2);
    font: var(--secondary);
  }
  .crumb b,
  .tp2 b {
    color: var(--text);
    font-weight: 600;
  }
  .pri {
    flex: none;
    min-height: 44px;
    padding: 0 var(--space-4);
    border-radius: var(--radius-control);
    background: var(--primary);
    color: var(--primary-ink);
    border: 0;
    font: var(--body);
    font-weight: 600;
    cursor: pointer;
  }
  /* a game not reviewed yet, a lite review, a review that stopped */
  .note {
    flex: 0 1 auto;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding: var(--space-4);
    background: var(--surface);
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
  }
  .note .n1 {
    margin: 0;
    font-weight: 600;
  }
  .note .n2 {
    margin: var(--space-1) 0 var(--space-3);
    color: var(--text-2);
    font: var(--body);                           /* DESIGN-1 C4: the body token (was font-size: 13px over the same inherited body) */
  }
  .note .cbtn {
    width: 100%;
    border-radius: var(--radius-panel);          /* his yes on t-phone-radii: the notice's button is not the sentence card's */
  }
  .note.tight {
    display: grid;
    grid-template: minmax(0, 1fr) / minmax(0, 1fr) auto;
    column-gap: var(--space-4);
    align-items: center;
    box-sizing: border-box;
    padding: var(--space-1) var(--space-4);
  }
  /* a long text (a review's error) scrolls; the button stays whole over the bottom bar */
  .nt {
    flex: 0 1 auto;
    min-height: 0;
    overflow-y: auto;
  }
  .note .cbtn {
    flex: none;
  }
  .note.tight .nt {
    max-height: 100%;
  }
  .note.tight .n2 {
    margin-bottom: 0;
  }
  .note.tight .cbtn {
    width: auto;
  }
  /* Try it */
  .tryp {
    flex: 0 1 auto;
    overflow-y: auto;
    min-height: 58px;
    box-sizing: border-box;
    padding: var(--space-4) var(--space-4) var(--space-4);
    background: var(--surface);
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
  }
  .tp1 {
    font-weight: 600;
    font-size: 16px;
  }
  .tp2 {
    margin-top: var(--space-1);
    color: var(--text-2);
    font-size: 13px;
    line-height: 20px;
  }
  /* the bottom bar: never moves */
  .bbar {
    flex: none;
    display: flex;
    gap: var(--space-3);
    height: 68px;
    box-sizing: border-box;
    padding: 8px 12px max(12px, env(safe-area-inset-bottom));
    border-top: 1px solid var(--border);
    background: var(--bg);
  }
  /* the summary's bar: the bottom bar's box (68 px), no rule above it, a 50 px button (WB6) */
  .sumbar {
    border-top-color: transparent;
    padding: var(--space-2) var(--space-4) var(--space-4);
  }
  .sumbar .wide {
    font-size: 16px;
  }
  /* ACC-FIX C5 (checker): no top padding in landscape either, so the graph's height is the room restParts measured */
  .pr.land .rest {
    padding-top: 0;
  }
  .pr.land .bbar {
    height: 58px;
    padding: var(--space-2) var(--space-4);
  }
  .big {
    flex: none;
    width: 76px;
    border-radius: var(--radius-panel);
    background: var(--border);
    border: 0;
    color: var(--text);
    font-size: 26px;
    line-height: 1;
    cursor: pointer;
    touch-action: manipulation;
    -webkit-user-select: none;
    user-select: none;
  }
  .mid {
    flex: 1;
    min-width: 0;
    border-radius: var(--radius-panel);
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 1px;
    cursor: pointer;
  }
  .mid:disabled {
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    cursor: default;
  }
  .mid:disabled .m2 {
    color: var(--disabled-control);
  }
  .m1 {
    font-weight: 600;
    font-size: 14px;
  }
  .m2 {
    color: var(--text-3);
    font-size: 11.5px;
  }
  .wide {
    flex: 1;
    border-radius: var(--radius-panel);
    background: transparent;
    color: var(--text);
    border: 1px solid var(--border-control);
    font: var(--body);
    font-weight: 500;
    cursor: pointer;
  }
  .wide.soft {
    background: var(--border);
    border: 0;
    font-weight: 600;
  }
  .wide.fill {
    background: var(--primary);
    color: var(--primary-ink);
    border: 0;
    font-weight: 600;
  }
  .wide:disabled {
    background: var(--raised);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    color: var(--disabled-control);
  }
  /* the summary */
  .sum {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: var(--space-4) var(--space-4);
  }
  .accs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
  }
  .acc {
    padding: var(--space-4) var(--space-4);
    border-radius: var(--radius-panel);
    background: var(--surface);
    border: 1px solid var(--border);
    min-width: 0;
  }
  .an {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    font: var(--secondary);
    min-width: 0;
  }
  .nm {
    font-weight: 500;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .sw {
    flex: none;
    width: 10px;
    height: 10px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
    background: var(--side-white);               /* DESIGN-1b (his yes on t-side-squares) */
    box-shadow: inset 0 0 0 1px var(--border-strong);
  }
  .sw.black {
    background: var(--side-black);
  }
  .ar {
    margin: var(--space-1) 0 var(--space-3);
    color: var(--text-3);
    font: var(--secondary);
  }
  .chg {
    color: var(--win);
  }
  .chg.down {
    color: var(--loss);
  }
  .al {
    color: var(--text-2);
    font: var(--secondary);
  }
  .av {
    font: var(--metric);
    font-size: 26px;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }
  .res {
    margin: var(--space-3) 0 0;
    color: var(--text-2);
    font: var(--body);                           /* DESIGN-1 C4: the body token (was font-size: 13px over the same inherited body) */
  }
  .sgraph {
    margin-top: var(--space-2);
  }
  .counts {
    margin-top: var(--space-3);
    padding: var(--space-2) 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
  }
  .ch,
  .crow {
    display: grid;
    grid-template-columns: 56px 1fr 56px;
    align-items: center;
  }
  .ch {
    color: var(--text-3);
    font-size: 11.5px;
    text-align: center;
  }
  .ch span {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .crow {
    height: 28px;
    font-size: 14px;
  }
  .cn {
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .cn.strong {
    font-weight: 600;
  }
  .cn.z {
    color: var(--text-3);
    font-weight: 400;
  }
  .cn.strong.z {
    font-weight: 600;
  }
  .cq {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-3);
  }
  .cq span {
    width: 84px;
  }
  .crow.zero .cq {
    color: var(--text-3);
  }
  /* reviewing */
  .prog {
    padding: var(--space-5) var(--space-5) 0;
  }
  .ph {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: var(--space-3);
  }
  .pt {
    font-weight: 600;
    font-size: 16px;
  }
  .pc {
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }
  .pbar {
    display: block;
    height: 6px;
    border-radius: var(--radius-round);
    background: var(--border-control);
    overflow: hidden;
  }
  .pbar span {
    display: block;
    height: 100%;
    background: var(--text);
  }
  .pn {
    margin: var(--space-3) 0 0;
    color: var(--text-3);
    font: var(--secondary);
    line-height: 1.5;
  }
  .msg {
    flex: 1;
    padding: var(--space-5);
  }
  .msg .m1 {
    margin: 0 0 var(--space-1);
    font-weight: 600;
    font-size: 16px;
  }
  .msg .m2 {
    margin: 0 0 var(--space-4);
    color: var(--text-2);
    font-size: 14px;
  }
  @media (prefers-reduced-motion: reduce) {
    .card {
      transition: none;
    }
  }
  /* DESIGN-1b (his yes, hold-fill): the hold's half second drawn as a fill from the bottom */
  .big {
    position: relative;
    overflow: hidden;
    isolation: isolate;                          /* the fill sits over the button's own fill, under its arrow */
  }
  .big::after {
    content: '';
    position: absolute;
    inset: 0;
    background: var(--border-strong);
    transform: scaleY(0);
    transform-origin: bottom;
    pointer-events: none;
    z-index: -1;
  }
  .big.holding::after {
    transform: scaleY(1);
    transition: transform var(--hold-ms) linear; /* token-exempt: the hold's own length (phoneMotion.ts HOLD_MS), not a motion */
  }
</style>
