import { Chess } from 'chess.js'
/**
 * Scenarios for the fake sidecar: how the answers change for an empty, loading or error
 * state. Each is a set of handlers that override the fixtures for some methods.
 */
import { fixtureKey, type Fixtures } from './fakeSidecar'
import { playHandlers } from './fakePlay'
import { coachHandlers } from './coachHarness'
import { labelLine } from './fakeAnalysis'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

export function scenarioHandlers(fx: Fixtures, scenario: string | undefined): Record<string, Handler> {
  const main = fx.meta.mainGameId
  const game = fx.responses[fixtureKey('get_game', { game_id: main })] as {
    analysis: { moves: unknown[] } | null
    plies: unknown[]
  }
  const insightsAll = () => fx.responses[fixtureKey('insights', { view: 'v2', color: 'all' })] as Record<string, unknown>
  switch (scenario) {
    case 'noclocks':
      // BOARD-1 C5: a game with no clock data: Review's Eval / Time switch is hidden
      return {
        review_extras: (p) => {
          const r = fx.responses[fixtureKey('review_extras', p)] as { clock: Record<string, unknown> } & Record<string, unknown>
          return { ...r, clock: { ...r.clock, clocks: [], spent: [], base: null, increment: null } }
        },
      }
    case 'plans': {
      // EXPLAIN-3 D: the results of ?state=cards, each with the plan line the sidecar's explain_move adds while POS_PLANS is on
      // (the top line's plan from the position after the move, for the engine panel; a sample sentence, the longest shape,
      // for the layout; the plan lines themselves are tested in Python and measured on the copy)
      const cards = scenarioHandlers(fx, 'cards')
      return {
        explain_move: (p, emit) => {
          const r = cards.explain_move(p, emit) as Record<string, unknown> | undefined
          if (!r) return r
          const plan = {
            rule: 'P', feature: 'passed', text: "The engine's line pushes the passed d-pawn (d5), which also anchors the knight on e4.",
            ucis: ['d4d5'], line: '23.d5', depth: 14, at: 0, target: 'd4', anchors: ['knight', 'e4'],
          }
          return { ...r, plan }
        },
      }
    }
    case 'effects': {
      // EFFECTS-3 D: the cards of ?state=cards, each move's answer with the "what the move does" line the sidecar adds
      // (core/move_effects/line.py; sample lines from EFFECTS-2B's read for the layout: the lines themselves are tested in
      // Python); none on a book move; and Analysis's labels with a line on each move that is not a book move
      const cards = scenarioHandlers(fx, 'cards')
      const lab = labelLine()
      return {
        explain_move: (p, emit) => {
          const r = cards.explain_move(p, emit) as { card?: unknown; ply: number } | undefined
          if (!r) return r
          const gg = fx.responses[fixtureKey('get_game', { game_id: p.game_id })] as { playerColor?: string; analysis: { moves: { ply: number; classification?: string }[] } | null } | undefined
          const cls = gg?.analysis?.moves.find((m) => m.ply === Number(p.ply))?.classification
          const line = cls === 'book' ? null : r.card ? 'threatens their queen and defends your bishop' : 'develops your knight'
          // the core's voice (line.py voiced): the sides' names on the opponent's moves (White moves on even plies here)
          const mover = Number(p.ply) % 2 === 0 ? 'White' : 'Black'
          const other = mover === 'White' ? 'Black' : 'White'
          const voiced = (s: string) => (gg?.playerColor && gg.playerColor !== mover.toLowerCase() ? s.replace(/\byour\b/g, `${mover}'s`).replace(/\btheir\b/g, `${other}'s`) : s)
          return { ...r, effects_line: line && voiced(line) }
        },
        label_line: (p, emit) =>
          lab(p, (event, data) =>
            emit(event, { ...data, labels: (data.labels as { label: string }[]).map((l) => (l.label === 'book' ? l : { ...l, line: 'opens lines for your bishop' })) }),
          ),
      }
    }
    case 'why': {
      // EXPLAIN-2 D: the cards of ?state=cards, each with its evidence trail as core/card.py's why_of shapes it (sample items
      // from the card's own fields for the layout; the trail's content is tested in Python and checked on the copy's corpus)
      const cards = scenarioHandlers(fx, 'cards')
      return {
        explain_move: (p, emit) => {
          const r = cards.explain_move(p, emit) as { card?: Record<string, unknown> | null } | undefined
          if (!r?.card) return r
          const c = r.card as { marks: { kind: string; sq?: string }[]; line: { sans: string[] } | null }
          const sq = c.marks.find((m) => m.kind === 'square')?.sq ?? 'e4'
          const why = {
            certainty: "Proven from the engine's line: every move up to the gain is a check, a capture or a promotion.",
            groups: [
              { type: 'board', items: [{ text: `The piece on ${sq}, which the line takes`, squares: [sq] }] },
              { type: 'engine', items: c.line ? [{ text: `The engine's line at depth 14: ${c.line.sans.join(' ')}`, line: true }] : [{ text: "The engine's reply at the next move" }] },
              { type: 'game', items: [{ text: 'Played: the move' }] },
              { type: 'inference', items: [{ text: 'Gate P: the claim stands only where the line forces the gain and the position was not already decided' }] },
            ],
          }
          return { ...r, card: { ...r.card, why } }
        },
      }
    }
    case 'cards': {
      // EXPLAIN-1 / BOARD-2: the recorded explanations carry no card (recorded before it); here every main-game move with a
      // shown claim gets one as core/card.py shapes it: the claim's sentence; the opponent's best reply after the move, red,
      // on the move's own board; the stored best move green (before the move); a line over the stored best line, rooted
      // before the move, with a red square on its first move where the next capture lands (sample data for the layout;
      // core/card.py's marks are tested in Python and on the copy's corpus)
      // BOARD-2 D3: any recorded game (the main game's claims; another game's moves with a best move other than the one
      // played get a sample sentence), so the perf run can open a 60-move game with cards
      // the cards of a game are built once, on its first request (the page's load), so stepping through it in the perf run
      // measures the app, not this stand-in sidecar's chess.js (the real sidecar is another process)
      const built = new Map<string, unknown>()
      const one = (p: Record<string, unknown>): unknown => cardFor(p)
      return {
        explain_move: (p) => {
          const k = `${p.game_id}:${p.ply}`
          if (!built.has(k)) {
            const gg = fx.responses[fixtureKey('get_game', { game_id: p.game_id })] as { plies: unknown[] } | undefined
            const n = gg?.plies.length ?? 0
            for (let i = 0; i < n; i++) built.set(`${p.game_id}:${i}`, one({ ...p, ply: i }))
            if (!built.has(k)) built.set(k, one(p))
          }
          return built.get(k)
        },
      }
      function cardFor(p: Record<string, unknown>): unknown {
        {
          const r = fx.responses[fixtureKey('explain_move', p)] as Record<string, unknown> | undefined
          const ply = Number(p.ply)
          const gg = fx.responses[fixtureKey('get_game', { game_id: p.game_id })] as typeof game | undefined
          if (!gg) return r ?? { ply, findings: [], sentences: [], claims: [], descriptions: [], analysed: true, card: null }
          const plies = gg.plies as { uci: string; fen: string }[]
          const moves = (gg.analysis?.moves ?? []) as { ply: number; bestUci: string | null; pvUci: string }[]
          const fenBefore = (q: number) => (q === 0 ? 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1' : plies[q - 1].fen)
          const base = r ?? { ply, findings: [], sentences: [], claims: [], descriptions: [], analysed: true }
          let claims = (base.claims ?? []) as { text: string }[]
          if (p.game_id !== main && !claims.length) {
            const mm = moves.find((x) => x.ply === ply)
            if (mm?.bestUci && mm.bestUci !== plies[ply]?.uci) claims = [{ text: 'A sample sentence for the card (harness).' }]
          }
          if (!claims.length) return { ...base, card: null }
          const m = moves.find((x) => x.ply === ply)
          const reply = moves.find((x) => x.ply === ply + 1)?.bestUci ?? null
          const played = plies[ply].uci
          const best = m?.bestUci && m.bestUci !== played ? m.bestUci : null
          const pv = (m?.pvUci ?? '').split(' ').filter(Boolean).slice(0, 4)
          const fen = fenBefore(ply)
          const marks: Record<string, unknown>[] = [
            ...(reply ? [{ kind: 'arrow', from: reply.slice(0, 2), to: reply.slice(2, 4), color: 'red', dashed: false, field: 'proof.line[0]', position: 'after', step: 0 }] : []),
            ...(best ? [{ kind: 'arrow', from: best.slice(0, 2), to: best.slice(2, 4), color: 'green', dashed: false, field: 'about (best)', position: 'before', step: 0 }] : []),
          ]
          let line = null
          if (best && pv.length >= 2 && pv[0] === best) {
            const c = new Chess(fen)
            const sans: string[] = []
            for (const u of pv) sans.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }).san)
            const c1 = new Chess(fen)
            c1.move({ from: pv[0].slice(0, 2), to: pv[0].slice(2, 4), promotion: pv[0][4] })
            const target = pv[2]?.slice(2, 4)
            const held = target ? c1.get(target as never) : undefined
            if (held) marks.push({ kind: 'square', sq: target, color: 'red', field: 'pieces[0]', position: 'before', step: 1, piece: held.type.toUpperCase(), pieceColor: held.color === 'w' ? 'white' : 'black' })
            line = { root: 'before', startFen: fen, ucis: pv, sans, depth: 14, label: 'Show the tactic' }
          }
          return { ...base, card: { source: 'rules', sentence: claims[0].text, grey: best ? 'The move played only won a pawn.' : null, marks, line, fen } }
        }
      }
    }
    case 'report-throws':
      // FIX-B7 (ruling HF2): the main game's report built to throw while drawing (no moments: ReportTab reads
      // report.moments.shown), so Review shows its error instead of "Opening the game…"
      return {
        game_report: (p) => {
          const r = fx.responses[fixtureKey('game_report', p)] as Record<string, unknown>
          return p.game_id === main ? { ...r, moments: null } : r
        },
      }
    case 'no-moments':
      // UX-2 B review (13, P9): the main game's report with no key moments: the heading stays and says so
      return {
        game_report: (p) => {
          const r = fx.responses[fixtureKey('game_report', p)] as Record<string, unknown>
          return p.game_id === main ? { ...r, moments: { groups: [], shown: [], total: 0 } } : r
        },
      }
    case 'long-label': {
      // UX-2 B review (19): a constructed long key-moment label, a three-digit move with a promotion ("104... exd1=Q+"),
      // in the first moment's place (its san cleared, so the row shows the label as given)
      return {
        game_report: (p) => {
          const r = fx.responses[fixtureKey('game_report', p)] as { moments: { shown: Record<string, unknown>[] } } & Record<string, unknown>
          if (p.game_id !== main) return r
          const shown = r.moments.shown.map((m, i) => (i === 0 ? { ...m, san: '', label: '104... exd1=Q+' } : m))
          return { ...r, moments: { ...r.moments, shown } }
        },
      }
    }
    case 'coach-throws-once': {
      // FIX-B7 (ruling HF2): the Coach page's first overview throws while drawing (no focus list); "Try again"
      // redraws the screen, which asks again and gets the harness's usual overview
      let calls = 0
      const usual = coachHandlers(fx, undefined).coach_overview
      return {
        coach_overview: (p, emit) => (++calls === 1 ? { status: 'ready', focus: null, behind: null } : usual(p, emit)),
      }
    }
    case 'analysing': {
      // The main game with its analysis taken away; Analyse replays the stored moves as
      // analysis_ply events, one every 40 ms, and never finishes (the running state).
      return {
        get_game: (p) => {
          const g = fx.responses[fixtureKey('get_game', p)] as Record<string, unknown>
          return p.game_id === main ? { ...g, analysis: null } : g
        },
        game_report: (p) =>
          p.game_id === main
            ? fx.responses[fixtureKey('game_report', { game_id: fx.meta.unanalysedGameId })]
            : fx.responses[fixtureKey('game_report', p)],
        analyze_game: (p, emit) => {
          const moves = game.analysis?.moves ?? []
          const total = game.plies.length
          moves.slice(0, Math.floor(total * 0.42)).forEach((m, i) =>
            setTimeout(() => emit('analysis_ply', { gameId: p.game_id, ply: i, total, analysis: m, runId: 1, depth: p.depth ?? 14 }), 40 * (i + 1)),
          )
          return { runId: 1, depth: p.depth ?? 14 }
        },
      }
    }
    case 'analysing-24': {
      // FIX-B8 B: a depth-24 run started elsewhere (Games, an earlier visit) is under way when Review opens: the main
      // game has no analysis, and analysis_ply events carrying depth 24 (ruling CB1) arrive without Review asking.
      return {
        get_game: (p, emit) => {
          const g = fx.responses[fixtureKey('get_game', p)] as Record<string, unknown>
          if (p.game_id !== main) return g
          const moves = game.analysis?.moves ?? []
          const total = game.plies.length
          moves.slice(0, 30).forEach((m, i) =>
            setTimeout(() => emit('analysis_ply', { gameId: p.game_id, ply: i, total, analysis: m, runId: 7, depth: 24 }), 300 + 40 * i),
          )
          return { ...g, analysis: null }
        },
        game_report: (p) =>
          p.game_id === main
            ? fx.responses[fixtureKey('game_report', { game_id: fx.meta.unanalysedGameId })]
            : fx.responses[fixtureKey('game_report', p)],
      }
    }
    case 'no-games':
      return {
        home_summary: () => ({ games: 0, analysed: 0, avgAccuracy: null, winRate: null, ratings: [], puzzles: null, recent: [] }),
        insights: (p) => ({ ...insightsAll(), overview: { total: 0, analyzed: 0, pending: 0, excluded: 0 }, ready: false, view: p.view }),
      }
    case 'insights-pending':
      // Games synced, none analysed yet.
      return {
        insights: () => ({ ...insightsAll(), overview: { total: 412, analyzed: 0, pending: 412, excluded: 0 }, ready: false }),
      }
    case 'insights-error':
      return {
        insights: () => {
          throw new Error('database is locked')
        },
      }
    case 'home-error':
      return {
        home_summary: () => {
          throw new Error('database is locked')
        },
      }
    // Settings (E1): sync, books. Events carry the scenario's own figures (a state, not data).
    case 'sync-running':
      return {
        start_sync: (_p, emit) => {
          setTimeout(() => emit('sync_progress', { phase: 'fetching', source: 'chesscom', done: 0, total: 0 }), 20)
          setTimeout(() => emit('sync_progress', { phase: 'analyzing', source: 'chesscom', done: 37, total: 100 }), 120)
          return { started: true, sources: ['chesscom'] }
        },
      }
    case 'sync-finished':
      return {
        start_sync: (_p, emit) => {
          setTimeout(() => emit('sync_progress', { phase: 'fetching', source: 'chesscom', done: 0, total: 0 }), 20)
          setTimeout(() => emit('sync_done', { source: 'chesscom', new: 2, analyzed: 2 }), 80)
          setTimeout(() => emit('sync_finished', {}), 120)
          return { started: true, sources: ['chesscom'] }
        },
      }
    case 'sync-failed':
      return {
        start_sync: (_p, emit) => {
          setTimeout(() => emit('sync_progress', { phase: 'fetching', source: 'chesscom', done: 0, total: 0 }), 20)
          setTimeout(() => emit('sync_error', { source: 'chesscom', message: 'Chess.com did not answer (HTTP 503).' }), 80)
          setTimeout(() => emit('sync_finished', {}), 120)
          return { started: true, sources: ['chesscom'] }
        },
      }
    case 'no-book': {
      const st = fx.responses[fixtureKey('books_status', {})] as { books: Record<string, unknown>[] }
      return {
        books_status: () => ({
          ...st,
          active: null,
          books: st.books.map((b) => ({ ...b, active: false, installed: false })),
        }),
        // the trainer's no-book state (E3)
        trainer_lobby: () => ({ ...(fx.responses[fixtureKey('trainer_lobby', {})] as object), bookAvailable: false, bookId: null }),
      }
    }
    case 'elite-book': {
      // OPEN-1 C: the elite book in use for Review, the trainer keeping the Standard book
      const st = fx.responses[fixtureKey('books_status', {})] as { books: Record<string, unknown>[] }
      return {
        books_status: () => ({
          ...st,
          active: 'elite-10',
          trainerId: 'all-20',
          books: [
            ...st.books.map((b) => ({ ...b, active: false, trainer: true, note: '', installed: b.id === 'all-20' })),
            {
              id: 'elite-10', label: 'Elite', minGames: 10, bytes: 64_212_960,
              sha256: 'da6ec0ed795556f2ccda4ab1182ee14179f3786ea56faacb3595ff077e179552',
              url: 'https://github.com/SolomonSherrill/zugzwang-app/releases/download/books-v1/zugzwang-book-elite-10-games.bin',
              default: false, trainer: false, installed: true, active: true,
              note: "From the Lichess Elite Database by nikonoel: games between players rated 2400+ and 2200+ (2500+ and 2300+ since December 2021), no bullet. It marks the book moves in your games; the opening trainer keeps its own book.",
            },
          ],
        }),
      }
    }
    // UX-2 B trainer: the one-time indexing of the book (Openings' tab bar stays)
    case 'trainer-indexing':
      return { trainer_lobby: () => ({ ...(fx.responses[fixtureKey('trainer_lobby', {})] as object), indexed: false, indexing: true }) }
    case 'trainer-book-download':
    case 'trainer-book-failed': {
      // BOOK1 (FIX-B10): the trainer's first open with no trainer book downloads the Standard book
      const lobby = fx.responses[fixtureKey('trainer_lobby', {})] as object
      return {
        trainer_lobby: () => ({ ...lobby, bookAvailable: false, bookId: null,
          trainerBook: { id: 'all-20', label: 'Standard', bytes: 151_320_480 }, trainerBookJob: null }),
        trainer_book_install: (_p, emit) => {
          if (scenario === 'trainer-book-download')
            setTimeout(() => emit('trainer_book_progress', { id: 'all-20', done: 93_818_697, total: 151_320_480 }), 50)
          else setTimeout(() => emit('trainer_book_error', { id: 'all-20', message: 'all-20: <urlopen error [Errno 8] nodename nor servname provided, or not known>' }), 50)
          return { started: true, id: 'all-20' }
        },
        // CHECK-1 C: Openings' Cancel. Then, as a download cancelled while still connecting failed in the checker's run (its
        // cancel seen only between chunks), a late error; the page must stay on its button. The flag says it was sent.
        trainer_book_cancel: (_p, emit) => {
          setTimeout(() => emit('trainer_book_cancelled', { id: 'all-20' }), 30)
          setTimeout(() => {
            emit('trainer_book_error', { id: 'all-20', message: 'all-20: <urlopen error [Errno 60] Operation timed out>' })
            ;(window as unknown as { __lateBookError?: boolean }).__lateBookError = true
          }, 80)
          return { cancelled: true }
        },
      }
    }
    // LEVEL-1 D2: the switch refused (games being analysed: his install after its first sync), or answered "already in use"
    case 'book-refused':
      return {
        book_use: () => {
          throw new Error('Games are being analysed; switch the book when that has finished.')
        },
      }
    case 'book-already':
      return { book_use: (p) => ({ started: false, active: p.id }) }
    // check-D round 1: the switch fails before its reply is written (the sidecar's thread starts first)
    case 'book-error-first':
      return {
        book_use: (p, emit) => {
          emit('book_error', { id: p.id, message: 'The download stopped: the connection was reset.' })
          return { started: true, id: p.id }
        },
      }
    // LEVEL-1 D3: the label worker asked and never answering (the stop the dev-only counter is for)
    case 'labels-silent':
      return { label_line: () => ({ ok: true }) }
    case 'book-downloading':
    case 'book-failed': {
      return {
        book_use: (p, emit) => {
          if (scenario === 'book-downloading')
            setTimeout(() => emit('book_progress', { id: p.id, phase: 'download', done: 214_000_000, total: 572_067_472 }), 50)
          else setTimeout(() => emit('book_error', { id: p.id, message: 'The download stopped: the connection was reset.' }), 50)
          return { started: true, id: p.id }
        },
      }
    }
    // Settings' username check (UI-BUILD-3 G): Chess.com has no such player, Lichess has; or
    // neither site can be reached (the sidecar's own words for a timeout).
    case 'username-missing':
      return {
        check_usernames: (p) => ({
          chesscom: p.chesscom ? { status: 'not_found', message: null } : null,
          lichess: p.lichess ? { status: 'found', message: null } : null,
        }),
      }
    case 'username-checking':
      return { check_usernames: () => new Promise(() => {}) }
    case 'username-unreachable':
      return {
        check_usernames: (p) =>
          new Promise((done) =>
            setTimeout(
              () =>
                done({
                  chesscom: p.chesscom ? { status: 'unreachable', message: 'timed out' } : null,
                  lichess: p.lichess ? { status: 'unreachable', message: 'HTTP 503' } : null,
                }),
              300,
            ),
          ),
      }
    // Exploring / Analyse a position (UI-BUILD-3 C/D): the live search fails, or never answers
    case 'live-error':
      return {
        analyze_fen: (p, emit) => {
          setTimeout(() => emit('analysis_error', { fen: p.fen, message: 'The engine stopped unexpectedly (exit code -11) and has been restarted — try again.' }), 60)
          return { ok: true }
        },
      }
    case 'live-illegal':
      // a FEN chess.js reads but the sidecar refuses (VAL-FEN legality)
      return {
        analyze_fen: () => {
          throw new Error('Illegal position: the side not to move is in check.')
        },
      }
    case 'live-pending':
      return { analyze_fen: () => ({ ok: true }) }
    case 'no-engine':
      return {
        engine_status: () => ({ ok: false, path: null, source: null, name: null }),
      }
    // Play's states (UI-BUILD-2)
    case 'engine-starting':
      return { engine_status: () => new Promise(() => {}) }
    case 'play-start-error':
      return {
        new_game: () => {
          throw new Error('Stockfish did not answer the new game.')
        },
      }
    // A sidecar from before the clocks (UI-BUILD-3 F): user_move refuses clock_ms with the old
    // dispatch's own TypeError; Play resends without it and the game goes on.
    case 'old-sidecar': {
      const play = playHandlers({ gameId: main })
      return {
        ...play,
        user_move: (p, emit) => {
          if ('clock_ms' in p) throw new Error("Server.rpc_user_move() got an unexpected keyword argument 'clock_ms'")
          return play.user_move(p, emit)
        },
      }
    }
    case 'engine-stops':
      return playHandlers({ gameId: main, engineFails: true })
    case 'engine-mates':
      return playHandlers({ gameId: main, engineEnds: true, replyMs: 1200 })
    default:
      return {}
  }
}

/** The ready event a scenario sends instead of the fixtures' (undefined: the fixtures'). */
export function scenarioReady(scenario: string | undefined): Record<string, unknown> | null | undefined {
  if (scenario === 'no-engine') return { ok: false, error: 'Stockfish not found' }
  if (scenario === 'engine-starting') return null
  return undefined
}
