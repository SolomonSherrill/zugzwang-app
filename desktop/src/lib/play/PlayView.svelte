<script lang="ts">
  /**
   * Play, rebuilt (UI-BUILD-2; DESIGN.md "Play: new game", "Play: game in progress", ruling 15).
   * New game: the board between the two player strips (clocks at the right), the panel "New game
   * against Stockfish" with You play, Level (0–20) and the ten time controls grouped by
   * speed, Start the game (↵); UX-2 (46): the words of Play from here's popover, one set for both. In game: breadcrumb "Play / Stockfish, level N" with the time control,
   * Flip (F), the opening with ECO and "casual", a plain move list, Offer a draw, Resign; Review
   * opens when the game ends.
   *
   * An honest game by default: no eval bar, no engine lines, no move icons and no hints during a
   * game. Turning help on is COACH-1's, not built here. The game logic is the old PlayScreen's
   * (sidecar RPCs new_game / user_move / resign / draw / flag, the engine_move and opening
   * events, frontend-owned clocks), unchanged but for the time control now written to the PGN and,
   * UI-BUILD-3 F, each move's clock: the user's sent with the move, the engine's measured by the
   * sidecar and shown as it reports it.
   */
  import { onDestroy, onMount, tick } from 'svelte'
  import { Chess, type Square } from 'chess.js'
  import type { Key } from 'chessground/types'
  import Board from '../Board.svelte'
  import { asResult } from '../board/gameEnd'
  import { endSound, holdSound, moveSound, playSound } from '../sound/events'
  import { ThreatSearch } from '../board/threat.svelte'
  import PlayMoveList from './PlayMoveList.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import { whichShortcut } from '../shell/shortcuts'
  import type { PromotionPiece } from '../board/promotion'
  import Button from '../ui/Button.svelte'
  import Kbd from '../ui/Kbd.svelte'
  import PlayerStrip from '../ui/PlayerStrip.svelte'
  import { CapturedLine, stripOf } from '../board/captured'
  import EmptyState from '../ui/EmptyState.svelte'
  import { api, sidecar, type Color, type GameEndInfo, type EngineMoveEvent, type ReadyEvent, type NewGameResult, type SparEngine, type SparLevel } from '../api'
  import { cancelDownload, ensureModel, jobLine, maia } from '../maia/maiaState.svelte'
  import {
    HUMANLIKE_SENTENCE, HUMAN_STRENGTHS, RATING_MAX, RATING_MIN, SPAR_COLORS, SPAR_SAVED, fallbackLine, humanlikeStrengthLine, momentRows,
    ratingText, readHumanPrefs, sparSub, tcValue, type SparColor, type SparConfig,
  } from '../spar/sparModel'
  import { refreshMaia, firstGameLine } from '../maia/maiaState.svelte'
  import type { SparSetup, StrengthOption } from '../api'
  import { accounts } from '../settings.svelte'
  import { commandMenu, registerCommands, type Command } from '../shell/commands.svelte'
  import { playState } from './playState.svelte'
  import FriendSetup from './FriendSetup.svelte'
  import { SHOW_FRIENDS } from '../build'
  import { friendsState } from '../friends/friendsState.svelte'
  import {
    LEVEL_MAX, PLAY_TIME_CONTROLS, TC_GROUPS, clockAfterMove, clockText, crumbTitle, engineClockAfter, engineStrip, moveRows, openingSub,
    readPrefs, resultSentence, tcLabel, tcPgn, writePrefs, youStrip,
  } from './playModel'

  // 'preparing': a Spar or Humanlike game waits for the humanlike model (the first game's download)
  type Phase = 'boot' | 'noengine' | 'setup' | 'preparing' | 'playing' | 'thinking' | 'over' | 'error'
  const PREFS_KEY = 'zugzwang-play-prefs'
  const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
  const NO_DESTS = new Map<Key, Key[]>()
  const SIDES: Color[] = ['white', 'black']

  interface Props {
    /** the game is saved: open its review (at its last move) */
    onreview: (gameId: number, lastPly: number) => void
    onsettings: () => void
    /** true while the Play route is visible: gates the keys and Review opening by itself */
    active?: boolean
    /** FRIENDS-2: the Friends screen (Play's "A friend" with no friends yet) */
    onfriends?: () => void
  }
  let { onreview, onsettings, active = false, onfriends }: Props = $props()
  // FRIENDS-2 D (MinimalPlaySetup-friend.html): against Stockfish or a friend, once signed in to Friends; COACH-3 E
  // (C3Play): or the Humanlike opponent (Maia), always
  const HUMAN_KEY = 'zugzwang-humanlike-prefs'
  const humanSaved = readHumanPrefs(globalThis.localStorage?.getItem(HUMAN_KEY) ?? null)
  let against = $state<'stockfish' | 'humanlike' | 'friend'>(humanSaved.opponent)
  const friendsOn = $derived(SHOW_FRIENDS && !!friendsState.status?.signedIn)
  const vsFriend = $derived(friendsOn && against === 'friend')
  const vsHuman = $derived(against === 'humanlike')
  let humanColor = $state<SparColor>(humanSaved.color)
  let humanOption = $state<StrengthOption>(humanSaved.option)
  let humanRating = $state<number>(humanSaved.rating ?? 1500)
  let humanSetup = $state<SparSetup | null>(null)
  let humanRatingTouched = humanSaved.rating != null
  // the panel's level and starts (his rating shows in his strip before the game too, with either opponent)
  $effect(() => {
    if (vsFriend || phase !== 'setup') return
    const tc = tcPgn(PLAY_TIME_CONTROLS[tcIndex])
    api
      .sparSetup('humanlike', tc)
      .then((s) => {
        humanSetup = s
        // Set a rating starts at where Equal would (Maia's label), until the user moves it
        if (!humanRatingTouched) humanRating = s.plans.equal.label
      })
      .catch(() => (humanSetup = null))
  })
  $effect(() => {
    if (vsHuman) void refreshMaia()
  })
  // where the choice is made (C): on a Mac that cannot run the model, or with it off, Stockfish plays Humanlike's games
  const humanFallback = $derived(
    maia.status && (!maia.status.enabled || !maia.status.available)
      ? fallbackLine({
          engine: 'stockfish',
          model: null,
          reason: maia.status.enabled ? (maia.status.reason ?? 'The humanlike model cannot run on this computer.') : 'The humanlike model is off in this build.',
        }, (humanOption !== 'rating' ? humanSetup?.plans[humanOption]?.target : null) ?? null, 'Humanlike')   // a set rating: no claim
      : null,
  )
  function saveHuman() {
    globalThis.localStorage?.setItem(
      HUMAN_KEY,
      JSON.stringify({ opponent: against === 'friend' ? 'stockfish' : against, color: humanColor, option: humanOption, rating: humanRatingTouched ? humanRating : null }),
    )
  }
  /** C3Play's Start the game against Humanlike: the model first (the first game downloads it), then the game. */
  function startHuman() {
    if (phase !== 'setup') return
    saveHuman()
    void startSpar({
      opponent: 'humanlike',
      color: humanColor,
      tc: tcIndex,
      option: humanOption,
      aim: 'all',
      aimTitle: null,
      rating: humanOption === 'rating' ? humanRating : undefined,
    })
  }
  /** choose against whom, from outside (a friend's "Challenge" elsewhere lands here with a friend) */
  export function chooseFriend() {
    against = 'friend'
  }

  const chess = new Chess()
  let board: Board | undefined = $state()

  // ── setup (persisted under the old screen's key) ───────────────────────────
  const saved = readPrefs(globalThis.localStorage?.getItem(PREFS_KEY) ?? null)
  let color = $state<Color>(saved.color)
  let level = $state(saved.level)
  let tcIndex = $state(saved.tc)
  function savePrefs() {
    globalThis.localStorage?.setItem(PREFS_KEY, writePrefs({ color, level, tc: tcIndex }))
  }

  // ── game state ─────────────────────────────────────────────────────────────
  let phase = $state<Phase>('boot')
  let fen = $state(START_FEN)
  let startFen = $state(START_FEN)
  let lastMove = $state<[Key, Key] | null>(null)
  let dests = $state<Map<Key, Key[]>>(new Map())
  let check = $state(false)
  let sans = $state<string[]>([])
  let positions = $state<string[]>([START_FEN]) // fen after each ply; [0] = start
  let moveSquares = $state<[Key, Key][]>([])
  let viewPly = $state<number | null>(null) // null = following live play
  let opening = $state<{ eco: string; name: string } | null>(null)
  let fromFen = $state(false)
  let endInfo = $state<GameEndInfo | null>(null)
  let errorText = $state('')
  let errorKind = $state<'start' | 'engine'>('engine')
  let confirmAction = $state<'resign' | 'draw' | null>(null)
  // a declined draw offer's message (COACH.md ruling 8), shown until the next move
  let drawNote = $state<string | null>(null)
  let confirmTimer: ReturnType<typeof setTimeout> | undefined
  let flipped = $state(false)
  let lostAt = $state<number | null>(null)

  // fixed per game: what the strips, breadcrumb and board orientation read once it starts
  let gameColor = $state<Color>(saved.color)
  let gameLevel = $state(saved.level)
  let gameTc = $state(saved.tc)

  const inGame = $derived(phase === 'playing' || phase === 'thinking')
  const started = $derived(inGame || phase === 'over')
  // the board, strips and breadcrumb keep the game's own state once one has started, and
  // through an engine failure in it
  const hasGame = $derived(started || (phase === 'error' && errorKind === 'engine'))
  $effect(() => {
    playState.inGame = inGame
    holdSound(inGame) // FIX-1 F8: the sound output stays open between moves while the game is on
  })

  const you = $derived<Color>(hasGame ? gameColor : color)
  const engineSide = $derived<Color>(you === 'white' ? 'black' : 'white')
  const orientation = $derived<Color>(flipped ? engineSide : you)
  const top = $derived<Color>(orientation === 'white' ? 'black' : 'white')
  const bottom = $derived<Color>(orientation)

  // ── clocks (frontend-owned, as before) ──────────────────────────────────────
  let clocks = $state({ white: 0, black: 0 })
  let running = $state<Color | null>(null)
  let incrementMs = 0
  let lastTick = 0
  let ticker: ReturnType<typeof setInterval> | undefined
  let flagInFlight = false

  const setupTc = $derived(PLAY_TIME_CONTROLS[tcIndex])
  function clockFor(side: Color): string {
    return hasGame ? clockText(clocks[side], prefs.tenths) : clockText(setupTc.initialS * 1000, prefs.tenths)
  }

  function clockTick() {
    if (!running || flagInFlight) return
    const now = performance.now()
    clocks[running] = Math.max(0, clocks[running] - (now - lastTick))
    lastTick = now
    if (clocks[running] <= 0) void onFlag(running)
  }
  /** Charge the running clock the time since the last tick, so a move stops it to the ms rather
   *  than to the 100 ms tick (the clock it leaves is saved with the move, UI-BUILD-3 F). */
  function settleClock() {
    if (!running) return
    const now = performance.now()
    clocks[running] = Math.max(0, clocks[running] - (now - lastTick))
    lastTick = now
  }
  function switchClock(justMoved: Color | null, next: Color | null) {
    settleClock()
    if (justMoved) clocks[justMoved] += incrementMs
    running = next
    lastTick = performance.now()
  }
  async function onFlag(loser: Color) {
    flagInFlight = true
    running = null
    try {
      finishGame((await api.flag(loser)).end)
    } catch (e) {
      fail(e)
    } finally {
      flagInFlight = false
    }
  }

  // ── reviewing an earlier move vs following live ─────────────────────────────
  const isLive = $derived(viewPly === null || viewPly >= sans.length)
  const viewFen = $derived(isLive ? fen : (positions[viewPly!] ?? fen))
  const viewLastMove = $derived<[Key, Key] | null>(isLive ? lastMove : viewPly! > 0 ? (moveSquares[viewPly! - 1] ?? null) : null)
  const viewTurn = $derived<Color>(viewFen.split(' ')[1] === 'w' ? 'white' : 'black')
  const viewCheck = $derived(isLive ? check : new Chess(viewFen).inCheck())
  // the player's colour while thinking too: chessground premoves need it (turnColor is the engine's)
  const movable = $derived<Color | null>(inGame && isLive ? gameColor : null)
  const currentPly = $derived(viewPly === null ? sans.length : viewPly) // positions index shown
  const rows = $derived(moveRows(sans, startFen))

  function computeDests(): Map<Key, Key[]> {
    const map = new Map<Key, Key[]>()
    for (const m of chess.moves({ verbose: true })) {
      const arr = map.get(m.from as Key) ?? []
      arr.push(m.to as Key)
      map.set(m.from as Key, arr)
    }
    return map
  }
  function syncFromFen(newFen: string) {
    chess.load(newFen)
    fen = newFen
    check = chess.inCheck()
    dests = phase === 'playing' ? computeDests() : new Map()
  }

  // ── lifecycle ──────────────────────────────────────────────────────────────
  /** Start a game from a position (FEN analysis and the trainer's "Play from here"). */
  export function startFromFen(f: string) {
    void startGame(f)
  }

  async function startGame(fenOverride?: string) {
    if (phase === 'boot' || phase === 'noengine' || phase === 'preparing' || inGame) return
    savePrefs()
    const tc = PLAY_TIME_CONTROLS[tcIndex]
    try {
      const res = await api.newGame(color, level, fenOverride, tcPgn(tc))
      opp = null
      begin(res, color, tcIndex, !!fenOverride)
      // COACH-3 E: his rating in his strip against Stockfish too (the time control's, as Humanlike's strip reads it)
      myLevel = null
      const asked = tcPgn(tc)
      api
        .sparSetup('humanlike', asked)
        .then((s) => {
          if (!opp && hasGame && tcPgn(PLAY_TIME_CONTROLS[gameTc]) === asked) myLevel = s.level
        })
        .catch(() => {})
    } catch (e) {
      errorKind = 'start'
      fail(e)
    }
  }

  // ── COACH-3 D/E: a game against Spar's coach or the Humanlike opponent ───────────────────────────────────────────
  interface OppGame {
    cfg: SparConfig
    strip: string
    engine: SparEngine & { target?: number | null }
    you: SparLevel
  }
  let opp = $state<OppGame | null>(null)
  let myLevel = $state<SparLevel | null>(null)
  const isCoach = $derived(opp?.cfg.opponent === 'coach')
  $effect(() => {
    playState.spar = isCoach || (phase === 'preparing' && preparingCoach)
  })
  let preparingCoach = $state(false)
  /** Play the coach (Spar, from the Coach page) or the Humanlike opponent: the model first (downloaded by the first
   *  game; Stockfish plays, saying why, when it cannot be had), then the game. */
  export async function startSpar(cfg: SparConfig) {
    if (phase === 'boot' || phase === 'noengine' || phase === 'preparing' || inGame) return
    if (phase === 'over' || phase === 'error') newGame()
    preparingCoach = cfg.opponent === 'coach'
    phase = 'preparing'
    const got = await ensureModel()
    if (phase !== 'preparing') return
    try {
      const res = await api.sparNewGame({
        opponent: cfg.opponent,
        color: cfg.color,
        timeControl: tcValue(cfg.tc),
        option: cfg.option,
        aim: cfg.aim,
        rating: cfg.rating,
        fallbackReason: got.ok ? null : got.reason,
      })
      opp = { cfg, strip: res.opponent.strip, engine: res.opponent, you: res.you }
      phase = 'setup'
      begin(res, res.color, cfg.tc, false)
    } catch (e) {
      phase = 'setup'
      errorKind = 'start'
      fail(e)
    }
  }

  /** A game the sidecar has started: the board, clocks and moves from its first position. */
  function begin(res: NewGameResult, c: Color, tcI: number, fromPosition: boolean) {
    const tc = PLAY_TIME_CONTROLS[tcI]
    lostAt = null
      gameColor = c
      gameLevel = level
      gameTc = tcI
      flipped = false
      opening = null
      fromFen = fromPosition
      endInfo = null
      sans = []
      lastMove = null
      confirmAction = null
      incrementMs = tc.incrementS * 1000
      clocks = { white: tc.initialS * 1000, black: tc.initialS * 1000 }
      running = null
      phase = res.engineToMove ? 'thinking' : 'playing'
      startFen = res.fen
      syncFromFen(res.fen)
      positions = [res.fen]
      moveSquares = []
      viewPly = null
      switchClock(null, res.fen.split(' ')[1] === 'b' ? 'black' : 'white')
      lowTimeSaid = false
      playSound('start')
  }

  // D1: the low-time warning: one sound when your clock falls under the threshold (Settings → Board and play)
  let lowTimeSaid = false
  $effect(() => {
    const left = clocks[gameColor]
    if (!inGame || !prefs.lowTime || lowTimeSaid) return
    if (left > 0 && left <= prefs.lowTimeSeconds * 1000) {
      lowTimeSaid = true
      playSound('lowtime')
    }
  })
  function finishGame(end: GameEndInfo) {
    playSound(endSound(end.result, gameColor))
    endInfo = end
    phase = 'over'
    running = null
    dests = new Map()
    confirmAction = null
    board?.cancelPremove()
    // Review opens when the game ends (ruling 15), if Play is on screen; a game that ends
    // while you look elsewhere waits here with its result. A Spar game shows its end first (C3Over).
    if (active && !isCoach) openReview()
  }
  function openReview() {
    if (!endInfo) return
    const id = endInfo.gameId
    const last = Math.max(0, sans.length - 1)
    newGame()
    onreview(id, last)
  }
  /** C7: a rematch against Stockfish, colours swapped, the same level and time control. */
  function rematch() {
    if (phase !== 'over') return
    if (opp) {
      const cfg = { ...opp.cfg, color: gameColor === 'white' ? ('black' as const) : ('white' as const) }
      newGame()
      void startSpar(cfg)
      return
    }
    color = gameColor === 'white' ? 'black' : 'white'
    level = gameLevel
    tcIndex = gameTc
    newGame()
    void startGame()
  }
  /** C6: Play from here: a game against Stockfish from `f`, the side and level chosen (Review, Analyse a position). */
  export function startFrom(f: string, side: Color, lvl: number, tc?: string | null) {
    color = side
    level = lvl
    if (tc) {
      const i = PLAY_TIME_CONTROLS.findIndex((t) => tcPgn(t) === tc)
      if (i >= 0) tcIndex = i
    }
    if (phase === 'over') newGame()
    void startGame(f === START_FEN ? undefined : f)
  }
  /** Back to the new-game panel: the board returns to the start. */
  /** C3Over's Play again: the same settings (a random colour drawn again) */
  function playAgain() {
    if (phase !== 'over' || !opp) return
    const cfg = opp.cfg
    newGame()
    void startSpar(cfg)
  }
  function newGame() {
    phase = 'setup'
    opp = null
    drawNote = null
    endInfo = null
    errorText = ''
    sans = []
    positions = [START_FEN]
    moveSquares = []
    viewPly = null
    lastMove = null
    opening = null
    startFen = START_FEN
    flipped = false
    chess.load(START_FEN)
    fen = START_FEN
    check = false
    dests = new Map()
  }
  function fail(e: unknown) {
    errorText = e instanceof Error ? e.message : String(e)
    phase = 'error'
    running = null
  }

  // A restart of the backend loses an unfinished game (it lives in the sidecar until it ends).
  let wasPlayingAtRestart = false
  async function resyncAfterRestart() {
    const state = await api.getState().catch(() => null)
    if (state?.active) return
    lostAt = sans.length
    running = null
    board?.cancelPremove()
    newGame()
  }

  // ── moves ──────────────────────────────────────────────────────────────────
  // A promotion arrives with its piece: the board's picker asks first (UI-BUILD-4 D). The
  // clocks keep running while it is open.
  function onUserMove(orig: Key, dest: Key, promo?: PromotionPiece) {
    void submitMove(orig, dest, promo)
  }
  async function submitMove(orig: Key, dest: Key, promo: string | undefined) {
    const prevFen = fen
    let mv
    try {
      mv = chess.move({ from: orig, to: dest, promotion: promo as 'q' | 'n' | 'r' | 'b' | undefined })
    } catch {
      board?.sync()
      return
    }
    fen = chess.fen()
    check = chess.inCheck()
    lastMove = [orig, dest]
    playSound(moveSound(mv.san))
    sans = [...sans, mv.san]
    positions = [...positions, fen]
    moveSquares = [...moveSquares, [orig, dest]]
    viewPly = null
    dests = new Map()
    phase = 'thinking'
    switchClock(null, engineSide)
    // the clock this move leaves (increment included), saved as its [%clk] (UI-BUILD-3 F)
    const clockMs = clockAfterMove(clocks[gameColor], incrementMs)
    try {
      const res = await api.userMove(orig + dest + (promo ?? ''), clockMs)
      if (!res.ok) {
        phase = 'playing'
        sans = sans.slice(0, -1)
        positions = positions.slice(0, -1)
        moveSquares = moveSquares.slice(0, -1)
        syncFromFen(prevFen)
        switchClock(null, gameColor)
        return
      }
      clocks[gameColor] += incrementMs
      if (res.end) finishGame(res.end)
    } catch (e) {
      fail(e)
    }
  }
  async function onEngineMove(d: EngineMoveEvent) {
    if (!inGame) return
    drawNote = null
    lastMove = [d.uci.slice(0, 2) as Key, d.uci.slice(2, 4) as Key]
    playSound(moveSound(d.san))
    sans = [...sans, d.san]
    positions = [...positions, d.fen]
    moveSquares = [...moveSquares, [lastMove[0], lastMove[1]]]
    const wasLive = isLive
    if (d.end) {
      syncFromFen(d.fen)
      finishGame(d.end)
      return
    }
    phase = 'playing'
    syncFromFen(d.fen)
    switchClock(engineSide, gameColor)
    // the sidecar measured the engine's move and saved this clock with it (UI-BUILD-3 F)
    clocks[engineSide] = engineClockAfter(d.clockMs, clocks[engineSide])
    await tick()
    if (wasLive) board?.playPremove()
  }

  // ── resign / offer a draw: a second click within 3 s confirms ───────────────
  function requestAction(action: 'resign' | 'draw') {
    if (!inGame) return
    // D1: "Confirm resigning and draw offers" off: one click acts
    if (confirmAction === action || !prefs.confirmResign) {
      confirmAction = null
      clearTimeout(confirmTimer)
      void (action === 'resign' ? doEnd(api.resign) : offerDraw())
      return
    }
    confirmAction = action
    clearTimeout(confirmTimer)
    confirmTimer = setTimeout(() => (confirmAction = null), 3000)
  }
  async function offerDraw() {
    try {
      const res = await api.draw()
      if (res.end) finishGame(res.end)
      else drawNote = res.declined ?? null
    } catch (e) {
      fail(e)
    }
  }
  async function doEnd(call: () => Promise<{ end: GameEndInfo }>) {
    try {
      finishGame((await call()).end)
    } catch (e) {
      fail(e)
    }
  }

  // ── keys and ⌘K ───────────────────────────────────────────────────────────
  function flip() {
    flipped = !flipped
  }
  function selectPly(p: number) {
    // p: positions index (moves played); the last one is live
    viewPly = p >= sans.length ? null : p
  }
  function onKey(e: KeyboardEvent) {
    if (!active || commandMenu.open || e.defaultPrevented) return   // B6: once per key press
    const t = e.target as HTMLElement | null
    if (t && (t.tagName === 'TEXTAREA' || t.isContentEditable || (t.tagName === 'INPUT' && (t as HTMLInputElement).type !== 'range'))) return
    if (e.metaKey || e.ctrlKey || e.altKey) return
    const sc = whichShortcut(['play.flip', 'play.threat', 'play.focus', 'play.start-game', 'play.back', 'play.forward', 'play.start', 'play.end'] as const, e)
    if (e.key === 'Escape' && prefs.focusMode && started) {
      setPref('focusMode', false)
    } else if (sc === 'play.flip') {
      flip()
    } else if (sc === 'play.focus' && started) {
      setPref('focusMode', !prefs.focusMode)
    } else if (sc === 'play.threat' && inGame && !vsFriend && !isCoach) {
      threat.toggle()
    } else if (sc === 'play.start-game') {
      // ↵ is the panel's primary action; a focused button other than a choice keeps its own
      if (t && (t.tagName === 'A' || (t.tagName === 'BUTTON' && t.getAttribute('role') !== 'radio'))) return
      if (phase === 'setup' && vsHuman) startHuman()
      else if (phase === 'setup' && !vsFriend) void startGame()
      else if (phase === 'setup') return
      else if (phase === 'over') openReview()
      else return
    } else if ((sc === 'play.back' || sc === 'play.forward' || sc === 'play.start' || sc === 'play.end') && started && t?.getAttribute('role') !== 'radio') {
      // C3: ←/→, Home/End through the game; off the live position the board is view-only
      if (t?.tagName === 'INPUT') return
      const total = sans.length
      if (!total) return
      const cur = viewPly === null ? total : viewPly
      selectPly(sc === 'play.back' ? Math.max(0, cur - 1) : sc === 'play.forward' ? Math.min(total, cur + 1) : sc === 'play.start' ? 0 : total)
    } else return
    e.preventDefault()
  }
  function provide(): Command[] {
    if (!active) return []
    const out: Command[] = []
    if (phase === 'setup' && !vsFriend)
      out.push({ id: 'play-start', group: 'Actions', label: 'Start the game', kbd: '↵', run: () => (vsHuman ? startHuman() : void startGame()) })
    if (inGame) {
      out.push({ id: 'play-draw', group: 'Actions', label: 'Offer a draw', run: () => requestAction('draw') })
      out.push({ id: 'play-resign', group: 'Actions', label: 'Resign', run: () => requestAction('resign') })
    }
    if (phase === 'over') out.push({ id: 'play-review', group: 'Actions', label: isCoach ? 'Open the report' : 'Review the game', kbd: '↵', run: openReview })
    if (phase === 'over' && isCoach) out.push({ id: 'play-again', group: 'Actions', label: 'Play again', run: playAgain })
    out.push({ id: 'play-flip', group: 'Actions', label: 'Flip the board', kbd: 'F', run: flip })
    return out
  }

  // ── radiogroups: arrow keys move the choice ───────────────────────────────
  function radioKeys(e: KeyboardEvent, values: number[], current: number, set: (v: number) => void) {
    const i = values.indexOf(current)
    let next: number | null = null
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = values[(i + 1) % values.length]
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = values[(i + values.length - 1) % values.length]
    if (next === null) return
    e.preventDefault()
    e.stopPropagation()
    set(next)
    ;(e.currentTarget as HTMLElement).closest('[role=radiogroup]')?.querySelector<HTMLElement>('[data-v="' + next + '"]')?.focus()
  }
  const TC_ORDER = TC_GROUPS.flatMap((g) => g.indexes)

  // ── the board fills its column ────────────────────────────────────────────
  let section: HTMLElement | undefined = $state()
  let boardPx = $state(560)

  let unregister: (() => void) | null = null
  let unsubscribe: (() => void) | null = null
  const onReady = (d: Record<string, unknown>) => {
    const r = d as unknown as ReadyEvent
    if (r.ok) {
      if (phase === 'boot' || phase === 'noengine') phase = 'setup'
    } else if (!started) phase = 'noengine'
  }
  const onEngineMoveEvt = (d: Record<string, unknown>) => void onEngineMove(d as unknown as EngineMoveEvent)
  const onOpening = (d: Record<string, unknown>) => {
    if (started) opening = { eco: String(d.eco), name: String(d.name) }
  }
  const onEngineError = (d: Record<string, unknown>) => {
    if (!inGame) return
    errorKind = 'engine'
    fail(String(d.message ?? 'unknown error'))
  }

  onMount(() => {
    const ro = new ResizeObserver(() => {
      if (!section) return
      const r = section.getBoundingClientRect()
      // the smaller of the column's width and the height left (fifth rulings, 2): no 744 px cap
      // a multiple of 8: chessground draws whole-pixel squares, so the strips, bar and
      // navigator line up with the board drawn (UI-BUILD-4 C)
      // C2: the board grows with the window, up to 900 px (R9PlayFull at 1920 x 1080)
      boardPx = Math.min(900, Math.max(240, Math.floor((Math.min(r.width - 56, r.height - 44 - 88)) / 8) * 8))
    })
    if (section) ro.observe(section)
    let asked = false
    unsubscribe = sidecar.onStatus((s) => {
      if (s === 'restarting') wasPlayingAtRestart = inGame
      else if (s === 'up') {
        if (wasPlayingAtRestart) {
          wasPlayingAtRestart = false
          void resyncAfterRestart()
        }
        // The ready event can come before this screen subscribes (the harness starts the
        // sidecar first); ask once as well, and let a later ready win.
        if (!asked) {
          asked = true
          api
            .engineStatus()
            .then((st) => {
              if (phase === 'boot') phase = st.ok ? 'setup' : 'noengine'
            })
            .catch(() => {})
        }
      }
    })
    sidecar.on('ready', onReady)
    sidecar.on('engine_move', onEngineMoveEvt)
    sidecar.on('opening', onOpening)
    sidecar.on('engine_error', onEngineError)
    unregister = registerCommands('play', provide)
    detachThreat = threat.attach()
    ticker = setInterval(clockTick, 100)
    return () => ro.disconnect()
  })
  const threat = new ThreatSearch()
  let detachThreat: (() => void) | null = null
  onDestroy(() => {
    detachThreat?.()
    clearInterval(ticker)
    clearTimeout(confirmTimer)
    sidecar.off('ready', onReady)
    sidecar.off('engine_move', onEngineMoveEvt)
    sidecar.off('opening', onOpening)
    sidecar.off('engine_error', onEngineError)
    unsubscribe?.()
    unregister?.()
    playState.inGame = false
    holdSound(false)
  })

  const strips = $derived.by(() => {
    const oppClock = opp && hasGame ? (isCoach ? "The coach's" : "Humanlike's") : null
    // C3Play: with Humanlike chosen, its strip before the game too ("Humanlike ≈1200"; a set rating is Maia's setting)
    const humanStrip =
      humanOption === 'rating'
        ? `Humanlike · Maia ${humanRating}`
        : humanSetup?.plans[humanOption]?.shown != null
          ? `Humanlike ≈${humanSetup.plans[humanOption].shown}`
          : 'Humanlike'
    // C3Over, C3Play: the name, then its strength muted ("Coach" "≈1200", "Humanlike" "· Maia 1500")
    const named = (s: string) => {
      const n = s.startsWith('Coach') ? 'Coach' : s.startsWith('Humanlike') ? 'Humanlike' : s
      return { name: n, rating: s.slice(n.length).trim() || null, bare: true }
    }
    const engine: { name: string; rating: string | number | null; bare?: boolean } =
      opp && hasGame ? named(opp.strip) : !hasGame && vsHuman ? named(humanStrip) : engineStrip(hasGame ? gameLevel : level)
    const me = youStrip(accounts)
    // COACH-3: the user's rating in his strip against the coach or Humanlike (Stockfish games keep none)
    const myRating = hasGame ? (opp ? ratingText(opp.you) : ratingText(myLevel)) : vsFriend ? null : ratingText(humanSetup?.level ?? null)
    // D1 Zen mode: no ratings or names while you play
    const zen = prefs.zen && inGame
    const strip = (side: Color) =>
      side === engineSide
        ? { name: zen ? 'Opponent' : engine.name, rating: zen ? null : engine.rating, bare: engine.bare ?? false, you: false, engine: true, note: null, clockOf: oppClock }
        : { name: zen ? 'You' : me.name, rating: zen ? null : myRating, bare: !!opp || (!hasGame && vsHuman), you: me.you, engine: false, note: phase === 'playing' ? 'Your move' : null, clockOf: null }
    return { top: strip(top), bottom: strip(bottom) }
  })
  // BOARD-2 C2: captured pieces and the lead from the moves played, following the board shown (arrow keys); hidden with
  // the names in Zen mode
  const capLine = new CapturedLine()
  const capSeries = $derived(capLine.update(startFen, sans))
  const caps = $derived(prefs.zen && inGame ? null : (capSeries[currentPly] ?? capSeries[capSeries.length - 1] ?? null))
  const openingTitle = $derived(opening?.name ?? (fromFen ? 'From a set position' : 'Starting position'))
</script>

<svelte:window onkeydown={onKey} />

<div class="play">
  <header>
    {#if hasGame}
      <div class="crumb">
        <span class="back">{isCoach ? 'Coach' : 'Play'}</span>
        <span class="sep" aria-hidden="true">/</span>
        <span class="title">{isCoach ? 'Spar' : opp ? opp.strip : crumbTitle(gameLevel)}</span>
        <span class="ctc">{tcLabel(PLAY_TIME_CONTROLS[gameTc])}</span>
      </div>
    {:else}
      <h1>Play</h1>
    {/if}
    <span class="hbtns">
      {#if inGame && !vsFriend && !isCoach}
        <Button kbd="X" pressed={threat.on} onclick={() => threat.toggle()}>Show threat</Button>
      {/if}
      {#if started}
        <Button kbd="Z" pressed={prefs.focusMode} onclick={() => setPref('focusMode', !prefs.focusMode)}>Focus</Button>
      {/if}
      <Button kbd="F" onclick={flip}>Flip</Button>
    </span>
  </header>

  <div class="body">
    <section class="board-col" aria-label="Board" bind:this={section}>
      <div class="col" style:width="{boardPx}px">
        <PlayerStrip
          size="lg"
          name={strips.top.name}
          rating={strips.top.rating}
          you={strips.top.you}
          engine={strips.top.engine}
          note={strips.top.note}
          clockOf={strips.top.clockOf}
          bare={strips.top.bare}
          clock={clockFor(top)}
          active={running === top}
          captured={caps ? stripOf(caps, top) : null}
        />
        <div class="board" style:width="{boardPx}px" style:height="{boardPx}px">
          <Board
            bind:this={board}
            fen={viewFen}
            lastMove={viewLastMove}
            turnColor={viewTurn}
            movableColor={movable}
            dests={movable ? dests : NO_DESTS}
            check={viewCheck}
            {orientation}
            premovable={inGame && isLive}
            marks={inGame && !vsFriend && !isCoach ? threat.marks(viewFen) : []}
            onpremovecancel={() => playSound('illegal')}
            gameOver={phase === 'over' && endInfo && isLive && asResult(endInfo.result) ? { result: asResult(endInfo.result)!, termination: endInfo.termination } : null}
            onmove={onUserMove}
          />
        </div>
        <PlayerStrip
          size="lg"
          name={strips.bottom.name}
          rating={strips.bottom.rating}
          you={strips.bottom.you}
          engine={strips.bottom.engine}
          note={strips.bottom.note}
          clockOf={strips.bottom.clockOf}
          bare={strips.bottom.bare}
          clock={clockFor(bottom)}
          active={running === bottom}
          captured={caps ? stripOf(caps, bottom) : null}
        />
      </div>
    </section>

    {#if (started || phase === 'error') && !(prefs.focusMode && started)}
      <aside aria-label="Game">
        {#if phase === 'error'}
          <div class="pad">
            {#if errorKind === 'start'}
              <EmptyState tone="error" sentence="The game could not start." sub={errorText} action={{ label: 'Back to a new game', run: newGame }} />
            {:else}
              <EmptyState
                tone="error"
                sentence="The engine stopped, so this game ended unsaved."
                sub={errorText}
                action={{ label: 'New game', run: newGame, primary: true }}
              />
            {/if}
          </div>
        {:else}
          <div class="opening">
            <div class="oname">{openingTitle}</div>
            <div class="osub">{isCoach ? sparSub(opening?.eco ?? null, opp?.cfg.aimTitle ?? null) : openingSub(opening?.eco ?? null)}</div>
          </div>
          <PlayMoveList {rows} shown={currentPly} onselect={selectPly} />
          <div class="foot">
            {#if phase === 'over' && endInfo && isCoach}
              <p class="result" role="status">{resultSentence(endInfo, gameColor)}</p>
              {#if endInfo.spar?.summary}
                <div class="sparbox" data-testid="spar-end">
                  <p class="sum">{endInfo.spar.summary}</p>
                  {#if endInfo.spar.blunders}<p class="blunders" data-testid="spar-blunders" title={(endInfo.spar.blunderMoves ?? []).map((b) => b.label).join(', ')}>{endInfo.spar.blunders}</p>{/if}
                  {#if endInfo.spar.moments?.length}
                    <ul aria-label="The coach's moments">
                      {#each momentRows(endInfo.spar.moments) as r (r.key)}
                        <li><span class="mv">{r.move}</span><span class="what" title={r.what}>{r.what}</span><span class="out" class:missed={!r.caught}>{r.outcome}</span></li>
                      {/each}
                    </ul>
                  {/if}
                </div>
              {/if}
              {#if endInfo.spar}<p class="sline" data-testid="spar-strength-line">{endInfo.spar.strengthLine}</p>{/if}
              <div class="two">
                <Button variant="primary" kbd="↵" onclick={openReview}>Open the report</Button>
                <Button onclick={playAgain}>Play again</Button>
              </div>
              <p class="note">{SPAR_SAVED}</p>
            {:else if phase === 'over' && endInfo}
              <p class="result" role="status">{resultSentence(endInfo, gameColor)}</p>
              {#if endInfo.spar}<p class="sline" data-testid="spar-strength-line">{endInfo.spar.strengthLine}</p>{/if}
              <Button variant="primary" kbd="↵" onclick={openReview}>Review the game</Button>
              <Button onclick={rematch}>Rematch</Button>
              <Button onclick={newGame}>New game</Button>
            {:else}
              <div class="two drains">
                <Button pressed={confirmAction === 'draw'} onclick={() => requestAction('draw')}
                  >{confirmAction === 'draw' ? 'Confirm the draw offer' : 'Offer a draw'}</Button
                >
                <Button pressed={confirmAction === 'resign'} onclick={() => requestAction('resign')}
                  >{confirmAction === 'resign' ? 'Confirm resign' : 'Resign'}</Button
                >
              </div>
              {#if drawNote}<p class="note declined" role="status">{drawNote}</p>{/if}
              {#if opp && fallbackLine(opp.engine)}<p class="note fallback" data-testid="spar-fallback">{fallbackLine(opp.engine, opp.engine.target ?? null, isCoach ? 'the coach' : 'Humanlike')}</p>{/if}
              {#if isCoach}
                <p class="note">No hints while you play the coach. Its report opens from here when the game ends.</p>
              {:else}
                <p class="note">No engine help while you play. Review opens when the game ends.</p>
              {/if}
            {/if}
          </div>
        {/if}
      </aside>
    {:else if phase === 'preparing'}
      <aside aria-label="Preparing the game">
        <div class="pad" data-testid="spar-preparing">
          <EmptyState
            sentence={jobLine(maia.job) ?? 'Getting the humanlike model ready…'}
            sub="The first game downloads the humanlike model, once. Cancel it and Stockfish plays this game instead."
            action={maia.job ? { label: 'Cancel the download', run: () => void cancelDownload() } : undefined}
          />
          {#if maia.job && maia.job.total}
            <div class="bar" role="progressbar" aria-label="Download" aria-valuemin="0" aria-valuemax={maia.job.total} aria-valuenow={maia.job.done}>
              <span style:width="{Math.round((100 * maia.job.done) / maia.job.total)}%"></span>
            </div>
          {/if}
        </div>
      </aside>
    {:else if !started}
      <aside aria-label="New game">
        <div class="ptitle"><h2>{vsFriend ? 'New game against a friend' : vsHuman ? 'New game against Humanlike' : 'New game against Stockfish'}</h2></div>
        {#snippet againstSeg()}
          {@const OPPS = (friendsOn ? ['stockfish', 'humanlike', 'friend'] : ['stockfish', 'humanlike']) as ('stockfish' | 'humanlike' | 'friend')[]}
          {@const LABELS = { stockfish: 'Stockfish', humanlike: 'Humanlike', friend: 'A friend' }}
          <div>
            <div id="vs-l" class="lbl">Opponent</div>
            <div class="seg" role="radiogroup" aria-labelledby="vs-l">
              {#each OPPS as v, i (v)}
                <button
                  type="button"
                  role="radio"
                  aria-checked={against === v}
                  tabindex={against === v ? 0 : -1}
                  data-v={i}
                  onclick={() => (against = v)}
                  onkeydown={(e) => radioKeys(e, OPPS.map((_, k) => k), Math.max(0, OPPS.indexOf(against)), (n) => (against = OPPS[n]))}
                  >{LABELS[v]}</button
                >
              {/each}
            </div>
            {#if vsHuman}<p class="hint" data-testid="humanlike-sentence">{HUMANLIKE_SENTENCE}</p>{/if}
          </div>
        {/snippet}
        {#if vsFriend}
          <FriendSetup active={active && phase === 'setup'} {onfriends} head={againstSeg} />
        {:else if phase === 'boot'}
          <div class="pad"><EmptyState sentence="Starting the engine…" /></div>
        {:else if phase === 'noengine'}
          <div class="pad">
            <EmptyState
              sentence="Play needs Stockfish, and none was found."
              sub="Choose a Stockfish binary in Settings, then start a game."
              action={{ label: 'Open Settings', run: onsettings }}
            />
          </div>
        {:else}
          <div class="form">
            {@render againstSeg()}
            {#if lostAt !== null}
              <EmptyState
                tone="error"
                sentence="The engine restarted, so the game in progress was lost."
                sub="Games are saved only when they finish."
                action={{ label: 'Dismiss', run: () => (lostAt = null) }}
              />
            {/if}
            {#if vsHuman}
            <div>
              <div id="side-l" class="lbl">You play</div>
              <div class="seg" role="radiogroup" aria-labelledby="side-l">
                {#each SPAR_COLORS as c, i (c.value)}
                  <button
                    type="button"
                    role="radio"
                    aria-checked={humanColor === c.value}
                    tabindex={humanColor === c.value ? 0 : -1}
                    data-v={i}
                    onclick={() => (humanColor = c.value)}
                    onkeydown={(e) => radioKeys(e, [0, 1, 2], SPAR_COLORS.findIndex((x) => x.value === humanColor), (v) => (humanColor = SPAR_COLORS[v].value))}
                    >{#if c.value !== 'random'}<span class="sw {c.value}" aria-hidden="true"></span>{/if}{c.label}</button
                  >
                {/each}
              </div>
            </div>
            <div>
              <div id="hstr-l" class="lbl">Strength</div>
              <div class="seg" role="radiogroup" aria-labelledby="hstr-l">
                {#each HUMAN_STRENGTHS as s, i (s.value)}
                  <button
                    type="button"
                    role="radio"
                    aria-checked={humanOption === s.value}
                    tabindex={humanOption === s.value ? 0 : -1}
                    data-v={i}
                    onclick={() => (humanOption = s.value)}
                    onkeydown={(e) => radioKeys(e, [0, 1, 2], HUMAN_STRENGTHS.findIndex((x) => x.value === humanOption), (v) => (humanOption = HUMAN_STRENGTHS[v].value))}
                    >{s.label}</button
                  >
                {/each}
              </div>
              {#if humanOption === 'rating'}
                <div class="lblrow rate">
                  <label class="lbl" for="hrate">Maia's setting</label>
                  <span class="lv">{humanRating}</span>
                </div>
                <input
                  id="hrate"
                  class="slider"
                  type="range"
                  min={RATING_MIN}
                  max={RATING_MAX}
                  step="100"
                  bind:value={humanRating}
                  oninput={() => (humanRatingTouched = true)}
                  aria-valuetext="Maia's setting {humanRating}"
                  style:--pct="{((humanRating - RATING_MIN) / (RATING_MAX - RATING_MIN)) * 100}%"
                />
                <p class="hint" data-testid="humanlike-strength">Maia's own rating scale, the setting it plays at; it does not adjust.</p>
              {:else}
                <p class="hint" data-testid="humanlike-strength">{humanlikeStrengthLine(humanSetup?.plans[humanOption] ?? null, humanSetup?.level ?? null)}</p>
              {/if}
            </div>
            {:else}
            <div>
              <div id="side-l" class="lbl">You play</div>
              <div class="seg" role="radiogroup" aria-labelledby="side-l">
                {#each SIDES as c, i (c)}
                  <button
                    type="button"
                    role="radio"
                    aria-checked={color === c}
                    tabindex={color === c ? 0 : -1}
                    data-v={i}
                    onclick={() => (color = c)}
                    onkeydown={(e) => radioKeys(e, [0, 1], color === 'white' ? 0 : 1, (v) => (color = v === 0 ? 'white' : 'black'))}
                    ><span class="sw {c}" aria-hidden="true"></span>{c === 'white' ? 'White' : 'Black'}</button
                  >
                {/each}
              </div>
            </div>
            <div>
              <div class="lblrow">
                <label id="lvl-l" class="lbl" for="lvl">Level</label>
                <span class="lv" data-testid="level-value">{level} <span class="of">of {LEVEL_MAX}</span></span>
              </div>
              <input
                id="lvl"
                class="slider"
                type="range"
                min="0"
                max={LEVEL_MAX}
                step="1"
                bind:value={level}
                aria-valuetext="Level {level} of {LEVEL_MAX}"
                style:--pct="{(level / LEVEL_MAX) * 100}%"
              />
              <div class="ticks" aria-hidden="true"><span>0</span><span>5</span><span>10</span><span>15</span><span>20</span></div>
            </div>
            {/if}
            <div>
              <div id="tc-l" class="lbl">Time control</div>
              <div class="tcs" role="radiogroup" aria-labelledby="tc-l">
                {#each TC_GROUPS as g (g.speed)}
                  <span class="speed">{g.label}</span>
                  {#each g.indexes as i (i)}
                    <button
                      type="button"
                      role="radio"
                      class="tc"
                      aria-checked={tcIndex === i}
                      aria-label="{tcLabel(PLAY_TIME_CONTROLS[i])} {g.label}"
                      tabindex={tcIndex === i ? 0 : -1}
                      data-v={i}
                      onclick={() => (tcIndex = i)}
                      onkeydown={(e) => radioKeys(e, TC_ORDER, tcIndex, (v) => (tcIndex = v))}>{tcLabel(PLAY_TIME_CONTROLS[i])}</button
                    >
                  {/each}
                  {#each Array(4 - g.indexes.length) as _, k (k)}<span></span>{/each}
                {/each}
              </div>
            </div>
          </div>
          <div class="start">
            <button type="button" class="startbtn" onclick={() => (vsHuman ? startHuman() : startGame())}>Start the game <Kbd keys="↵" plain /></button>
            {#if vsHuman && humanFallback}
              <p class="saved fallback" data-testid="humanlike-fallback">{humanFallback}</p>
            {:else}
              <p class="saved">{(vsHuman && firstGameLine(maia.status)) || 'Saved to your games when it finishes.'}</p>
            {/if}
          </div>
        {/if}
      </aside>
    {/if}
  </div>
</div>

<style>
  .play {
    flex: 1;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .hbtns {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  header {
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
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .crumb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
    white-space: nowrap;
  }
  .back,
  .ctc {
    color: var(--text-3);
  }
  .sep {
    color: var(--disabled);
  }
  .title {
    font-weight: 500;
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
  /* C2 (R9PlayFull): at 1920 x 1080 the side panel is 460 px beside a board of up to 900 */
  @media (min-width: 1800px) {
    aside {
      flex-basis: 460px !important;
    }
  }
  aside {
    flex: 0 1 var(--panel-width);
    min-width: 320px;
    min-height: 0;
    box-sizing: border-box;
    border-left: 1px solid var(--border);
    display: flex;
    flex-direction: column;
  }
  .pad {
    padding: var(--space-6);
  }
  .ptitle {
    height: var(--tab-height);
    flex: none;
    display: flex;
    align-items: center;
    padding: 0 var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  h2 {
    margin: 0;
    font: var(--body-strong);
  }
  .form {
    padding: var(--space-6);
    display: flex;
    flex-direction: column;
    gap: var(--space-7);
    overflow-y: auto;
  }
  .lbl {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
    margin-bottom: var(--space-3);
  }
  .lblrow {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: var(--space-4);
  }
  .lblrow .lbl {
    margin: 0;
  }
  .lv {
    font-weight: 500;
  }
  .of {
    color: var(--text-3);
    font-weight: 400;
  }
  .seg {
    display: flex;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .seg button {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-3);
    background: transparent;
    border: 0;
    border-radius: var(--radius-board);
    padding: var(--space-2) var(--space-3);
    color: var(--text-2);
    font: var(--body);
    cursor: pointer;
  }
  .seg button:hover:not([aria-checked='true']) {
    color: var(--text); /* as ui/SegmentedControl (UX-1 C playgames#13) */
  }
  .seg button[aria-checked='true'] {
    background: var(--border);
    color: var(--text);
  }
  .sw {
    width: 12px;
    height: 12px;
    border-radius: 3px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
  }
  .sw.white {
    background: var(--text);
    box-shadow: inset 0 0 0 1px var(--text-3);
  }
  .sw.black {
    background: var(--sidebar);
    box-shadow: inset 0 0 0 1px var(--disabled);
  }
  /* the level slider: a 4px track, filled to the thumb in text colour */
  .slider {
    -webkit-appearance: none;
    appearance: none;
    width: 100%;
    height: 18px;
    margin: 0;
    background: transparent;
    cursor: pointer;
  }
  .slider::-webkit-slider-runnable-track {
    height: 4px;
    border-radius: var(--radius-round);
    background: linear-gradient(to right, var(--text) var(--pct), var(--border) var(--pct));
  }
  .slider::-moz-range-track {
    height: 4px;
    border-radius: var(--radius-round);
    background: linear-gradient(to right, var(--text) var(--pct), var(--border) var(--pct));
  }
  .slider::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 16px;
    height: 16px;
    margin-top: -6px;
    border-radius: var(--radius-round);
    background: var(--text);
    box-shadow: 0 0 0 3px var(--bg);
    border: 0;
  }
  .slider::-moz-range-thumb {
    width: 16px;
    height: 16px;
    border-radius: var(--radius-round);
    background: var(--text);
    box-shadow: 0 0 0 3px var(--bg);
    border: 0;
  }
  .ticks {
    display: flex;
    justify-content: space-between;
    margin-top: var(--space-2);
    font-size: 11px;
    color: var(--text-3);
  }
  .tcs {
    display: grid;
    grid-template-columns: 72px repeat(4, minmax(0, 1fr));
    gap: var(--space-2);
    align-items: center;
  }
  .speed {
    color: var(--text-2);
  }
  .tc {
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-2) 0;
    color: var(--text-2);
    text-align: center;
    font: var(--body);
    font-variant-numeric: tabular-nums;
    cursor: pointer;
  }
  .tc:hover {
    border-color: var(--border-strong);
    color: var(--text);
  }
  .tc[aria-checked='true'] {
    background: var(--primary);
    border-color: var(--primary);
    color: var(--primary-ink);
    font-weight: 500;
  }
  .start {
    margin-top: auto;
    padding: var(--space-5) var(--space-6) var(--space-6);
    border-top: 1px solid var(--border);
  }
  .startbtn {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-3);
    background: var(--primary);
    border: 1px solid var(--primary);
    border-radius: var(--radius-control);
    padding: var(--space-3) var(--space-4);
    color: var(--primary-ink);
    font: var(--body-strong);
    cursor: pointer;
  }
  .startbtn:hover {
    background: var(--primary-hover); /* DESIGN-1 (DS-C): ui/Button's primary hover (was #ffffff, from before the token) */
  }
  .saved {
    margin: var(--space-4) 0 0;
    text-align: center;
    color: var(--text-3);
    font: var(--secondary);
  }
  .opening {
    flex: none;
    padding: var(--space-5) var(--space-6) var(--space-4);
    border-bottom: 1px solid var(--border);
  }
  .oname {
    font-weight: 500;
  }
  .osub {
    color: var(--text-3);
    font: var(--secondary);
    margin-top: var(--space-1);
  }
  .foot {
    flex: none;
    padding: var(--space-5) var(--space-6) var(--space-6);
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .two {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
  }
  .two :global(.btn) {
    padding: var(--space-2) var(--space-4);
  }
  .note {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
    text-align: center;
  }
  /* COACH-3 D: the Spar end (C3Over) */
  .hint {
    margin: var(--space-3) 0 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .lblrow.rate {
    margin-top: var(--space-5);
  }
  .sparbox {
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    padding: var(--space-4);
  }
  .sum {
    margin: 0;
    font-weight: 600;
  }
  .blunders {
    margin: var(--space-1) 0 0;
  }
  .sparbox ul {
    list-style: none;
    margin: var(--space-3) 0 0;
    padding: 0;
  }
  .sparbox li {
    display: grid;
    grid-template-columns: 72px minmax(0, 1fr) auto;
    gap: var(--space-4);
    align-items: baseline;
    padding: var(--space-2) 0;
    border-top: 1px solid var(--divider);
    font: var(--secondary);
  }
  .sparbox li span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .mv {
    color: var(--text-3);
  }
  .what {
    color: var(--text);
    font-weight: 500;
  }
  .out {
    color: var(--win);
  }
  .out.missed {
    color: var(--loss);
  }
  .sline {
    margin: 0;
    color: var(--text-2);
    font: var(--secondary);
  }
  .note.fallback {
    text-align: left;
  }
  .bar {
    margin-top: var(--space-5);
    height: 4px;
    border-radius: var(--radius-round);
    background: var(--border);
    overflow: hidden;
  }
  .bar span {
    display: block;
    height: 100%;
    background: var(--yours);                    /* FIX-1 F7: work in progress is yours again (the accent; reverses OPEN-6 E 29, COACH-3 21) */
  }
  .result {
    margin: 0;
    font-weight: 500;
  }
  button:focus-visible,
  .slider:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
</style>
