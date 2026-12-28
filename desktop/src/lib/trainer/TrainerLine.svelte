<script lang="ts">
  /**
   * The opening trainer, rebuilt (UI-BUILD-2 E3; DESIGN.md "Openings: choose a line",
   * "Openings: training a line", rulings 18, 21; ruling 9 of 2026-11-20, third). Two states.
   * Choose: the family's lines with their progress word, the selected line, the options in plain
   * words (Colour; Replies Popular / Any book move / Main line; Accept This line only / Popular
   * moves / Any book move; Start Move 1 / Line start), Start training (↵). Train: the options
   * folded to one line with Change; feedback, the moves, this run's score, Hint (H), Play from
   * here (UX-2 27: was "Play it out vs Stockfish"). This line only ends at the line's last move; the book modes end where the book
   * ends (Off-book is dropped). The run logic is the old workspace's (book_moves, book_reply,
   * trainer_attempt, trainer_complete), unchanged but for those rulings.
   */
  import { onDestroy, onMount } from 'svelte'
  import { Chess } from 'chess.js'
  import type { Key } from 'chessground/types'
  import { uciArrow, type Mark } from '../board/marks'
  import Board from '../Board.svelte'
  import { reducedMotion } from '../prefs.svelte'
  import { correctMoveSound, playSound } from '../sound/events'
  import { uciOf, type PromotionPiece } from '../board/promotion'
  import Button from '../ui/Button.svelte'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import { api, sidecar, type Color, type TrainerDueItem, type TrainerFamily, type TrainerFamilySummary, type TrainerLine, type TrainerReplies, type TrainerSchedule, type TrainerStep } from '../api'
  import { registerCommands } from '../shell/commands.svelte'
  import { formatBytes } from '../books'
  import { alreadyHandled, ownsEnter } from '../ui/keyTargets'
  import {
    ACCEPT_DEFAULT, ACCEPT_OPTIONS, ACCEPT_THRESHOLD, REPLIES_OPTIONS, fullMoves, lineTail, movesText, plyLabel,
    shortName, summaryLine, type Accept, type Replies,
    finishesLine, LearnRun, NEW_SCHEDULE, daysBetween, dueWhen, runSentence, scheduleSentence, stateWord,
    lineNote, mistakeBadge, namedParts, pctText, replyInfo, stepLabel,
    countLine, coverHeadline, levelText, itemText, itemParts, ifClean, openingQueue, type OpeningItem,
  } from './trainerModel'
  import CoverBar from './CoverBar.svelte'
  import TrainerMoves from './TrainerMoves.svelte'
  import { barTitle, coverParts, linesInfo, moveRows as rowsOf, nextParts, rowState, trainHeader } from './open6Model'
  import OpeningDescription from './OpeningDescription.svelte'
  import { descriptionFor } from './descriptions'
  import type { OpeningDescription as Description } from '../api'

  interface Props {
    family: TrainerFamilySummary
    onback: () => void
    onplayfen: (fen: string) => void
    /** ANALYSIS-2 B7: the exact line sent from Analysis ("Train this opening"): selected when the family has it, else
     *  added first as its own line; trained from move 1, "This line only" */
    focusLine?: { uci: string[]; eco: string; name: string; fen: string; startFen?: string } | null
    /** OPEN-2 Review: the due line being reviewed (played as a Test of This line only, from move 1, in its colour), the
     *  queue it belongs to and where it stands in it; with onreviewnext for the next due line */
    review?: { item: TrainerDueItem; index: number; queue: TrainerDueItem[] } | null
    onreviewnext?: () => void
    /** OPEN-6 C: the colour it was opened in (a repertoire card's column, Explore's "Play as") */
    startColor?: Color | null
  }
  let { family, onback, onplayfen, focusLine = null, review = null, onreviewnext = () => {}, startColor = null }: Props = $props()

  // OPEN-3: the opening's description under its name, only once the owner has approved it (none: figures only)
  let description = $state<Description | null>(null)
  $effect(() => {
    const name = family.name
    let live = true
    void descriptionFor(name).then((d) => {
      if (live) description = d
    })
    return () => {
      live = false
    }
  })
  /** the line from Analysis, when the family does not have it */
  let ownLine: TrainerLine | null = null
  let focused = false
  let reviewStarted = false

  const OPP_ANIM = 400
  const SETUP_DELAY = 500
  const ANIM = 250
  const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

  // ── family and options ───────────────────────────────────────────────────
  let fam = $state<TrainerFamily | null>(null)
  let loadError = $state<string | null>(null)
  let selectedIdx = $state(0)
  let color = $state<Color>('white')
  /** the book modes' replies (Popular, weighted by the book); TRAINER-2 replaced the options' Replies row with the
   *  opening's own (lineReplies) */
  let replies = $state<Replies>('varied')
  /** TRAINER-2 B5: whose replies the opening's lines follow: at the user's level, or the strong players' main line */
  let lineReplies = $state<TrainerReplies>('level')
  let colorLoaded = false
  /** TRAINER-2 B1: the engine judging the opening's positions in the background */
  let checking = $state<{ done: number; total: number } | null>(null)
  let refreshAfterRun = false
  /** TRAINER-2 B8: only the lines with a common mistake */
  let mistakesOnly = $state(false)
  /** the options past Mode, Colour and Accept (T2Opening draws three): Replies and Start */
  /** TRAINER-2 B4: what "Use this move instead" changed */
  let changedNote = $state<string | null>(null)
  /** Learn: the line's index of the user's move now (pass 1's notes read the steps around it) */
  let learnAt = $state(0)
  /** TRAINER-2 D: "Train this opening": the session (lines done, the line number) and the line being trained */
  let opening = $state<{ done: string[]; n: number } | null>(null)
  let openingItem = $state<OpeningItem | null>(null)
  /** B7: the strong players' games (Lichess 2000+), downloaded on first use like the explorer */
  let strongJob = $state<{ done: number; total: number } | null>(null)
  let strongError = $state<string | null>(null)
  let accept = $state<Accept>(ACCEPT_DEFAULT)
  let fromMove1 = $state(true)
  /** OPEN-2: Learn (two passes, unscored) or Test (scored; it moves the schedule) */
  let mode = $state<'learn' | 'test'>('test')
  let orientation = $state<Color>('white')
  $effect(() => {
    orientation = color
  })
  $effect(() => {
    if (accept === 'line') fromMove1 = true // the line ends where Line start begins
  })
  const line = $derived<TrainerLine | null>(fam ? (fam.lines[selectedIdx] ?? null) : null)

  // ── run state ───────────────────────────────────────────────────────────
  type Phase = 'choose' | 'train' | 'done'
  let phase = $state<Phase>('choose')
  const chess = new Chess()
  let board: Board | undefined = $state()
  let busy = $state(true)
  let fen = $state(START_FEN)
  let lastMove = $state<[Key, Key] | null>(null)
  let dests = $state<Map<Key, Key[]>>(new Map())
  let check = $state(false)
  let arrows = $state<Mark[]>([])
  let history = $state<string[]>([])
  // OPEN-6 D2: the move list's marks (a wrong move tried, a hint shown) by the ply they were at, and the position looked at
  let runMarks = $state<Record<number, { wrong?: string; hint?: boolean }>>({})
  let viewPly = $state<number | null>(null)
  let runStart = $state<string | undefined>(undefined)
  const INFO_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 11v6M12 7.5v.01"></path></svg>'
  let feedback = $state<{ text: string; strong?: string; then?: string; tail?: string; kind: 'ok' | 'wrong' | 'info' } | null>(null)
  let right = $state(0)
  let yourMoves = $state(0)
  let hintsShown = $state(0)
  let result = $state<{ title: string; detail: string; schedule?: string } | null>(null)
  /** OPEN-2 Learn: the two passes (null in Test); `pass` mirrors it for the screen */
  let learn: LearnRun | null = null
  let pass = $state<0 | 1 | 2>(0)
  let learnErrors = $state(0)
  let terminalFen = ''

  // the old workspace's counters, kept for the recorded accuracy (unchanged definition)
  let movesPlayed = 0
  let errors = 0
  let hintsUsed = 0
  let hintUsedThisPos = false
  let wrongThisPos = false
  let attemptRecorded = false
  let steerLine: string[] = []
  let steerIdx = 0
  let steerUserMoves = 0
  let steerErrors = 0
  let steerHints = 0
  let generation = 0
  let timeouts: ReturnType<typeof setTimeout>[] = []

  const turnColor = $derived<Color>(fen.split(' ')[1] === 'w' ? 'white' : 'black')
  const inSteering = () => steerLine.length > 0 && steerIdx < steerLine.length
  const threshold = () => (accept === 'line' ? ACCEPT_THRESHOLD.popular : ACCEPT_THRESHOLD[accept])

  function later(ms: number, gen: number, fn: () => void) {
    timeouts.push(setTimeout(() => gen === generation && fn(), ms))
  }
  function computeDests(): Map<Key, Key[]> {
    const map = new Map<Key, Key[]>()
    for (const m of chess.moves({ verbose: true })) {
      const arr = map.get(m.from as Key) ?? []
      arr.push(m.to as Key)
      map.set(m.from as Key, arr)
    }
    return map
  }
  function syncBoard() {
    viewPly = null
    fen = chess.fen()
    check = chess.inCheck()
    dests = computeDests()
    history = chess.history()
  }
  function applyUci(uci: string): string {
    const white = chess.turn() === 'w'
    const n = chess.moveNumber()
    const m = chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || undefined })
    lastMove = [uci.slice(0, 2) as Key, uci.slice(2, 4) as Key]
    syncBoard()
    return plyLabel(n, white, m.san)
  }
  /** "This run"'s moves, numbered from the run's own first position (FIX-B7: a run from the line start begins at the
   *  line's FEN, and replaying its moves from the standard start threw while drawing, an error the screen's boundary
   *  now shows) */
  function runMoves(): string {
    const h = chess.history({ verbose: true })
    return movesText(h.map((m) => m.lan), h[0]?.before)
  }
  const arrowFor = (uci: string): Mark => uciArrow(uci, 'green')

  // ── OPEN-6 D2: the move list ──────────────────────────────────────────────────────────────────────────────
  const moveRows = $derived(rowsOf(history, runStart, runMarks))
  /** the position looked at (a move clicked in the list), or null: the live position */
  const looked = $derived.by(() => {
    if (viewPly === null || viewPly >= history.length) return null
    const c = new Chess(runStart ?? START_FEN)
    let last: [Key, Key] | null = null
    for (const san of history.slice(0, viewPly)) {
      const m = c.move(san)
      last = [m.from as Key, m.to as Key]
    }
    return { fen: c.fen(), last }
  })
  /** a row's tooltip (OPEN-6 D1: what the line block said): its name, its other names, a line from Analysis's moves, its
   *  schedule in this colour */
  function rowTitle(l: TrainerLine, aka: string, s: TrainerSchedule): string {
    const parts = [shortName(family.name, l.name)]
    if (aka) parts.push(`Also known as: ${aka}`)
    if (!l.steps || l.startFen)
      parts.push(l.uci.length ? `${movesText(l.uci, l.startFen)}, ${l.startFen?.split(' ')[1] === 'b' ? Math.ceil((l.uci.length + 1) / 2) : fullMoves(l.uci.length)} moves` : 'From the position set up in Analysis')
    parts.push(`As ${color === 'white' ? 'White' : 'Black'}: ${scheduleSentence(s)}`)
    return parts.join('\n')
  }
  function lookAt(pos: number) {
    viewPly = pos >= history.length ? null : pos
  }
  /** a wrong move or a hint at the position the user is to move in (the ply their move takes) */
  function markHere(m: { wrong?: string; hint?: boolean }) {
    const ply = history.length
    const was = runMarks[ply] ?? {}
    runMarks = { ...runMarks, [ply]: { wrong: was.wrong ?? m.wrong, hint: was.hint || m.hint } }
  }
  function resetMoves() {
    runMarks = {}
    viewPly = null
    runStart = chess.fen()
  }

  /** the position the line starts from: the standard start, or (OPEN-2 E3) the set-up position it was sent from */
  function toLineStart() {
    if (line?.startFen) chess.load(line.startFen)
    else chess.reset()
  }

  // ── choose ──────────────────────────────────────────────────────────────
  function preview() {
    if (phase !== 'choose' || !line) return
    arrows = []
    if (line.steps && !line.startFen && line.uci.length) {
      // TRAINER-2 (T2Opening): the extended line's end, its last move marked
      chess.reset()
      for (const u of line.uci) chess.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || undefined })
      const last = line.uci[line.uci.length - 1]
      lastMove = [last.slice(0, 2) as Key, last.slice(2, 4) as Key]
    } else {
      chess.load(line.fen)
      lastMove = null
    }
    syncBoard()
  }
  $effect(() => {
    void [line, phase]
    preview()
  })

  // ── a run ───────────────────────────────────────────────────────────────
  /** OPEN-5 F1 (owner, 2026-12-01): the picked line (Train this line, Learn this line, Train this opening's next line,
   *  Again) is engine-checked first; Learn and Test wait for it, shown as being checked; the rest of the opening's check goes
   *  on in the background as before. A line with nothing left to judge starts at once. */
  let lineCheck = $state<{ key: string; done: number; total: number } | null>(null)
  let lineWait: { key: string; resolve: () => void } | null = null
  let pickGen = 0
  const LINE_CHECK_MAX_MS = 180_000
  async function start() {
    if (!line || lineCheck) return
    const gen = ++pickGen
    await checkLineFirst(line, gen)
    if (gen !== pickGen) return
    run()
  }
  async function checkLineFirst(l: TrainerLine, gen: number) {
    // a line sent from Analysis that the opening lacks, or one from a set-up position, is not one of its lines
    if (!fam?.engine?.available || l.pgn === '' || l.startFen) return
    const key = `${l.eco}|${l.name}`
    const doneKey = `${color}|${key}`
    lineDone.delete(doneKey)
    let r: { started: boolean; running?: boolean } | null = null
    try {
      r = await api.trainerCheckLine(family.name, color, l.eco, l.name)
    } catch {
      return
    }
    if (gen !== pickGen || !(r.started || r.running)) return
    if (lineDone.has(doneKey)) {
      if (gen === pickGen) await refreshFamily()
      return
    }
    lineCheck = { key, done: 0, total: 0 }
    // never stuck: should its end not come (the sidecar restarted), the run starts after LINE_CHECK_MAX_MS (the longest wait
    // measured was 48.8 s on a busy machine: review/scratch/open5/line_check.out)
    await new Promise<void>((resolve) => {
      const t = setTimeout(resolve, LINE_CHECK_MAX_MS)
      lineWait = { key, resolve: () => (clearTimeout(t), resolve()) }
    })
    lineWait = null
    lineCheck = null
    // the judgements may change the line's moves (a move worse than an inaccuracy is passed over): read it again, the same
    // line selected
    if (gen === pickGen) await refreshFamily()
  }
  function cancelLineCheck() {
    // also while the request is in flight (no wait set yet): its answer then finds pickGen moved on (checker F)
    pickGen += 1
    lineWait?.resolve()
    // a Train this opening run still waiting for its line's check (or for the check's answer) is let go: its options go back
    // (checker D, rounds 2 and 3); every caller ends the run anyway (stopOpening, a row, the colour, closing the screen)
    if (opening) {
      opening = null
      openingItem = null
      restoreOpts()
    }
  }
  const lineKey = (d: Record<string, unknown>) => `${d.eco}|${d.name}`
  const onLineProgress = (d: Record<string, unknown>) => {
    if (lineCheck && d.family === family.name && d.color === color && lineKey(d) === lineCheck.key)
      lineCheck = { ...lineCheck, done: Number(d.done ?? 0), total: Number(d.total ?? 0) }
  }
  /** the lines whose check ended (an end can arrive before the request's own answer, in the same chunk: checker F) */
  const lineDone = new Set<string>()
  const onLineDone = (d: Record<string, unknown>) => {
    if (d.family !== family.name) return
    lineDone.add(`${d.color}|${lineKey(d)}`)
    if (lineWait && d.color === color && lineKey(d) === lineWait.key) lineWait.resolve()
  }
  function checkingWords(c: { done: number; total: number }): string {
    return `Checking this line with the engine${c.total ? `: ${c.done} of ${c.total} positions` : '…'}`
  }
  function run() {
    if (!line) return
    // OPEN-6 C (approved 2026-12-01): an opening you start training joins your repertoire in that colour on its own (not
    // one removed by hand); nothing waits on it
    void api.repertoireJoin(family.name, color).catch(() => {})
    generation += 1
    const gen = generation
    for (const t of timeouts) clearTimeout(t)
    timeouts = []
    phase = 'train'
    movesPlayed = errors = hintsUsed = steerUserMoves = steerErrors = steerHints = 0
    right = yourMoves = hintsShown = 0
    hintUsedThisPos = wrongThisPos = false
    attemptRecorded = false
    feedback = null
    result = null
    arrows = []
    lastMove = null
    terminalFen = ''
    learn = null
    pass = 0
    learnErrors = 0
    if (mode === 'learn') {
      startLearn(gen)
      return
    }
    if (fromMove1) {
      toLineStart()
      steerLine = line.uci.slice()
    } else {
      chess.load(line.fen)
      steerLine = []
    }
    steerIdx = 0
    busy = true
    syncBoard()
    resetMoves()
    if (fromMove1) {
      if (inSteering() && turnColor !== color) later(SETUP_DELAY, gen, () => advanceSteering(gen))
      else advanceSteering(gen)
    } else if (turnColor !== color) {
      later(SETUP_DELAY, gen, () => void playOpponentMove(gen))
    } else {
      busy = false
    }
  }

  // ── Learn (OPEN-2): pass 1 shown, pass 2 from memory; the line itself whatever Accept says (DESIGN.md "OPEN-2") ──
  const PASS_PAUSE = 1100
  function startLearn(gen: number) {
    if (!line) return
    learn = new LearnRun(line.uci, color, line.startFen?.split(' ')[1] === 'b' ? 'black' : 'white')
    pass = 1
    beginPass(gen)
  }
  function beginPass(gen: number) {
    toLineStart()
    lastMove = null
    arrows = []
    busy = true
    syncBoard()
    resetMoves()
    later(learn && learn.sideAt(0) !== color ? SETUP_DELAY : 0, gen, () => learnAdvance(gen))
  }
  function learnAdvance(gen: number) {
    if (gen !== generation || !learn) return
    const run = learn
    if (run.passEnded) {
      if (run.pass === 1) {
        feedback = { text: 'Pass 1 done. Now the line again from its start, from memory.', kind: 'info' }
        busy = true
        later(PASS_PAUSE, gen, () => {
          run.startPassTwo()
          pass = 2
          feedback = { text: 'From memory: no arrows. A wrong move is shown, then you play the line\'s move.', kind: 'info' }
          beginPass(gen)
        })
      } else void learnEnd(gen)
      return
    }
    if (!run.yourTurn()) {
      applyUci(run.opponent())
      busy = true
      later(OPP_ANIM + 50, gen, () => learnAdvance(gen))
      return
    }
    busy = false
    learnAt = run.idx
    const shown = run.shown()
    arrows = shown ? [arrowFor(shown)] : []
    if (run.pass === 1) feedback = { text: 'is the line\'s next move. Play it.', strong: nextLabel(run.expected()), kind: 'info' }
  }
  /** "3. Nc3" / "3… Nf6": the move about to be played, with its number */
  function nextLabel(uci: string): string {
    return plyLabel(chess.moveNumber(), chess.turn() === 'w', sanOf(uci))
  }
  function learnMove(uci: string, gen: number) {
    const run = learn!
    const want = run.expected()
    if (run.play(uci) === 'right') {
      const last = run.pass === 2 && run.passEnded
      const label = applyUci(uci)
      playSound(correctMoveSound(chess.history().at(-1) ?? '', last))
      arrows = []
      feedback = { text: 'is in the line.', strong: label, kind: 'ok' }
      busy = true
      later(ANIM + 50, gen, () => learnAdvance(gen))
      return
    }
    learnErrors = run.errors
    markHere({ wrong: sanOf(uci) })
    playSound('wrong')
    arrows = [arrowFor(want)]
    feedback = { text: 'is not the line. The line plays', strong: sanOf(uci), then: nextLabel(want), tail: ': play it.', kind: 'wrong' }
    board?.sync()
  }
  async function learnEnd(gen: number) {
    if (!line || !learn) return
    const run = learn
    terminalFen = chess.fen()
    phase = 'done'
    busy = true
    const before = scheduleOf(line)
    result = { title: 'Both passes done', detail: `Pass 2 from memory: ${run.moves - run.errors} of ${run.moves} right first time.` }
    await recordRun(gen, 'learn', run.moves, run.errors, 0, 'line_end', before)
  }

  /** OPEN-2: a finished run moves the line's schedule (and is logged); the result says what changed */
  async function recordRun(
    gen: number, runMode: 'learn' | 'test' | 'review', moves: number, errs: number, hints: number,
    ended: 'line_end' | 'book_end', before: TrainerSchedule,
  ) {
    if (!line) return
    const at = selectedIdx
    try {
      const res = await api.trainerRun({
        eco: line.eco, name: line.name, color, mode: runMode, moves, errors: errs, hints, ended,
        ...(runMode === 'learn' ? {} : { accept, replies }),
      })
      if (gen !== generation || !fam || !result) return
      fam.lines[at].schedule = res.schedule
      result = { ...result, schedule: runSentence(runMode, before, res.schedule[color], errs, hints) }
      void refreshFamily()        // TRAINER-2 C: the opening's progress after the run
    } catch (e) {
      if (gen === generation && result) result = { ...result, schedule: `Not recorded: ${e instanceof Error ? e.message : String(e)}` }
    }
  }

  function advanceSteering(gen: number) {
    if (gen !== generation) return
    if (!inSteering()) {
      if (accept === 'line') {
        lineEnd()
        return
      }
      feedback = { text: 'The line is played. The book takes over from here.', kind: 'info' }
      if (turnColor !== color) later(SETUP_DELAY, gen, () => void playOpponentMove(gen))
      else busy = false
      return
    }
    if (turnColor !== color) {
      applyUci(steerLine[steerIdx])
      steerIdx += 1
      busy = true
      later(OPP_ANIM + 50, gen, () => advanceSteering(gen))
    } else {
      busy = false
    }
  }

  /** UX-1 C: a book call that fails ends the wait with a line saying so (it hung on "The book is replying…") */
  function bookFailed(gen: number, e: unknown) {
    if (gen !== generation) return
    busy = false
    feedback = { text: `The book could not be read: ${e instanceof Error ? e.message : String(e)}`, kind: 'info' }
  }

  async function playOpponentMove(gen: number) {
    let reply: { uci: string | null }
    try {
      reply = await api.bookReply(chess.fen(), replies)
    } catch (e) {
      bookFailed(gen, e)
      return
    }
    if (gen !== generation) return
    if (reply.uci === null) {
      void bookEnd(gen)
      return
    }
    applyUci(reply.uci)
    busy = true
    later(OPP_ANIM + 50, gen, () => void afterOpponentMove(gen))
  }

  async function afterOpponentMove(gen: number) {
    let res: { accepted: string[] }
    try {
      res = await api.bookMoves(chess.fen(), threshold())
    } catch (e) {
      bookFailed(gen, e)
      return
    }
    if (gen !== generation) return
    if (res.accepted.length === 0) {
      void bookEnd(gen)
      return
    }
    busy = false
  }

  async function onUserMove(orig: Key, dest: Key, promo?: PromotionPiece) {
    if (busy || phase !== 'train' || !line) return
    const gen = generation
    // the move as played: a promotion carries the piece chosen in the board's picker (UI-BUILD-4
    // D), and is judged with it: a book's e7e8n is not met by e7e8q
    const uci = uciOf(orig, dest, promo)
    if (learn) {
      learnMove(uci, gen)
      return
    }
    if (inSteering()) {
      const target = steerLine[steerIdx]
      if (target === uci) {
        await accepted(target, gen, true)
      } else {
        errors += 1
        steerErrors += 1
        wrongThisPos = true
        markHere({ wrong: sanOf(uci) })
        playSound('wrong')
        feedback = { text: 'is not the line. Try again.', strong: sanOf(uci), kind: 'wrong' }
        board?.sync()
      }
      return
    }
    busy = true
    let res: { accepted: string[] }
    try {
      res = await api.bookMoves(chess.fen(), threshold())
    } catch (e) {
      bookFailed(gen, e)
      board?.sync()
      return
    }
    if (gen !== generation) return
    const match = res.accepted.find((u) => u === uci)
    if (match) {
      await accepted(match, gen, false)
      return
    }
    errors += 1
    wrongThisPos = true
    if (res.accepted.length) markHere({ wrong: sanOf(uci) })
    if (res.accepted.length) playSound('wrong')
    feedback = res.accepted.length
      ? { text: `is not a book move ${accept === 'popular' ? 'popular enough ' : ''}here. Try again.`, strong: sanOf(uci), kind: 'wrong' }
      : { text: 'No book moves from here.', kind: 'info' }
    busy = false
    board?.sync()
  }

  function sanOf(uci: string): string {
    try {
      const c = new Chess(chess.fen())
      const m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] || undefined })
      return m.san
    } catch {
      return uci
    }
  }

  async function accepted(uci: string, gen: number, steering: boolean) {
    if (!attemptRecorded && line) {
      attemptRecorded = true
      api.trainerAttempt(line.eco, line.name, color).catch(() => {})
    }
    // FIX-B11 D: "right" only on the move that finishes the line; an earlier correct move plays its own move sound
    const last = finishesLine(steering, accept, steerLine.length, steerIdx)
    const label = applyUci(uci)
    playSound(correctMoveSound(chess.history().at(-1) ?? '', last))
    movesPlayed += 1
    yourMoves += 1
    if (!wrongThisPos && !hintUsedThisPos) right += 1
    wrongThisPos = hintUsedThisPos = false
    if (steering) {
      steerIdx += 1
      steerUserMoves += 1
    }
    feedback = { text: steering ? 'is in the line.' : 'is in the book.', strong: label, kind: 'ok' }
    arrows = []
    busy = true
    if (steering) later(ANIM + 50, gen, () => advanceSteering(gen))
    else later(ANIM + 50, gen, () => void playOpponentMove(gen))
  }

  async function hint() {
    if (busy || phase !== 'train' || !line || learn) return
    let shown: string[]
    const gen = generation
    if (inSteering()) shown = [steerLine[steerIdx]]
    else {
      try {
        shown = (await api.bookMoves(chess.fen(), threshold())).accepted.slice(0, 4)
      } catch (e) {
        bookFailed(gen, e)
        return
      }
      if (gen !== generation) return
    }
    arrows = shown.map(arrowFor)
    markHere({ hint: true })
    if (!hintUsedThisPos) {
      hintsUsed += 1
      hintsShown += 1
      if (inSteering()) steerHints += 1
      hintUsedThisPos = true
    }
  }

  function lineEnd() {
    // This line only (ruling 9): the run ends at the line's last move. The attempt is recorded
    // (first accepted move); no completion, which the record keeps for runs to the end of the book.
    terminalFen = chess.fen()
    phase = 'done'
    busy = true
    const before = line ? scheduleOf(line) : NEW_SCHEDULE
    result = { title: 'Line finished', detail: `${right} of ${yourMoves} right${hintsShown ? `, ${hintsShown} ${hintsShown === 1 ? 'hint' : 'hints'}` : ''}.` }
    void recordRun(generation, review || openingItem?.mode === 'review' ? 'review' : 'test', yourMoves, errors, hintsUsed, 'line_end', before)
  }

  async function bookEnd(gen: number) {
    // FIX-B11 D: a book run's end is known only now (the opponent's reply looked up): "right" for finishing it
    if (yourMoves > 0) playSound('right')
    terminalFen = chess.fen()
    const postErrors = errors - steerErrors
    const postMoves = movesPlayed - steerUserMoves
    const postHints = hintsUsed - steerHints
    const accuracy = postMoves > 0 ? Math.max(0, (postMoves - postErrors - postHints) / postMoves) : 1.0
    phase = 'done'
    busy = true
    result = { title: 'End of the book', detail: `${right} of ${yourMoves} right${hintsShown ? `, ${hintsShown} ${hintsShown === 1 ? 'hint' : 'hints'}` : ''}.` }
    if (!line) return
    void recordRun(gen, review ? 'review' : 'test', yourMoves, errors, hintsUsed, 'book_end', scheduleOf(line))
    let res: Awaited<ReturnType<typeof api.trainerComplete>>
    try {
      res = await api.trainerComplete({
        eco: line.eco, name: line.name, color, mode: replies, terminal_fen: terminalFen,
        moves_played: movesPlayed, errors_made: errors, accuracy,
      })
    } catch {
      return // UX-1 C: the result is on screen already; only the line's progress mark is not updated
    }
    if (gen !== generation || !fam) return
    fam.lines[selectedIdx].progress = res.progress
  }

  function change() {
    cancelLineCheck()
    generation += 1
    for (const t of timeouts) clearTimeout(t)
    learn = null
    pass = 0
    phase = 'choose'
    feedback = null
    result = null
    preview()
    if (refreshAfterRun) {
      refreshAfterRun = false
      void refreshFamily()
    }
  }
  async function refreshFamily() {
    try {
      // TRAINER-2: the lines are per colour (the user's moves and the opponent's replies differ)
      const want: Color | undefined = review && !reviewStarted ? review.item.color : colorLoaded ? color : (startColor ?? undefined)
      const keyBefore = line ? `${line.eco}|${line.name}` : null
      const f = await api.trainerFamily(family.name, want)
      if (!colorLoaded) {
        colorLoaded = true
        if (startColor && !review) color = startColor
        else if (f.color && !focusLine && !review) color = f.color
      }
      lineReplies = f.replies ?? 'level'
      if (keyBefore && focused) {
        const at = f.lines.findIndex((l) => `${l.eco}|${l.name}` === keyBefore)
        if (at >= 0) selectedIdx = at + (ownLine ? 1 : 0)
      }
      maybeCheck(f)
      if (focusLine && !focused) {
        focused = true
        const want = focusLine.uci.join(' ')
        // OPEN-2 E3: a line from a set-up position is never one of the family's (they start at the standard position)
        const at = focusLine.startFen ? -1 : f.lines.findIndex((l) => l.uci.join(' ') === want)
        if (at < 0)
          ownLine = {
            // its own name (the list is keyed by name, and the family has lines under the opening's own: check-B round 1)
            eco: focusLine.eco, name: `${focusLine.name} (from Analysis)`, fen: focusLine.fen, pgn: '', uci: focusLine.uci.slice(),
            coverage: { white: true, black: true }, progress: { distinctLines: 0, bestAccuracy: null, mastered: false },
            ...(focusLine.startFen ? { startFen: focusLine.startFen } : {}),
          }
        selectedIdx = at < 0 ? 0 : at
        // the line itself, from its start; a set-up position with no moves played: the book from that position
        accept = focusLine.uci.length ? 'line' : ACCEPT_DEFAULT
        fromMove1 = focusLine.uci.length > 0
      }
      fam = ownLine ? { ...f, lines: [ownLine, ...f.lines] } : f
      focused = true
      if (review && !reviewStarted) {
        // OPEN-2 Review: the due line, as a Test of This line only from move 1, in the colour it is due in
        reviewStarted = true
        const at = fam.lines.findIndex((l) => l.eco === review.item.eco && l.name === review.item.name)
        if (at >= 0) {
          selectedIdx = at
          color = review.item.color
          mode = 'test'
          accept = 'line'
          fromMove1 = true
          start()
        } else loadError = `${review.item.name} is no longer in the book's lines.`
      }
    } catch (e) {
      loadError = e instanceof Error ? e.message : String(e)
    }
  }
  // ── TRAINER-2: colour, Replies, the user's own moves, the engine check ─────────────────────────────────────
  function setColor(c: Color) {
    if (c === color) return
    cancelLineCheck()
    color = c
    selectedIdx = 0
    if (phase === 'choose') void refreshFamily()
  }
  /** UX-2 (28): the page's choices as ui/SegmentedControl options (the titles as the buttons had them) */
  const COLOUR_OPTIONS: { value: Color; label: string }[] = [{ value: 'white', label: 'White' }, { value: 'black', label: 'Black' }]
  const MODE_OPTIONS: { value: 'learn' | 'test'; label: string; title: string }[] = [
    { value: 'learn', label: 'Learn', title: 'See the line, then play it back from memory; not scored' },
    { value: 'test', label: 'Test', title: "Play the line yourself; scored, and it moves the line's next review" },
  ]
  /** with titles on the opening's page; without while learning (as before) */
  function repliesOptions(titled: boolean): { value: TrainerReplies; label: string; title?: string }[] {
    return [
      { value: 'level', label: 'At your level', title: titled ? `For every line of this opening: ${fam?.level?.installed ? `the most common replies in ${fam.level.label}` : 'the most common replies at your level, once "Your level" is downloaded in Analysis; until then, the strong players\' main line'}` : undefined },
      { value: 'elite', label: 'Main line (strong players)', title: titled ? "For every line of this opening: the strong players' main line (elite games)" : undefined },
    ]
  }
  const startOptions = $derived<{ value: 'move1' | 'start'; label: string; disabled: boolean; title?: string }[]>([
    { value: 'move1', label: 'Move 1', disabled: mode === 'learn', title: mode === 'learn' ? 'Learn plays the line from move 1' : undefined },
    { value: 'start', label: 'Line start', disabled: accept === 'line' || mode === 'learn', title: mode === 'learn' ? 'Learn plays the line from move 1' : accept === 'line' ? 'This line only ends where Line start begins' : undefined },
  ])
  async function setReplies(r: TrainerReplies) {
    if (r === lineReplies) return
    lineReplies = r
    try {
      await api.trainerReplies(family.name, r, color)
      await refreshFamily()
    } catch (e) {
      changedNote = `Not changed: ${e instanceof Error ? e.message : String(e)}`
    }
  }
  /** the position before ply i of a line (from the standard start) */
  function fenAtPly(l: TrainerLine, i: number): string {
    const c = l.startFen ? new Chess(l.startFen) : new Chess()
    for (const u of l.uci.slice(0, i)) c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] || undefined })
    return c.fen()
  }
  /** B4: "Use this move instead" (uci), or the curated move again (null); the lines are rebuilt, a changed one is New */
  async function useInstead(at: number, uci: string | null, relearn = false) {
    if (!line) return
    try {
      const f = await api.trainerChoose(family.name, color, fenAtPly(line, at), uci)
      const n = f.reset?.length ?? 0
      changedNote = n ? `${n} ${n === 1 ? 'line' : 'lines'} changed and ${n === 1 ? 'starts' : 'start'} again as New.` : null
      await refreshFamily()
      if (relearn) {
        mode = 'learn'
        start()
      }
    } catch (e) {
      changedNote = `Not changed: ${e instanceof Error ? e.message : String(e)}`
    }
  }
  async function getStrong() {
    if (!fam?.strong) return
    strongError = null
    strongJob = { done: 0, total: fam.strong.bytes }
    try {
      await api.explorerDownload(fam.strong.missing)
    } catch (e) {
      strongJob = null
      strongError = e instanceof Error ? e.message : String(e)
    }
  }
  const onExplorerProgress = (d: Record<string, unknown>) => {
    if (strongJob) strongJob = { done: Number(d.done ?? 0), total: Number(d.total ?? strongJob.total) }
  }
  const onExplorerDone = () => {
    if (!strongJob) return
    strongJob = null
    checkAsked.clear()
    void refreshFamily()
  }
  const onExplorerError = (d: Record<string, unknown>) => {
    if (!strongJob) return
    strongJob = null
    strongError = String(d.message)
  }
  const checkAsked = new Set<string>()
  function maybeCheck(f: TrainerFamily) {
    const c = f.color ?? color
    if (!f.engine?.available || checkAsked.has(c)) return
    checkAsked.add(c)
    api.trainerCheck(family.name, c)
      .then((r) => { if (r.started || r.running) checking = { done: 0, total: 0 } })
      .catch(() => {})
  }
  const onCheckProgress = (d: Record<string, unknown>) => {
    if (d.family === family.name && d.color === color) checking = { done: d.done as number, total: d.total as number }
  }
  const onCheckDone = (d: Record<string, unknown>) => {
    if (d.family !== family.name) return
    checking = null
    if ((d.positions as number) > 0) {
      if (phase === 'choose') void refreshFamily()
      else refreshAfterRun = true
    }
  }

  // ── TRAINER-2 D: Train this opening ────────────────────────────────────────────────────────────────────────
  /** the opening's own lines: a line sent from Analysis that the opening lacks (ownLine, no PGN) is not one of them */
  const ownLines = $derived(fam ? fam.lines.filter((l) => l.pgn !== '') : [])
  const queueNow = $derived(fam ? openingQueue(ownLines, color) : [])
  const upNext = $derived(fam && opening ? openingQueue(ownLines, color, new Set(opening.done)).slice(0, 2) : [])
  function trainOpening() {
    if (lineCheck) return // a line is being checked: Enter and the command palette wait too (checker F)
    opening = { done: [], n: 0 }
    nextInOpening()
  }
  function nextInOpening() {
    if (!fam || !opening || lineCheck) return
    const q = openingQueue(ownLines, color, new Set(opening.done))
    if (!q.length) {
      stopOpening()
      changedNote = 'Every line of this opening is learned or waiting for its date.'
      return
    }
    const item = q[0]
    const at = fam.lines.findIndex((l) => l.eco === item.eco && l.name === item.name)
    if (at < 0) return
    selectedIdx = at
    opening = { done: [...opening.done, `${item.eco}|${item.name}`], n: opening.n + 1 }
    openingItem = item
    // OPEN-6 D1: the line options are Train this line's; Train this opening sets its own and gives them back when it stops
    savedOpts ??= { mode, accept, fromMove1 }
    mode = item.mode === 'learn' ? 'learn' : 'test'
    accept = 'line'
    fromMove1 = true
    start()
  }
  function stopOpening() {
    cancelLineCheck()
    opening = null
    openingItem = null
    restoreOpts()
    change()
  }
  /** what the line options were before Train this opening set its own */
  let savedOpts: { mode: typeof mode; accept: typeof accept; fromMove1: boolean } | null = null
  function restoreOpts() {
    if (!savedOpts) return
    ;({ mode, accept, fromMove1 } = savedOpts)
    savedOpts = null
  }

  function nextLine() {
    if (!fam || lineCheck) return
    selectedIdx = (selectedIdx + 1) % fam.lines.length
    void refreshFamily().then(start)
  }

  // ── keys, commands ──────────────────────────────────────────────────────
  function onKey(e: KeyboardEvent) {
    // UI-BUILD-3 B6: a key a focused control handled, or Enter on a button or choice, is not
    // the screen's (Enter on "Change" or a line row started training instead of acting)
    if (alreadyHandled(e)) return
    if (e.metaKey || e.ctrlKey || e.altKey) return
    if (e.key === 'f' || e.key === 'F') orientation = orientation === 'white' ? 'black' : 'white'
    else if ((e.key === 'h' || e.key === 'H') && phase === 'train') void hint()
    else if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && phase !== 'choose' && history.length) {
      // OPEN-6 D2: ← looks back a move, → forward; at the last move the board is yours again
      const at = viewPly ?? history.length
      lookAt(e.key === 'ArrowLeft' ? Math.max(0, at - 1) : at + 1)
    }
    else if (e.key === 'Enter' && phase === 'choose' && !ownsEnter(e.target as HTMLElement | null) && (queueNow.length || line)) {
      // TRAINER-2 D: Enter trains the opening (T2Opening's ↵); with nothing left in it, the line selected
      if (queueNow.length) trainOpening()
      else start()
    }
    else return
    e.preventDefault()
  }
  let unregister: (() => void) | null = null
  onMount(() => {
    sidecar.on('trainer_check_line_progress', onLineProgress)
    sidecar.on('trainer_check_line_done', onLineDone)
    sidecar.on('trainer_check_progress', onCheckProgress)
    sidecar.on('trainer_check_done', onCheckDone)
    sidecar.on('explorer_progress', onExplorerProgress)
    sidecar.on('explorer_done', onExplorerDone)
    sidecar.on('explorer_error', onExplorerError)
    void refreshFamily()
    unregister = registerCommands('trainer', () => [
      { id: 'tr-flip', group: 'Actions', label: 'Flip the board', kbd: 'F', run: () => (orientation = orientation === 'white' ? 'black' : 'white') },
      ...(phase === 'choose' && queueNow.length ? [{ id: 'tr-opening', group: 'Actions', label: 'Train this opening', kbd: '↵', run: trainOpening }] : []),
      ...(phase === 'choose' && line ? [{ id: 'tr-start', group: 'Actions', label: 'Train this line', run: start }] : []),
      ...(phase === 'train' ? [{ id: 'tr-hint', group: 'Actions', label: 'Hint', kbd: 'H', run: () => void hint() }] : []),
    ])
  })
  onDestroy(() => {
    generation += 1
    cancelLineCheck()
    for (const t of timeouts) clearTimeout(t)
    unregister?.()
    sidecar.off('trainer_check_line_progress', onLineProgress)
    sidecar.off('trainer_check_line_done', onLineDone)
    sidecar.off('trainer_check_progress', onCheckProgress)
    sidecar.off('trainer_check_done', onCheckDone)
    sidecar.off('explorer_progress', onExplorerProgress)
    sidecar.off('explorer_done', onExplorerDone)
    sidecar.off('explorer_error', onExplorerError)
  })

  // ── derived ─────────────────────────────────────────────────────────────
  /** OPEN-2: the line's schedule in the chosen colour (ruling 18's words replaced by its states) */
  const scheduleOf = (l: TrainerLine): TrainerSchedule => l.schedule?.[color] ?? NEW_SCHEDULE
  const lineName = $derived(line ? shortName(family.name, line.name) : '')
  // the move number within the line (a line from a set-up position counts from its own start: OPEN-2 E3)
  const moveNo = $derived(chess && fen ? Number(fen.split(' ')[5]) - Number(line?.startFen?.split(' ')[5] ?? 1) + 1 : 1)
  // the move numbers the line spans (a line from a set-up position with Black to move spans one more: OPEN-2 E3)
  const totalMoves = $derived(line ? (line.startFen?.split(' ')[1] === 'b' ? Math.ceil((line.uci.length + 1) / 2) : fullMoves(line.uci.length)) : 0)
  const repliesLabel = $derived(REPLIES_OPTIONS.find((o) => o.value === replies)!.label)
  const yourTurn = $derived(phase === 'train' && !busy && turnColor === color)
  /** a review item's days until due, against the day the sidecar read the schedule */
  const dueDays = (iso: string) => daysBetween(fam?.today ?? new Date().toISOString().slice(0, 10), iso)
  const scheduleNow = $derived(line ? scheduleOf(line) : NEW_SCHEDULE)
  const learning = $derived(phase !== 'choose' && pass > 0)
  // TRAINER-2: the lines listed (B8's filter), the selected line's parts and its moves with alternatives (B4)
  const listed = $derived(fam ? fam.lines.map((l, i) => ({ l, i })).filter((x) => !mistakesOnly || (x.l.mistakePly ?? null) !== null) : [])
  const anyMistake = $derived(!!fam && fam.lines.some((l) => (l.mistakePly ?? null) !== null))
  const parts = $derived(line ? namedParts(line) : { named: '', rest: '' })
  const yourAlts = $derived(
    line?.steps
      ? line.steps.map((s, i) => ({ s, i })).filter((x) => x.s.side === 'you' && x.s.part === 'line' && ((x.s.alts?.length ?? 0) > 0 || x.s.source === 'choice'))
      : [],
  )
  // Learn's pass 1 (T2Learn): the opponent's last move and the user's other good moves here
  const learnSteps = $derived<TrainerStep[] | null>(learning && pass === 1 && line?.steps ? line.steps : null)
  const oppStep = $derived<TrainerStep | null>(learnSteps && learnAt > 0 ? (learnSteps[learnAt - 1] ?? null) : null)
  const oppInfo = $derived(oppStep ? replyInfo(oppStep, learnAt - 1, color) : null)
  const yourStep = $derived<TrainerStep | null>(learnSteps && yourTurn ? (learnSteps[learnAt] ?? null) : null)

  // the board fills its column
  let col: HTMLElement | undefined = $state()
  let boardPx = $state(560)
  onMount(() => {
    const ro = new ResizeObserver(() => {
      if (!col) return
      const r = col.getBoundingClientRect()
      // a multiple of 8: chessground draws whole-pixel squares, so the strips, bar and
      // navigator line up with the board drawn (UI-BUILD-4 C)
      boardPx = Math.max(240, Math.floor((Math.min(r.width - 56, r.height - 40 - 64 - 40)) / 8) * 8)
    })
    if (col) ro.observe(col)
    return () => ro.disconnect()
  })
</script>

<svelte:window onkeydown={onKey} />

<div class="trainer">
  <header>
    <div class="crumb">
      <button type="button" class="back" onclick={onback}>Openings</button>
      <span class="sep" aria-hidden="true">/</span>
      {#if review}
        <span class="title">Review, {review.index + 1} of {review.queue.length}: {family.name}{#if phase !== 'choose' && line}, {lineName}{/if}</span>
      {:else if phase !== 'choose' && line}
        <!-- TRAINER-2 (T2Train, T2Learn): Openings / the opening / the line -->
        <button type="button" class="back" onclick={opening ? stopOpening : change}>{family.name}</button>
        <span class="sep" aria-hidden="true">/</span>
        <span class="title">{lineName}</span>
      {:else}
        <span class="title">{family.name}</span>
      {/if}
    </div>
    <Button kbd="F" onclick={() => (orientation = orientation === 'white' ? 'black' : 'white')}>Flip</Button>
  </header>

  <div class="body">
    <section class="left" bind:this={col} aria-label="Board">
      <div class="colw" style:width="{boardPx}px">
        <div class="above">
          {#if phase !== 'choose'}
            <!-- OPEN-6 D2: an "Opponent · Black" strip over the board, as in Play -->
            <span class="you" data-testid="opponent-strip"><span class="av opp" aria-hidden="true"></span><span class="strong">Opponent</span><span class="dim">{color === 'white' ? 'Black' : 'White'}</span></span>
          {:else if line?.steps && !line.startFen}
            <span class="strong">{lineName}</span><span class="dim">the line's end, move {totalMoves}</span>
          {:else}
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--text-2)" stroke-width="1.8" aria-hidden="true"><path d="M2 5h6a4 4 0 0 1 4 4v11a3 3 0 0 0-3-3H2zM22 5h-6a4 4 0 0 0-4 4v11a3 3 0 0 1 3-3h7z" /></svg>
            <span class="strong">Book</span><span class="dim">{accept === 'line' ? 'The line\'s own replies' : `${repliesLabel} replies`}</span>
          {/if}
        </div>
        <div class="board" style:width="{boardPx}px" style:height="{boardPx}px">
          <Board
            bind:this={board}
            fen={looked ? looked.fen : fen}
            lastMove={looked ? looked.last : lastMove}
            {turnColor}
            movableColor={yourTurn && !looked ? color : null}
            dests={yourTurn && !looked ? dests : new Map()}
            {check}
            {orientation}
            marks={looked ? [] : arrows}
            animationMs={reducedMotion() ? 0 : ANIM}
            onmove={(o, d, p) => void onUserMove(o, d, p)}
          />
        </div>
        <div class="below">
          <span class="you"><span class="av" aria-hidden="true">Y</span><span class="strong">You</span><span class="dim">{color === 'white' ? 'White' : 'Black'}</span></span>
          {#if phase === 'choose' && line?.steps && !line.startFen}
            <span></span>
          {:else if phase === 'choose'}
            <span class="dim">Preview: the line's position</span>
          {:else if accept === 'line' || learning}
            <span class="prog"><span class="dim">{learning ? `Pass ${pass} of 2 · ` : ''}Move {Math.min(moveNo, totalMoves)} of {totalMoves}</span><span class="track" aria-hidden="true"><span style:width="{(100 * Math.min(history.length, line?.uci.length ?? 0)) / Math.max(1, line?.uci.length ?? 1)}%"></span></span></span>
          {:else}
            <span class="dim">Move {moveNo}</span>
          {/if}
        </div>
      </div>
    </section>

    <aside aria-label="Trainer">
      {#if loadError}
        <div class="pad"><EmptyState tone="error" sentence="This family's lines could not be read." sub={loadError} action={{ label: 'Back to openings', run: onback }} /></div>
      {:else if !fam}
        <div class="pad"><EmptyState sentence="Reading the family's lines from the book…" /></div>
      {:else if phase === 'choose'}
        <!-- OPEN-6 D1 (T3Opening, P2's purple): the opening's name heads the panel with the colour switch beside it; its
             description; the progress as one headline, the bar and one line; Train this opening with what is next. The
             list of every line takes the rest of the panel and scrolls under its header; Line options and Train this line
             (naming the selected row) under it, in view at every supported window (the list gives up the room first). -->
        <div class="ohead" data-testid="opening-progress">
          <div class="otop">
            <h2 class="oname" data-testid="opening-name">{family.name}</h2>
            <!-- UX-2 (28): the shared segmented control (ui/SegmentedControl, a radiogroup) for every choice on this page -->
            <SegmentedControl label="Colour" value={color} options={COLOUR_OPTIONS} onchange={setColor} />
          </div>
          {#if description}<div class="desc in"><OpeningDescription d={description} /></div>{/if}
          {#if fam.progress}
            {@const cp = coverParts(fam.progress, fam.level?.installed ?? false)}
            <div class="hrow">
              <span class="headline" data-testid="cover-headline">{cp.head}</span><span class="dim">{cp.rest}</span>
              {#if fam.level}<button type="button" class="info" data-testid="level-info" aria-label={levelText(fam.level)} title={levelText(fam.level)}>{@html INFO_SVG}</button>{/if}
            </div>
            <div class="bar" title={barTitle(fam.progress)}><CoverBar covered={fam.progress.covered} learning={fam.progress.coveredLearning} width="100%" height={6} /></div>
            <div class="cnt dim small" data-testid="opening-count">{countLine(fam.progress)}</div>
            <div class="trainop">
              <Button variant="primary" kbd="↵" disabled={!queueNow.length || !!lineCheck} onclick={trainOpening}>Train this opening</Button>
              <span class="dim small next" data-testid="opening-next"
                >{#if queueNow.length}{@const a = nextParts(queueNow[0], fam.lines, family.name, color)}Next: <span class="nm">{a.name}</span>{' '}({a.tag}){:else}Every line is learned or waiting for its date.{/if}</span
              >
            </div>
          {/if}
        </div>
        <div class="lsec">
          <div class="sh">
            <span class="dim small shl">Lines, most played first <button type="button" class="info" data-testid="lines-info" aria-label={linesInfo(color, lineReplies)} title={linesInfo(color, lineReplies)}>{@html INFO_SVG}</button></span>
            <span class="shr">
              {#if anyMistake}<button type="button" class="filt" aria-pressed={mistakesOnly} title="Only the lines whose most common reply at your level is a mistake" onclick={() => (mistakesOnly = !mistakesOnly)}>Common mistakes</button>{/if}
              <span class="dim">{fam.lines.length}</span>
            </span>
          </div>
          {#if checking}<div class="dim small chk" data-testid="engine-check">Checking the lines with the engine{checking.total ? `: ${checking.done} of ${checking.total} positions` : '…'}</div>{/if}
          <ul class="lines" data-testid="lines-list">
            {#each listed as { l, i } (l.eco + l.name)}
              {@const s = scheduleOf(l)}
              {@const badge = mistakeBadge(l)}
              {@const st = rowState(s)}
              {@const aka = l.also?.length ? l.also.map((a) => shortName(family.name, a.name)).join(', ') : ''}
              <li>
                <button type="button" class:on={i === selectedIdx} aria-pressed={i === selectedIdx} data-state={s.state}
                  title={rowTitle(l, aka, s)}
                  onclick={() => { cancelLineCheck(); selectedIdx = i }}>
                  <span class="ln"><span class="lnn">{shortName(family.name, l.name)}</span>{#if badge}<span class="badge" data-testid="mistake-badge">{badge}</span>{/if}</span>
                  <span class="lw" class:due={s.state === 'due'}>{#if st}<span class="lws">{st.word}</span>{#if st.when}<span class="ld">{' · '}{st.when}</span>{/if}{/if}</span>
                  <span class="lt">{l.weight !== undefined ? pctText(l.weight) : lineTail(l.uci, l.startFen)}</span>
                </button>
              </li>
            {/each}
          </ul>
          {#if fam.strong?.wanted && !fam.strong.installed && fam.strong.missing.length}
            <div class="strongdl dim small" data-testid="strong-download" title="Some lines stop early: strong players' games run out where your moves come from. Lichess 2000+ games extend them.">
              Some lines stop early.
              {#if strongJob}Downloading Lichess 2000+ games: {formatBytes(strongJob.done)} of {formatBytes(strongJob.total)}{:else}
                <button type="button" class="use" onclick={() => void getStrong()}>Get Lichess 2000+ games ({formatBytes(fam.strong.bytes)})</button>{/if}
              {#if strongError}<span class="err">{strongError}</span>{/if}
            </div>
          {/if}
          {#if changedNote}<div class="dim small chg" data-testid="changed-note">{changedNote}</div>{/if}
        </div>
        <div class="lopts" data-testid="line-options">
          <div class="dim small olh">Line options</div>
          <div class="opts">
            <span class="ol">Mode</span>
            <SegmentedControl label="Mode" fill bind:value={mode} options={MODE_OPTIONS} />
            <span class="ol">Accept</span>
            <SegmentedControl label="Accept" fill bind:value={accept} options={ACCEPT_OPTIONS.map((o) => ({ ...o, disabled: mode === 'learn', title: mode === 'learn' ? 'Learn takes only the line\'s own move' : undefined }))} />
            <span class="ol">Replies</span>
            <SegmentedControl label="Replies" fill value={lineReplies} options={repliesOptions(true)} onchange={(r) => void setReplies(r)} />
            <span class="ol">Start</span>
            <SegmentedControl label="Start" fill value={fromMove1 || mode === 'learn' ? 'move1' : 'start'} options={startOptions} onchange={(v) => (fromMove1 = v === 'move1')} />
          </div>
        </div>
        <div class="tlwrap">
          {#if lineCheck}<div class="dim small chkline" data-testid="line-check" role="status">{checkingWords(lineCheck)}</div>{/if}
          <button type="button" class="tline" data-testid="train-line" disabled={!line || !!lineCheck} onclick={() => { opening = null; openingItem = null; start() }}
            >{lineCheck ? 'Checking…' : mode === 'learn' ? 'Learn this line' : 'Train this line'}{#if line && !lineCheck}<span class="tln">{'\u00a0·\u00a0'}{lineName}</span>{/if}</button
          >
        </div>
      {:else}
        <div class="scroll">
          <!-- OPEN-6 D2 (T3Train): the header says what this is ("Reviewing the Ruy Lopez", "You're on the Berlin Defense · due
               since 30 Nov"; Learning and Testing in the other modes); the Mode / Line / If clean row and the caption over the
               board are gone -->
          <div class="sec sumrow" data-testid="training-header">
            {#if line}
              {@const h = trainHeader(learning ? 'learn' : review || openingItem?.mode === 'review' ? 'review' : 'test', family.name, lineName, scheduleNow)}
              <div class="thd">
                <div class="strong" data-testid={opening && openingItem ? 'opening-training' : undefined}>{h.title}</div>
                <div class="dim">You're on the <span class="nm">{h.name}</span>{#if h.state}<span class="tst">{' · '}{h.state}</span>{/if}</div>
              </div>
            {/if}
            <Button size="sm" onclick={opening ? stopOpening : change}>Change</Button>
          </div>
          {#if oppInfo && yourTurn && oppStep}
            <!-- TRAINER-2 B5, B6 (T2Learn): the opponent's last move at the user's level, the others, the strong players' -->
            <div class="sec rsec" data-testid="learn-reply">
              <div class="dim small">{color === 'white' ? 'Black' : 'White'}'s last move</div>
              <div class="rlead">{oppInfo.lead}</div>
              {#if oppStep.others?.length || (oppStep.strong && oppStep.source !== 'elite')}
                <div class="dim small"
                  >{#if oppStep.others?.length}Also at your level: {#each oppStep.others as o, k (o.uci)}{k ? ' · ' : ''}{stepLabel(learnAt - 1, o.san)}{' '}<span class="pc">{pctText(o.share)}</span>{/each}.{/if}{#if oppStep.strong && oppStep.source !== 'elite'}{oppStep.others?.length ? ' ' : ''}Strong players: {stepLabel(learnAt - 1, oppStep.strong.san)}{' '}<span class="pc">{pctText(oppStep.strong.share)}</span>.{/if}</div
                >
              {/if}
              {#if oppInfo.mistake}<div class="mis">{oppInfo.mistake}</div>{/if}
            </div>
          {/if}
          <div class="sec">
            {#if phase === 'done' && result}
              <div class="res">
                <div class="heading">{result.title}</div>
                <p class="dim">{result.detail}</p>
                {#if result.schedule}<p class="sched" data-testid="run-schedule">{result.schedule}</p>{/if}
              </div>
            {:else}
              {#if feedback}
                <p class="fb {feedback.kind}">
                  {#if feedback.kind === 'ok'}<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="var(--q-good)" /><path d="m7 12.5 3.2 3.2L17 9" fill="none" stroke="var(--q-ink)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" /></svg>{/if}
                  <span class="fbt">{#if feedback.strong}<span class="strong">{feedback.strong}</span>{' '}{/if}{feedback.text}{#if feedback.then}{' '}<span class="strong">{feedback.then}</span>{feedback.tail ?? ''}{/if}</span>
                </p>
              {/if}
              <div class="heading">{yourTurn ? 'Your move' : busy ? (learning ? 'The line is playing…' : 'The book is replying…') : ''}</div>
            {/if}
            <!-- OPEN-6 D2: the moves played so far as Play and Review list them, ending at the opponent's last move; a click
                 looks at that position, → or the last move comes back; a wrong move red with the line's move beside it, a
                 hinted move "hint" -->
            {#if history.length}
              <TrainerMoves rows={moveRows} shown={viewPly ?? history.length} onselect={lookAt} />
            {:else}
              <p class="moves">No moves yet.</p>
            {/if}
          </div>
          {#if yourStep && (yourStep.alts?.length ?? 0) > 0}
            <!-- TRAINER-2 B4 (T2Learn): the user's other good moves, from elite games, engine-checked -->
            <div class="sec asec" data-testid="learn-alternatives">
              <div class="sh"><span class="dim small">Your other good moves here (strong players)</span><span class="small"><span class="strong">{stepLabel(learnAt, yourStep.san)}</span>{' '}<span class="dim">{pctText(yourStep.share)}</span></span></div>
              <ul class="alist">
                {#each yourStep.alts ?? [] as a (a.uci)}
                  <li><span class="strong">{stepLabel(learnAt, a.san)}</span><span class="dim">{pctText(a.share)}</span>{#if yourStep.part === 'line'}<button type="button" class="use big" onclick={() => void useInstead(learnAt, a.uci, true)}>Use this move instead</button>{:else}<span class="dim small">the name's move stands</span>{/if}</li>
                {/each}
              </ul>
            </div>
          {/if}
          {#if learning && fam?.replies}
            <div class="sec opts">
              <span class="ol">Replies</span>
              <SegmentedControl label="Replies" fill value={lineReplies} options={repliesOptions(false)} onchange={(r) => void setReplies(r)} />
            </div>
          {/if}
          {#if learning}
            <dl class="sec score">
              <div><dt>Pass</dt><dd>{pass} of 2</dd></div>
              <div><dt>{pass === 1 ? 'Shown' : 'From memory'}</dt><dd>{pass === 1 ? 'Every move' : `${learnErrors} wrong`}</dd></div>
              <div><dt>Schedule</dt><dd>{stateWord(scheduleNow.state)}</dd></div>
            </dl>
          {:else if opening && openingItem}
            <!-- OPEN-6 D2: the Mode / Line / If clean row is gone (the header says it; the next review shows with the result) -->
          {:else}
            <dl class="sec score">
              <div><dt>This run</dt><dd>{right} of {yourMoves} right</dd></div>
              <div><dt>Hints</dt><dd>{hintsShown}</dd></div>
              <div><dt>Schedule</dt><dd>{stateWord(scheduleNow.state)}</dd></div>
            </dl>
          {/if}
          {#if opening && fam}
            <!-- TRAINER-2 D (T2Train): what comes next; stop after any line -->
            <div class="sec upnext" data-testid="up-next">
              <div class="sh"><span class="dim small">Up next in this opening</span><span class="dim small">then stop, or keep going</span></div>
              {#each upNext as u (u.eco + u.name)}
                {@const p = itemParts(u, fam.lines, family.name, color)}
                <div class="un"><span class="unn"><span class="nm">{p.name}</span>{' '}<span class="dim">· {p.rest}</span></span><span class="dim">{u.mode === 'review' ? 'Review' : 'Learn'}</span></div>
              {:else}
                <div class="dim small">Nothing more: every other line is learned or waiting for its date.</div>
              {/each}
            </div>
          {/if}
          {#if fam?.progress && !line?.startFen}
            <!-- TRAINER-2 C (T2Train): the opening's progress while training -->
            <div class="sec opcov" data-testid="training-progress">
              <div class="dim small">{family.name}</div>
              <div class="tbar"><CoverBar covered={fam.progress.covered} learning={fam.progress.coveredLearning} width="100%" height={6} /></div>
              <div class="dim small">{coverHeadline(fam.progress, fam.level?.installed ?? false)} · {fam.progress.learned} of {fam.progress.lines} learned</div>
            </div>
          {/if}
          {#if review}
            <div class="sec queue" data-testid="review-queue">
              <div class="sh"><span class="strong">Review</span><span class="dim">{review.index + 1} of {review.queue.length}</span></div>
              <ol>
                {#each review.queue as q, i (q.eco + q.name + q.color)}
                  <li class:on={i === review.index} class:done={i < review.index}>
                    <span class="qn" title={q.name}>{shortName(q.family, q.name)}</span><span>{q.color === 'white' ? 'White' : 'Black'}</span><span class="qd">{dueWhen({ state: 'due', dueOn: q.dueOn, intervalDays: q.intervalDays, dueInDays: dueDays(q.dueOn) })}</span>
                  </li>
                {/each}
              </ol>
            </div>
          {/if}
        </div>
        {#if lineCheck}<div class="dim small chkline after" data-testid="line-check" role="status">{checkingWords(lineCheck)}</div>{/if}
        <div class="foot two" class:fit={!!opening}>
          {#if phase === 'done' && opening}
            <Button onclick={stopOpening}>Stop</Button>
            <Button onclick={() => onplayfen(terminalFen)}>Play from here</Button>
            {#if upNext.length}<Button variant="primary" disabled={!!lineCheck} onclick={nextInOpening}>Next line</Button>{:else}<Button variant="primary" onclick={stopOpening}>Done</Button>{/if}
          {:else if phase === 'done' && review}
            <Button onclick={() => onplayfen(terminalFen)}>Play from here</Button>
            {#if review.index + 1 < review.queue.length}
              <Button variant="primary" onclick={onreviewnext}>Next due line</Button>
            {:else}
              <Button variant="primary" onclick={onback}>Review done</Button>
            {/if}
          {:else if phase === 'done' && mode === 'learn'}
            <Button onclick={start}>Learn again</Button>
            <Button disabled={!!lineCheck} onclick={nextLine}>Next line</Button>
            <Button variant="primary" onclick={() => { mode = 'test'; start() }}>Test it now</Button>
          {:else if phase === 'done'}
            <Button onclick={start}>Again</Button>
            <Button disabled={!!lineCheck} onclick={nextLine}>Next line</Button>
            <Button variant="primary" onclick={() => onplayfen(terminalFen)}>Play from here</Button>
          {:else if learning}
            <Button onclick={opening ? stopOpening : change}>Stop</Button>
            <Button onclick={() => onplayfen(chess.fen())}>Play from here</Button>
          {:else}
            {#if opening}<Button onclick={stopOpening}>Stop</Button>{/if}
            <Button kbd="H" disabled={!yourTurn} onclick={() => void hint()}>Hint</Button>
            <Button onclick={() => onplayfen(chess.fen())}>Play from here</Button>
          {/if}
        </div>
      {/if}
    </aside>
  </div>
</div>

<style>
  .trainer {
    display: flex;
    flex-direction: column;
    height: 100%;
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  header {
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-5) 0 var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  .crumb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
  }
  .back {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    background: none;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
  }
  .back:hover {
    color: var(--text);
  }
  .sep {
    color: var(--disabled);
  }
  .title {
    font: var(--body-strong);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .body {
    flex: 1;
    min-height: 0;
    display: flex;
  }
  .left {
    flex: 1;
    min-width: 0;
    display: flex;
    justify-content: center;
    padding: var(--space-8);
  }
  .colw {
    display: flex;
    flex-direction: column;
  }
  .above,
  .below {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    height: 40px;
  }
  .below {
    justify-content: space-between;
  }
  .board {
    flex: none;
  }
  .you {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .av {
    width: 20px;
    height: 20px;
    border-radius: var(--radius-round);          /* UX-2 (30): the avatars' radius (was 10px: the same circle) */
    background: var(--text);
    color: var(--bg);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font: var(--avatar);                         /* UX-2 (31): the token named for it, at the size drawn (600 11px) */
  }
  .prog {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .track {
    width: 120px;
    height: 3px;
    border-radius: var(--radius-round);
    background: var(--border);
    overflow: hidden;
  }
  .track span {
    display: block;
    height: 100%;
    background: var(--text);
  }
  aside {
    flex: 0 0 var(--panel-width);
    min-width: 0;          /* TRAINER-2: a long one-line text (Also known as) never widens the panel */
    max-width: var(--panel-width);
    border-left: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .scroll {
    flex: 1;
    overflow-y: auto;
  }
  .pad {
    padding: var(--space-6);
  }
  .sec {
    padding: var(--space-5) var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  .sh {
    display: flex;
    justify-content: space-between;
    margin-bottom: var(--space-2);
  }
  .strong {
    font-weight: 500;
  }
  .fb .strong {
    color: var(--text);                          /* OPEN-6 D (T3Train): the move, bold, then what it was */
    font-weight: 600;
  }
  .dim {
    color: var(--text-2);
  }
  .small {
    font: var(--secondary);
    margin-top: var(--space-1);
  }
  .lines {
    list-style: none;
    margin: 0 -8px;
    padding: 0;
  }
  .lines button {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    width: 100%;
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto minmax(46px, auto);
    gap: var(--space-3);
    align-items: center;
    padding: var(--space-2) var(--space-3);
    border: 1px solid transparent;
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  .lines button:hover {
    background: var(--surface);
  }
  .lines button.on {
    background: var(--surface);
    border-color: var(--border-strong);
    box-shadow: inset 2px 0 0 var(--yours);     /* OPEN-6 E (P2): the selected row, a 2 px bar on its left edge */
  }
  .ln {
    font-weight: 600;
    overflow: hidden;
    white-space: nowrap;
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .trainop {
    display: flex;
    align-items: center;
    gap: var(--space-4);
    margin-top: var(--space-4);
    min-width: 0;
  }
  .trainop :global(button) {
    flex: none;
  }
  /* OPEN-6 D1 (T3Opening): the panel's parts; only the list scrolls */
  .ohead {
    flex: none;
    padding: var(--space-5) var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  .oname {
    margin: 0;
    font: var(--heading);                        /* UX-2 (30): 15 px (was 16px) */
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  /* UX-2 (28): the colour switch beside the name keeps its width (ui/SegmentedControl) */
  .otop > :global(.seg) {
    flex: none;
  }
  .hrow {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    margin: var(--space-4) 0 var(--space-3);
    min-width: 0;
  }
  .hrow .headline {
    margin: 0;
    font: var(--heading);                        /* UX-2 (30): 15 px (was 16px) */
  }
  /* UX-1 C: a button, so the keyboard reaches what it says (it was a span with a title only) */
  .info {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    display: inline-flex;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--text-3);
    cursor: help;
  }
  .info:hover {
    color: var(--text);                          /* DESIGN-1 C4: as ExploreTab's .i */
  }
  .bar {
    display: flex;
  }
  .lsec {
    flex: 1 1 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding: var(--space-4) var(--space-4) var(--space-3);
    border-bottom: 1px solid var(--border);
  }
  .lsec .sh {
    padding: 0 var(--space-3);
    flex: none;
  }
  .shl {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }
  .lsec .lines {
    flex: 1 1 0;
    min-height: 0;
    overflow-y: auto;
    margin: 0;
    padding-right: var(--space-1);
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  .lsec .strongdl,
  .lsec .chg,
  .lsec .chk {
    flex: none;
    padding: 0 var(--space-3);
  }
  .lopts {
    flex: none;
    padding: var(--space-4) var(--space-6) 0;
  }
  .olh {
    margin: 0 0 var(--space-3);
  }
  .lopts .opts {
    grid-template-columns: 68px minmax(0, 1fr);   /* T3Opening: the controls start 80 px in */
    padding: 0;
  }
  .tlwrap {
    flex: none;
    padding: var(--space-4) var(--space-6) var(--space-5);
  }
  .tline {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0;
    padding: var(--space-3) var(--space-4);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text);
    font: var(--body-strong);
    cursor: pointer;
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .tline:hover:not(:disabled) {
    background: var(--surface);
  }
  .tline:disabled {
    color: var(--disabled-control);
    border-color: var(--border);                 /* DESIGN-1 C4: the shared disabled look's quiet border (ui/Button) */
    cursor: default;
  }
  .tln {
    color: var(--text-2);
    font-weight: 400;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .tlwrap .chkline {
    margin: 0 0 var(--space-3);
  }
  .thd {
    min-width: 0;
  }
  .thd .strong {
    font-weight: 600;                            /* T3Train: "Reviewing the Ruy Lopez" */
  }
  .thd .nm {
    color: var(--text);
    font-weight: 500;
  }
  .tst {
    color: var(--text-3);
  }
  .av.opp {
    background: var(--surface);
    border: 1px solid var(--border-strong);
    box-sizing: border-box;
  }
  .chkline {
    margin-right: auto;
    align-self: center;
  }
  .chkline.after {
    padding: var(--space-3) var(--space-5) 0;
  }
  .desc.in {
    margin: var(--space-2) 0 0;
  }
  /* OPEN-6 D3: opened in full, the description scrolls past six lines, so the options and both buttons stay in view */
  .desc.in :global(.desc-box[data-state='expanded']) {
    max-height: 9em;
    overflow-y: auto;
  }
  .otop {
    display: flex;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .next .nm,
  .un .nm {
    color: var(--text);
    font-weight: 500;
  }
  .tbar {
    display: flex;
    margin: var(--space-3) 0 var(--space-2);
  }
  .foot.fit :global(button) {
    flex: none;
  }
  .foot.fit :global(button:last-child) {
    margin-left: auto;
  }
  .rlead {
    margin: var(--space-1) 0 var(--space-1);
    font-weight: 500;
  }
  .rsec .pc {
    color: var(--text);
  }
  .rsec .mis {
    margin-top: var(--space-2);
    font-weight: 500;
  }
  .asec .alist li {
    grid-template-columns: max-content 48px minmax(0, 1fr);
    border-top: 1px solid var(--divider);
    padding: var(--space-2) 0;
  }
  .asec .alist li:first-child {
    border-top: 0;
  }
  .use.big {
    padding: var(--space-1) var(--space-3);
    font: var(--body);
    justify-self: end;
  }
  .next {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .un {
    display: flex;
    justify-content: space-between;
    gap: var(--space-3);
    padding: var(--space-2) 0;
    border-top: 1px solid var(--divider);
    font: var(--body);
  }
  .unn {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .cnt {
    display: flex;
    justify-content: space-between;
    gap: var(--space-4);
    margin-top: var(--space-1);
  }
  .lnn {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .badge {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
    font-size: 11px;
    font-weight: 400;
  }
  .shr {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .filt {
    transition: color var(--motion-fast) var(--ease), background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    background: none;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    padding: 1px var(--space-2);
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
  }
  .filt[aria-pressed='true'] {
    background: var(--border);
    color: var(--text);
  }
  .filt:hover:not([aria-pressed='true']) {
    color: var(--text);
    background: var(--surface);
  }
  .chk {
    margin: 0 0 var(--space-2);
  }
  .strongdl {
    margin-top: var(--space-3);
    line-height: 1.6;
  }
  .err {
    color: var(--loss);
    margin-left: var(--space-2);
  }
  .use {
    transition: color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    background: none;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    padding: 1px var(--space-2);
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
    white-space: nowrap;
  }
  .use:hover {
    color: var(--text);
    border-color: var(--border-strong);
  }
  .alist {
    list-style: none;
    margin: var(--space-1) 0 0;
    padding: 0;
  }
  .alist li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 48px auto;
    gap: var(--space-3);
    align-items: center;
    padding: var(--space-1) 0;
    font: var(--secondary);
  }
  .lt,
  .lw {
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
  }
  .lw {
    text-align: right;
    color: var(--text-2);
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .lw.due .lws {
    color: var(--yours);                         /* OPEN-6 E (P2): "Due" waits for you */
    font-weight: 600;
  }
  .lt {
    text-align: right;
  }
  .ld {
    color: var(--text-3);
    font-weight: 400;
    font-size: 11px;
  }
  .sched {
    margin: 0 0 var(--space-3);
    color: var(--text-2);
  }
  .queue ol {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .queue li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto 84px;
    gap: var(--space-3);
    padding: var(--space-1) 0;
    color: var(--text-2);
    font: var(--secondary);
  }
  .queue li.on {
    color: var(--text);
    font-weight: 500;
  }
  .queue li.done {
    color: var(--text-3);
  }
  .qn {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .qd {
    text-align: right;
    white-space: nowrap;
  }
  .opts {
    display: grid;
    grid-template-columns: 76px minmax(0, 1fr);
    gap: var(--space-2) var(--space-4);
    align-items: center;
    border-bottom: 0;
  }
  .ol {
    color: var(--text-2);
    font: var(--secondary);
  }
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .foot {
    flex: none;
    padding: var(--space-4) var(--space-6);
    border-top: 1px solid var(--border);
    display: flex;
  }
  .foot :global(button) {
    flex: 1;
  }
  .foot.two {
    gap: var(--space-3);
  }
  .sumrow {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .heading {
    font: var(--heading);
    margin: var(--space-2) 0 var(--space-3);
  }
  .fb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin: 0 0 var(--space-1);
    color: var(--text-2);
  }
  .fb.wrong {
    color: var(--loss);
  }
  .fb.wrong .strong,
  .fb.info .strong {
    color: var(--text);
  }
  .moves {
    margin: 0;
    color: var(--text-2);
    font: var(--secondary);
    line-height: 1.6;
  }
  .score {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin: 0;
  }
  .score dt {
    color: var(--text-3);
    font: var(--secondary);
  }
  .score dd {
    margin: var(--space-1) 0 0;
    font-weight: 500;
  }
  .res p {
    margin: 0 0 var(--space-3);
  }
</style>
