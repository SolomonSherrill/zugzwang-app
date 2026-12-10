/**
 * A fake sidecar for the browser harness (UI-BUILD A5): answers the RPC protocol of
 * `src/lib/sidecar.ts` from recorded fixtures, so screens render in a plain browser with no
 * Tauri and no Python. Fixtures are recorded from the real sidecar against a backup-API copy
 * of the database (`review/ui_fixtures/record_fixtures.py`, private: never published) and
 * served to the page as `/fixtures.json`.
 *
 * A scenario (the URL's `?state=`) changes what the fake answers, for the empty and loading
 * states: `analysing` replays the main game's analysis as `analysis_ply` events.
 */
import type { SidecarProcess, SidecarTransport } from '../src/lib/sidecar'
import { BETA } from '../src/lib/build'
import { Chess } from 'chess.js'
import { playHandlers } from './fakePlay'
import { analysisLive, analyzeFen, labelLine, probeMove, threatFor } from './fakeAnalysis'
import { explorerHandlers } from './fakeExplorer'
import { open2Handlers } from './open2Harness'
import { trainer2Handlers } from './trainer2Harness'
import { open6Fallback } from './open6Harness'

export interface Fixtures {
  meta: Record<string, unknown> & { mainGameId: number; unanalysedGameId: number }
  events: Record<string, Record<string, unknown>>
  responses: Record<string, unknown>
}

export function fixtureKey(method: string, params: Record<string, unknown>): string {
  const sorted = (v: unknown): unknown =>
    v && typeof v === 'object' && !Array.isArray(v)
      ? Object.fromEntries(
          Object.keys(v as object)
            .sort()
            .map((k) => [k, sorted((v as Record<string, unknown>)[k])]),
        )
      : Array.isArray(v)
        ? v.map(sorted)
        : v
  return method + ' ' + JSON.stringify(sorted(params))
}

type Handler = (params: Record<string, unknown>, emit: Emit) => unknown
type Emit = (event: string, data: Record<string, unknown>) => void

export interface FakeOptions {
  scenario?: string
  /** answer delay, so loading states can be seen; 0 by default */
  latencyMs?: number
  /** extra or overriding handlers, by method */
  handlers?: Record<string, Handler>
  /** the ready event to send instead of the fixtures' (null: none, the engine still starting) */
  ready?: Record<string, unknown> | null
  /** how long the spawn takes before the process is up (Tauri's spawn is not instant); 0 by default */
  spawnDelayMs?: number
}

/** UX-2 C: "This is my game" as set_game_mine left it, per game id, in memory (get_game and Games' rows read it back). */
export const mineState = new Map<number, { mine: boolean; side: 'white' | 'black' | null }>()

/** Every flag saved through flag_item ("Flag this", beta builds), for the harness's checks. */
export const flagLog: Record<string, unknown>[] = []

/** Every request the page made, for the harness's own checks. */
export const requestLog: { method: string; params: Record<string, unknown>; missing: boolean }[] = []

/** REPORTS-1 C: every report sent through report_send, for the harness's checks (kept in memory, sent nowhere) */
export const reportLog: string[] = []

/** CHECK-1: every check sent (check_line), for the harness's checks (the note stays on this computer: never sent anywhere else). */
export const checkLog: Record<string, unknown>[] = []

export function fakeTransport(fx: Fixtures, opts: FakeOptions = {}): SidecarTransport {
  let judgeToken = 0
  let checkToken = 0
  let keptChecks = 0
  /** a method as the page would get it: the scenario's handler, the built-in one, or the fixture */
  const callAny = async (m: string, p: Record<string, unknown>): Promise<unknown> => {
    const h = opts.handlers?.[m] ?? builtin[m]
    if (h) return h(p, () => {})
    const key = fixtureKey(m, p)
    if (key in fx.responses) return fx.responses[key]
    throw new Error(`harness: no fixture for ${key}`)
  }
  const live = analysisLive()
  const builtin: Record<string, Handler> = {
    // ANALYSIS-1: the analysis board's live lines and the explorer
    analysis_live: live.live,
    analysis_live_stop: live.stop,
    ...explorerHandlers(opts.scenario),
    // Pure functions of their params that the fixtures cannot enumerate.
    list_games: (p) => {
      const all = fx.responses[fixtureKey('list_games', {})] as { games: unknown[] }
      return { games: typeof p.limit === 'number' ? all.games.slice(0, p.limit) : all.games }
    },
    set_active_screen: (p) => ({ screen: p.screen, bulkSlots: 1, cores: 8, ceiling: 8 }),
    // exploring and Analyse a position (UI-BUILD-3 C/D): chess.js and canned lines
    analyze_fen: analyzeFen(),
    probe_move: probeMove,
    // ANALYSIS-2 C: labels on dragged moves and Analysis's moves
    label_line: labelLine(),
    threat: threatFor(),
    cancel_analysis: () => ({ ok: true }),
    // BOOK1 (FIX-B10): the app asks at every start; the fixtures' install is already on its book
    book_default: () => ({ started: false, done: true, id: 'elite-10' }),
    // FIX-B7 (ruling HF2): a screen that failed while drawing; the request log keeps its params (the error, its stack)
    client_error: () => ({ ok: true }),
    // the trainer's record writes (UI-BUILD-2 E3): acknowledged, nothing stored
    trainer_attempt: () => ({ ok: true }),
    // OPEN-5 F1: the picked line's engine check; nothing to judge here (?state=trainer2 can make it run)
    trainer_check_line: () => ({ started: false, checked: true }),
    // OPEN-2: the review schedule, in memory on a fixed day (?state=open2 seeds it; open2Harness.ts)
    ...open2Handlers(fx, opts.scenario),
    // TRAINER-2 F: the extended lines, progress and Train this opening from real data (?state=trainer2; trainer2Harness.ts)
    ...trainer2Handlers(opts.scenario),
    // OPEN-6 C: Openings' tabs worked out from the scenario's own lobby (?state=open6 records them: open6Harness.ts)
    ...open6Fallback((m, p) => callAny(m, p)),
    // FIX-1 D: sharing a game as PGN. A canned PGN (the options shown as a NAG and a comment), and the save acknowledged
    // with the dialog's path; nothing written anywhere (the request log keeps the params)
    game_pgn: (p) => ({
      pgn: `[Event "Harness"]\n[White "me"]\n[Black "opp"]\n[Result "*"]\n\n1. e4${p.labels ? ' $1' : ''}${p.explanations ? ' { A centre pawn. }' : ''} e5 *\n`,
      filename: 'me vs opp, 2026.12.02.pgn',
    }),
    save_game_pgn: (p) => ({ path: String(p.path).replace(/(\.pgn)?$/, '.pgn') }),
    // REPORTS-1 C: reports as the sidecar would build them (a fixed shape, no scrubbing: the harness's errors carry nothing personal);
    // a beta build sends (into reportLog, nowhere else), a dev build never does. ?state=report-send-fails: the server says 503
    report_status: () => ({ canSend: BETA }),
    report_names: () => ({ ok: true }),
    report_build: (p) => ({
      text: JSON.stringify(
        { report: 'error', app: '0.1.0-beta.36', platform: 'darwin-aarch64', os: 'macOS 26', where: p.where === 'screen' ? `screen ${p.screen}` : 'app', error: p.kind, message: p.message, frames: ['… 2 frames outside the app', 'src/lib/review/MoveCard.svelte:120:9 in render'] },
        null,
        2,
      ),
      canSend: BETA,
    }),
    report_send: (p) => {
      if (opts.scenario === 'report-send-fails') throw new Error("Not sent: Zugzwang's server answered 503.")
      if (!BETA) throw new Error('A development build never sends reports.')
      reportLog.push(String(p.text))
      return { ok: true }
    },
    flag_report: (p) => ({
      text: JSON.stringify(
        { report: 'flag', app: '0.1.0-beta.36', platform: 'darwin-aarch64', os: 'macOS 26', flag: p.kind, shown: p.shown, ...(p.label ? { label: p.label } : {}), note: p.note, versions: 'classifier 15 (run 15), rules 3', ...(p.include_link ? { link: 'https://lichess.org/AbCd1234', move: '32.' } : {}) },
        null,
        2,
      ),
      linkAvailable: p.game_id != null,
      canSend: BETA,
    }),
    // "Flag this" (beta builds): kept in memory, never written anywhere
    flag_item: (p) => {
      flagLog.push(p)
      return { path: '/harness/flags.jsonl', count: flagLog.length }
    },
    // Settings' username check (UI-BUILD-3 G): every name is found, after a short wait (the
    // scenarios username-missing and username-unreachable answer otherwise). Never the network.
    check_usernames: (p) =>
      new Promise((done) =>
        setTimeout(
          () =>
            done({
              chesscom: p.chesscom ? { status: 'found', message: null } : null,
              lichess: p.lichess ? { status: 'found', message: null } : null,
            }),
          150,
        ),
      ),
    // Play (UI-BUILD-2): a scripted engine over chess.js
    ...playHandlers({ gameId: fx.meta.mainGameId }),
    // CHECK-1: Check my line. A line recorded by review/ui_fixtures/record_check1_results.py gets the real checker's verdict;
    // any other a canned one (the line breaks at its last move, the reply a legal move of the position after it), so the
    // card's states can be driven anywhere. "Let them answer": the recorded reply, else the first legal capture or move.
    check_line: (p, emit) => {
      const token = ++checkToken
      checkLog.push(p)
      const moves = (p.moves as string[]) ?? []
      // CHECK-2 E: ?state=check-unclear answers CK1's line with its recorded "Unclear" (review/ui_fixtures/record_check2_unclear.py)
      const unclear = opts.scenario === 'check-unclear' ? fx.responses[`check_unclear ${p.startFen}|${moves.join(' ')}|${p.expect}`] : undefined
      const rec = (unclear ?? fx.responses[`check_result ${p.startFen}|${moves.join(' ')}|${p.expect}`]) as Record<string, unknown> | undefined
      setTimeout(() => {
        keptChecks++
        emit('line_checked', { ...(rec ?? cannedCheck(String(p.startFen), moves, String(p.expect))), token })
      }, opts.scenario === 'check-slow' ? 1500 : 120)
      return { token }
    },
    check_answer: (p, emit) => {
      const token = ++checkToken
      const rec = fx.responses[`check_answer ${p.fen}`] as Record<string, unknown> | undefined
      setTimeout(() => emit('line_answer', { ...(rec ?? cannedAnswer(String(p.fen))), token }), 80)
      return { token }
    },
    check_cancel: () => ({ ok: true }),
    line_checks_status: () => ({ count: keptChecks }),
    line_checks_delete: () => {
      const n = keptChecks
      keptChecks = 0
      return { deleted: n }
    },
    // UX-2 C: Review's "This is my game". Off: someone else's. On: the side chosen, else the side a linked username plays in
    // the recorded game's headers, else the question (needsSide), as the sidecar answers
    set_game_mine: (p) => {
      const id = Number(p.game_id)
      if (!p.mine) {
        const was = mineState.get(id)
        mineState.set(id, { mine: false, side: was?.side ?? null })
        return { mine: false, playerColor: null }
      }
      let side = p.side === 'white' || p.side === 'black' ? p.side : null
      if (!side) {
        const g = fx.responses[fixtureKey('get_game', { game_id: id })] as { white?: string; black?: string } | undefined
        const names = ((p.usernames as string[] | undefined) ?? []).map((u) => u.trim().toLowerCase()).filter(Boolean)
        if (g && names.includes(String(g.white ?? '').toLowerCase())) side = 'white'
        else if (g && names.includes(String(g.black ?? '').toLowerCase())) side = 'black'
      }
      if (!side) return { mine: false, playerColor: null, needsSide: true }
      mineState.set(id, { mine: true, side })
      return { mine: true, playerColor: side }
    },
    judge_move: (p, emit) => {
      const token = ++judgeToken
      setTimeout(() => emit('move_judged', { token, fen: p.fen, uci: p.uci, accepted: false, loss: 0 }), 50)
      return { token }
    },
  }
  return {
    async spawn(onLine, onClose): Promise<SidecarProcess> {
      if (opts.spawnDelayMs) await new Promise((r) => setTimeout(r, opts.spawnDelayMs))
      let open = true
      const send = (msg: unknown) => {
        if (open) onLine(JSON.stringify(msg) + '\n')
      }
      const emit: Emit = (event, data) => send({ event, data })
      const ready = opts.ready === undefined ? (fx.events.ready ?? { ok: true }) : opts.ready
      if (ready) setTimeout(() => emit('ready', ready), 0)
      return {
        async write(line: string) {
          const req = JSON.parse(line) as { id: number; method: string; params: Record<string, unknown> }
          const handler = opts.handlers?.[req.method] ?? builtin[req.method]
          const key = fixtureKey(req.method, req.params ?? {})
          let reply: unknown
          let missing = false
          if (handler) {
            try {
              reply = { id: req.id, result: await handler(req.params ?? {}, emit) }
            } catch (e) {
              reply = { id: req.id, error: { message: String((e as Error).message ?? e) } }
            }
          } else if (key in fx.responses) {
            const res = fx.responses[key] as { __error?: { message: string } }
            // UX-2 C: a recorded game as set_game_mine left it (none: as recorded)
            const st = req.method === 'get_game' ? mineState.get(Number(req.params?.game_id)) : undefined
            const got = st && res && !res.__error ? { ...res, mine: st.mine, playerColor: st.mine ? st.side : null } : res
            reply = res && res.__error ? { id: req.id, error: res.__error } : { id: req.id, result: got }
          } else {
            missing = true
            reply = { id: req.id, error: { message: `harness: no fixture for ${key}` } }
            console.warn('[harness] no fixture for', key)
          }
          requestLog.push({ method: req.method, params: req.params ?? {}, missing })
          setTimeout(() => send(reply), opts.latencyMs ?? 0)
        },
        async kill() {
          // FIX-1 E4: ?state=backups-restart-fails, a backend that cannot be stopped (Settings → Backups' restart fails)
          if (opts.scenario === 'backups-restart-fails') throw new Error('the backend did not stop')
          open = false
          onClose()
        },
      }
    },
  }
}

/** CHECK-1: a canned verdict for a line no fixture holds: it breaks at its last move, answered by a legal move. */
function cannedCheck(startFen: string, moves: string[], expect: string): Record<string, unknown> {
  const c = new Chess(startFen)
  const labels: string[] = []
  for (const u of moves) {
    const before = c.fen()
    const mv = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] })
    const n = Number(before.split(' ')[5])
    labels.push(before.split(' ')[1] === 'w' ? `${n}. ${mv.san}` : `${n}... ${mv.san}`)
  }
  const reply = c.moves({ verbose: true }).find((m) => m.captured) ?? c.moves({ verbose: true })[0]
  const at = moves.length - 1
  const you = startFen.split(' ')[1]
  return {
    verdict: expect === 'unsure' ? 'ended' : 'breaks',
    expect,
    title: expect === 'unsure' ? 'How your line ends' : `Your line breaks at ${labels[at]}`,
    sentences: [reply ? `${reply.san} answers it (harness).` : 'The game is over (harness).'],
    rows: labels.map((label, index) => ({
      index,
      label,
      side: (index % 2 === 0) === true ? 'you' : 'they',
      ok: expect === 'unsure' ? null : index !== at,
      reason: index === at ? 'The harness says it breaks here.' : you ? 'Holds (harness).' : '',
    })),
    marks: reply ? [{ fen: c.fen(), kind: 'arrow', from: reply.from, to: reply.to, colour: 'red' }] : [],
    show: null,
    at: expect === 'unsure' ? null : at,
    depth: 14,
    endDepth: 14,
  }
}

/** CHECK-1: "Let them answer" with no recorded reply: the first legal capture, else the first legal move; Maia's the second. */
function cannedAnswer(fen: string): Record<string, unknown> {
  const all = new Chess(fen).moves({ verbose: true })
  const best = all.find((m) => m.captured) ?? all[0]
  const other = all.find((m) => m !== best)
  return {
    fen,
    move: best ? best.from + best.to + (best.promotion ?? '') : null,
    san: best?.san ?? null,
    pv: [],
    maia: other ? { move: other.from + other.to + (other.promotion ?? ''), san: other.san, p: 0.42 } : null,
  }
}
