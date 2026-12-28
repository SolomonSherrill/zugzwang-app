<script lang="ts">
  /**
   * Review, rebuilt (UI-BUILD B1–B6; DESIGN.md "Review: report", "Review: moves", rulings
   * 2–7, 9, 11). The frame: header with breadcrumb, Flip, Analyse again (depth menu) and
   * overflow; the board filling its column between the player strips, with the eval bar and
   * the move navigator; a resizable split; the panel with the Report and Moves tabs.
   */
  import { PLATFORM } from '../platform'
  import { WEB_DEPTH_LINE } from '../settings/settingsModel'
  import { phone } from '../web/phone.svelte'
  import { touch } from '../web/touch.svelte'
  import PhoneReview from './phone/PhoneReview.svelte'
  import { FALLBACK_LINE } from '../web/webEngineModel'
  import { tryFullAgain } from '../web/webEngine.svelte'
  import { tick, onDestroy, onMount } from 'svelte'
  import { jobs, analysisStarted } from '../background/jobs.svelte'
  import { analysisFor, analysisText } from '../background/jobsModel'
  import { Chess, type Square } from 'chess.js'
  import type { Key } from 'chessground/types'
  import { uciArrow, type Mark } from '../board/marks'
  import EvalBar from '../board/EvalBar.svelte'
  import { holdDeeper, type EvalValue } from '../board/evalBar'
  import { prefs, setPref } from '../prefs.svelte'
  import { asResult } from '../board/gameEnd'
  import { moveSound, playSound } from '../sound/events'
  import { soundMove } from '../sound/boardMove'
  import { capturedAt, capturedSeries, stripOf } from '../board/captured'
  import PlayFromHere from '../play/PlayFromHere.svelte'
  import { whichShortcut } from '../shell/shortcuts'
  import { LineCheck } from '../check/lineCheck.svelte'
  import type { Origin } from '../check/checkModel'
  import { onATap } from '../board/aKey.svelte'
  import { ThreatSearch } from '../board/threat.svelte'
  import { cardMarks, legend, marksAt, planOf, samePlace, whyMarks, type CardPlan } from './cardModel'
  import { checkLegend } from '../check/checkModel'
  import type { ExplainCard, ExplainResult } from '../api'
  import { MARK_HEX, swatchFill, type MarkColor } from '../board/marks'
  import { storedEvalAt, toWhite } from './reviewModel'
  import Board from '../Board.svelte'
  import { uciOf, type PromotionPiece } from '../board/promotion'
  import Button from '../ui/Button.svelte'
  import CopiedCheck from '../ui/CopiedCheck.svelte'
  import Kbd from '../ui/Kbd.svelte'
  import PlayerStrip from '../ui/PlayerStrip.svelte'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import Skeleton from '../ui/Skeleton.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import ReportSkeleton from './ReportSkeleton.svelte'
  import ScreenBoundary from '../shell/ScreenBoundary.svelte'
  import ReportTab from './ReportTab.svelte'
  import MovesTab from './MovesTab.svelte'
  import DepthMenu from './DepthMenu.svelte'
  import SharePgn from '../share/SharePgn.svelte'
  import { copyText } from '../share/clipboard'
  import MineSwitch from '../games/MineSwitch.svelte'
  import { linkedUsernames } from '../games/mineModel'
  import { accounts } from '../settings.svelte'
  import { moveCosts } from './moveCost.svelte'
  import { cardWithCost, lineOnlyMarks, reviewCostKey } from './costModel'
  import {
    api,
    sidecar,
    type AnalysisPlyEvent,
    type GameDetail,
    type GameReport,
    type MoveJudgedEvent,
    type ReportMoment,
    type ReviewExtras,
  } from '../api'
  import { clockText, judgeOffline, timeControlText, canTry, type AnalysedReport, type TryVerdict } from '../report'
  import { registerCommands, commandMenu, parseMoveQuery, type Command } from '../shell/commands.svelte'
  import { QUALITY, isQualityClass } from '../ui/moveQuality'
  import { alreadyHandled } from '../ui/keyTargets'
  import { tabIndex, tabKeys } from '../ui/tabKeys'
  import { SHOW_COST, BETA, SHOW_LINE_CHECK, SHOW_WHY_NOW } from '../build'
  import { cardWithWhyNow, whyNowKey } from './whyNowModel'
  import { tintCovered } from './moveTint'
  import { whyNows } from './whyNow.svelte'
  import {
    clocksAt, gameMeta, materialSeries, moveLabel, players, runFromPly, sideOfPly, toMoveAt, type Side,
  } from './reviewModel'
  import { childrenOf, emptyTree, type NodeId, type VarTree } from '../variations'
  import {
    applyMoves, linesByRoot, nodeAt, nodePly, onMain, onVariation, pathTo, placeFen, placeOn, placeUci, step,
    type MainMove, type Place, type Step,
  } from './explore'
  import { liveRows, liveWp, positionEnd, storedRows, type LinesStatus } from './engineLines'
  import { LiveLines } from './liveLines.svelte'
  import { MoveLabels } from '../moveLabels.svelte'

  interface Props {
    gameId: number
    ply?: number | null
    /** opened from Home's "Retry a moment": start Try it or Show the best move at `ply`;
     *  from Play when a game ends: 'analyse' starts the depth-14 analysis if there is none */
    action?: 'try' | 'best' | 'analyse' | null
    onback: () => void
    onsettings: () => void
    /** C6 Play from here, C7 Rematch: a game against Stockfish from a position, the side, level and time control */
    onplayfrom?: (fen: string, side: 'white' | 'black', level: number, tc?: string | null) => void
    /** ANALYSIS-1 ruling 1: "Open in Analysis", the game's moves on the analysis board at the move on view */
    onanalysis?: (startFen: string, moves: string[], ply: number) => void
  }
  let { gameId, ply = null, action = null, onback, onsettings, onplayfrom, onanalysis }: Props = $props()
  /** ANALYSIS-1: the moves to the position on view (on a variation, the main line to its root and the variation's moves) */
  function openInAnalysis() {
    if (!onanalysis || !game) return
    const mainUcis = game.plies.map((p) => p.uci)
    if (onVar && varNode) {
      const moves = [...mainUcis.slice(0, varNode.rootPly), ...pathTo(tree, varNode.id).map((id) => tree.nodes.get(id)!.uci)]
      onanalysis(game.startFen, moves, moves.length)
    } else onanalysis(game.startFen, mainUcis, cur)
  }
  let actionDone = false

  // ── data ────────────────────────────────────────────────────────────────
  let game = $state<GameDetail | null>(null)
  let report = $state<GameReport | null>(null)
  let extras = $state<ReviewExtras | null>(null)
  let loadError = $state<string | null>(null)
  let engineOk = $state(false)
  // WEB-1 E (the checker's round 4): the website reviews on the page's own engine, so Review is always open there; its live
  // engine (lines, Show threat, judging a tried move) is not on the website yet, so engineOk stays false and those stay off
  const canReview = $derived(PLATFORM === 'web' || engineOk)
  // WEB-1 E (the checker's round 6): Check my line runs on its own thread and engine, which the tab does not start (Gap 8)
  const LINE_CHECK = SHOW_LINE_CHECK && PLATFORM !== 'web'
  /** RUNS-DEPTH: the run shown; null = the deepest complete run (the sidecar's default) */
  let runId = $state<number | null>(null)

  async function load(keepPosition = false) {
    loadError = null
    try {
      const want = runId
      const [g, r, x] = await Promise.all([
        api.getGame(gameId, want),
        api.gameReport(gameId, want),
        api.reviewExtras(gameId, want).catch(() => null),
      ])
      game = g
      report = r
      extras = x
      if (!keepPosition) cur = ply !== null && ply !== undefined ? Math.min(g.plies.length, ply + 1) : 0
      if (g.playerColor === 'black') orientation = 'black'
      if (action === 'analyse' && !actionDone && !r.analysed) {
        actionDone = true
        api
          .engineStatus()
          .then((s) => {
            if (s.ok) void analyse(14)
          })
          .catch(() => {})
      }
      if ((action === 'try' || action === 'best') && !actionDone && r.analysed && ply !== null) {
        actionDone = true
        const m = r.moments.shown.find((x) => x.ply === ply)
        if (m) {
          openPly = m.ply
          if (action === 'try') startTry(m)
          else showBest(m)
        }
      }
    } catch (e) {
      loadError = e instanceof Error ? e.message : String(e)
    }
  }

  const analysed = $derived(report && report.analysed ? (report as AnalysedReport) : null)
  const n = $derived(game?.plies.length ?? 0)
  const startsWhite = $derived(!game || !game.startFen.includes(' b '))
  const ppl = $derived(game ? players(game) : null)
  const names = $derived<Record<Side, string>>({
    white: ppl?.white.name ?? 'White',
    black: ppl?.black.name ?? 'Black',
  })
  const you = $derived<Side | null>(game?.playerColor ?? null)

  // ── UX-2 C, "This is my game": the header's switch, changeable at any time ─────────────────────────────────────────────
  /** off: the cards and the report speak of White and Black (the sidecar's unknown-side voice), and the game is out of
   *  Coach, Insights and Home; on: his side is the one his username plays, else he is asked (White / Black) */
  const isMine = $derived(game ? game.mine !== false : true)
  let mineAsk = $state(false)
  /** a change on its way: a second press waits (the switch is not disabled, so it keeps the keyboard's focus) */
  let mineBusy = $state(false)
  let mineError = $state<string | null>(null)
  /** Review has closed (the change still lands in the sidecar; nothing here to read again) */
  let gone = false
  async function mineChanged(after: Promise<{ needsSide?: boolean }>) {
    mineBusy = true
    mineError = null
    try {
      const res = await after
      if (gone) return
      if (res.needsSide) {
        mineAsk = true
        return
      }
      mineAsk = false
      moveCosts.forget(`r:${gameId}:`)          // the move's cost is asked again, in the game's voice now
      await load(true)
    } catch (e) {
      mineError = e instanceof Error ? e.message : String(e)
    } finally {
      mineBusy = false
    }
  }
  function setMine(v: boolean) {
    if (!game || mineBusy) return
    if (mineAsk) {
      mineAsk = false                              // a second press while it asks: no change
      return
    }
    void mineChanged(api.setGameMine(gameId, v, linkedUsernames(accounts)))
  }
  function setMineSide(c: Side) {
    if (!game || mineBusy) return
    void mineChanged(api.setGameMine(gameId, true, linkedUsernames(accounts), c))
  }
  const material = $derived(game ? materialSeries(game) : [])
  const byPly = $derived(new Map((game?.analysis?.moves ?? []).map((m) => [m.ply, m])))

  // ── position ─────────────────────────────────────────────────────────────
  let cur = $state(0)
  let orientation = $state<'white' | 'black'>('white')
  let tab = $state<'report' | 'moves'>('report')
  // WEB-1 E, WEB-1c C1: a phone's review reads the Moves panel's state (the card drawn under the board)
  $effect(() => {
    if (phone.on) tab = 'moves'
  })
  let openPly = $state<number | null>(null)
  /** "Flag this" on the Moves tab's explanation is open (⌘K "Flag this move", BETA-4 B) */
  let flagOpen = $state(false)

  function jump(position: number) {
    if (trying) stopTry(false)
    vpath = []
    vat = 0
    cur = Math.max(0, Math.min(n, position))
  }

  // ── exploring (UI-BUILD-3 C): moves played on the board become variations ──────
  // The tree keeps every move explored while this game is open (nothing removes one but
  // "Clear variations"); `vpath`/`vat` say which variation move is on the board.
  let tree = $state<VarTree>(emptyTree())
  let vpath = $state<NodeId[]>([])
  let vat = $state(0)
  const place = $derived<Place>({ cur, path: vpath, at: vat })
  const onVar = $derived(onVariation(place))
  const varNode = $derived(nodeAt(tree, place))
  const mainMoves = $derived<MainMove[]>((game?.plies ?? []).map((p) => ({ uci: p.uci, san: p.san, fen: p.fen })))
  const varLines = $derived(linesByRoot(tree))
  /** bumped on every move of the board, so a probe that returns late does not move it */
  let navSeq = 0
  function setPlace(p: Place) {
    navSeq++
    cur = p.cur
    vpath = p.path
    vat = p.at
  }
  // ── Check my line (CHECK-1 B3; CHECK.md): the moves he plays on the board make his line ────────────────────────────
  const lc = new LineCheck({
    screen: 'review',
    gameId: () => gameId,
    boardFen: () => boardFen,
    offMain: () => onVar,
    ply: () => cur,
    play: (ucis, origin) => playUcis(ucis, origin),
    back: () => go('back'),
    mark: () => ({ ...place }),
    restore: (p) => setPlace(p as Place),
  })
  function go(how: Step) {
    if (trying) stopTry(false)
    const before = cur
    // on a card's line where it follows the game's own moves (an opponent's line the game played), → follows the line
    const nextOnLine = how === 'forward' && lineActive && lineK > 0 && !onVar ? cardLine!.places[lineK] : undefined
    if (nextOnLine) {
      const ps = cardLine!.places
      const last = ps[ps.length - 1]
      setPlace(onVariation(nextOnLine) && onVariation(last) ? { ...last, at: nextOnLine.at } : nextOnLine)
      // the game's own move on the line sounds as any step along the game does (check-B round 2)
      if (!onVariation(nextOnLine) && game && game.plies[nextOnLine.cur - 1]) playSound(moveSound(game.plies[nextOnLine.cur - 1].san))
      return
    }
    setPlace(step(place, how, n))
    // D2: Review plays the move sounds when stepping, at the same volume
    if ((how === 'forward' || how === 'back') && game && cur !== before && !onVariation(place)) {
      const p = how === 'forward' ? cur - 1 : before - 1
      if (p >= 0 && game.plies[p]) playSound(moveSound(game.plies[p].san))
    }
  }
  function leaveVariation() {
    // from a card's line, back to the card's own move (BOARD-2 B3); from any other variation, where it left
    if (lineActive) setPlace(onMain(cardLine!.ply + 1))
    else if (onVar) setPlace(onMain(cur))
  }
  function clearVariations() {
    tree = emptyTree()
    moveLabels.clear()          // ANALYSIS-2 C: the node ids start again; no old line's label may show on a new one
    leaveVariation()
  }
  function showNode(id: NodeId) {
    if (trying) stopTry(false)
    const p = placeOn(tree, id)
    if (p) setPlace(p)
  }
  /** Play UCI moves from the board's position: each checked and named by the sidecar
   *  (probe_move, board truth), then placed: the game's own next move steps along the game,
   *  anything else is a variation. A line clicked in the engine lines plays up to its move. */
  async function playUcis(ucis: string[], origin: Origin = 'other') {
    if (!game) return
    const seq = navSeq
    let from = placeFen(tree, mainMoves, game.startFen, place)
    const from0 = from
    const moves = []
    for (const uci of ucis) {
      let probed
      try {
        probed = await api.probeMove(from, uci)
      } catch {
        break
      }
      if (!probed.legal) break
      moves.push({ uci, san: probed.san, fen: probed.fen })
      from = probed.fen
    }
    if (!moves.length) {
      boardEl?.sync()
      return
    }
    // CHECK-1: a move played on the board extends his line; a line from the engine lines or the explorer ends it
    let before = from0
    for (const m of moves) {
      lc.moved(before, m, origin)
      before = m.fen
    }
    const s = applyMoves({ tree, main: mainMoves, place }, moves, false)
    tree = s.tree
    // The board moved while the sidecar answered: keep the moves, not the cursor.
    if (navSeq !== seq) return
    setPlace(s.place)
    if (onVariation(s.place) && tab !== 'moves') tab = 'moves'
  }

  const fenAt = (p: number) => (p === 0 ? game!.startFen : game!.plies[p - 1].fen)
  // BOARD-2 C2: the captured pieces and the lead, following the board (a variation's too); the game's series once
  const capSeries = $derived(game ? capturedSeries(game.startFen, game.plies.map((p) => p.uci)) : [])
  const caps = $derived.by(() => {
    if (!game) return null
    if (guessing) return capSeries[cur - 1] ?? null
    const node = varNode
    if (!node) return capSeries[cur] ?? null
    return capturedAt(capSeries, place.cur, fenAt(place.cur), pathTo(tree, node.id).map((id) => tree.nodes.get(id)!.uci))
  })
  const positionFen = $derived(game ? fenAt(cur) : '8/8/8/8/8/8/8/8 w - - 0 1')


  // ── Try it (report.ts's judging and wording, unchanged) ───────────────────
  let trying = $state<ReportMoment | null>(null)
  let verdict = $state<TryVerdict | null>(null)
  let tryFen = $state<string | null>(null)
  let tryLast = $state<[Key, Key] | null>(null)
  let tryToken = -1

  // ── EXPLAIN-1 / BOARD-2: the card of the move that reached the position, drawn on the position after it ──────
  let ex = $state<ExplainResult | null>(null)
  $effect(() => {
    const id = game?.id
    const p = cur - 1
    const r = runId
    if (!id || !game?.analysis || p < 0) {
      ex = null
      return
    }
    let alive = true
    api
      .explainMove(id, p, r)
      .then((x) => {
        if (alive) ex = x
      })
      .catch(() => {
        if (alive) ex = null
      })
    return () => {
      alive = false
    }
  })
  /** Guess first (Settings → Review): the moves whose card a guess has revealed */
  let guessed = $state<Record<number, true>>({})
  /** BOARD-2 (EXPLANATIONS.md "BOARD-2: the cards", rule 3): the card's line played into the variation tree by "Show the
   *  tactic" / "Show the line" / "Show <SAN>": the card it belongs to and the place of each of its moves. While the board is
   *  on one of them (or a move explored past its first), the card stays open and draws the marks true there. */
  let cardLine = $state<{ ply: number; ex: ExplainResult; card: ExplainCard; root: 'before' | 'after'; places: Place[] } | null>(null)
  const lineK = $derived(cardLine ? cardLine.places.findIndex((p) => samePlace(p, place)) + 1 : 0)
  const onLineBranch = $derived.by(() => {
    if (!cardLine || !onVar || lineK > 0) return false
    const first = cardLine.places.find((p) => onVariation(p))
    return !!first && place.cur === first.cur && place.path[0] === first.path[0]
  })
  const lineActive = $derived(!!cardLine && !trying && (lineK > 0 || onLineBranch))
  // WHY-NOW-2 E (SHOW_WHY_NOW, on since SHIP-1 Z4): where "why it works now" speaks (MoveCard asks; the same answer here), its sentence and marks are
  // the card's, on a move with no card today too
  const ownWhyNow = $derived(SHOW_WHY_NOW && game && ex && ex.ply === cur - 1 ? whyNows.get(whyNowKey(game.id, runId, cur - 1)) : null)
  // COST-5 E, SHIP-2 D: the cost's texts bring marks (MoveCard asks; the same answer here)
  const ownCost = $derived.by(() => {
    const c = SHOW_COST && game && ex && ex.ply === cur - 1 ? moveCosts.get(reviewCostKey(game.id, runId, cur - 1)) : null
    return c && (c.marks || (phone.on && c.sentence)) ? c : null
  })
  const ownCard = $derived(game && ex && ex.ply === cur - 1 && !onVar && !trying ? cardWithWhyNow(cardWithCost(ex.card ?? null, ownCost, SHOW_COST), ownWhyNow, SHOW_WHY_NOW) : null)
  const card = $derived(lineActive ? cardLine!.card : ownCard)
  /** the ply whose card is open (the card's own move, also while its line is shown) */
  const cardPly = $derived(lineActive ? cardLine!.ply : cur - 1)
  const guessing = $derived(!lineActive && !!ownCard && tab === 'moves' && prefs.guessFirst && !guessed[cur - 1])
  const cardDrawn = $derived(!!card && tab === 'moves' && !guessing)
  $effect(() => {
    void game?.id
    void runId
    cardLine = null
  })
  // the board left the line (or a move explored past it): the line is forgotten, so a later visit to a main-line position
  // it passed through shows that position's own card (check-B round 1)
  $effect(() => {
    if (cardLine && lineK === 0 && !onLineBranch) cardLine = null
  })
  const beforeFen = $derived(game && cur > 0 ? fenAt(cur - 1) : null)
  const beforeLast = $derived.by((): [Key, Key] | null => {
    if (!game || cur < 2) return null
    const u = game.plies[cur - 2].uci
    return [u.slice(0, 2) as Key, u.slice(2, 4) as Key]
  })
  const guessDests = $derived.by(() => {
    const m = new Map<Key, Key[]>()
    if (!guessing || !beforeFen) return m
    for (const mv of new Chess(beforeFen).moves({ verbose: true })) m.set(mv.from as Key, [...(m.get(mv.from as Key) ?? []), mv.to as Key])
    return m
  })
  // the move's own board draws the "after" marks of step 0; the line's k-th move the marks of its root and step k
  // EXPLAIN-2 D: the squares the open "Why?" names, blue, on the move's own board only (not on the card's line)
  let whySq = $state<string[]>([])
  const shownMarks = $derived([
    ...(!cardDrawn || !card ? [] : lineActive ? (lineK > 0 ? cardMarks(marksAt(card.marks, cardLine!.root, lineK)) : []) : cardMarks(marksAt(card.marks, 'after', 0))),
    ...(!card && !lineActive && !onVar && !trying && tab === 'moves' ? cardMarks(lineOnlyMarks(ownCard, ownCost, SHOW_COST)) : []),
    ...(cardDrawn && card && !lineActive && whySq.length ? whyMarks(whySq) : []),
  ])
  // ── ANALYSIS-2 D1: the best-move arrow (key A; off by default in Review), for the side to move in the position shown ──
  // The run's stored best move on a game position (the move its engine lines show first), the live search's on a
  // variation or a position no stored line covers. Hidden while a card's marks are drawn and until the guess is made.
  const bestArrowUci = $derived.by((): string | null => {
    if (!prefs.bestArrowReview || trying || guessing || shownMarks.length || !game) return null
    if (!onVar && storedHere) return byPly.get(cur)?.bestUci ?? null
    const s = live.state(boardFen)
    return s.kind === 'done' ? s.ev.bestUci : null
  })
  const bestArrow = $derived<Mark[]>(
    bestArrowUci ? [{ kind: 'arrow', from: bestArrowUci.slice(0, 2) as Key, to: bestArrowUci.slice(2, 4) as Key, color: 'green' }] : [],
  )
  function onGuess() {
    guessed = { ...guessed, [cur - 1]: true }
    boardEl?.sync()
  }
  /** "Show the tactic" / "Show the line" / "Show <SAN>" (BOARD-2 B3): the card's line into the move list as moves dragged on
   *  the board go (each checked and named by the sidecar, probe_move), rooted before the move (a better move's line, a
   *  sibling of the played move) or after it (the opponent's), and its first move selected. */
  async function showLine() {
    if (!game || !card?.line) return
    const c = card
    const line = c.line!
    const ply = cardPly
    const theEx = lineActive ? cardLine!.ex : ex
    if (!theEx) return
    if (lineActive) {
      const ps = cardLine!.places
      const last = ps[ps.length - 1]
      setPlace(onVariation(ps[0]) && onVariation(last) ? { ...last, at: ps[0].at } : ps[0])
      return
    }
    const root = line.root === 'before' ? ply : ply + 1
    lc.interrupt()              // CHECK-1: a card's line is not one he played
    const seq = navSeq
    let s = { tree, main: mainMoves, place: onMain(root) }
    let from = fenAt(root)
    const places: Place[] = []
    for (const uci of line.ucis) {
      let probed
      try {
        probed = await api.probeMove(from, uci)
      } catch {
        break
      }
      if (!probed.legal) break
      s = applyMoves(s, [{ uci, san: probed.san, fen: probed.fen }], false)
      places.push(s.place)
      from = probed.fen
    }
    if (!places.length || navSeq !== seq) return
    tree = s.tree
    cardLine = { ply, ex: theEx, card: c, root: line.root, places }
    // its first move selected, with the whole line displayed after it (the last place's path)
    const last = places[places.length - 1]
    setPlace(onVariation(places[0]) && onVariation(last) ? { ...last, at: places[0].at } : places[0])
    tab = 'moves'
  }
  /** "Next moment": the next report moment after this move, opened in the Moves tab with its card */
  const nextMoment = $derived.by(() => {
    if (!analysed) return null
    const later = analysed.moments.shown.map((m) => m.ply).filter((p) => p > cur - 1).sort((a, b) => a - b)
    return later.length ? later[0] : null
  })
  // the moments in order (WEB-1c C1: the phone Review's Next moment names the one it goes to)
  // (WB6: "his next great, brilliant, miss, mistake or blunder": his own when he played the game, both sides' otherwise)
  const momentPlies = $derived.by(() => {
    if (!analysed) return []
    const kinds = new Set(['brilliant', 'great', 'miss', 'mistake', 'blunder'])
    const all = analysed.moments.shown.filter((m) => kinds.has(m.classification ?? ''))
    const mine = all.filter((m) => m.yours === true)
    return (mine.length || you ? mine : all).map((m) => m.ply).sort((a, b) => a - b)
  })
  const cardTry = $derived.by(() => {
    if (!analysed) return null
    const m = analysed.moments.shown.find((x) => x.ply === cur - 1)
    return m && canTry(m, engineOk) ? m : null
  })

  function startTry(m: ReportMoment) {
    setPlace(onMain(m.ply))
    trying = m
    verdict = null
    tryFen = null
    tryLast = null
    openPly = m.ply
    tab = 'report'
    shapes = null
  }
  function retryTry() {
    verdict = null
    tryFen = null
    tryLast = null
  }
  function stopTry(advance = true) {
    const m = trying
    trying = null
    verdict = null
    tryFen = null
    tryLast = null
    if (m && advance) cur = m.ply + 1
  }
  const tryDests = $derived.by(() => {
    const dests = new Map<Key, Key[]>()
    if (!trying || tryFen || !game) return dests
    const c = new Chess(positionFen)
    for (const mv of c.moves({ verbose: true })) {
      const list = dests.get(mv.from as Key) ?? []
      list.push(mv.to as Key)
      dests.set(mv.from as Key, list)
    }
    return dests
  })
  async function onBoardMove(orig: Key, dest: Key, promo?: PromotionPiece) {
    const m = trying
    if (!m) return onExploreMove(orig, dest, promo)
    if (tryFen) return
    const c = new Chess(positionFen)
    let mv
    try {
      // a promotion carries the piece chosen in the board's picker (UI-BUILD-4 D)
      mv = c.move({ from: orig as Square, to: dest as Square, promotion: promo })
    } catch {
      boardEl?.sync()
      return
    }
    const uci = mv.from + mv.to + (mv.promotion ?? '')
    playSound(moveSound(mv.san)) // BOARD-2 C1: as the move is made
    tryFen = c.fen()
    tryLast = [orig, dest]
    if (!engineOk) {
      verdict = judgeOffline(m, uci, mv.san)
      return
    }
    verdict = { kind: 'judging' }
    try {
      tryToken = (await api.judgeMove(positionFen, uci)).token
    } catch (e) {
      verdict = { kind: 'error', message: e instanceof Error ? e.message : String(e) }
    }
  }
  const onJudged = (d: Record<string, unknown>) => {
    const e = d as unknown as MoveJudgedEvent
    if (!trying || e.token !== tryToken) return
    if (e.error) {
      verdict = { kind: 'error', message: e.error }
      return
    }
    verdict = e.accepted
      ? { kind: 'good', san: e.san!, bestSan: e.bestSan ?? null, exact: e.uci === e.bestUci }
      : { kind: 'not-it', san: e.san!, bestSan: e.bestSan!, loss: e.loss! }
  }

  // ── Show the best move: an arrow on the position before the moment ────────
  let shapes = $state<{ position: number; list: Mark[] } | null>(null)
  function showBest(m: ReportMoment) {
    if (trying) stopTry(false)
    if (!m.bestUci) return
    setPlace(onMain(m.ply))
    shapes = {
      position: m.ply,
      list: [uciArrow(m.bestUci, 'green')],
    }
  }

  // ── the board ────────────────────────────────────────────────────────────
  const boardFen = $derived(tryFen ?? varNode?.fen ?? positionFen)
  /** the verdict's marks, on the board they are true on */
  const checkMarks = $derived<Mark[]>(
    lc.marksOn(boardFen).map((m) =>
      m.kind === 'arrow' ? uciArrow((m.from ?? '') + (m.to ?? ''), m.colour) : { kind: 'square', sq: m.square as Key, color: m.colour },
    ),
  )
  // CHECK-1 B3: a check's result names its own marks (boards CK1, CK2); a card's otherwise
  const shownLegend = $derived(checkMarks.length ? checkLegend(checkMarks) : legend(shownMarks))
  const lastMove = $derived.by((): [Key, Key] | null => {
    if (tryLast) return tryLast
    if (!game) return null
    const u = placeUci(tree, mainMoves, place)
    return u ? [u.slice(0, 2) as Key, u.slice(2, 4) as Key] : null
  })
  /** SHIP-1 Z3 (his words: "yellow square for what changes, and moves keep their glyph color"): the move's own two squares keep the
   *  label colour (Settings' label-colour switch) while a card's marks or a check's marks show; only where a mark colours one of
   *  those two squares does the tint go, so that square shows the mark's colour unmixed (CHECK-1 B's reason) */
  const tintGone = $derived(tintCovered(lastMove, checkMarks.length ? checkMarks : shownMarks))

  const badge = $derived.by(() => {
    // ANALYSIS-2 C: a dragged move's label, as the game's moves have theirs
    if (onVar && varNode && lastMove && !trying) {
      const l = nodeLabels.get(varNode.id)
      return l && isQualityClass(l.label) ? { square: lastMove[1], cls: l.label } : null
    }
    if (trying || onVar || !lastMove || cur === 0) return null
    const a = byPly.get(cur - 1)
    return a && isQualityClass(a.classification) ? { square: lastMove[1], cls: a.classification } : null
  })
  const check = $derived(
    tryFen || onVar ? new Chess(boardFen).inCheck() : !!(game && cur > 0 && game.plies[cur - 1].check),
  )
  /** Exploring: any legal move on the board, except while a moment is being tried. BOARD-2 D3: computed after the step's
   *  frame (chess.js's move generation was a millisecond of each ←/→ step) and kept per position; until then the board
   *  takes no move (empty, never the previous position's). */
  const destsCache = new Map<string, Map<Key, Key[]>>()
  let destsFor = $state<{ fen: string; dests: Map<Key, Key[]> } | null>(null)
  function legalDests(fen: string): Map<Key, Key[]> {
    const hit = destsCache.get(fen)
    if (hit) return hit
    const dests = new Map<Key, Key[]>()
    try {
      for (const mv of new Chess(fen).moves({ verbose: true })) {
        const list = dests.get(mv.from as Key) ?? []
        list.push(mv.to as Key)
        dests.set(mv.from as Key, list)
      }
    } catch {
      /* no legal position: no moves */
    }
    if (destsCache.size > 400) destsCache.clear()
    destsCache.set(fen, dests)
    return dests
  }
  $effect(() => {
    const fen = boardFen
    if (destsCache.has(fen)) {
      destsFor = { fen, dests: destsCache.get(fen)! }
      return
    }
    const t = setTimeout(() => (destsFor = { fen, dests: legalDests(fen) }), 0)
    return () => clearTimeout(t)
  })
  const NO_DESTS = new Map<Key, Key[]>()
  const exploreDests = $derived(trying || !game || !destsFor || destsFor.fen !== boardFen ? NO_DESTS : destsFor.dests)
  let boardEl: Board | undefined = $state()
  function onExploreMove(orig: Key, dest: Key, promo?: PromotionPiece) {
    soundMove(boardFen, orig, dest, promo) // BOARD-2 C1: as the move is made
    void playUcis([uciOf(orig, dest, promo)], 'board')
  }
  const turnColor = $derived<'white' | 'black'>(boardFen.split(' ')[1] === 'b' ? 'black' : 'white')

  // the board fills its column
  let section: HTMLElement | undefined = $state()
  let boardPx = $state(560)
  /** the eval bar (26 px) and its 10 px gap, beside the board */
  const BAR_W = 36
  /** POLISH-1 D: the report's meta line height last time, for the skeleton (it wraps with the details and the width) */
  const META_KEY = 'zugzwang.reviewMetaH'
  const lastMetaH = (() => {
    try {
      const v = Number(globalThis.localStorage?.getItem(META_KEY))
      return Number.isFinite(v) && v > 0 && v < 400 ? v : null
    } catch {
      return null
    }
  })()
  $effect(() => {
    if (!report || tab !== 'report') return
    void tick().then(() => {
      const h = (document.querySelector('[data-section=panel] .report .meta') as HTMLElement | null)?.offsetHeight
      try {
        if (h) globalThis.localStorage?.setItem(META_KEY, String(h))
      } catch {
        /* storage blocked */
      }
    })
  })
  // WEB-1 E: no bar on a phone: the board takes the width and the graph under the moves shows the evaluation (WB5)
  const hasBar = $derived(!!analysed && prefs.evalBar && !phone.on)
  // WEB-1c C1: observed whenever the column is drawn (a phone turned into a tablet's width draws it after the start)
  $effect(() => {
    const el = section
    if (!el) return
    const ro = new ResizeObserver(() => {
      if (!section) return
      const r = section.getBoundingClientRect()
      // the bar does not count: it takes its 20 px from the column's 28 px side padding, so the
      // board keeps its size when the analysis arrives. (It counted, but this callback ran before
      // the game loaded in Chromium and after it in WebKit, so the two drew 720 and 704 px boards
      // at 1440 x 940; UI-BUILD-4 E. Chromium's 720 is the mockup's.)
      const w = r.width - 64
      // and the legend's line under the navigator (EXPLAIN-1: it names the card's marks), so it never clips at 940
      const h = r.height - 44 - 72 - 53 - 28
      // a multiple of 8: chessground draws whole-pixel squares, so the strips, bar and
      // navigator line up with the board drawn (UI-BUILD-4 C)
      boardPx = Math.max(240, Math.floor((Math.min(w, h)) / 8) * 8)
    })
    if (section) ro.observe(section)
    return () => ro.disconnect()
  })

  // ── labels on dragged moves (ANALYSIS-2 C) ──────────────────────────────────
  // Each line of the variation tree (a leaf and the moves to it) is labelled by the game's classifier at depth 14, from
  // the game's stored analysis up to the move it leaves from (BRILLIANT.md "ANALYSIS-2: labels on dragged moves").
  const moveLabels = new MoveLabels()
  const leaves = $derived([...tree.nodes.values()].filter((nd) => childrenOf(tree, nd.id, nd.rootPly).length === 0))
  $effect(() => {
    if (!game || !engineOk) return
    const mainUcis = game.plies.map((p) => p.uci)
    for (const leaf of leaves) {
      const path = pathTo(tree, leaf.id).map((id) => tree.nodes.get(id)!.uci)
      moveLabels.request({
        key: `r${gameId}:${leaf.id}`, startFen: game.startFen, moves: [...mainUcis.slice(0, leaf.rootPly), ...path],
        fromIndex: leaf.rootPly, screen: 'review', gameId,
      })
    }
  })
  /** every variation move's label: the newest label of the moves that reach it (check-B round 1: a line asked again
   *  keeps its labels until the new answer) */
  const nodeLabels = $derived.by(() => {
    const out = new Map<NodeId, { label: string; checking: boolean }>()
    if (!game) return out
    const mainUcis = game.plies.map((p) => p.uci)
    for (const nd of tree.nodes.values()) {
      const l = moveLabels.labelAt(game.startFen, [...mainUcis.slice(0, nd.rootPly), ...pathTo(tree, nd.id).map((id) => tree.nodes.get(id)!.uci)])
      if (l) out.set(nd.id, l)
    }
    return out
  })
  const nodeCls = (id: NodeId) => nodeLabels.get(id)?.label ?? null

  // ── live engine lines (a variation, or a position no stored line covers) ─────────
  const live = new LiveLines()
  const storedHere = $derived(!onVar && (byPly.get(cur)?.lines.length ?? 0) > 0)
  const endHere = $derived(positionEnd(boardFen))
  /** the position wants a live search: not stored, not over, an engine to ask, no Try */
  const wantLive = $derived(!!game && engineOk && !trying && !storedHere && !endHere)
  $effect(() => {
    // the best-move arrow, when on, needs the live search on any tab (check-D round 1)
    if (wantLive && (onVar || tab === 'moves' || prefs.bestArrowReview)) live.request(boardFen)
  })
  const liveNow = $derived(wantLive ? live.state(boardFen) : null)
  /** The eval bar on a variation: the live score, held at the last one known while the
   *  next position is searched (so the bar does not jump to the middle and back). */
  let heldWp: number | null = null
  const varWp = $derived.by(() => {
    if (!onVar) return null
    if (endHere === 'Checkmate.') return turnColor === 'white' ? 0 : 1
    const v = liveNow?.kind === 'done' ? liveWp(liveNow.ev) : null
    if (v !== null) heldWp = v
    return v ?? heldWp
  })
  const wp = $derived(onVar ? varWp : analysed ? (analysed.series[cur] ?? null) : null)
  /** The eval bar's value (B7): the stored score of the position on the board (the depth-14 after-score of the move
   *  that reached it), a variation's live score held while the next is searched; White's share from the stored curve. */
  let heldBar: { key: string; value: EvalValue } | null = null
  const barValue = $derived.by((): EvalValue | null => {
    if (onVar) {
      if (endHere === 'Checkmate.') return { mate: turnColor === 'white' ? -1 : 1, wp }
      const ev = liveNow?.kind === 'done' ? liveNow.ev : null
      if (ev && (ev.cp !== null || ev.mate !== null)) {
        const w = toWhite(ev.fen.split(' ')[1] === 'b' ? 1 : 0, ev.cp, ev.mate)
        heldBar = holdDeeper(heldBar, { key: boardFen, value: { cp: w.cp, mate: w.mate, wp, depth: ev.depth ?? null } })
        return heldBar.value
      }
      return heldBar ? { ...heldBar.value } : null
    }
    if (!game || !analysed) return null
    const e = storedEvalAt(byPly, cur, !game.startFen.includes(' b '))
    if (!e) return wp === null ? null : { wp }
    return { cp: e.cp, mate: e.mate === 0 ? null : e.mate, wp, depth: analysed.basis.depth ?? null }
  })

  const engine = $derived.by((): { rows: ReturnType<typeof liveRows>; status: LinesStatus; depth: number | null; live: boolean; ply: number; plan?: CardPlan | null } => {
    const ply = onVar && varNode ? nodePly(tree, varNode.id) + 1 : cur
    const base = { rows: [], depth: null, live: false, ply }
    if (trying && (verdict === null || verdict.kind === 'judging'))
      return { ...base, status: { kind: 'note', text: 'Hidden while you try the move.' } }
    if (storedHere && game)
      return {
        ...base, rows: storedRows(game, byPly, cur), status: { kind: 'lines' }, depth: analysed?.basis.depth ?? null,
        // EXPLAIN-3 D: the top line's plan (POS_PLANS on only), from the result of the move that reached this position
        plan: !onVar && ex && ex.ply === cur - 1 ? planOf(ex) : null,
      }
    if (endHere) return { ...base, status: { kind: 'note', text: endHere } }
    if (!engineOk)
      return game?.analysis && !onVar
        ? { ...base, status: { kind: 'note', text: 'No stored lines for this position.' } }
        : PLATFORM === 'web'
          ? { ...base, status: { kind: 'note', text: game?.analysis ? 'No stored lines for this position.' : 'The engine\'s lines come with the review.' } }
          : { ...base, status: { kind: 'no-engine', onsettings } }
    const s = liveNow
    if (s?.kind === 'done')
      return { ...base, rows: liveRows(s.ev), status: { kind: 'lines' }, depth: s.ev.depth ?? null, live: true }
    if (s?.kind === 'error' || s?.kind === 'illegal')
      return { ...base, status: { kind: 'error', text: s.message, retry: () => live.retry(boardFen) } }
    return { ...base, status: { kind: 'pending' } }
  })
  const clocks = $derived(
    extras && extras.clock.clocks.length
      ? clocksAt(extras.clock.clocks, extras.clock.base, cur, startsWhite)
      : null,
  )
  const toMove = $derived(toMoveAt(cur, startsWhite))
  const top = $derived<Side>(orientation === 'white' ? 'black' : 'white')
  const bottom = $derived<Side>(orientation)

  // ── the split ───────────────────────────────────────────────────────────
  const PANEL_KEY = 'zugzwang.reviewPanel'
  let panelW = $state(Number(globalThis.localStorage?.getItem(PANEL_KEY)) || 420)
  function startDrag(e: PointerEvent) {
    const startX = e.clientX
    const startW = panelW
    const target = e.currentTarget as HTMLElement
    target.setPointerCapture(e.pointerId)
    const move = (ev: PointerEvent) => (panelW = Math.max(320, Math.min(640, startW - (ev.clientX - startX))))
    const up = () => {
      target.removeEventListener('pointermove', move)
      target.removeEventListener('pointerup', up)
      globalThis.localStorage?.setItem(PANEL_KEY, String(panelW))
    }
    target.addEventListener('pointermove', move)
    target.addEventListener('pointerup', up)
  }
  function splitKey(e: KeyboardEvent) {
    if (e.key === 'ArrowLeft') panelW = Math.min(640, panelW + 16)
    else if (e.key === 'ArrowRight') panelW = Math.max(320, panelW - 16)
    else return
    e.preventDefault()
    globalThis.localStorage?.setItem(PANEL_KEY, String(panelW))
  }

  // ── analysis (Analyse again, and the empty state's Analyse) ───────────────
  let depthMenu = $state(false)
  /** FIX-1 D: the Share popover (Copy PGN, Save as .pgn) */
  let sharing = $state(false)
  let headerEl = $state<HTMLElement | null>(null)
  /** FIX-1 D: a header popover's place, its right edge under its button's (the header's buttons vary: Play from here,
   *  Analyse or Analyse again, Share), its top the depth menu's */
  function under(test: (b: HTMLButtonElement) => boolean, fallback: number): string {
    const b = [...(headerEl?.querySelectorAll<HTMLButtonElement>('.actions button') ?? [])].find(test)
    const right = b && headerEl ? Math.round(headerEl.getBoundingClientRect().right - b.getBoundingClientRect().right) : fallback
    return `top: 44px; right: ${right}px`
  }
  const isAgain = (b: HTMLButtonElement) => b.getAttribute('aria-haspopup') === 'dialog' && /^\s*Analyse/.test(b.textContent ?? '')
  const isShare = (b: HTMLButtonElement) => b.getAttribute('aria-haspopup') === 'dialog' && (b.textContent ?? '').trim().startsWith('Share')
  let overflow = $state(false)
  /** UX-1 C: why the engine's buttons are off (the empty state's words: "Choose a Stockfish binary in Settings") */
  const NEEDS_STOCKFISH = 'Needs Stockfish: choose a Stockfish binary in Settings'
  const isMore = (b: HTMLButtonElement) => b.getAttribute('aria-label') === 'More actions'
  /** UX-1 C: a header popover closed from the keyboard gives the focus back to the button that opened it */
  function refocus(test: (b: HTMLButtonElement) => boolean) {
    void tick().then(() => [...(headerEl?.querySelectorAll<HTMLButtonElement>('.actions button') ?? [])].find(test)?.focus())
  }
  function closeDepth() {
    depthMenu = false
    refocus(isAgain)
  }
  function closeShare() {
    sharing = false
    refocus(isShare)
  }
  let run = $state<{ state: 'running' | 'error'; done: number; total: number; depth: number; message?: string } | null>(null)
  let pendingRun: number | null = null
  async function analyse(depth: number) {
    if (depthMenu) closeDepth()
    try {
      const r = await api.analyzeGame(gameId, depth)
      pendingRun = r.runId
      analysisStarted({ gameId, runId: r.runId, depth: r.depth })
      run = { state: 'running', done: 0, total: n, depth: r.depth }
    } catch (e) {
      run = { state: 'error', done: 0, total: n, depth, message: e instanceof Error ? e.message : String(e) }
    }
  }
  function showRun(id: number) {
    if (game?.analysis?.runId === id) return
    if (trying) stopTry(false)
    runId = id
    void load(true)
  }
  async function cancelAnalysis() {
    await api.cancelAnalysis().catch(() => {})
    run = null
  }
  const onPly = (d: Record<string, unknown>) => {
    const e = d as unknown as AnalysisPlyEvent
    if (e.gameId !== gameId) return
    run = runFromPly(e, run)
  }
  const onDone = (d: Record<string, unknown>) => {
    if ((d as { gameId?: number }).gameId !== gameId) return
    run = null
    // show the run just finished (an Analyse again at 14 beside a kept 18 shows the 14)
    if (pendingRun !== null) runId = pendingRun
    pendingRun = null
    void load(true)
  }
  const onCancelled = (d: Record<string, unknown>) => {
    if ((d as { gameId?: number }).gameId === gameId) run = null
  }
  const onError = (d: Record<string, unknown>) => {
    if (typeof d.fen === 'string') return // a live position's failure: the engine lines show it
    if ((d as { gameId?: number }).gameId !== undefined && (d as { gameId?: number }).gameId !== gameId) return
    run = { state: 'error', done: run?.done ?? 0, total: n, depth: (d as { depth?: number | null }).depth ?? run?.depth ?? 14, message: String((d as { message?: string }).message ?? 'unknown error') }
  }

  // ── commands, keys ──────────────────────────────────────────────────────
  /** UX-2 (20): ⌘K and ⌘⇧C say what happened in the header's status line, for 1.5 s (Analysis' timing for its "Copied") */
  let copyNote = $state<string | null>(null)
  let copyNoteTimer: ReturnType<typeof setTimeout> | null = null
  function copyFen() {
    if (!game) return // UX-1 C: no position to copy while the game opens
    void copyText(boardFen).then((ok) => {
      copyNote = ok ? 'Copied the position as FEN' : "Couldn't copy the position"
      if (copyNoteTimer) clearTimeout(copyNoteTimer)
      copyNoteTimer = setTimeout(() => (copyNote = null), 1500)
    })
  }
  /** UX-2 (20): the ··· menu's item says it in its own place ("Copied", "Couldn't copy") until the menu closes */
  let menuCopy = $state<'copied' | 'failed' | null>(null)
  function copyFenFromMenu() {
    if (!game) return
    void copyText(boardFen).then((ok) => {
      if (overflow) menuCopy = ok ? 'copied' : 'failed'
    })
  }
  $effect(() => {
    if (!overflow) menuCopy = null
  })
  let overEl = $state<HTMLElement | null>(null)
  /** UX-2 (20): a click outside the ··· menu closes it (its own button toggles it) */
  function outsideMenu(e: PointerEvent) {
    // DESIGN-1 (DS-D): a click outside Analyse again's depth menu closes it, as Esc does (its own button toggles it)
    const td = e.target as Element | null
    if (depthMenu && !td?.closest?.('[role="dialog"][aria-label="Analyse again"]') && !td?.closest?.('button[aria-haspopup="dialog"][aria-expanded="true"]')) closeDepth()
    if (!overflow || !overEl) return
    const t = e.target as Element | null
    if (overEl.contains(t) || t?.closest?.('button[aria-label="More actions"]')) return
    overflow = false
  }
  function flip() {
    orientation = orientation === 'white' ? 'black' : 'white'
  }
  function nextBlunder() {
    if (!game?.analysis) return
    const next = game.analysis.moves.find((m) => m.ply >= cur && m.classification === 'blunder')
    if (next) jump(next.ply + 1)
  }
  /** The moment T tries: the one open in the report, else the user's first one at or
   *  after the board's position, else their first. */
  const tryTarget = $derived.by((): ReportMoment | null => {
    if (!analysed) return null
    const mine = analysed.moments.shown.filter((m) => canTry(m, engineOk))
    return (
      mine.find((m) => m.ply === openPly) ??
      mine.find((m) => m.ply >= cur - 1) ??
      mine[0] ??
      null
    )
  })
  function describeMove(p: number): { detail: string; cls: string | null } {
    const a = byPly.get(p)
    const side = sideOfPly(p, startsWhite)
    const who = side === you ? 'you' : names[side]
    if (!a || !isQualityClass(a.classification)) return { detail: who, cls: null }
    const name = QUALITY[a.classification].name.toLowerCase()
    const art = ['inaccuracy', 'excellent'].includes(a.classification) ? 'an' : 'a'
    const word = ['brilliant', 'great', 'book'].includes(a.classification) ? `${art} ${name} move` : ['best', 'excellent', 'good'].includes(a.classification) ? name : `${art} ${name}`
    return { detail: `${who}, ${word}`, cls: a.classification }
  }
  function provide(query: string): Command[] {
    if (!game) return []
    const out: Command[] = []
    const mq = parseMoveQuery(query)
    const plies: number[] = []
    if (mq) {
      for (const side of ['white', 'black'] as Side[]) {
        if (mq.side && mq.side !== side) continue
        const p = (mq.move - 1) * 2 + (side === 'white' ? 0 : 1) - (startsWhite ? 0 : 1)
        if (p >= 0 && p < n) plies.push(p)
      }
    } else if (!query.trim() && analysed) {
      plies.push(...analysed.moments.shown.map((m) => m.ply))
    }
    for (const p of plies) {
      const d = describeMove(p)
      out.push({
        id: `go-${p}`,
        group: 'Go to move',
        label: moveLabel(p, game.plies[p].san, startsWhite),
        detail: d.detail,
        icon: (d.cls ?? undefined) as never,
        run: () => {
          jump(p + 1)
        },
      })
    }
    if (tryTarget) {
      const t = tryTarget
      const lbl = moveLabel(t.ply, '', startsWhite).trim()
      out.push({ id: 'try', group: 'Actions', label: `Try ${lbl} yourself`, kbd: 'T', run: () => startTry(t) })
    }
    if (game.analysis?.moves.some((m) => m.classification === 'blunder'))
      out.push({ id: 'blunder', group: 'Actions', label: 'Next blunder', kbd: 'B', run: nextBlunder })
    if (onVar || lineActive) out.push({ id: 'leave', group: 'Actions', label: 'Back to the game', kbd: 'Esc', run: leaveVariation })
    if (!trying && LINE_CHECK) out.push({ id: 'check-line', group: 'Actions', label: 'Check my line', kbd: 'L', run: () => { tab = 'moves'; lc.openCard() } })
    if (tree.nodes.size) out.push({ id: 'clear-vars', group: 'Actions', label: 'Clear variations', run: clearVariations })
    // FLAG-RESTORE (DESIGN.md "Owner rulings, 2026-11-21", 2): beta builds, a main-line move selected
    if (BETA && game.analysis && cur > 0 && !onVar) {
      const p = cur - 1
      out.push({
        id: 'flag',
        group: 'Actions',
        label: 'Flag this move',
        detail: moveLabel(p, game.plies[p].san, startsWhite),
        run: () => {
          tab = 'moves'
          flagOpen = true
        },
      })
    }
    out.push({ id: 'flip', group: 'Actions', label: 'Flip the board', kbd: 'F', run: flip })
    out.push({ id: 'fen', group: 'Actions', label: 'Copy the position as FEN', kbd: '⌘⇧C', run: copyFen })
    if (PLATFORM !== 'web') out.push({ id: 'again', group: 'Actions', label: 'Analyse again', run: () => (depthMenu = true) })
    for (const r of game?.runs ?? []) {   // RUNS-DEPTH: switch to a kept run
      if (r.id !== game?.analysis?.runId && r.engine === 'Stockfish')
        out.push({ id: `run-${r.id}`, group: 'Actions', label: `Show the depth-${r.depth} analysis`, run: () => showRun(r.id) })
    }
    return out
  }

  function onKey(e: KeyboardEvent) {
    if (commandMenu.open) return
    if (depthMenu) {
      // UX-1 C: Esc closes the depth menu wherever the focus is (its own handler covers a focus inside it)
      if (e.key === 'Escape' && !e.defaultPrevented) {
        e.preventDefault()
        closeDepth()
      }
      return
    }
    // A focused chart, split handle or radiogroup already acted on the key (B6).
    if (alreadyHandled(e)) return
    if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'c') {
      e.preventDefault()
      copyFen()
      return
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return
    // C8: which shortcut this press is, from the one registry the sheet ("?") is generated from
    switch (whichShortcut(['review.back', 'review.forward', 'review.start', 'review.end', 'review.flip', 'review.try', 'review.threat', 'review.arrow', 'review.blunder', 'review.escape', 'review.check', 'review.answer'] as const, e)) {
      case 'review.back':
        go('back')
        break
      case 'review.forward':
        go('forward')
        break
      case 'review.start':
        go('start')
        break
      case 'review.end':
        go('end')
        break
      case 'review.flip':
        flip()
        break
      case 'review.try':
        if (tryTarget) startTry(tryTarget)
        break
      case 'review.threat':
        if (engineOk && !trying && game) threat.toggle()
        break
      case 'review.arrow':
        // FIX-1 G1: on a tap of A (no board press while it was held: that draws)
        onATap(() => setPref('bestArrowReview', !prefs.bestArrowReview))
        break
      case 'review.blunder':
        nextBlunder()
        break
      case 'review.check':
        if (!LINE_CHECK || trying || !game || lc.open) return
        tab = 'moves'
        lc.openCard()
        break
      case 'review.answer':
        if (!LINE_CHECK || !lc.canAnswer) return
        void lc.answer()
        break
      case 'review.escape':
        if (lc.open) lc.close()
        else if (trying) stopTry(false)
        else if (overflow) {
          overflow = false
          refocus(isMore)
        }
        else if (onVar || lineActive) leaveVariation()
        else return
        break
      default:
        return
    }
    e.preventDefault()
  }

  let unregister: (() => void) | null = null
  let detachLive: (() => void) | null = null
  let detachThreat: (() => void) | null = null
  let detachLabels: (() => void) | null = null
  let detachCheck: (() => void) | null = null
  const threat = new ThreatSearch()
  onMount(() => {
    sidecar.on('analysis_ply', onPly)
    sidecar.on('analysis_done', onDone)
    sidecar.on('analysis_cancelled', onCancelled)
    sidecar.on('analysis_error', onError)
    sidecar.on('move_judged', onJudged)
    unregister = registerCommands('review', provide)
    detachLive = live.attach()
    detachThreat = threat.attach()
    detachLabels = moveLabels.attach()
    detachCheck = lc.attach()
    api
      .engineStatus()
      .then((s) => (engineOk = s.ok))
      .catch(() => (engineOk = false))
    void load()
  })
  onDestroy(() => {
    gone = true
    sidecar.off('analysis_ply', onPly)
    sidecar.off('analysis_done', onDone)
    sidecar.off('analysis_cancelled', onCancelled)
    sidecar.off('analysis_error', onError)
    sidecar.off('move_judged', onJudged)
    unregister?.()
    detachLive?.()
    detachThreat?.()
    detachLabels?.()
    detachCheck?.()
  })

  const meta = $derived.by(() => {
    if (!game) return []
    const out: string[] = []
    if (game.openingName) out.push(game.openingEco ? `${game.openingName} (${game.openingEco})` : game.openingName)
    const tc = analysed?.basis.timeControl ?? extras?.clock.timeControl ?? null
    const m = gameMeta(tc, game.speed, game.playedAt, timeControlText)
    if (m) out.push(m)
    if (analysed) out.push(`Depth ${analysed.basis.depth}`)
    return out
  })
  const curMove = $derived(
    varNode
      ? { label: moveLabel(nodePly(tree, varNode.id), varNode.san, startsWhite), cls: null }
      : game && cur > 0
        ? { label: moveLabel(cur - 1, game.plies[cur - 1].san, startsWhite), cls: byPly.get(cur - 1)?.classification ?? null }
        : null,
  )
  // COACH-2 D (ruling CB1): a running analysis of this game, on every tab, from the one store of background jobs
  const bgRun = $derived(analysisFor(jobs.now, gameId))
  /** "Back to the game" names where it returns: the move the variation leaves from. */
  const branchLabel = $derived(game && cur > 0 ? moveLabel(cur - 1, game.plies[cur - 1].san, startsWhite) : 'the start')
  /** The board's props, one object for both layouts (WEB-1c C1: the phone Review draws the same board) */
  const boardProps = $derived({
    fen: guessing && beforeFen ? beforeFen : boardFen,
    lastMove: guessing ? beforeLast : lastMove,
    turnColor: (guessing && beforeFen ? (beforeFen.split(' ')[1] === 'b' ? 'black' : 'white') : turnColor) as 'white' | 'black',
    movableColor: (guessing && beforeFen ? (beforeFen.split(' ')[1] === 'b' ? 'black' : 'white') : trying ? (tryFen ? null : turnColor) : turnColor) as 'white' | 'black' | null,
    dests: guessing ? guessDests : trying ? tryDests : exploreDests,
    check: guessing ? !!(game && cur > 1 && game.plies[cur - 2].check) : check,
    orientation,
    badge: guessing ? null : badge,
    lastMoveTint: prefs.labelColour && badge && !guessing && !tintGone ? badge.cls : null,
    gameOver: game && !onVar && !trying && cur === n && asResult(game.result) ? { result: asResult(game.result)!, termination: game.termination } : null,
    marks: checkMarks.length ? checkMarks : shownMarks.length ? shownMarks : [...(shapes && shapes.position === cur && !trying && !onVar ? shapes.list : []), ...(trying ? [] : threat.marks(boardFen)), ...bestArrow],
    onmove: guessing ? onGuess : onBoardMove,
  })

  // ── WEB-1c C1 (WEB.md V5; boards WB6-WB9): the phone Review reads this state through one view (no copy of the logic) ──
  const firstVarUci = $derived(vpath.length ? (tree.nodes.get(vpath[0])?.uci ?? null) : null)
  const reviewRun = $derived(run?.state === 'running' ? { done: run.done, total: run.total } : bgRun ? { done: bgRun.done, total: bgRun.total } : null)
  const phoneView = {
    get gameId() { return gameId },
    get initialPly() { return ply },
    get game() { return game },
    get report() { return report },
    get analysed() { return analysed },
    get loadError() { return loadError },
    get n() { return n },
    get cur() { return cur },
    get names() { return names },
    get you() { return you },
    get ppl() { return ppl },
    get orientation() { return orientation },
    get top() { return top },
    get bottom() { return bottom },
    get clocks() { return clocks },
    get toMove() { return toMove },
    get caps() { return caps },
    get byPly() { return byPly },
    get startsWhite() { return startsWhite },
    get barValue() { return barValue },
    get board() { return boardProps },
    get engine() { return engine },
    get onVar() { return onVar },
    get varNode() { return varNode },
    get firstVarUci() { return firstVarUci },
    get firstVarSan() { return vpath.length ? (tree.nodes.get(vpath[0])?.san ?? null) : null },
    get varAt() { return vat },
    get curMove() { return curMove },
    get card() { return card },
    get cardDrawn() { return cardDrawn },
    get ex() { return ex },
    get cardPly() { return cardPly },
    get lineActive() { return lineActive },
    get guessing() { return guessing },
    get cardTry() { return cardTry },
    get momentPlies() { return momentPlies },
    get trying() { return trying },
    get verdict() { return verdict },
    get reviewRun() { return reviewRun },
    get runError() { return run?.state === 'error' ? (run.message ?? '') : null },
    get runId() { return runId },
    get meta() { return meta },
    get canReview() { return canReview },
    get hasVariations() { return tree.nodes.size > 0 },
    get flagOpen() { return flagOpen },
    set flagOpen(v: boolean) { flagOpen = v },
    fenAt: (p: number) => (game ? fenAt(p) : null),
    jump,
    go,
    flip,
    leaveVariation,
    clearVariations,
    playUcis: (ucis: string[]) => void playUcis(ucis),
    showLine: () => void showLine(),
    startTry,
    stopTry,
    retryTry,
    showBest,
    review: () => void analyse(14),
    tryFull: () => { tryFullAgain(); void analyse(14) },
    copyFen: copyFenFromMenu,
    get menuCopy() { return menuCopy },
    onGuess,
    setWhy: (sq: string[] | null) => (whySq = sq ?? []),
    back: () => onback(),
    bindBoard: (b: Board | undefined) => (boardEl = b),
  }
</script>

<svelte:window onkeydown={onKey} onpointerdown={outsideMenu} />

{#if phone.on}
<PhoneReview v={phoneView} />
{:else}
<div class="review">
  <header bind:this={headerEl}>
    <div class="crumb">
      <button type="button" class="back" onclick={onback}>Games</button>
      <span class="sep" aria-hidden="true">/</span>
      <span class="title" title={game ? `${names.white} vs ${names.black}` : undefined}>{#if game}{`${names.white} vs ${names.black}`}{:else if !loadError}<Placeholder w="150px" />{/if}</span>
    </div>
    {#if game}
      <!-- UX-2 C: "This is my game", visible and reachable by Tab; the question (White / Black) inline when no name says it -->
      <div class="minebox" data-testid="review-mine">
        <MineSwitch checked={isMine || mineAsk} asking={mineAsk} onchange={setMine} onside={setMineSide} />
        {#if mineError}<span class="mineerr" role="alert">{mineError}</span>{/if}
      </div>
    {/if}
    {#if bgRun}
      <div class="bgrun" role="status" data-testid="review-analysing">
        <span class="bgt" title={analysisText(bgRun)}>{analysisText(bgRun)}</span>
        <span class="bgbar" aria-hidden="true"><span style:width="{bgRun.total ? Math.round((bgRun.done / bgRun.total) * 100) : 0}%"></span></span>
      </div>
    {/if}
    {#if copyNote}<span class="copynote" role="status" data-testid="review-copy-status">{copyNote}</span>{/if}
    <div class="actions">
      <Button kbd="F" onclick={flip}>Flip</Button>
      {#if PLATFORM !== 'web'}<Button kbd="X" pressed={threat.on} disabled={!engineOk || !!trying || !game} title={!engineOk ? NEEDS_STOCKFISH : undefined} onclick={() => threat.toggle()}>Show threat</Button>{/if}
      <!-- POLISH-1 D: drawn (disabled) while the game opens, so the buttons beside it do not move when it arrives -->
      <!-- UX-2 (next pass): opening it closes the depth menu, Share and ··· (one header popover at a time) -->
      {#if onplayfrom && PLATFORM !== 'web'}<PlayFromHere fen={boardFen} disabled={!engineOk || !game} reason={!engineOk ? NEEDS_STOCKFISH : undefined} onplay={(f, s, l) => onplayfrom(f, s, l)}
          onopen={() => { depthMenu = false; sharing = false; overflow = false }} />{/if}
      {#if PLATFORM === 'web'}
        <!-- WEB-1 E: the website's Review has no Play from here, Analyse again or Share yet; a game not reviewed has Review -->
        {#if game && !game.analysis && !run && !bgRun}<Button variant="primary" disabled={!canReview} onclick={() => analyse(14)}>Review</Button>{/if}
      {:else}
      <Button ariaHaspopup="dialog" ariaExpanded={depthMenu} pressed={depthMenu} disabled={!engineOk || !game} title={!engineOk ? NEEDS_STOCKFISH : undefined} onclick={() => { sharing = false; overflow = false; depthMenu = !depthMenu }}
        >{!game || game.analysis ? 'Analyse again' : 'Analyse'}
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg></Button
      >
      <!-- FIX-1 D: Copy PGN and Save as .pgn, the labels and explanations optional -->
      <Button ariaHaspopup="dialog" ariaExpanded={sharing} pressed={sharing} disabled={!game} onclick={() => { overflow = false; depthMenu = false; sharing = !sharing }}
        >Share
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg></Button
      >
      {/if}
      <Button ariaLabel="More actions" ariaHaspopup="menu" ariaExpanded={overflow} pressed={overflow} onclick={() => { sharing = false; depthMenu = false; overflow = !overflow }}>···</Button>
    </div>
    {#if sharing && game}
      <button type="button" class="veil" aria-label="Close" tabindex="-1" onclick={() => (sharing = false)}></button>
      <SharePgn {gameId} runId={game.analysis?.runId ?? null} style={under(isShare, 52)} onclose={closeShare} />
    {/if}
    {#if depthMenu && game}
      <DepthMenu currentDepth={analysed?.basis.depth ?? null} plies={n} onanalyse={analyse} oncancel={closeDepth} style={under(isAgain, 116)} />
    {/if}
    {#if overflow}
      <div class="over" role="menu" bind:this={overEl}>
        {#if onanalysis && game}
          <button type="button" role="menuitem" onclick={() => { overflow = false; openInAnalysis() }}>Open in Analysis</button>
        {/if}
        {#if game}
          <!-- UX-2 (20): the menu stays open and the item says what happened -->
          <button type="button" role="menuitem" data-testid="menu-copy-fen" onclick={copyFenFromMenu}
            >{#if menuCopy === 'copied'}<CopiedCheck />Copied{:else}{menuCopy === 'failed' ? "Couldn't copy" : 'Copy the position as FEN'}{/if}</button>
        {/if}
        {#if onplayfrom && game && game.source === 'local' && game.playerColor}
          <!-- C7: a rematch against Stockfish, colours swapped, the same level and time control -->
          <button type="button" role="menuitem" onclick={() => { overflow = false; onplayfrom(game!.startFen, game!.playerColor === 'white' ? 'black' : 'white', game!.skillLevel, analysed?.basis.timeControl ?? extras?.clock.timeControl ?? null) }}>Rematch, colours swapped</button>
        {/if}
        {#if tree.nodes.size}
          <button type="button" role="menuitem" onclick={() => { overflow = false; clearVariations() }}>Clear variations</button>
        {/if}
        {#if !touch.on}<button type="button" role="menuitem" onclick={() => { overflow = false; commandMenu.open = true }}>Command menu <Kbd keys="⌘K" /></button>{/if}
      </div>
    {/if}
  </header>

  <div class="body">
    <section class="board-col" aria-label="Board" bind:this={section}>
      {#if game}
        <div class="col" style:width="{boardPx + (hasBar ? BAR_W : 0)}px" data-section="board-col">
          <div class="strip" class:barpad={hasBar}>
            <PlayerStrip
              name={ppl![top].name}
              rating={ppl![top].rating}
              you={ppl![top].you}
              clock={clocks?.[top] != null ? clockText(clocks[top]!) : null}
              active={!!clocks && toMove === top}
              captured={caps ? stripOf(caps, top) : null}
            />
          </div>
          <div class="row">
            {#if hasBar}
              <EvalBar value={barValue} {orientation} />
            {/if}
            <div class="board" style:width="{boardPx}px">
              <Board bind:this={boardEl} {...boardProps} />
            </div>
          </div>
          <div class="strip" class:barpad={hasBar}>
            <PlayerStrip
              name={ppl![bottom].name}
              rating={ppl![bottom].rating}
              you={ppl![bottom].you}
              clock={clocks?.[bottom] != null ? clockText(clocks[bottom]!) : null}
              active={!!clocks && toMove === bottom}
              captured={caps ? stripOf(caps, bottom) : null}
            />
          </div>
          <div class="nav" class:barpad={hasBar}>
            <div class="btns">
              <button type="button" aria-label={onVar ? 'Back to the game' : 'Start'} onclick={() => go('start')}>|‹</button>
              <button type="button" aria-label="Previous move" onclick={() => go('back')}>‹</button>
              <button type="button" aria-label="Next move" onclick={() => go('forward')}>›</button>
              <button type="button" aria-label={onVar ? 'End of the variation' : 'End'} onclick={() => go('end')}>›|</button>
            </div>
            {#if onVar || lineActive}
              <button type="button" class="leave" title="Esc" onclick={leaveVariation}>Back to the game</button>
            {/if}
            <div class="where">
              {#if curMove && !guessing}
                <span class="cm" class:var={onVar}>{curMove.label}{#if curMove.cls}<MoveQualityIcon cls={curMove.cls} />{/if}</span>
              {/if}
              {#if guessing && curMove}<span class="before" data-testid="nav-where">Before <b>{curMove.label}</b>{#if curMove.cls}<MoveQualityIcon cls={curMove.cls} />{/if} <span class="of">{cur} of {n}</span></span>{:else if lc.lineWhere(boardFen)}<span data-testid="nav-where">{lc.lineWhere(boardFen)}</span>{:else if onVar}<span data-testid="nav-where">Variation, {vat} of {vpath.length}</span>{:else}<span data-testid="nav-where">{cur} of {n}</span>{/if}
            </div>
          </div>
          {#if shownLegend.length}
            <div class="legend" class:barpad={hasBar} data-testid="card-legend">
              {#each shownLegend as l (l.label)}
                <span class="lg"><span class="sw {l.swatch}" class:dashed={l.label === 'check'} style:background={l.swatch === 'square' ? swatchFill(l.color as MarkColor) : l.label === 'check' ? `repeating-linear-gradient(90deg, ${MARK_HEX.yellow} 0 6px, transparent 6px 10px)` : MARK_HEX[l.color as keyof typeof MARK_HEX]}></span>{l.label}</span>
              {/each}
            </div>
          {/if}
        </div>
      {:else if !loadError}
        <!-- C10 (R9Loading), POLISH-1 D: while the game opens, the column as it will stand: the two player strips, the
             eval bar's place when the setting shows it, the board's own placeholder, the move buttons -->
        {@const skBar = prefs.evalBar}
        <div class="col skel" style:width="{boardPx + (skBar ? BAR_W : 0)}px" data-section="board-col" aria-hidden="true">
          <div class="strip" class:barpad={skBar}><PlayerStrip name="" /></div>
          <div class="row">
            {#if skBar}<span class="bar-ph"></span>{/if}
            <div class="board board-ph" style:width="{boardPx}px">
              {#each Array(64) as _, i (i)}<span class:alt={(Math.floor(i / 8) + i) % 2 === 1}></span>{/each}
            </div>
          </div>
          <div class="strip" class:barpad={skBar}><PlayerStrip name="" /></div>
          <div class="nav" class:barpad={skBar}>
            <div class="btns">
              <button type="button" tabindex="-1" disabled>|‹</button><button type="button" tabindex="-1" disabled>‹</button
              ><button type="button" tabindex="-1" disabled>›</button><button type="button" tabindex="-1" disabled>›|</button>
            </div>
            <div class="where"><span><Placeholder w="64px" /></span></div>
          </div>
        </div>
      {/if}
    </section>

    <!-- A focusable separator is the ARIA splitter pattern: arrow keys resize. -->
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div
      class="split"
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize board and panel"
      aria-valuenow={panelW}
      aria-valuemin={320}
      aria-valuemax={640}
      tabindex="0"
      onpointerdown={startDrag}
      onkeydown={splitKey}
    >
      <span class="line"></span><span class="grip"></span>
    </div>

    <aside style:flex-basis="{panelW}px" aria-label="Game report">
      <div class="tabs" role="tablist" aria-label="Panel">
        <!-- UX-2 (16): roving arrow keys while a tab is focused (the board keeps ← → otherwise) -->
        {#each [['report', 'Report'], ['moves', 'Moves']] as const as [v, l] (v)}
          <button type="button" role="tab" aria-selected={tab === v} tabindex={tabIndex(tab === v)} onclick={() => (tab = v)}
            onkeydown={(e) => tabKeys(e, ['report', 'moves'] as const, tab, (t) => (tab = t))}>{l}</button>
        {/each}
      </div>
      {#if game && (game.runs ?? []).length > 1}
        <div class="runs" role="group" aria-label="Analysis shown">
          <span class="rl">Depth</span>
          {#each game.runs as r (r.id)}
            {@const on = game.analysis?.runId === r.id}
            <button type="button" class:on aria-pressed={on} onclick={() => showRun(r.id)}>{r.engine === 'Stockfish' ? r.depth : 'Cloud'}</button>
          {/each}
          <span class="rn">Insights and Home use the depth-14 run.</span>
        </div>
      {/if}
      <!-- FIX-B7 (ruling HF2): the panel that failed while drawing says so, in place of "Opening the game…" -->
      <ScreenBoundary screen="review" review={{ onback }}>
      {#if loadError}
        <div class="pad">
          <EmptyState tone="error" sentence="This game could not be opened." sub={loadError} action={{ label: 'Back to games', run: onback }} />
        </div>
      {:else if !game || !report}
        <!-- POLISH-1 D: the Report tab as it will stand (ReportSkeleton); the Moves tab keeps the list placeholder -->
        <div class="scroll pad" data-testid="skeleton" role="status" aria-busy="true" aria-label="Opening this game" data-section="panel">
          {#if tab === 'report'}<ReportSkeleton metaH={lastMetaH} />{:else}<Skeleton words="Still opening this game…" rows={4} />{/if}
        </div>
      {:else if tab === 'moves'}
        {#if run?.state === 'error'}
          <!-- UX-1 C: a failed Analyse says so on this tab too (the Report tab's state, word for word) -->
          <div class="pad runerr" data-testid="moves-run-error">
            <EmptyState tone="error" sentence={PLATFORM === 'web' ? 'The review stopped.' : 'The analysis stopped.'} sub={run.message ?? null} action={{ label: 'Try again', run: () => analyse(run!.depth), primary: true }} />
          </div>
        {/if}
        <MovesTab
          {game}
          series={analysed?.series ?? []}
          {names}
          {you}
          current={cur}
          {engine}
          playedCls={!onVar ? (byPly.get(cur)?.classification ?? null) : null}
          lines={varLines}
          selectedNode={varNode?.id ?? null}
          onjump={jump}
          onnode={showNode}
          {nodeCls}
          onpick={(ucis) => void playUcis(ucis)}
          {runId}
          bind:flagOpen
          {extras}
          {ex}
          {guessing}
          onreveal={onGuess}
          cardOpen={cardDrawn}
          cardPly={lineActive ? cardPly : null}
          cardEx={lineActive ? cardLine!.ex : null}
          showing={lineActive}
          onstep={() => void showLine()}
          onwhy={(sq: string[] | null) => (whySq = sq ?? [])}
          ontry={cardTry ? () => startTry(cardTry!) : null}
          onnext={nextMoment !== null ? () => jump(nextMoment! + 1) : null}
          boardFen={trying || tryFen ? null : boardFen}
          nextUci={!onVar && game.plies[cur] ? game.plies[cur].uci : null}
          onexplore={(uci) => void playUcis([uci])}
          lc={LINE_CHECK ? lc : null}
        />
      {:else}
        <div class="scroll pad" data-section="panel">
          {#if onVar}
            <EmptyState
              sentence="You are on a variation from {branchLabel}."
              sub="The report is about the game; the Moves tab shows the variation's engine lines."
              action={{ label: 'Back to the game', run: leaveVariation }}
            />
          {/if}
          {#if run?.state === 'running'}
            <EmptyState
              sentence="{PLATFORM === 'web' ? 'Reviewing' : 'Analysing'} at depth {run.depth}: {run.done} of {run.total} moves."
              sub="You can keep reviewing; the report appears when it finishes."
              progress={run.total ? run.done / run.total : 0}
              action={{ label: 'Cancel', run: cancelAnalysis }}
            />
          {:else if run?.state === 'error'}
            <EmptyState tone="error" sentence={PLATFORM === 'web' ? 'The review stopped.' : 'The analysis stopped.'} sub={run.message ?? null} action={{ label: 'Try again', run: () => analyse(run!.depth), primary: true }} />
          {/if}
          {#if analysed}
            <ReportTab
              {game}
              report={analysed}
              {extras}
              {names}
              {you}
              {meta}
              current={cur}
              {material}
              {engineOk}
              {trying}
              {verdict}
              {openPly}
              onjump={jump}
              ontoggle={(p) => (openPly = openPly === p ? null : p)}
              onopenmoves={(m) => {
                // EXPLAIN-1 ruling 1: a Report moment opens its move in the Moves tab with its card
                openPly = m.ply
                tab = 'moves'
                jump(m.ply + 1)
              }}
              ontry={startTry}
              onstoptry={() => stopTry()}
              onretry={retryTry}
              onshowbest={showBest}
              oncounts={() => {
                tab = 'moves'
                queueMicrotask(() => document.getElementById('counts')?.scrollIntoView({ block: 'start' }))
              }}
            />
          {:else if !run}
            <div class="unan">
              <div class="head">
                <h1>{names.white} vs {names.black}</h1>
                <div class="meta">{#each meta as m, i (i)}<span>{m}</span>{/each}</div>
              </div>
              {#if report && !report.analysed && report.lite}
                <!-- WEB-1 B5 (WEB.md Y6): the lite fallback's review: the board, the graph and the lines, no labels -->
                <EmptyState
                  sentence={FALLBACK_LINE}
                  sub="The graph and the engine's lines are from a quick engine, without move labels."
                  action={{ label: 'Try the full review', run: () => { tryFullAgain(); void analyse(14) }, primary: true }}
                />
              {:else if bgRun}
                <!-- WEB-1 E (the checker's round 5): a review started from Games is running: no second start from here -->
                <EmptyState sentence={PLATFORM === 'web' ? 'This game is being reviewed.' : 'This game is being analysed.'} sub={analysisText(bgRun)} />
              {:else if canReview}
                <EmptyState
                  sentence={PLATFORM === 'web' ? 'This game is not reviewed yet.' : 'This game has not been analysed yet.'}
                  sub={PLATFORM === 'web' ? WEB_DEPTH_LINE : 'Every game is analysed at depth 14, so all your games compare.'}
                  action={{ label: PLATFORM === 'web' ? 'Review this game' : 'Analyse at depth 14', run: () => analyse(14), primary: true }}
                />
              {:else}
                <EmptyState
                  sentence="Analysis needs Stockfish, and none was found."
                  sub="Choose a Stockfish binary in Settings, then analyse this game."
                  action={{ label: 'Open Settings', run: onsettings }}
                />
              {/if}
              {#each report.lines as l, i (i)}<p class="ctx">{l}</p>{/each}
            </div>
          {/if}
        </div>
      {/if}
      </ScreenBoundary>
    </aside>
  </div>
</div>
{/if}

<style>
  /* FIX-1 D: under the Share popover, so a click outside closes it (as a Games row's) */
  .veil {
    position: fixed;
    inset: 0;
    z-index: 29;
    background: transparent;
    border: 0;
    cursor: default;
  }
  .review {
    flex: 1;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  header {
    position: relative;
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    padding: 0 var(--space-5) 0 var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  .crumb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
  }
  .back {
    background: none;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hovers on the fast speed */
  }
  .back:hover {
    color: var(--text);
  }
  .sep {
    color: var(--disabled);
  }
  .title {
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  /* UX-2 C: "This is my game" beside the breadcrumb */
  .minebox {
    flex: none;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin-right: auto;
  }
  .mineerr {
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
  }
  .actions {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  /* UX-2 (20): ⌘K's and ⌘⇧C's copy, said beside the actions */
  .copynote {
    margin-left: auto;
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
  }
  /* a running analysis, beside the actions on every tab (COACH-2 D) */
  .bgrun {
    margin-left: auto;
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    min-width: 0;
    max-width: 280px;
    flex: 0 1 auto;
  }
  .bgt {
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .bgbar {
    display: block;
    height: 2px;
    border-radius: var(--radius-round);
    background: var(--raised);
    overflow: hidden;
  }
  .bgbar span {
    display: block;
    height: 100%;
    background: var(--yours);                    /* FIX-1 F7: work in progress is yours again (the accent; reverses OPEN-6 E 29, COACH-3 21) */
    transition: width var(--motion-fast) var(--ease);
  }
  .over {
    position: absolute;
    top: 44px;
    right: 16px;
    min-width: 220px;
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: var(--space-2);
    z-index: 20;
  }
  .over button {
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: var(--space-2) var(--space-3);
    background: none;
    border: 0;
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease);
  }
  .over button:hover {
    background: var(--raised);
  }
  .body {
    flex: 1;
    display: flex;
    min-height: 0;
  }
  .board-col {
    flex: 1 1 520px;
    min-width: 0;
    box-sizing: border-box;
    padding: var(--space-6) var(--space-8) var(--space-7);
    display: flex;
    justify-content: center;
    overflow: hidden;
  }
  .col {
    display: flex;
    flex-direction: column;
  }
  .barpad {
    padding-left: 36px;
  }
  .row {
    display: flex;
    gap: 10px; /* token-exempt: with the eval bar's 26 px it makes the 36 px beside the board (.barpad, BAR_W) */
  }
  .before {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }
  .before b {
    color: var(--text);
    font-weight: 600;
  }
  .before .of {
    margin-left: var(--space-2);
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin-top: var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
  }
  .legend.barpad {
    padding-left: 36px;
  }
  .lg {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
  }
  /* F11's legend: a 16 px line (a check's dashed, as its arrow), a 10 px square in the attacked squares' red */
  .sw.line {
    width: 16px;
    height: 4px;
    border-radius: var(--radius-round);
  }
  .sw.line.dashed {
    border-radius: 0;
  }
  .sw.square {
    width: 10px;
    height: 10px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
  }
  .nav {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
    margin-top: var(--space-3);
    padding-top: var(--space-4);
    border-top: 1px solid var(--border);
  }
  .nav.barpad {
    margin-left: 36px;
    padding-left: 0;
  }
  .btns {
    display: flex;
    gap: var(--space-1);
  }
  .btns button {
    width: 32px;
    height: 30px;
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text-2);
    cursor: pointer;
    font: var(--body);
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease);
  }
  .btns button:hover:not(:disabled) {
    color: var(--text);
    background: var(--surface);
  }
  .btns button:disabled {
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    border-color: var(--border);
    cursor: default;
  }
  .btns button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .where {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    color: var(--text-3);
  }
  .leave {
    margin-left: auto;
    height: 30px;
    padding: 0 var(--space-3);
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease);
  }
  .leave:hover {
    background: var(--surface);
  }
  .leave:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .cm.var {
    color: var(--text-2);
  }
  .cm {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    color: var(--text);
    font-weight: 500;
  }
  .split {
    flex: none;
    width: 9px;
    margin: 0 -4px;
    position: relative;
    z-index: 1;
    cursor: col-resize;
    touch-action: none;
  }
  .split .line {
    position: absolute;
    left: 4px;
    top: 0;
    bottom: 0;
    width: 1px;
    background: var(--border);
  }
  .split .grip {
    position: absolute;
    left: 2px;
    top: 50%;
    width: 5px;
    height: 32px;
    margin-top: -16px;
    border-radius: var(--radius-round);
    background: var(--border-control);
    opacity: 0.7;
    transition: opacity var(--motion-fast) var(--ease), background-color var(--motion-fast) var(--ease);
  }
  .split:hover .grip,
  .split:focus-visible .grip {
    opacity: 1;
    background: var(--track);
  }
  .split:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  aside {
    flex: 0 1 420px;
    min-width: 320px;
    min-height: 0;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
  }
  .runs {
    flex: none;
    display: flex;
    align-items: center;
    gap: var(--space-1);
    padding: var(--space-3) var(--space-6);
    border-bottom: 1px solid var(--border);
    font: var(--secondary);
  }
  .runs .rl {
    color: var(--text-3);
    margin-right: var(--space-1);
  }
  .runs button {
    min-width: 32px;
    height: 24px;
    padding: 0 var(--space-3);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text-2);
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);
  }
  .runs button:hover {
    background: var(--raised);
  }
  .runs button.on {
    background: var(--selected);
    color: var(--text);
    border-color: var(--selected);
  }
  .runs button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .runs .rn {
    margin-left: auto;
    color: var(--text-3);
  }
  .tabs {
    flex: none;
    display: flex;
    gap: var(--space-5);
    padding: 0 var(--space-6);
    border-bottom: 1px solid var(--border);
    height: var(--tab-height);
    align-items: stretch;
  }
  .tabs button {
    background: none;
    border: 0;
    border-bottom: 1.5px solid transparent;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);
  }
  .tabs button:hover {
    color: var(--text-2);                         /* UX-1 C: a hover, one step up from text-3 */
  }
  .tabs button[aria-selected='true'] {
    border-bottom-color: var(--yours);           /* OPEN-6 E: the selected tab's underline */
    color: var(--text);
    font-weight: 500;
  }
  .tabs button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
  .scroll {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  /* POLISH-1 D: the eval bar's place in the skeleton (EvalBar is 26 px, then the row's 10 px gap) */
  /* the board's squares, edge to edge in the board's own box (Skeleton's board has padding) */
  .board-ph {
    display: grid;
    grid-template-columns: repeat(8, 1fr);
    aspect-ratio: 1;
    border-radius: var(--radius-board);
    overflow: hidden;
  }
  .board-ph span {
    background: var(--skeleton);
  }
  .board-ph span.alt {
    background: var(--border-control);
  }
  .bar-ph {
    flex: none;
    width: 26px;
    border-radius: var(--radius-board);
    background: var(--skeleton);
  }
  .pad {
    padding: var(--space-5) var(--space-6) var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .runerr {
    flex: none;
  }
  .unan {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .unan h1 {
    margin: 0;
    font: var(--heading);
  }
  .unan .meta {
    margin-top: var(--space-1);
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-4);
    color: var(--text-3);
    font: var(--secondary);
  }
  .ctx {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
