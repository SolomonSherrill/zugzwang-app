<script lang="ts">
  import { centreInScroller } from '../ui/scrollWithin'
  /**
   * Analysis, the analysis board (ANALYSIS-1; DESIGN.md "Owner rulings, 2026-11-29 (ANALYSIS-1 ...)"; mockup A1Explore):
   * its own section after Games. A free board with the move list and its variations (the variation tree, as exploring
   * in Review), Copy FEN, Copy PGN, Play from here, Flip, the arrow keys, captured pieces with the material lead (BOARD-2
   * ruling 4). The panel: the engine lines, live until paused or until they reach Settings' maximum depth (ruling 3);
   * the explorer, Elite / Your level / Your games, a row playing its move and the line sent to the trainer (ruling 4);
   * the moves, each with a small dot in its light label's colour from the live engine (ruling 6, no badge on the board,
   * no card) and the user's glyph and comment, by right-click (ruling 7). Analyse a position (Games' and Home's)
   * and Review's "Open in Analysis" open it; from the sidebar it shows the last board (study.ts).
   */
  import { onDestroy, onMount, tick } from 'svelte'
  import { Chess } from 'chess.js'
  import type { Key } from 'chessground/types'
  import Board from '../Board.svelte'
  import PlayFromHere from '../play/PlayFromHere.svelte'
  import { whichShortcut } from '../shell/shortcuts'
  import { SHOW_LABEL_COUNTER, SHOW_LINE_CHECK } from '../build'
  import { LineCheck } from '../check/lineCheck.svelte'
  import CheckLinePanel from '../check/CheckLinePanel.svelte'
  import type { Origin } from '../check/checkModel'
  import CheckLegend from '../check/CheckLegend.svelte'
  import { onATap } from '../board/aKey.svelte'
  import { ThreatSearch } from '../board/threat.svelte'
  import { uciOf, type PromotionPiece } from '../board/promotion'
  import { soundMove } from '../sound/boardMove'
  import { capturedAt, capturedSeries, stripOf } from '../board/captured'
  import Button from '../ui/Button.svelte'
  import CopiedCheck from '../ui/CopiedCheck.svelte'
  import PlayerStrip from '../ui/PlayerStrip.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import EngineLinesPanel from '../review/EngineLinesPanel.svelte'
  import MoveGrid from '../review/MoveGrid.svelte'
  import ExplorerPanel from './ExplorerPanel.svelte'
  import { api, type FenAnalyzedEvent, type MoveLabel } from '../api'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { isQualityClass, labelledEffects } from '../ui/moveQuality'
  import { SHOW_COST } from '../build'
  import { analysisCostKey, analysisLineWithCost, isBadLabel } from '../review/costModel'
  import { moveCosts } from '../review/moveCost.svelte'
  import { MoveLabels } from '../moveLabels.svelte'
  import { alreadyHandled } from '../ui/keyTargets'
  import { registerCommands, commandMenu, type Command } from '../shell/commands.svelte'
  import { childrenOf, emptyTree, type NodeId, type VarTree } from '../variations'
  import {
    applyMoves, linesByRoot, nodeAt, nodePly, onMain, onVariation, pathTo, placeFen, placeOn, placeUci, plyBaseOf, step,
    type MainMove, type Place, type Step,
  } from '../review/explore'
  import { liveRows, liveWp, positionEnd, sideToMove, type LineRow, type LinesStatus } from '../review/engineLines'
  import { LiveStream } from './liveStream.svelte'
  import { cellRows, formatEval, lineTokens, toWhite, type MoveCell } from '../review/reviewModel'
  import EvalBar from '../board/EvalBar.svelte'
  import { holdDeeper, type EvalValue } from '../board/evalBar'
  import { prefs, setPref } from '../prefs.svelte'
  import { copyText } from '../share/clipboard'
  import {
    COMMENT_MAX, GLYPHS, STUDY_KEY, START_FEN, glyphClass, hasContent, labelPhrase, mainKey, nodeKey, packStudy, sameBoard,
    toPgn, unpackStudy, type Glyph, type Notes, type SavedLabels,
  } from './study'

  interface Props {
    /** the position to analyse; null: the last board (from the sidebar), or the start position */
    fen?: string | null
    /** moves (UCI) from the FEN laid out as the main line: a game opened from Review, a friend's game */
    initialMoves?: string[] | null
    /** the main-line position to show first (Review's current move) */
    initialPly?: number | null
    /** a friend's game names itself; else "Analysis" */
    title?: string | null
    /** where Back goes, when Analysis was opened from another screen */
    backLabel?: string | null
    onback?: (() => void) | null
    onplayfen: (fen: string) => void
    onplayfrom?: (fen: string, side: 'white' | 'black', level: number) => void
    onsettings: () => void
    /** the explorer's "Train this opening": the board's line (from the starting position) and the opening it reaches, in
     *  the trainer (ANALYSIS-2 B7) */
    ontrain?: ((opening: { eco: string; name: string; family?: string; line?: { uci: string[]; fen: string; startFen?: string } | null }) => void) | null
  }
  let {
    fen = null, initialMoves = null, initialPly = null, title = null, backLabel = null, onback = null, onplayfen, onplayfrom, onsettings,
    ontrain = null,
  }: Props = $props()

  // ── the board: the last one kept, or a new one from the props (asked first: ANALYSIS-2 B4) ────────────────
  const stored = unpackStudy(globalThis.localStorage?.getItem(STUDY_KEY) ?? null)
  // svelte-ignore state_referenced_locally
  const incoming = fen !== null ? { fen: fen.trim(), moves: initialMoves ?? [], ply: initialPly } : null
  /** the board asked for is the one kept (its moves a prefix of the kept main line): keep it, annotations and all */
  const same = !!(incoming && stored && sameBoard(stored, incoming.fen, incoming.moves))
  /** a kept board with moves or annotations is never replaced without asking */
  const askFirst = !!(incoming && !same && stored && hasContent(stored))
  let replaceAsk = $state(askFirst)
  /** the kept board was chosen over the one asked for: the header names it as Analysis, not the other game */
  let keptOwn = $state(false)
  const restored = incoming && !same && !askFirst ? null : stored
  let startFen = $state((restored?.fen ?? incoming?.fen ?? START_FEN).trim())
  const startError = $derived.by(() => {
    try {
      new Chess(startFen)
      return null
    } catch (e) {
      return e instanceof Error ? e.message : String(e)
    }
  })
  const base = $derived(plyBaseOf(startFen))

  let main = $state<MainMove[]>(restored?.main ?? [])
  let tree = $state<VarTree>(restored?.tree ?? emptyTree())
  let notes = $state<Notes>(restored?.notes ?? {})
  let cur = $state(restored?.cur ?? 0)
  let vpath = $state<NodeId[]>([])
  let vat = $state(0)
  const place = $derived<Place>({ cur, path: vpath, at: vat })
  const onVar = $derived(onVariation(place))
  const varNode = $derived(nodeAt(tree, place))
  let navSeq = 0
  function setPlace(p: Place) {
    navSeq++
    cur = p.cur
    vpath = p.path
    vat = p.at
  }
  const go = (how: Step) => setPlace(step(place, how, main.length))
  const leaveVariation = () => onVar && setPlace(onMain(cur))
  function clearVariations() {
    tree = emptyTree()
    const kept: Notes = {}
    for (const [k, v] of Object.entries(notes)) if (k.startsWith('m')) kept[k] = v
    notes = kept
    leaveVariation()
  }
  function newBoard(at: string = START_FEN) {
    startFen = at
    main = []
    tree = emptyTree()
    notes = {}
    moveLabels.clear()
    live.results = {}
    lc.reset()
    setPlace(onMain(0))
  }
  /** the board has something a reset or a replacement would lose */
  const boardHasContent = $derived(main.length > 0 || tree.nodes.size > 0 || Object.keys(notes).length > 0)
  // ── in-app confirmations (ANALYSIS-2 B4, B5): never a browser dialog ──────────────
  let confirmAsk = $state<{ title: string; body: string; yes: string; run: () => void } | null>(null)
  function resetBoard() {
    if (!boardHasContent) return newBoard()
    confirmAsk = { title: 'Reset the board?', body: whatGoes(), yes: 'Reset board', run: () => newBoard() }
  }
  function whatGoes(): string {
    const n = main.length + tree.nodes.size
    const a = Object.keys(notes).length
    const parts = [n ? `${n} move${n === 1 ? '' : 's'}` : '', a ? `${a} annotation${a === 1 ? '' : 's'}` : ''].filter(Boolean)
    return `The board's ${parts.join(' and ')} will be cleared. Copy PGN keeps a copy.`
  }
  /** a confirmation takes the focus on its first button, so Enter or Tab acts inside it */
  function focusFirst(node: HTMLElement) {
    queueMicrotask(() => node.querySelector<HTMLButtonElement>('button')?.focus())
  }
  /** UX-1 C (review#19): a dialog keeps Tab inside it (aria-modal), and gives the focus back to where it was when it closes */
  function modal(node: HTMLElement, opts: { trap?: boolean } = {}) {
    const back = document.activeElement as HTMLElement | null
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab' || !opts.trap) return
      const els = [...node.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled)')]
      if (!els.length) return
      const first = els[0]
      const last = els[els.length - 1]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      } else if (!node.contains(document.activeElement)) {
        e.preventDefault()
        first.focus()
      }
    }
    node.addEventListener('keydown', onTab)
    return {
      destroy() {
        node.removeEventListener('keydown', onTab)
        if (back && back.isConnected) queueMicrotask(() => back.focus())
      },
    }
  }
  function askClearVariations() {
    const varNotes = Object.keys(notes).filter((k) => k.startsWith('n')).length
    if (!varNotes) return clearVariations()
    confirmAsk = {
      title: 'Clear the variations?',
      body: `Every variation goes, with ${varNotes} annotation${varNotes === 1 ? '' : 's'} on them.`,
      yes: 'Clear variations',
      run: clearVariations,
    }
  }
  function replaceBoard() {
    replaceAsk = false
    if (!incoming) return
    newBoard(incoming.fen)
    orientation = incoming.fen.split(' ')[1] === 'b' ? 'black' : 'white'
    if (incoming.moves.length) void playUcis(incoming.moves, incoming.fen, onMain(0)).then(() => setPlace(onMain(Math.min(main.length, Math.max(0, incoming.ply ?? 0)))))
  }
  function showNode(id: NodeId) {
    const p = placeOn(tree, id)
    if (p) setPlace(p)
  }
  // kept for the next visit from the sidebar (study.ts: how long annotations are kept)
  $effect(() => {
    if (startError) return
    try {
      if (replaceAsk) return
      globalThis.localStorage?.setItem(
        STUDY_KEY,
        JSON.stringify(packStudy(startFen, main, tree, notes, cur, { labels: moveLabels.snapshot(), searches: keptSearches() })),
      )
    } catch {
      /* private mode: the board lasts the visit */
    }
  })

  const boardFen = $derived(startError ? startFen : placeFen(tree, main, startFen, place))
  const capSeries = $derived(startError ? [] : capturedSeries(startFen, main.map((m) => m.uci)))
  const caps = $derived.by(() => {
    if (startError) return null
    if (!varNode) return capSeries[cur] ?? null
    const rootFen = place.cur === 0 ? startFen : main[place.cur - 1].fen
    return capturedAt(capSeries, place.cur, rootFen, pathTo(tree, varNode.id).map((id) => tree.nodes.get(id)!.uci))
  })
  const lastMove = $derived.by((): [Key, Key] | null => {
    const u = placeUci(tree, main, place)
    return u ? [u.slice(0, 2) as Key, u.slice(2, 4) as Key] : null
  })
  const chess = $derived.by(() => {
    try {
      return new Chess(boardFen)
    } catch {
      return null
    }
  })
  const turnColor = $derived<'white' | 'black'>(boardFen.split(' ')[1] === 'b' ? 'black' : 'white')
  const check = $derived(chess?.inCheck() ?? false)
  const dests = $derived.by(() => {
    const d = new Map<Key, Key[]>()
    for (const mv of chess?.moves({ verbose: true }) ?? []) d.set(mv.from as Key, [...(d.get(mv.from as Key) ?? []), mv.to as Key])
    return d
  })

  async function playUcis(ucis: string[], from: string = boardFen, at: Place = place, origin: Origin = 'other'): Promise<void> {
    const seq = navSeq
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
    // CHECK-1 B4: a move played on the board extends his line; anything else (an engine line, the explorer) ends it
    let before = from0
    for (const m of moves) {
      lc.moved(before, m, origin)
      before = m.fen
    }
    const s = applyMoves({ tree, main, place: at }, moves, true)
    tree = s.tree
    main = s.main
    if (navSeq === seq) setPlace(s.place)
  }

  let boardEl: Board | undefined = $state()
  function onBoardMove(orig: Key, dest: Key, promo?: PromotionPiece) {
    soundMove(boardFen, orig, dest, promo)
    void playUcis([uciOf(orig, dest, promo)], boardFen, place, 'board')
  }

  // ── Check my line (CHECK-1 B4; CHECK.md): the same question and card as Review's. From "Check it" until the result the
  // engine lines, the best-move arrow, the eval bar and the line's labels are hidden (they give the answer away) ──────────
  const lc = new LineCheck({
    screen: 'analysis',
    boardFen: () => boardFen,
    // Analysis has no game: every line he plays on the board is his own, its main line too (Review asks off the game only)
    offMain: () => true,
    play: (ucis, origin) => playUcis(ucis, boardFen, place, origin),
    back: () => go('back'),
    mark: () => ({ ...place }),
    restore: (p) => setPlace(p as Place),
  })
  const hiding = $derived(lc.hiding)
  /** the positions of his line, whose moves' labels are hidden while he checks it */
  const lineFens = $derived(new Set(lc.hiding && lc.built ? lc.built.moves.map((m) => m.fen) : []))
  const checkMarks = $derived(
    lc.marksOn(boardFen).map((m) =>
      m.kind === 'arrow'
        ? { kind: 'arrow' as const, from: (m.from ?? 'a1') as Key, to: (m.to ?? 'a1') as Key, color: m.colour }
        : { kind: 'square' as const, sq: (m.square ?? 'a1') as Key, color: m.colour },
    ),
  )

  // ── live lines (ruling 3) ─────────────────────────────────────────────────────
  let engineOk = $state<boolean | null>(null)
  const live = new LiveStream()
  // svelte-ignore state_referenced_locally
  if (restored?.searches) live.results = restored.searches
  const threat = new ThreatSearch()
  const endHere = $derived(positionEnd(boardFen))
  $effect(() => {
    if (!startError && engineOk && !endHere) live.request(boardFen, prefs.analysisDepth)
  })
  const liveNow = $derived(live.state(boardFen))
  const refused = $derived.by(() => {
    const s = live.state(startFen)
    return s.kind === 'illegal' ? s.message : null
  })
  const evNow = $derived(liveNow.kind === 'lines' ? (liveNow.ev as unknown as FenAnalyzedEvent) : null)
  let heldWp: number | null = null
  const wp = $derived.by(() => {
    if (endHere === 'Checkmate.') return turnColor === 'white' ? 0 : 1
    const v = evNow ? liveWp(evNow) : null
    if (v !== null) heldWp = v
    return v ?? heldWp
  })
  let heldBar: { key: string; value: EvalValue } | null = null
  const barValue = $derived.by((): EvalValue | null => {
    if (endHere === 'Checkmate.') return { mate: turnColor === 'white' ? -1 : 1, wp }
    if (evNow && (evNow.cp !== null || evNow.mate !== null)) {
      const w = toWhite(evNow.fen.split(' ')[1] === 'b' ? 1 : 0, evNow.cp, evNow.mate)
      heldBar = holdDeeper(heldBar, { key: boardFen, value: { cp: w.cp, mate: w.mate, wp, depth: evNow.depth ?? null } })
      return heldBar.value
    }
    return heldBar ? { ...heldBar.value } : null
  })
  const plyHere = $derived(onVar && varNode ? nodePly(tree, varNode.id) + 1 : cur)
  const engine = $derived.by((): { rows: LineRow[]; status: LinesStatus; depthText: string | null } => {
    if (endHere) return { rows: [], status: { kind: 'note', text: endHere }, depthText: null }
    if (engineOk === false) return { rows: [], status: { kind: 'no-engine', onsettings }, depthText: null }
    if (liveNow.kind === 'lines') {
      const d = liveNow.ev.depth
      const text = live.paused ? `Depth ${d} · paused` : liveNow.searching ? `Depth ${d} · live` : `Depth ${d}`
      return { rows: liveRows(liveNow.ev as unknown as FenAnalyzedEvent), status: { kind: 'lines' }, depthText: text }
    }
    if (liveNow.kind === 'error' || liveNow.kind === 'illegal')
      return { rows: [], status: { kind: 'error', text: liveNow.message, retry: () => live.retry(boardFen) }, depthText: null }
    if (live.paused) return { rows: [], status: { kind: 'note', text: 'Paused. Resume to search this position.' }, depthText: 'Paused' }
    return { rows: [], status: { kind: 'pending' }, depthText: 'Searching' }
  })
  // ── ANALYSIS-2 D1: the best-move arrow (key A; on by default in Analysis): the live engine's first line for the side to
  // move, shown once the search reaches BEST_ARROW_DEPTH so it does not jump while the shallow depths change their minds
  const BEST_ARROW_DEPTH = 14
  const bestArrow = $derived.by(() => {
    if (!prefs.bestArrowAnalysis || startError || liveNow.kind !== 'lines' || liveNow.ev.depth < BEST_ARROW_DEPTH) return []
    const u = liveNow.ev.bestUci
    return u ? [{ kind: 'arrow' as const, from: u.slice(0, 2) as Key, to: u.slice(2, 4) as Key, color: 'green' as const }] : []
  })
  function togglePause() {
    if (live.paused) live.resume(boardFen)
    else live.pause()
  }

  // ── labels (ANALYSIS-2 B3, C): the game's classifier at depth 14, from the label worker ──────────────────────
  // The main line is one request and each variation's line (a leaf and the moves to it) another; the labels are kept
  // with the board (study.ts), and a line already labelled is not asked for again when the board comes back.
  const moveLabels = new MoveLabels()
  // svelte-ignore state_referenced_locally
  if (restored?.labels) moveLabels.restore(restored.labels)
  const leaves = $derived([...tree.nodes.values()].filter((nd) => childrenOf(tree, nd.id, nd.rootPly).length === 0))
  $effect(() => {
    if (startError || !engineOk || replaceAsk) return
    const mainUcis = main.map((m) => m.uci)
    if (mainUcis.length) moveLabels.request({ key: 'a:main', startFen, moves: mainUcis, fromIndex: 0, screen: 'analysis' })
    // the line on the board last, so it is served first
    const ordered = [...leaves].sort((a, b) => (varNode && pathTo(tree, a.id).includes(varNode.id) ? 1 : 0) - (varNode && pathTo(tree, b.id).includes(varNode.id) ? 1 : 0))
    for (const leaf of ordered) {
      const path = pathTo(tree, leaf.id).map((id) => tree.nodes.get(id)!.uci)
      moveLabels.request({ key: `a:${leaf.id}`, startFen, moves: [...mainUcis.slice(0, leaf.rootPly), ...path], fromIndex: 0, screen: 'analysis' })
    }
  })
  /** every move's label by its key (m<ply>, n<node id>): the newest label of the moves that reach it (check-B round 1) */
  const labels = $derived.by(() => {
    const out = new Map<string, MoveLabel>()
    const ucis = main.map((m) => m.uci)
    main.forEach((_m, p) => {
      const l = moveLabels.labelAt(startFen, ucis.slice(0, p + 1))
      if (l) out.set(mainKey(p), l)
    })
    for (const nd of tree.nodes.values()) {
      const l = moveLabels.labelAt(startFen, [...ucis.slice(0, nd.rootPly), ...pathTo(tree, nd.id).map((id) => tree.nodes.get(id)!.uci)])
      if (l) out.set(nodeKey(nd.id), l)
    }
    return out
  })
  const clsOf = (key: string) => labels.get(key)?.label ?? null
  const qualityOf = (c: string | null) => (c && isQualityClass(c) ? c : null)
  function annot(key: string) {
    const note = notes[key]
    if (!note) return null
    return { glyph: note.glyph ?? null, glyphCls: note.glyph ? glyphClass(note.glyph) : null, comment: note.comment ?? '' }
  }
  /** the board's positions' deepest live answers, kept with the board so its evals and lines come back at once */
  function keptSearches() {
    const fens = new Set<string>([startFen, ...main.map((m) => m.fen), ...[...tree.nodes.values()].map((nd) => nd.fen)])
    return Object.fromEntries(Object.entries(live.results).filter(([f]) => fens.has(f)))
  }
  /** a position's eval after the move, from White's side, once searched */
  function evalAfter(f: string): string {
    const r = live.results[f]
    if (!r) return ''
    return formatEval(toWhite(f.split(' ')[1] === 'b' ? 1 : 0, r.cp, r.mate))
  }

  // ── the move list ──────────────────────────────────────────────────────────
  // a line he checks may be the main line itself (a line played from its end extends it): its moves' labels and evals are
  // hidden there too until the result (CHECK-1 B4)
  const rows = $derived(
    cellRows(
      main.map((m, ply): MoveCell => {
        const hid = lineFens.has(m.fen)
        return { ply, san: m.san, cls: hid ? null : qualityOf(clsOf(mainKey(ply))), eval: hid ? '' : evalAfter(m.fen) }
      }),
      base,
    ),
  )
  const nodeCls = (id: NodeId) => (lineFens.has(tree.nodes.get(id)?.fen ?? '') ? null : clsOf(nodeKey(id)))
  /** ANALYSIS-1 gap 3: a variation move's eval, once its position is searched */
  const nodeEval = (id: NodeId) => (lineFens.has(tree.nodes.get(id)?.fen ?? '') ? '' : nodeEvalShown(id))
  const nodeEvalShown = (id: NodeId) => {
    const nd = tree.nodes.get(id)
    return nd ? evalAfter(nd.fen) : ''
  }
  const varLines = $derived(linesByRoot(tree))
  let list: HTMLDivElement | undefined = $state()
  $effect(() => {
    const sel = varNode ? `[data-node="${varNode.id}"]` : cur > 0 ? `[data-ply="${cur - 1}"]` : null
    const el = sel && list?.querySelector<HTMLElement>(sel)
    if (!list || !el) return
    centreInScroller(el)
  })
  const label = (ply: number, san: string) => `${lineTokens(base + ply, [san], true)[0].num} ${san}`
  const curMove = $derived(varNode ? label(nodePly(tree, varNode.id), varNode.san) : cur > 0 ? label(cur - 1, main[cur - 1].san) : null)
  const curKey = $derived(varNode ? nodeKey(varNode.id) : cur > 0 ? mainKey(cur - 1) : null)
  /** ANALYSIS-2 B2, the move line: "4... Nf6 is a book move", once the label is known */
  const curLabel = $derived(curKey ? clsOf(curKey) : null)
  /** EFFECTS-3 D: what the move on the board does ("13. Nc4 develops your knight."), from its depth-14 search; none on a book move.
   *  FIX-2 B: only with the move's final label, never on a mistake, miss or blunder (a saved study's labels too) */
  /** COST-3 C: the moves from the start to the move on the board, for its cost */
  const curMoves = $derived.by(() => {
    const ucis = main.map((m) => m.uci)
    if (varNode) return [...ucis.slice(0, varNode.rootPly), ...pathTo(tree, varNode.id).map((id) => tree.nodes.get(id)!.uci)]
    return cur > 0 ? ucis.slice(0, cur) : []
  })
  const curCostKey = $derived.by(() => {
    const l = curKey ? labels.get(curKey) : null
    return SHOW_COST && l && !l.checking && isBadLabel(l.label) && curMoves.length ? analysisCostKey(startFen, curMoves) : null
  })
  $effect(() => {
    const k = curCostKey
    const l = curKey ? labels.get(curKey) : null
    const ms = curMoves
    if (k && l) moveCosts.ask(k, () => api.moveCostLine(k, startFen, ms, ms.length - 1, l.label))
  })
  const curEffects = $derived(
    curKey && curMove ? analysisLineWithCost(labelledEffects(labels.get(curKey)), moveCosts.get(curCostKey), SHOW_COST) : null,
  )

  // ── annotations (ruling 7): right-click a move ────────────────────────────────
  let editing = $state<{ key: string; x: number; y: number; san: string; keyboard: boolean } | null>(null)
  let draft = $state('')
  function sanOf(key: string): string {
    if (key.startsWith('m')) return main[Number(key.slice(1))]?.san ?? ''
    return tree.nodes.get(key.slice(1))?.san ?? ''
  }
  function openNote(key: string, at: { x: number; y: number; keyboard: boolean }) {
    draft = notes[key]?.comment ?? ''
    const x = Math.min(at.x, window.innerWidth - 300)
    const y = Math.min(at.y, window.innerHeight - 170)
    editing = { key, x, y, san: sanOf(key), keyboard: at.keyboard }
    // UX-2 (18): the focus into the popover, its comment (autofocus does not reach an element added after the page loads)
    void tick().then(() => document.querySelector<HTMLInputElement>('.note-pop input')?.focus())
  }
  /** UX-2 (18): opened from the keyboard, the popover gives the focus back to its move when it closes */
  function refocusMove(key: string) {
    const sel = key.startsWith('m') ? `[data-ply="${key.slice(1)}"]` : `[data-node="${key.slice(1)}"]`
    void tick().then(() => document.querySelector<HTMLElement>(`[role="grid"][aria-label="Moves"] ${sel}`)?.focus())
  }
  function setNote(key: string, glyph: Glyph | null, comment: string) {
    const c = comment.slice(0, COMMENT_MAX)
    const next = { ...notes }
    if (glyph || c.trim()) next[key] = { glyph, comment: c }
    else delete next[key]
    notes = next
  }
  function pickGlyph(g: Glyph) {
    if (!editing) return
    const was = notes[editing.key]?.glyph ?? null
    setNote(editing.key, was === g ? null : g, draft)
  }
  function closeNote(save = true) {
    if (editing && save) setNote(editing.key, notes[editing.key]?.glyph ?? null, draft)
    if (editing?.keyboard) refocusMove(editing.key)
    editing = null
  }
  function removeNote() {
    if (editing) setNote(editing.key, null, '')
    if (editing?.keyboard) refocusMove(editing.key)
    editing = null
  }

  // ── board frame ─────────────────────────────────────────────────────────────
  // svelte-ignore state_referenced_locally
  let orientation = $state<'white' | 'black'>(startFen.split(' ')[1] === 'b' ? 'black' : 'white')
  const top = $derived<'white' | 'black'>(orientation === 'white' ? 'black' : 'white')
  const bottom = $derived<'white' | 'black'>(orientation)
  const flip = () => (orientation = orientation === 'white' ? 'black' : 'white')
  let section: HTMLElement | undefined = $state()
  let boardPx = $state(560)
  onMount(() => {
    const ro = new ResizeObserver(() => {
      if (!section) return
      const r = section.getBoundingClientRect()
      boardPx = Math.max(240, Math.floor((Math.min(r.width - 56 - 36, r.height - 44 - 72 - 53)) / 8) * 8)
    })
    if (section) ro.observe(section)
    return () => ro.disconnect()
  })
  const PANEL_KEY = 'zugzwang.analysisPanel'
  let panelW = $state(Number(globalThis.localStorage?.getItem(PANEL_KEY)) || 440)
  function startDrag(e: PointerEvent) {
    const startX = e.clientX
    const startW = panelW
    const target = e.currentTarget as HTMLElement
    target.setPointerCapture(e.pointerId)
    const move = (ev: PointerEvent) => (panelW = Math.max(360, Math.min(640, startW - (ev.clientX - startX))))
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
    else if (e.key === 'ArrowRight') panelW = Math.max(360, panelW - 16)
    else return
    e.preventDefault()
    globalThis.localStorage?.setItem(PANEL_KEY, String(panelW))
  }

  // ── actions, keys, commands ───────────────────────────────────────────────────
  let copied = $state<'fen' | 'pgn' | null>(null)
  /** UX-1 C (review#14): a refused copy says so in the button's place, as "Copied" does */
  let copyFailed = $state<'fen' | 'pgn' | null>(null)
  /** DESIGN-1 C4: the label's timer, cleared by a second copy, so that copy's "Copied" keeps its full 1.5 s */
  let copyTimer: ReturnType<typeof setTimeout> | undefined
  function copy(what: 'fen' | 'pgn') {
    const text = what === 'fen' ? boardFen : toPgn(startFen, main, tree, notes)
    void copyText(text).then((ok) => {
      copied = ok ? what : null
      copyFailed = ok ? null : what
      clearTimeout(copyTimer)
      copyTimer = setTimeout(() => {
        copied = null
        copyFailed = null
      }, 1500)
    })
  }
  const copyLabel = (what: 'fen' | 'pgn') => (copied === what ? 'Copied' : copyFailed === what ? 'Failed' : null)
  const playIt = () => onplayfen(boardFen)
  const illegal = $derived(startError ?? refused)

  /** the board's position, then each position before it back to the start (the variation's, then the main line's) */
  function fensBack(): string[] {
    const fens = [boardFen]
    if (varNode) for (const id of [...pathTo(tree, varNode.id)].reverse().slice(1)) fens.push(tree.nodes.get(id)!.fen)
    for (let p = place.cur; p > 0; p--) fens.push(main[p - 1].fen)
    return fens
  }

  // OPEN-5 (the owner's (a), 2026-12-01; it replaces OPEN-3's description line): no description here; under the explorer, the
  // name of the opening the board is at or inside (the first named position from the board back to the start), a link to
  // the opening's page in the trainer, where its description is.
  let boardOpening = $state<{ eco: string; name: string; family: string } | null>(null)
  $effect(() => {
    const fens = fensBack()
    let live = true
    const t = setTimeout(async () => {
      try {
        const r = await api.openingFamilyAt(fens)
        if (live) boardOpening = r.opening
      } catch {
        if (live) boardOpening = null
      }
    }, 120)
    return () => {
      live = false
      clearTimeout(t)
    }
  })
  const openingPage = () => {
    // the family named, so the page opened is the one whose description the line shows (checker D, round 1)
    if (ontrain && boardOpening) ontrain({ eco: boardOpening.eco, name: boardOpening.name, family: boardOpening.family, line: null })
  }

  /** the trainer takes an opening: the one named at the board's position, or the last one named on the way to it */
  /** true: opened; false: no opening named on the way here; null: the lookup failed */
  async function train(): Promise<boolean | null> {
    if (!ontrain) return false
    // the board's line, sent as it is (ANALYSIS-2 B7): from the starting position, or (OPEN-2 E3) from a set-up position
    // with that position as its start, so the trainer plays it from there (no moves yet: the position itself)
    const lineUcis = varNode
      ? [...main.slice(0, varNode.rootPly).map((m) => m.uci), ...pathTo(tree, varNode.id).map((id) => tree.nodes.get(id)!.uci)]
      : main.slice(0, cur).map((m) => m.uci)
    const line = startFen !== START_FEN
      ? { uci: lineUcis, fen: boardFen, startFen }
      : lineUcis.length
        ? { uci: lineUcis, fen: boardFen }
        : null
    for (const f of fensBack()) {
      try {
        const r = await api.openingAt(f)
        if (r.opening) {
          ontrain({ ...r.opening, line })
          return true
        }
      } catch {
        return null
      }
    }
    return false
  }

  function onKey(e: KeyboardEvent) {
    if (commandMenu.open || illegal) return
    if (confirmAsk || replaceAsk) {
      if (e.key === 'Escape') {
        e.preventDefault()
        if (replaceAsk) {
          replaceAsk = false
          keptOwn = true
        }
        confirmAsk = null
      }
      return
    }
    if (editing) {
      if (e.key === 'Escape') {
        // ANALYSIS-2 B4: Esc closes and keeps what was typed (it used to drop the comment)
        e.preventDefault()
        closeNote(true)
      }
      return
    }
    if (alreadyHandled(e)) return
    if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'c') {
      e.preventDefault()
      copy('fen')
      return
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return
    switch (whichShortcut(['analyse.back', 'analyse.forward', 'analyse.start', 'analyse.end', 'analyse.flip', 'analyse.threat', 'analyse.arrow', 'analyse.escape', 'analyse.check', 'analyse.answer'] as const, e)) {
      case 'analyse.check':
        if (!SHOW_LINE_CHECK || lc.open) return
        lc.openCard()
        break
      case 'analyse.answer':
        if (!SHOW_LINE_CHECK || !lc.canAnswer) return
        void lc.answer()
        break
      case 'analyse.back':
        go('back')
        break
      case 'analyse.forward':
        go('forward')
        break
      case 'analyse.start':
        go('start')
        break
      case 'analyse.end':
        go('end')
        break
      case 'analyse.flip':
        flip()
        break
      case 'analyse.threat':
        if (engineOk !== false) threat.toggle()
        break
      case 'analyse.arrow':
        // FIX-1 G1: on a tap of A (no board press while it was held: that draws)
        onATap(() => setPref('bestArrowAnalysis', !prefs.bestArrowAnalysis))
        break
      case 'analyse.escape':
        if (lc.open) lc.close()
        else if (onVar) leaveVariation()
        else return
        break
      default:
        return
    }
    e.preventDefault()
  }
  function provide(): Command[] {
    if (illegal) return []
    const out: Command[] = []
    if (onVar) out.push({ id: 'leave', group: 'Actions', label: 'Back to the main line', kbd: 'Esc', run: leaveVariation })
    if (SHOW_LINE_CHECK) out.push({ id: 'check-line', group: 'Actions', label: 'Check my line', kbd: 'L', run: () => lc.openCard() })
    out.push({ id: 'play', group: 'Actions', label: 'Play from here', run: playIt })
    out.push({ id: 'flip', group: 'Actions', label: 'Flip the board', kbd: 'F', run: flip })
    out.push({ id: 'fen', group: 'Actions', label: 'Copy the position as FEN', kbd: '⌘⇧C', run: () => copy('fen') })
    out.push({ id: 'pgn', group: 'Actions', label: 'Copy the moves as PGN', run: () => copy('pgn') })
    out.push({ id: 'pause', group: 'Actions', label: live.paused ? 'Resume the engine' : 'Pause the engine', run: togglePause })
    out.push({ id: 'threat', group: 'Actions', label: 'Show threat', kbd: 'X', run: () => threat.toggle() })
    if (tree.nodes.size) out.push({ id: 'clear-vars', group: 'Actions', label: 'Clear variations', run: askClearVariations })
    out.push({ id: 'new-board', group: 'Actions', label: 'Reset board', run: resetBoard })
    return out
  }

  let cleanups: (() => void)[] = []
  let detachLabels: (() => void) | null = null
  onMount(() => {
    cleanups.push(live.attach(), threat.attach(), registerCommands('analysis', provide), lc.attach())
    detachLabels = moveLabels.attach()
    if (incoming && same) setPlace(onMain(Math.min(main.length, Math.max(0, incoming.ply ?? 0))))
    else if (incoming && !replaceAsk && incoming.moves.length) {
      const ply = incoming.ply
      void playUcis(incoming.moves, startFen, onMain(0)).then(() => setPlace(onMain(Math.min(main.length, Math.max(0, ply ?? 0)))))
    }
    api
      .engineStatus()
      .then((s) => (engineOk = s.ok))
      .catch(() => (engineOk = false))
  })
  onDestroy(() => {
    cleanups.forEach((f) => f())
    detachLabels?.()
  })
</script>

<svelte:window onkeydown={onKey} />

<div class="review">
  <header>
    <div class="crumb">
      {#if onback && backLabel}
        <button type="button" class="back" onclick={onback}>{backLabel}</button>
        <span class="sep" aria-hidden="true">/</span>
      {/if}
      <span class="title">{keptOwn ? 'Analysis' : (title ?? 'Analysis')}</span>
    </div>
    <div class="actions">
      <!-- CHECK-1 D2 (owner, 2026-12-03): the side to move first, left of "Reset board"; shown only while the position is legal -->
      {#if !illegal}
        <span class="tomove" data-testid="to-move"><span class="dot {turnColor}" aria-hidden="true"></span>{sideToMove(boardFen)} to move</span>
      {/if}
      <!-- ANALYSIS-2 B5: always visible; asks first when the board has moves or annotations -->
      <Button onclick={resetBoard}>Reset board</Button>
    {#if !illegal}
        <!-- UX-1 C (review#32): the labels share one cell, so "Copied" keeps the button's width and nothing beside it moves -->
        <Button onclick={() => copy('fen')}>{@render swap('Copy FEN', copyLabel('fen'))}</Button>
        <Button onclick={() => copy('pgn')}>{@render swap('Copy PGN', copyLabel('pgn'))}</Button>
        {#if onplayfrom}
          <PlayFromHere fen={boardFen} disabled={!!endHere} onplay={onplayfrom} />
        {:else}
          <Button onclick={playIt} disabled={!!endHere} title={endHere ? 'The game is over in this position' : undefined}>Play from here</Button>
        {/if}
        <Button kbd="F" onclick={flip}>Flip</Button>
    {/if}
    </div>
  </header>

  {#if illegal}
    <div class="illegal">
      <EmptyState
        tone="error"
        sentence="This position cannot be analysed."
        sub={illegal}
        action={onback && backLabel ? { label: `Back to ${backLabel}`, run: onback } : { label: 'New board', run: () => newBoard() }}
      />
      <code class="fen">{startFen}</code>
    </div>
  {:else}
    <div class="body">
      <section class="board-col" aria-label="Board" bind:this={section}>
        <div class="col" style:width="{boardPx + (prefs.evalBar ? 36 : 0)}px">
          <div class="strip" class:barpad={prefs.evalBar}>
            <PlayerStrip name={top === 'white' ? 'White' : 'Black'} note={turnColor === top ? 'To move' : null} captured={caps ? stripOf(caps, top) : null} />
          </div>
          <div class="row">
            {#if prefs.evalBar}
              <!-- CHECK-1 B4: hidden (its place kept) while he checks a line -->
              <span class="evh" style:visibility={hiding ? 'hidden' : null} data-testid="analysis-evalbar"><EvalBar value={hiding ? null : barValue} {orientation} /></span>
            {/if}
            <div class="board" style:width="{boardPx}px">
              <Board
                bind:this={boardEl}
                fen={boardFen}
                {lastMove}
                {turnColor}
                movableColor={turnColor}
                {dests}
                {check}
                {orientation}
                marks={checkMarks.length ? checkMarks : [...threat.marks(boardFen), ...(hiding ? [] : bestArrow)]}
                onmove={onBoardMove}
              />
            </div>
          </div>
          <div class="strip" class:barpad={prefs.evalBar}>
            <PlayerStrip name={bottom === 'white' ? 'White' : 'Black'} note={turnColor === bottom ? 'To move' : null} captured={caps ? stripOf(caps, bottom) : null} />
          </div>
          <div class="nav" class:barpad={prefs.evalBar}>
            <div class="btns">
              <button type="button" aria-label={onVar ? 'Back to the main line' : 'Start'} onclick={() => go('start')}>|‹</button>
              <button type="button" aria-label="Previous move" onclick={() => go('back')}>‹</button>
              <button type="button" aria-label="Next move" onclick={() => go('forward')}>›</button>
              <button type="button" aria-label={onVar ? 'End of the variation' : 'End'} onclick={() => go('end')}>›|</button>
            </div>
            {#if onVar}
              <button type="button" class="leave" title="Esc" onclick={leaveVariation}>Back to the main line</button>
            {/if}
            <div class="where">
              {#if curMove}<span class="cm" class:var={onVar}>{curMove}</span>{/if}
              {#if lc.lineWhere(boardFen)}<span data-testid="nav-where">{lc.lineWhere(boardFen)}</span>{:else if onVar}<span data-testid="nav-where">Variation, {vat} of {vpath.length}</span>{:else}<span data-testid="nav-where">{cur} of {main.length}</span>{/if}
            </div>
          </div>
          <CheckLegend marks={checkMarks} barpad={prefs.evalBar} />
        </div>
      </section>

      <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
      <div
        class="split"
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize board and panel"
        aria-valuenow={panelW}
        aria-valuemin={360}
        aria-valuemax={640}
        tabindex="0"
        onpointerdown={startDrag}
        onkeydown={splitKey}
      >
        <span class="line"></span><span class="grip"></span>
      </div>

      <aside style:flex-basis="{panelW}px" aria-label="Analysis">
        <div class="sec" data-testid="analysis-engine">
          <EngineLinesPanel
            rows={hiding ? [] : engine.rows}
            status={hiding ? { kind: 'note', text: 'Hidden while you check your line.' } : engine.status}
            ply={base + plyHere}
            startsWhite={true}
            depth={null}
            depthText={engine.depthText}
            onpause={engineOk && !endHere ? togglePause : null}
            paused={live.paused}
            onpick={(ucis) => void playUcis(ucis)}
          />
        </div>
        <!-- ANALYSIS-2 B2: the move line, the label only, in its colour with its icon; nothing until it is known. FIX-1 F6 (owner,
             2026-12-02): between the engine lines and the explorer, in a small section of its own with the panel's divider -->
        {#if SHOW_LINE_CHECK && (lc.asking || lc.open)}
          <div class="sec checksec" data-testid="analysis-check"><CheckLinePanel {lc} /></div>
        {/if}
        <div class="sec moveline" data-testid="move-line" role="status">
          {#if curMove && curLabel && !(hiding && lineFens.has(boardFen))}<span class="ml" data-cls={curLabel} style:color="var(--q-{curLabel})"
              ><MoveQualityIcon cls={curLabel} decorative />{curMove} {labelPhrase(curLabel)}</span
            >{/if}
          {#if curMove && curEffects && !(hiding && lineFens.has(boardFen))}<span class="effects" data-testid="move-effects">{curMove} {curEffects}.</span>{/if}
        </div>
        <div class="sec" data-testid="analysis-explorer">
          <ExplorerPanel fen={boardFen} onplay={(uci) => void playUcis([uci])} ontrain={ontrain ? train : null} engineRows={hiding ? [] : engine.rows} />
          {#if boardOpening}
            <div class="opname" data-testid="explorer-opening">
              {#if ontrain}<button type="button" class="oplink" onclick={openingPage} title="The {boardOpening.family}'s page in the trainer, with its description">{boardOpening.family}</button
                >{:else}<span class="opplain">{boardOpening.family}</span>{/if}
            </div>
          {/if}
        </div>
        <div class="scroll list" bind:this={list}>
          <div class="mh"><span class="t">Moves</span><span class="hintr">Right-click a move to annotate</span></div>
          {#if SHOW_LABEL_COUNTER}
            <!-- LEVEL-1 D3 (dev builds only): the move labels asked and answered on this board -->
            <p class="lcount" data-testid="label-counter" title="Dev builds only (LEVEL-1 D3): the move-label lines this board asked the sidecar for; how many it answered (the line's last move labelled); how many of the lines shown now still wait for their answer; and when the last of those answers came">
              Labels asked {moveLabels.counts.asked}, answered {moveLabels.counts.answered}, waiting {moveLabels.waiting()}{#if moveLabels.counts.failed}, failed {moveLabels.counts.failed}{/if}{#if moveLabels.counts.last}, last at {new Date(moveLabels.counts.last).toLocaleTimeString('en-GB')}{/if}
            </p>
          {/if}
          {#if main.length === 0 && tree.nodes.size === 0 && !endHere}
            <p class="hint">Play a move on the board, or click a move in an engine line or the explorer.</p>
          {:else if main.length || tree.nodes.size}
            <MoveGrid
              {rows}
              selectedPly={varNode ? null : cur > 0 ? cur - 1 : null}
              lines={varLines}
              selectedNode={varNode?.id ?? null}
              {base}
              onjump={(p) => setPlace(onMain(p))}
              onnode={showNode}
              {annot}
              {nodeCls}
              {nodeEval}
              oncontext={openNote}
            />
          {/if}
          {#if startFen !== START_FEN}<p class="from"><span>From</span> <code>{startFen}</code></p>{/if}
        </div>
      </aside>
    </div>
  {/if}
</div>

{#if editing}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="scrim" onclick={() => closeNote(true)}></div>
  <div class="note-pop" role="dialog" aria-label="Annotate {editing.san}" use:modal style:left="{editing.x}px" style:top="{editing.y}px">
    <div class="np-head">Annotate <strong>{editing.san}</strong></div>
    <div class="glyphs" role="group" aria-label="Glyph">
      {#each GLYPHS as g (g)}
        <button type="button" aria-pressed={notes[editing.key]?.glyph === g} style:color="var(--q-{glyphClass(g)})" onclick={() => pickGlyph(g)}>{g}</button>
      {/each}
    </div>
    <!-- svelte-ignore a11y_autofocus -->
    <input
      type="text"
      maxlength={COMMENT_MAX}
      placeholder="A short comment"
      aria-label="Comment"
      bind:value={draft}
      autofocus
      onkeydown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          closeNote(true)
        }
      }}
    />
    <div class="np-actions">
      <button type="button" class="np-quiet" onclick={removeNote}>Remove</button>
      <button type="button" class="np-done" onclick={() => closeNote(true)}>Done</button>
    </div>
  </div>
{/if}

{#snippet swap(base: string, now: string | null)}
  <span class="swap"><span class:off={!!now}>{base}</span>{#if now}<span>{#if now === 'Copied'}<CopiedCheck />{/if}{now}</span>{/if}</span>
{/snippet}

{#if replaceAsk && incoming}
  <!-- ANALYSIS-2 B4: opening another position or game asks before it replaces a board with moves or annotations. DESIGN-1 (DS-D): a
       click outside does what Esc does, keeps the board -->
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="scrim dim" onclick={() => { replaceAsk = false; keptOwn = true }}></div>
  <div class="confirm" role="alertdialog" aria-modal="true" aria-labelledby="cf-t" data-testid="replace-ask" tabindex="-1" use:focusFirst use:modal={{ trap: true }}>
    <h2 id="cf-t">Replace your analysis board?</h2>
    <p>{whatGoes().replace(' will be cleared.', ' will be replaced by the new position.')}</p>
    <div class="cf-actions">
      <Button
        onclick={() => {
          replaceAsk = false
          keptOwn = true
        }}>Keep my board</Button
      >
      <Button variant="primary" onclick={replaceBoard}>Replace</Button>
    </div>
  </div>
{:else if confirmAsk}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="scrim dim" onclick={() => (confirmAsk = null)}></div>
  <div class="confirm" role="alertdialog" aria-modal="true" aria-labelledby="cf-t" data-testid="confirm-ask" tabindex="-1" use:focusFirst use:modal={{ trap: true }}>
    <h2 id="cf-t">{confirmAsk.title}</h2>
    <p>{confirmAsk.body}</p>
    <div class="cf-actions">
      <Button onclick={() => (confirmAsk = null)}>Cancel</Button>
      <Button
        variant="primary"
        onclick={() => {
          const run = confirmAsk!.run
          confirmAsk = null
          run()
        }}>{confirmAsk.yes}</Button
      >
    </div>
  </div>
{/if}

<style>
  /* FIX-1 F6: a small section (the .sec divider below it), its height kept when empty so the explorer never jumps */
  .sec.moveline {
    min-height: 21px;
    padding: var(--space-1) var(--space-5);
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: center;
    gap: var(--space-1);
    font: var(--body-strong);
  }
  /* EFFECTS-3 D: what the move does, in grey under the label (Review's card's grey line) */
  .moveline .effects {
    font: var(--body);
    color: var(--text-2);
  }
  .ml {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
  }
  /* DESIGN-1 C4 (DS-D): the move's label, its effects line and the opening name fade in slightly when they load; opacity only, on the
     fast speed, so stepping never waits on them */
  .ml,
  .effects,
  .opname {
    animation: d1-soft var(--motion-fast) var(--ease);
  }
  .scrim.dim {
    position: fixed;
    inset: 0;
    z-index: 1060;                               /* UX-2 (43): a modal, above every notice (1050) */
    background: var(--scrim);                    /* UX-2 (42): the one scrim tint (was 0.6) */
  }
  .confirm {
    position: fixed;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    z-index: 1061;
    width: 380px;
    box-sizing: border-box;
    padding: var(--space-5) var(--space-5) var(--space-4);
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
  }
  .swap {
    display: inline-grid;
  }
  .swap > span {
    grid-area: 1 / 1;
    text-align: center;
  }
  .swap > span.off {
    visibility: hidden;
  }
  .confirm h2 {
    margin: 0 0 var(--space-2);
    font: var(--body-strong);
  }
  .confirm p {
    margin: 0 0 var(--space-4);
    color: var(--text-2);
  }
  .cf-actions {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-3);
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
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): hovers on the fast speed */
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

  .actions {
    display: flex;
    align-items: center;
    gap: var(--space-2);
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
    gap: 10px; /* token-exempt: with the eval bar's 26 px it makes the 36 px beside the board (.barpad, boardPx) */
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

  .btns button:hover {
    color: var(--text);
    background: var(--surface);
  }

  .btns button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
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

  .where {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    color: var(--text-3);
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

  .split:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }

  aside {
    flex: 0 1 440px;
    min-width: 360px;
    min-height: 0;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
  }

  .scroll {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }


  .split:hover .grip,
  .split:focus-visible .grip {
    opacity: 1;
    background: var(--track);
  }

  .tomove {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    margin-right: var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
  }
  .tomove .dot {
    width: 9px;
    height: 9px;
    border-radius: var(--radius-round);
    box-shadow: inset 0 0 0 1px var(--border-control);
  }
  .tomove .dot.white {
    background: var(--text);
  }
  .tomove .dot.black {
    background: var(--track);
  }
  .list {
    padding: var(--space-3) var(--space-4) var(--space-5);
  }
  .hint {
    margin: var(--space-2) var(--space-3);
    color: var(--text-3);
    font: var(--secondary);
  }
  .from {
    margin: var(--space-5) var(--space-3) 0;
    color: var(--text-3);
    font: var(--secondary);
    overflow-wrap: anywhere;
  }
  .from code {
    font-family: inherit;
    color: var(--text-2);
    user-select: text;
  }
  .illegal {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: var(--space-4);
    padding: 40px;
  }
  .illegal :global(> *:first-child) {
    width: min(520px, 100%);
  }
  .illegal .fen {
    color: var(--text-3);
    font: var(--secondary);
    user-select: text;
    overflow-wrap: anywhere;
    max-width: 520px;
  }
  .sec {
    flex: none;
    padding: var(--space-4) var(--space-5) var(--space-4);
    border-bottom: 1px solid var(--border);
  }
  /* Check my line's panel brings its own margin (12 px all round, as in Review's card place) */
  .checksec {
    padding: 0 0 var(--space-4);
  }
  .evh {
    display: contents;
  }
  /* the engine lines' own padding and divider give way to the section's (visual-check: one left edge, one rule) */
  /* in line with the explorer table's content (its cells sit 6 px inside the section) */
  .opname {
    margin-top: var(--space-3);
    padding: 0 var(--space-2);
    min-width: 0;
    font: var(--secondary);
  }
  .oplink {
    display: inline-block;
    max-width: 100%;
    background: none;
    border: 0;
    padding: 0;
    color: var(--yours);                         /* OPEN-6 E: a text link */
    font: inherit;
    text-decoration: underline;
    text-decoration-color: var(--yours-mid);
    text-underline-offset: 2px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);
  }
  .oplink:hover {
    color: var(--text);
  }
  .opplain {
    color: var(--text-2);
  }
  .sec :global(.lines) {
    padding: 0;
    border-bottom: 0;
  }
  .sec :global(.lh) {
    padding-left: 0;
    padding-right: 0;
  }
  .mh {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 0 var(--space-1) var(--space-3);
  }
  .mh .t {
    font: var(--body-strong);
  }
  .hintr {
    font: var(--secondary);
    color: var(--text-3);
  }
  .lcount {
    margin: -4px 4px 8px;
    font: var(--secondary);
    color: var(--text-3);
  }
  .scrim {
    position: fixed;
    inset: 0;
    z-index: 40;
  }
  .note-pop {
    position: fixed;
    z-index: 41;
    width: 280px;
    box-sizing: border-box;
    padding: var(--space-4);
    background: var(--raised);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .np-head {
    font: var(--secondary);
    color: var(--text-2);
  }
  .np-head strong {
    color: var(--text);
    font-weight: 500;
  }
  .glyphs {
    display: flex;
    gap: var(--space-1);
  }
  .glyphs button {
    flex: 1;
    height: 28px;
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    font: var(--body-strong);
    font-weight: 700;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);
  }
  .glyphs button[aria-pressed='true'] {
    background: var(--selected);
    border-color: var(--border-strong);
  }
  .note-pop input {
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    padding: var(--space-1) var(--space-3);
  }
  .np-actions {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-2);
  }
  .np-quiet,
  .np-done {
    font: var(--secondary);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);
  }
  .np-quiet {
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text-2);
  }
  .np-done {
    background: var(--primary);
    border: 1px solid var(--primary);
    color: var(--primary-ink);
  }
  /* UX-1 C: hovers, as ui/Button's (ghost: surface and text; primary: white) */
  .glyphs button:hover:not([aria-pressed='true']),
  .np-quiet:hover {
    background: var(--surface);
  }
  .np-quiet:hover {
    color: var(--text);
  }
  .np-done:hover {
    background: var(--primary-hover); /* DESIGN-1 (DS-C): ui/Button's primary hover (was #ffffff, from before the token) */
  }
  .glyphs button:focus-visible,
  .np-quiet:focus-visible,
  .np-done:focus-visible,
  .note-pop input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
</style>
