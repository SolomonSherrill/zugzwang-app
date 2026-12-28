/**
 * The browser harness's entry (UI-BUILD A5): the real App over a fake sidecar.
 *
 *   ?screen=review&game=main|unanalysed|played|<id>[&ply=N]   open a screen (default home)
 *   ?screen=review&fen=<FEN>                                  Analyse a position
 *   ?screen=review&game=promo, ?state=promotion        promotion positions (promotionHarness.ts)
 *   ?state=<scenario>                                  see fakeSidecar.ts (FIX-B7: report-throws, coach-throws-once)
 *   ?jobs=all|analysis                                 background jobs running (jobsHarness.ts, COACH-2 D)
 *   ?maia=none|installed|both|unavailable|fail|off    COACH-3 C: the humanlike model's state (maiaHarness.ts)
 *   ?spar=none|games|report|lost                       COACH-3 D/E: Spar's games, the report's marks, the end (sparHarness.ts)
 *   ?latency=<ms>                                      delay every answer (loading states)
 *   ?fail=<method>[,<method>…]                         UX-1 C: these methods answer with an error (error states)
 *   ?descriptions=test                                 OPEN-3: a test bundle with a few descriptions approved (open3Harness.ts)
 *   ?descriptions=open5                                OPEN-5: the bundle as reviewed: a short text, a paragraph, an edit, a borrowed one
 *   ?state=open6                                       OPEN-6 C: Openings' tabs as recorded on the 30 Nov copy (open6Harness.ts)
 *   ?state=welcome[-hold|-empty|-failed], ?syncMs=<ms>   FIX-1 E: a new install's welcome and walkthrough (welcomeHarness.ts)
 *   ?state=backups-none|backups-restored|backups-restore-failed|backups-fail   FIX-1 E4: Settings → Backups (welcomeHarness.ts)
 *   ?state=nocost                                      COST-3 C: the move's cost answers "none" (today's card; fakeCost.ts)
 *   ?relabel=running|done|error                        UX-2 B shell: the relabel banner (relabel_status's answer; sample figures)
 *   ?update=offer|backing-up|backup-failed|downloading|installing|error   UX-2 B shell: the updater's notice as a beta build
 *                                                      shows it (UpdateNotice, sample versions), placed where UpdateCheck puts it
 *   ?cold=1                                            mount the app before the sidecar starts, as
 *                                                      the real app does (FIX-STARTUP; harness/coldStart.ts)
 *   ?spawnMs=<ms>                                      how long the spawn takes (with cold, the window
 *                                                      in which screens ask before the process is up)
 *
 * `window.__harness` exposes the request log so a script can wait for the page to settle.
 */
import { mount } from 'svelte'
import 'chessground/assets/chessground.base.css'
import 'chessground/assets/chessground.cburnett.css'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import App from '../src/App.svelte'
import { sidecar } from '../src/lib/api'
import { fakeTransport, flagLog, reportLog, requestLog, type Fixtures } from './fakeSidecar'
import { scenarioHandlers, scenarioReady } from './scenarios'
import { maiaHandlers } from './maiaHarness'
import { sparHandlers } from './sparHarness'
import { open3Handlers, open5Handlers } from './open3Harness'
import { open6Handlers } from './open6Harness'
import { jobsHandlers } from './jobsHarness'
import { puzzleHandlers, type PuzzleFixtures } from './puzzlesHarness'
import { gamesHandlers, type GamesFixtures } from './gamesHarness'
import { PROMO_GAME_ID, promotionHandlers } from './promotionHarness'
import { soundsHandlers } from './soundsHarness'
import { friendsHandlers, type FriendsFixtures } from './friendsHarness'
import { coachHandlers } from './coachHarness'
import { longNamer } from './longNames'
import { backupsHandlers, welcomeHandlers } from './welcomeHarness'
import { costHandlers, type CostFixtures } from './fakeCost'
import type { SidecarTransport } from '../src/lib/sidecar'

const q = new URLSearchParams(location.search)
const fx = (await (await fetch('/fixtures.json')).json()) as Fixtures
// A game played in the app, with its clocks (UI-BUILD-3 F; review/ui_fixtures/record_played_fixtures.py),
// optional: its Review responses join the fixtures and `game=played` opens it.
const played = (await fetch('/played_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as { meta: { playedGameId: number }; responses: Record<string, unknown> } | null
if (played) Object.assign(fx.responses, played.responses)
// FIX-B7: games recorded by review/ui_fixtures/record_keys_fixtures.py (optional, private); `game=<id>` opens one
const keysFx = (await fetch('/keys_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as { responses: Record<string, unknown> } | null
if (keysFx) Object.assign(fx.responses, keysFx.responses)
// BOARD-2: the six cards' games (S1–S6) and the no-line "Show <SAN>" case, with their real cards
// (review/ui_fixtures/record_board2_fixtures.py; optional, private)
const board2Fx = (await fetch('/board2_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as { responses: Record<string, unknown> } | null
if (board2Fx) Object.assign(fx.responses, board2Fx.responses)
// CHECK-1: the boards' game (CK0a-c, CK1, CK2) and Check my line's real answers for its lines
// (review/ui_fixtures/record_board2_fixtures.py and record_check1_results.py; optional, private)
const check1Fx = (await fetch('/check1_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as { responses: Record<string, unknown> } | null
if (check1Fx) Object.assign(fx.responses, check1Fx.responses)
// COST-3 C: the move's cost for the fixtures' games, from the real core (review/ui_fixtures/record_cost3.py; optional, private)
const costFx = (await fetch('/cost3_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as CostFixtures | null
// SHIP-2 D and F: his C1, C4, C7, C8, a missed move and a brilliant (review/ui_fixtures/record_ship2_fixtures.py; optional, private)
const ship2Fx = (await fetch('/ship2_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as ({ responses: Record<string, unknown> } & CostFixtures) | null
if (ship2Fx) {
  Object.assign(fx.responses, ship2Fx.responses)
  if (costFx) Object.assign(costFx.byGame, ship2Fx.byGame)
}
const gameParam = q.get('game')
const gameId =
  gameParam === 'main'
    ? fx.meta.mainGameId
    : gameParam === 'promo'
      ? PROMO_GAME_ID
    : gameParam === 'played' && played
      ? played.meta.playedGameId
    : gameParam === 'unanalysed'
      ? fx.meta.unanalysedGameId
      : gameParam
        ? Number(gameParam)
        : undefined
const scenario = q.get('state') ?? undefined
// Puzzles (UI-BUILD-2 E2): their own fixture file, optional.
const pfx = (await fetch('/puzzles_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as PuzzleFixtures | null
// Games (UI-BUILD-3 E): its own fixture file, optional.
const gfx = (await fetch('/games_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as GamesFixtures | null
// Friends (FRIENDS-1 E): synthetic, committed (desktop/harness/friends_fixtures.json).
const ffx = (await fetch('/friends_fixtures.json')
  .then((r) => (r.ok ? r.json() : null))
  .catch(() => null)) as FriendsFixtures | null
// BETA-6 (ruling S7): ?names=long gives every name the longest allowed (longNames.ts)
function withLongNames(t: SidecarTransport): SidecarTransport {
  const n = longNamer()
  const back = (v: unknown): unknown =>
    typeof v === 'string' ? n.original(v) : Array.isArray(v) ? v.map(back) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, back(x)])) : v
  ;(window as unknown as { __longNames: Map<string, string> }).__longNames = n.map
  return {
    async spawn(onLine, onClose) {
      const p = await t.spawn((line) => {
        for (const l of line.split('\n')) if (l.trim()) onLine(JSON.stringify(n.message(JSON.parse(l))) + '\n')
      }, onClose)
      return { write: (line: string) => p.write(JSON.stringify(back(JSON.parse(line))) + '\n'), kill: () => p.kill() }
    },
  }
}
/** OPEN-5 D: ?descriptions=open5 wraps the handlers chosen above (it adds a borrowed description's page to the lobby) */
const withOpen5 = (hs: Parameters<typeof open5Handlers>[1]) => ({ ...hs, ...open5Handlers(q.get('descriptions'), hs, scenario) })
/** COACH-3 D/E: Spar and Humanlike over the handlers chosen above (the model's state is maiaHarness's) */
const withSpar = (hs: Parameters<typeof sparHandlers>[2]) => ({ ...hs, ...sparHandlers(q.get('spar'), fx.meta.mainGameId, hs) })
/** FIX-1 E: the new-install states over the handlers chosen above (welcomeHarness.ts) */
const withWelcome = (hs: NonNullable<Parameters<typeof welcomeHandlers>[3]>) => ({ ...hs, ...welcomeHandlers(fx, scenario, Number(q.get('syncMs') ?? 600), hs) })
/** UX-1 C: ?fail=… makes these methods answer with an error, over every handler chosen above */
const failing = (q.get('fail') ?? '').split(',').filter(Boolean)
const withFail = <T extends object>(hs: T): T => ({
  ...hs,
  ...Object.fromEntries(failing.map((m) => [m, () => { throw new Error(`harness: ${m} failed (?fail)`) }])),
})
/** UX-2 B shell: ?relabel=…, the relabel banner's three states (sample figures, no owner data) */
const relabelQ = q.get('relabel')
const relabelHandlers = relabelQ
  ? {
      relabel_status: () =>
        relabelQ === 'running'
          ? { state: 'running', done: 1, total: 4, result: null, error: null }
          : relabelQ === 'done'
            ? { state: 'done', done: 4, total: 4, result: { runs: 4, labelsChanged: 12, backup: 'backups/sample.db', integrity: null, unstamped: 0, from: [] }, error: null }
            : { state: 'error', done: 0, total: 0, result: null, error: 'sample error' },
    }
  : {}
const transport = fakeTransport(fx, {
    scenario,
    latencyMs: Number(q.get('latency') ?? 0),
    handlers: withFail(withWelcome(withSpar(withOpen5({ ...relabelHandlers, ...jobsHandlers(fx, q.get('jobs')), ...coachHandlers(fx, scenario), ...puzzleHandlers(pfx, scenario), ...gamesHandlers(gfx, scenario, fx.meta.mainGameId), ...scenarioHandlers(fx, scenario), ...promotionHandlers(fx, scenario, gameParam), ...friendsHandlers(ffx, scenario), ...soundsHandlers(fx, scenario), ...open3Handlers(q.get('descriptions')), ...open6Handlers(scenario), ...maiaHandlers(q.get('maia')), ...backupsHandlers(scenario), ...costHandlers(costFx, scenario) })))),
    ready: scenarioReady(scenario),
    spawnDelayMs: Number(q.get('spawnMs') ?? 0),
  })
sidecar.useTransport(q.get('names') === 'long' ? withLongNames(transport) : transport)
;(window as unknown as { __harness: unknown }).__harness = { requestLog, flagLog, reportLog, fixtures: fx.meta }
// By default started before mounting, so a screen's first request never meets a sidecar that is
// still starting. That hid FIX-STARTUP: the real app mounts first and App's onMount starts the
// sidecar after the screens' own onMounts have asked. ?cold=1 does it the app's way.
const cold = q.get('cold') === '1'
if (!cold) await sidecar.start()

type Route = 'home' | 'play' | 'games' | 'review' | 'analysis' | 'puzzles' | 'trainer' | 'coach' | 'insights' | 'friends' | 'friend' | 'settings' | 'welcome'
mount(App, {
  target: document.getElementById('app')!,
  props: {
    initial: {
      route: (q.get('screen') ?? 'home') as Route,
      gameId,
      ply: q.get('ply') != null ? Number(q.get('ply')) : undefined,
      // Analyse a position (UI-BUILD-3 D): ?screen=review&fen=<FEN>
      fen: q.get('fen') ?? undefined,
      // Friends (FRIENDS-1 E): ?screen=friend&friend=<handle>; the fixtures' clock
      friend: q.get('friend') ?? undefined,
      now: ffx?.now,
    },
  },
})
// UX-2 B shell: ?update=<phase>: the updater's notice (beta builds only in the app), mounted where UpdateCheck renders it: the
// bottom notices' stack when there is one, else the page (the notice then places itself, as before UX-2)
const updateQ = q.get('update')
if (updateQ) {
  const { default: UpdateNotice } = await import('../src/lib/UpdateNotice.svelte')
  await new Promise((r) => setTimeout(r, 0))
  mount(UpdateNotice, {
    target: document.querySelector('[data-testid="notice-stack"]') ?? document.body,
    props: {
      phase: updateQ as 'offer', version: '0.1.0-beta.27', current: '0.1.0-beta.26', got: 3_200_000, total: 9_600_000,
      error: updateQ === 'backup-failed' ? 'disk full' : updateQ === 'error' ? 'the download was interrupted' : '',
      oninstall: () => {}, onanyway: () => {}, onlater: () => {},
    },
  })
}
