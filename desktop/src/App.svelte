<script lang="ts">
  import { onMount, tick } from 'svelte'
  import PlayView from './lib/play/PlayView.svelte'
  import { playState } from './lib/play/playState.svelte'
  import type { SparConfig } from './lib/spar/sparModel'
  import GamesView from './lib/games/GamesView.svelte'
  import PositionPopover from './lib/games/PositionPopover.svelte'
  import TrainerScreen from './lib/screens/TrainerScreen.svelte'
  import InsightsView from './lib/insights/InsightsView.svelte'
  import CoachView from './lib/coach/CoachView.svelte'
  import {
    api,
    sidecar,
    type SidecarStatus,
    type RelabelStatus,
    type RelabelResult,
  } from './lib/api'
  import Sidebar, { type NavRoute } from './lib/shell/Sidebar.svelte'
  import { capabilities, offers, PLATFORM } from './lib/platform'
  import { initWebEngine, webEngine } from './lib/web/webEngine.svelte'
  import WebEngineNotice from './lib/web/WebEngineNotice.svelte'
  import MemoryNotice from './lib/web/MemoryNotice.svelte'
  import PhoneReviewSheet from './lib/web/PhoneReviewSheet.svelte'
  import PhoneTabs from './lib/web/PhoneTabs.svelte'
  import { stoppedRun } from './lib/web/reviewResume'
  import { phone } from './lib/web/phone.svelte'
  import OtherTab from './lib/web/OtherTab.svelte'
  import { ownerNotice } from './lib/web/libraryOwner.svelte'
  import { webStart } from './lib/web/webStart.svelte'
  import { webUpdate } from './lib/web/webUpdate.svelte'
  import CommandMenu from './lib/shell/CommandMenu.svelte'
  import { startSound } from './lib/sound/sound.svelte'
  import ShortcutsSheet from './lib/shell/ShortcutsSheet.svelte'
  import FrameMeter from './lib/shell/FrameMeter.svelte'
  import { isShortcut } from './lib/shell/shortcuts'
  import { commandMenu, commandsFor, registerCommands } from './lib/shell/commands.svelte'
  import { touch } from './lib/web/touch.svelte'
  import GameReview from './lib/review/GameReview.svelte'
  import ScreenBoundary from './lib/shell/ScreenBoundary.svelte'
  import AnalysisScreen from './lib/analysis/AnalysisScreen.svelte'
  import HomeView from './lib/home/HomeView.svelte'
  import SettingsView from './lib/settings/SettingsView.svelte'
  import PuzzlesView from './lib/puzzles/PuzzlesView.svelte'
  import type { GameSummary } from './lib/api'
  import { prefs, reducedMotion } from './lib/prefs.svelte'
  import { SHOW_FRIENDS, SHOW_TRAINER } from './lib/build'
  import FriendsView from './lib/friends/FriendsView.svelte'
  import FriendProfile from './lib/friends/FriendProfile.svelte'
  import { friendsApi } from './lib/friends/friendsApi'
  import { incomingCount, startFriends, friendsState } from './lib/friends/friendsState.svelte'
  import ChallengeBanners from './lib/friends/ChallengeBanners.svelte'
  import FriendGame from './lib/play/FriendGame.svelte'
  import { incomingChallenges, live, liveHooks, startLive } from './lib/friends/live.svelte'
  import UpdateCheck from './lib/UpdateCheck.svelte'
  import RulesNotice from './lib/RulesNotice.svelte'
  import NoticeStack from './lib/shell/NoticeStack.svelte'
  import ReportLine from './lib/reports/ReportLine.svelte'
  import ReportDialog from './lib/reports/ReportDialog.svelte'
  import { reports, startReports } from './lib/reports/reports.svelte'
  import { stacked } from './lib/shell/noticeStack'
  import { refresh as refreshJobs, start as startJobs } from './lib/background/jobs.svelte'
  import type { JobTarget } from './lib/background/jobsModel'
  import { dueCount, refreshPractice, startPractice } from './lib/coach/practiceState.svelte'
  import { startIdleChecks } from './lib/trainer/idleChecks'
  import WelcomeView from './lib/welcome/WelcomeView.svelte'
  import HintLine from './lib/welcome/HintLine.svelte'
  import { resetHints, tour, welcomed } from './lib/welcome/welcome.svelte'
  import { isNewInstall } from './lib/welcome/welcomeModel'
  import { hasAnyAccount } from './lib/settings.svelte'

  type Route = 'home' | 'play' | 'games' | 'review' | 'analysis' | 'puzzles' | 'trainer' | 'coach' | 'insights' | 'friends' | 'friend' | 'settings' | 'welcome'


  /** Where the app opens: always Home in the app; the browser harness passes a screen. */
  interface Props {
    initial?: { route: Route; gameId?: number; ply?: number; fen?: string; friend?: string; now?: number }
  }
  let { initial }: Props = $props()

  // svelte-ignore state_referenced_locally
  let route = $state<Route>(initial?.route === 'review' && initial.gameId == null && initial.fen ? 'analysis' : (initial?.route ?? 'home'))
  // ── Analysis (ANALYSIS-1 ruling 1): its own section; Analyse a position (Games' and Home's), Review's "Open in
  // Analysis" and a friend's game open it with a board of their own; the sidebar opens the last board (fen null) ──
  interface AnalysisTarget {
    fen: string | null
    moves?: string[]
    ply?: number
    title?: string
    origin?: Route | null
    key: number
  }
  let analysisKey = 0
  // svelte-ignore state_referenced_locally
  let analysisTarget = $state<AnalysisTarget>({ fen: initial?.route === 'review' && initial.gameId == null ? (initial?.fen ?? null) : (initial?.route === 'analysis' ? (initial?.fen ?? null) : null), key: 0 })
  function openAnalysis(t: Omit<AnalysisTarget, 'key'>) {
    if (!offers(capabilities, 'analysis')) return   // WEB-0 B1: not on this platform (the website's Analysis is WEB-1's)
    analysisTarget = { ...t, key: ++analysisKey }
    route = 'analysis'
  }
  // svelte-ignore state_referenced_locally
  let reviewTarget = $state<{
    gameId?: number
    fen?: string
    ply?: number
    action?: 'try' | 'best' | 'analyse'
    /** a friend's game analysed on request (FRIENDS.md G1): its moves from the FEN, and a title */
    moves?: string[]
    title?: string
  } | null>(
    initial?.gameId != null ? { gameId: initial.gameId, ply: initial.ply } : null,
  )
  // Friends (FRIENDS-1): the profile on view
  // svelte-ignore state_referenced_locally
  let friendHandle = $state<string | null>(initial?.friend ?? null)
  // where a Back from the review/analysis screen should return to
  let reviewOrigin = $state<Route>('games')
  let spawnError = $state('')
  let backend = $state<SidecarStatus>('starting')
  let play: PlayView | undefined = $state()
  // deep-link: an opening picked from Insights to train directly
  let trainerOpening = $state<{ eco: string; name: string; family?: string; line?: { uci: string[]; fen: string; startFen?: string } | null } | null>(null)
  // OPEN-2: Home's Review button: the trainer opens on the review queue
  let trainerReview = $state(false)

  // ── Analyse a position, as a dialog (Home's "Analyse a position", named "Analyse a game" until UX-2 32; UI-BUILD-3 E) ──────
  let positionDialog = $state(false)
  /** UX-1 C: where focus was when the dialog opened; Cancel, Esc or a click outside puts it back */
  let positionBack: HTMLElement | null = null
  function openPositionDialog() {
    positionBack = document.activeElement instanceof HTMLElement ? document.activeElement : null
    positionDialog = true
  }
  function cancelPositionDialog() {
    positionDialog = false
    const b = positionBack
    positionBack = null
    if (b?.isConnected) b.focus({ preventScroll: true })
  }
  /** UX-1 C: Home's "Import PGN" opens Games with its Import PGN popover open, through Games' own ⌘K action */
  async function importFromHome() {
    navTo('games')
    await tick()
    commandsFor('').find((c) => c.id === 'games-import')?.run()
  }

  // The app is dark only (DESIGN.md); the old light theme is gone (UI-BUILD A6).
  document.documentElement.removeAttribute('data-theme')

  function openReview(gameId: number) {
    reviewOrigin = 'games'
    reviewTarget = { gameId }
    route = 'review'
  }
  // R6: a ply behind an Insights pattern, opened in Review; Back returns to Insights.
  function openReviewAt(gameId: number, ply: number) {
    reviewOrigin = 'insights'
    reviewTarget = { gameId, ply }
    route = 'review'
  }
  // COACH-1 C: a moment behind a focus item, opened in Review; Back returns to Coach.
  function openReviewFromCoach(gameId: number, ply: number) {
    reviewOrigin = 'coach'
    reviewTarget = { gameId, ply }
    route = 'review'
  }
  // Home's "Retry a moment": the review opens on the moment and starts Try it or the arrow.
  function openFromHome(gameId: number, ply: number, action: 'try' | 'best') {
    reviewOrigin = 'home'
    reviewTarget = { gameId, ply, action }
    route = 'review'
  }
  /** UX-2 C: "Analyse the game" in Analyse a position: the game imported, its Review opens and analyses it at depth 14 */
  function openImportedGame(gameId: number, origin: Route) {
    reviewOrigin = origin
    reviewTarget = { gameId, action: 'analyse' }
    route = 'review'
  }
  function openFromHomeList(gameId: number) {
    reviewOrigin = 'home'
    reviewTarget = { gameId }
    route = 'review'
  }
  // Play: Review opens when the game ends (ruling 15), at its last move, and analyses it at 14.
  function openFromPlay(gameId: number, lastPly: number) {
    reviewOrigin = 'play'
    reviewTarget = { gameId, ply: lastPly, action: 'analyse' }
    route = 'review'
  }
  /** Review the game (a friend game, saved to the library): it is analysed there as any game */
  function openFromPlayFriend(gameId: number, lastPly: number) {
    reviewOrigin = 'play'
    reviewTarget = { gameId, ply: lastPly }
    route = 'review'
  }
  /** The breadcrumb's first word on Analyse a position: where Back returns. */
  const ORIGIN_LABEL: Partial<Record<Route, string>> = {
    home: 'Home', games: 'Games', play: 'Play', puzzles: 'Puzzles', trainer: 'Openings', coach: 'Coach', insights: 'Insights', settings: 'Settings',
    review: 'Review',
    friends: 'Friends', friend: 'Friends',
  }
  function openFenReview(fen: string, origin: Route = 'games') {
    openAnalysis({ fen, origin })
  }
  function openFriend(handle: string) {
    friendGameError = null
    friendHandle = handle
    route = 'friend'
  }
  /** UX-1 C: a friend's game that cannot be fetched says so (it was an unhandled rejection, and the click did nothing) */
  let friendGameError = $state<string | null>(null)
  async function analyseFriendGame(id: number, label: string) {
    friendGameError = null
    try {
      const g = await friendsApi.game(id)
      openAnalysis({ fen: g.startFen, moves: g.moves, title: label, origin: 'friend' })
    } catch (e) {
      friendGameError = e instanceof Error ? e.message : String(e)
    }
  }
  function playFromFen(fen: string) {
    if (!offers(capabilities, 'play')) return       // WEB-0 B1: as openAnalysis
    route = 'play'
    play?.startFromFen(fen)
  }
  /** C6: Play from here, the side and level chosen; C7: a rematch from Review (the same start, colours swapped) */
  function playFrom(fen: string, side: 'white' | 'black', level: number, tc?: string | null) {
    if (!offers(capabilities, 'play')) return
    route = 'play'
    play?.startFrom(fen, side, level, tc)
  }
  /** COACH-3 D: a Spar game, set on the Coach page, played on Play's board (the sidebar keeps Coach marked) */
  function startSpar(cfg: SparConfig) {
    if (!offers(capabilities, 'play')) return
    route = 'play'
    play?.startSpar(cfg)
  }
  function navTo(r: Route) {
    // WEB-0 B1: a section this platform does not offer (the website's Play, Analysis, …) opens Home instead
    if (!offers(capabilities, r)) r = 'home'
    friendGameError = null
    if (r === 'analysis' && route !== 'analysis') analysisTarget = { fen: null, key: ++analysisKey }
    route = r
    if (r !== 'review') reviewTarget = null
  }
  /** Back from Analysis: to where it was opened from (Review keeps its game) */
  function analysisBack() {
    const o = analysisTarget.origin
    if (o === 'review') route = 'review'
    else if (o) navTo(o)
  }



  // ── shell (UI-BUILD B1): the sidebar's active item, recent games on Review, ⌘K ──
  const sidebarActive = $derived<NavRoute | null>(
    route === 'review'
      ? reviewOrigin === 'friend'
        ? 'friends'
        : 'games'
      : route === 'friend'
        ? 'friends'
        : route === 'analysis'
          ? 'analysis'
          : route === 'play' && playState.spar && !live.activeId
            ? 'coach'
            : (route as NavRoute),
  )
  onMount(() => {
    startSound()
    if (SHOW_FRIENDS) startFriends()
  })
  // REPORTS-1 (R4): the sidecar's reports and the window's uncaught errors offer "Send a report"
  onMount(startReports)
  // WEB-1 B2 (WEB.md Y3): the website's engine (its download on computers when games are here; the phone's sheet)
  onMount(() => {
    if (PLATFORM === 'web') {
      initWebEngine()
      // WEB-1 D: the browser asked to keep the library when the first games come in
      void import('./lib/web/library').then((m) => m.initLibrary())
      // WEB-1 F (WEB.md Y13): the rules file, fetched by the page and checked by the core
      void import('./lib/web/webRules').then((m) => m.readWebRules())
      // WEB-1 F (WEB.md Y13): the anonymous visit count, once a visit, with the site's version (Settings → About's switch)
      void Promise.all([import('./lib/web/webCount'), api.appInfo()])
        .then(([m, i]) => m.sendWebCount({ on: prefs.countInstall, origin: location.origin, version: i.version, now: new Date() }))
        .catch(() => {})
    }
  })
  // DESIGN-1 (DS-A): reduced motion on <html>, so app.css turns every animation and transition off at once
  $effect(() => {
    document.documentElement.toggleAttribute('data-reduce-motion', reducedMotion())
  })
  // OPEN-6 D4: while the app is idle, the repertoire's openings are engine-checked in the background
  $effect(() => {
    if (!SHOW_TRAINER || backend !== 'up') return
    return startIdleChecks({
      send: (idle) => api.trainerBackground(idle),
      onDone: (fn) => {
        const h = (d: Record<string, unknown>) => fn(d as { yielded?: string | null })
        sidecar.on('trainer_background_done', h)
        return () => sidecar.off('trainer_background_done', h)
      },
    })
  })
  // FRIENDS-2: the live connection once signed in; a game that starts opens Play
  liveHooks.ongamestart = () => navTo('play')
  $effect(() => {
    if (SHOW_FRIENDS && backend === 'up' && friendsState.status?.signedIn) startLive()
  })
  let recent = $state<GameSummary[] | null>(null)
  $effect(() => {
    if (backend !== 'up' || route !== 'review') return
    api
      .listGames(5)
      .then((r) => (recent = r.games))
      .catch(() => (recent = null))
  })
  // WEB-1c C2: a text box has focus (the phone's keyboard is up): the tabs step aside
  let typing = $state(false)
  const typingBox = (t: EventTarget | null) =>
    t instanceof HTMLTextAreaElement || (t instanceof HTMLInputElement && !['checkbox', 'radio', 'range', 'button', 'submit', 'file', 'color'].includes(t.type))
  $effect(() => {
    if (!phone.on) {
      typing = false
      return
    }
    const on = (e: FocusEvent) => (typing = typingBox(e.target))
    const off = () => setTimeout(() => (typing = typingBox(document.activeElement)), 0)
    window.addEventListener('focusin', on)
    window.addEventListener('focusout', off)
    return () => {
      window.removeEventListener('focusin', on)
      window.removeEventListener('focusout', off)
    }
  })
  // WEB-1c C2: the phone's touch rules (44 px targets, 16 px text boxes) hang on <html class="phone">, the website's phone only,
  // so dialogs outside the shell follow them too
  $effect(() => {
    if (typeof document !== 'undefined') document.documentElement.classList.toggle('phone', phone.on)
  })
  // WEB-1c C1: a phone review a reload stopped (the phone dropped the tab) opens again, and the phone Review starts it again
  let resumeAsked = false
  $effect(() => {
    if (PLATFORM !== 'web' || !phone.on || backend !== 'up' || resumeAsked) return
    resumeAsked = true
    const id = stoppedRun()
    if (id !== null && route === 'home') openReview(id)
  })
  // ── FIX-1 E: the welcome on a new install (no account, no games, never answered), the walkthrough, the hints ──
  let welcomeMode = $state<'welcome' | 'tour'>('welcome')
  let welcomeKey = $state(0)
  let welcomeAsked = false
  $effect(() => {
    if (backend !== 'up' || welcomeAsked) return
    welcomeAsked = true
    if (route !== 'home' || welcomed() || hasAnyAccount()) return
    api
      .listGames(1)
      .then((r) => {
        if (route === 'home' && isNewInstall({ hasAccount: hasAnyAccount(), games: r.games.length, welcomed: welcomed() })) {
          welcomeMode = 'welcome'
          route = 'welcome'
        }
      })
      .catch(() => {})
  })
  /** "Show me around again" (Settings, ⌘K): the walkthrough's cards, and every hint once more */
  function showAround() {
    resetHints()
    welcomeMode = 'tour'
    welcomeKey++
    route = 'welcome'
  }
  tour.show = showAround
  onMount(() =>
    registerCommands('tour', () => [{ id: 'tour-again', group: 'Actions', label: 'Show me around again', run: showAround }]),
  )
  function openFromWelcome(gameId: number) {
    reviewOrigin = 'home'
    reviewTarget = { gameId }
    route = 'review'
  }

  // WEB-0 B1: "Go to" lists what the platform offers (capabilities.nav, in its order), as the sidebar does
  const NAV_COMMANDS: { route: Route; label: string }[] = [
    ...capabilities.nav
      .filter((n) => n.route !== 'trainer' || SHOW_TRAINER)
      .map((n) => ({ route: n.route as Route, label: n.label })),
    ...(SHOW_FRIENDS && capabilities.friends ? [{ route: 'friends' as Route, label: 'Friends' }] : []),
    { route: 'settings', label: 'Settings' },
  ]
  onMount(() =>
    registerCommands('nav', () =>
      NAV_COMMANDS.map((c) => ({ id: `nav-${c.route}`, group: 'Go to', label: c.label, run: () => navTo(c.route) })),
    ),
  )
  // C8: "?" opens the shortcuts sheet, generated from the key registry; Esc closes it
  let sheetOpen = $state(false)
  function onGlobalKey(e: KeyboardEvent) {
    // WEB-1c C4: on a touch screen no key opens the command menu, the shortcuts sheet or the frame meter (a phone keyboard's keys
    // included: a Bluetooth keyboard's ⌘K, a "?" typed outside a box)
    if (touch.on) return
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && e.key.toLowerCase() === 'k') {
      e.preventDefault()
      commandMenu.open = !commandMenu.open
      return
    }
    if (sheetOpen && e.key === 'Escape') {
      e.preventDefault()
      e.stopImmediatePropagation()
      sheetOpen = false
      return
    }
    const t = e.target as HTMLElement | null
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
    if (isShortcut('help', e) && !commandMenu.open) {
      e.preventDefault()
      sheetOpen = !sheetOpen
    } else if (isShortcut('meter', e) && !commandMenu.open) {
      // BOARD-2 D2: off by default, never stored
      e.preventDefault()
      meterOn = !meterOn
    }
  }
  let meterOn = $state(false)

  // Tell the sidecar which screen is on view: its engine budget reserves live play
  // while Play is open and the FEN path while Review or Puzzles is, and gives bulk
  // analysis the rest. Re-sent whenever the backend comes (back) up, since a
  // respawned sidecar starts with no screen.
  $effect(() => {
    // Analysis searches on an engine of its own; the budget reserves for it as for Review's FEN path (FEN_SCREENS)
    if (backend === 'up') api.setActiveScreen(route).catch(() => {})
  })

  // BOOK1 (FIX-B10, owner 2026-11-28): the default book for Review's book labels is the elite book; the
  // sidecar puts this install on it once (a backup first), waiting for any relabel or analysis to finish.
  $effect(() => {
    if (backend === 'up') api.bookDefault().catch(() => {})
  })

  // COACH-2 D (ruling CB1): the one store of background jobs, read again whenever the backend comes (back) up
  $effect(() => {
    if (backend === 'up') {
      refreshJobs()
      refreshPractice()
    }
  })
  function openJob(t: JobTarget) {
    if (t.route === 'review') openReview(t.gameId)
    else navTo(t.route)
  }

  // ── relabel on update (BETA item 5) ──────────────────────────────────────
  // The sidecar relabels runs an older classifier wrote, on open, in the background.
  // Its events can fire before this subscribes, so the state is also asked for.
  let relabel = $state<RelabelStatus | null>(null)
  let relabelDismissed = $state(false)
  $effect(() => {
    if (backend !== 'up') return
    api.relabelStatus().then((r) => (relabel = r)).catch(() => {})
  })
  const onRelabelProgress = (d: { done: number; total: number }) =>
    (relabel = { state: 'running', done: d.done, total: d.total, result: null, error: null })
  const onRelabelDone = (d: RelabelResult) =>
    (relabel = { state: 'done', done: d.runs, total: d.runs, result: d, error: null })
  const onRelabelError = (d: { message: string }) =>
    (relabel = { state: 'error', done: 0, total: 0, result: null, error: d.message })

  onMount(() => {
    sidecar.on('relabel_progress', onRelabelProgress)
    sidecar.on('relabel_done', onRelabelDone)
    sidecar.on('relabel_error', onRelabelError)
    const stopJobs = startJobs()
    const stopPractice = startPractice()
    const unsubscribe = sidecar.onStatus((s) => (backend = s))
    sidecar.start().catch((e) => (spawnError = String(e)))
    return () => {
      unsubscribe()
      stopJobs()
      stopPractice()
    }
  })
</script>

<div class="shell" class:phone={phone.on && route !== 'welcome'} class:notabs={phone.on && (route === 'review' || typing)}>
  {#if phone.on}
    <!-- WEB-1c C1 (WB6): the phone Review has its own bottom bar (‹ Next moment ›) and no tabs under it -->
    <!-- WEB-1c C2: no tabs while a text box has the keyboard up (as phones' own apps do), so they never cover the box -->
    {#if route !== 'welcome' && route !== 'review' && !typing}<PhoneTabs active={sidebarActive ?? route} onnav={(r) => navTo(r as Route)} />{/if}
  {:else}
  <Sidebar
    active={sidebarActive}
    showOpenings={SHOW_TRAINER}
    showFriends={SHOW_FRIENDS && capabilities.friends}
    friendsCount={SHOW_FRIENDS ? incomingCount() + incomingChallenges().length : 0}
    coachCount={dueCount()}
    recent={route === 'review' ? recent : null}
    currentGameId={reviewTarget?.gameId ?? null}
    onnav={(r) => navTo(r as Route)}
    onopengame={openReview}
    onsearch={touch.on ? null : () => (commandMenu.open = true)}
    onopenjob={openJob}
  />
  {/if}

  <!-- FIX-B7 (ruling HF2): each screen in a ScreenBoundary, so one that fails while drawing says so instead of staying
       on its loading state -->
  <main class="content">
    {#if spawnError}
      <!-- WEB-1b C4: the website's words (a reload restarts a web page) -->
      <div class="spawn-error">Zugzwang could not start its engine: {spawnError}. {PLATFORM === 'web' ? 'Reload the page.' : 'Quit and reopen Zugzwang.'}</div>
    {:else}
      <!-- FRIENDS-2: challenges to you, on any screen (ruling S2); BETA-6 (S6): a floating card, in no screen's flow;
           FIX-B6 (S8): where it would cover a control, a strip at the top of the content instead -->
      {#if SHOW_FRIENDS}<ChallengeBanners screen={route} />{/if}
      <!-- Play stays mounted so a running game (and its clocks) survives navigation -->
      <div class="screen" style:display={route === 'play' && !live.activeId ? '' : 'none'}>
        <ScreenBoundary screen="play">
          <PlayView
            bind:this={play}
            onreview={openFromPlay}
            onsettings={() => navTo('settings')}
            onfriends={() => navTo('friends')}
            active={route === 'play' && !live.activeId}
          />
        </ScreenBoundary>
      </div>
      {#if SHOW_FRIENDS && live.activeId}
        <!-- FRIENDS-2: a game against a friend, on Play's screen while it lasts; mounted on every screen so
             its clocks and chat keep up -->
        <div class="screen" style:display={route === 'play' ? '' : 'none'}>
          <ScreenBoundary screen="play-friend">
            <FriendGame onreview={openFromPlayFriend} active={route === 'play'} />
          </ScreenBoundary>
        </div>
      {/if}
      {#if route === 'home'}
        <ScreenBoundary screen="home">
          <HomeView
            showTrain={SHOW_TRAINER && offers(capabilities, 'trainer')}
            canPlay={offers(capabilities, 'play')}
            canAnalyse={offers(capabilities, 'analysis')}
            onnav={(r) => navTo(r)}
            onanalyze={openPositionDialog}
            onimport={importFromHome}
            onopen={openFromHomeList}
            onopenat={openFromHome}
            onreview={() => {
              trainerReview = true
              navTo('trainer')
            }}
          />
        </ScreenBoundary>
      {:else if route === 'games'}
        <ScreenBoundary screen="games">
          <GamesView onopen={openReview} onfen={(fen) => openFenReview(fen, 'games')} onplayfen={playFromFen} onnav={navTo}
            ongame={(id) => openImportedGame(id, 'games')} />
        </ScreenBoundary>
      {:else if route === 'review' && reviewTarget?.gameId != null}
        {#key reviewTarget.gameId}
          <ScreenBoundary screen="review" review={{ onback: () => navTo(reviewOrigin) }}>
            <GameReview
              gameId={reviewTarget.gameId}
              ply={reviewTarget.ply ?? null}
              action={reviewTarget.action ?? null}
              onplayfrom={playFrom}
              onback={() => navTo(reviewOrigin)}
              onsettings={() => navTo('settings')}
              onanalysis={PLATFORM === 'web' ? undefined : (fen, moves, ply) => openAnalysis({ fen, moves, ply, origin: 'review' })}
            />
          </ScreenBoundary>
        {/key}
      {:else if route === 'analysis'}
        <!-- Analysis (ANALYSIS-1): its own section; a board of its own per entry, the last board from the sidebar -->
        {#key analysisTarget.key}
          <ScreenBoundary screen="analysis">
            <AnalysisScreen
              fen={analysisTarget.fen}
              initialMoves={analysisTarget.moves ?? null}
              initialPly={analysisTarget.ply ?? null}
              title={analysisTarget.title ?? null}
              backLabel={analysisTarget.origin ? (ORIGIN_LABEL[analysisTarget.origin] ?? null) : null}
              onback={analysisTarget.origin ? analysisBack : null}
              onplayfen={playFromFen}
              onplayfrom={playFrom}
              onsettings={() => navTo('settings')}
              ontrain={SHOW_TRAINER
                ? (o) => {
                    trainerOpening = o
                    navTo('trainer')
                  }
                : null}
            />
          </ScreenBoundary>
        {/key}
      {:else if route === 'puzzles'}
        <ScreenBoundary screen="puzzles">
          <PuzzlesView />
        </ScreenBoundary>
      {:else if route === 'trainer' && SHOW_TRAINER}
        <ScreenBoundary screen="trainer">
          <TrainerScreen
            onplayfen={playFromFen}
            openingRequest={trainerOpening}
            onrequesthandled={() => (trainerOpening = null)}
            onsettings={() => navTo('settings')}
            reviewRequest={trainerReview}
            onreviewhandled={() => (trainerReview = false)}
          />
        </ScreenBoundary>
      {:else if route === 'coach'}
        <ScreenBoundary screen="coach">
          <CoachView onopen={openReviewFromCoach} onspar={startSpar} />
        </ScreenBoundary>
      {:else if route === 'insights'}
        <ScreenBoundary screen="insights">
          <InsightsView onconnect={() => navTo('settings')} onopen={openReviewAt} />
        </ScreenBoundary>
      {:else if route === 'friends' && SHOW_FRIENDS}
        <ScreenBoundary screen="friends">
          <FriendsView onopen={openFriend} now={initial?.now} />
        </ScreenBoundary>
      {:else if route === 'friend' && SHOW_FRIENDS && friendHandle}
        {#key friendHandle}
          <ScreenBoundary screen="friend">
            <FriendProfile handle={friendHandle} onback={() => navTo('friends')} onanalyse={analyseFriendGame} now={initial?.now} />
          </ScreenBoundary>
        {/key}
      {:else if route === 'settings'}
        <ScreenBoundary screen="settings">
          <SettingsView onnav={(r) => navTo(r)} />
        </ScreenBoundary>
      {:else if route === 'welcome'}
        {#key welcomeKey}
          <ScreenBoundary screen="welcome">
            <WelcomeView
              mode={welcomeMode}
              showTrainer={SHOW_TRAINER && offers(capabilities, 'trainer')}
              showFriends={SHOW_FRIENDS && capabilities.friends}
              onnav={(r) => navTo(r)}
              onopen={openFromWelcome}
            />
          </ScreenBoundary>
        {/key}
      {/if}
    {/if}
  </main>
</div>

<!-- Overlaid rather than placed in the layout: every screen needs the backend,
     so this has to be visible from all of them without any of them reserving
     space for a bar that is almost never there. -->
{#if PLATFORM === 'web'}
  <!-- WEB-1b C1, C4 (WEB.md "WEB-1b"): the website's own words. A start waiting for the library says so; a stop says
       "Reload the page" (a reload is what restarts a web page), not the desktop's "Quit and reopen" -->
  {#if ownerNotice.shown}
    <OtherTab />
  {:else if webStart.held && backend !== 'up'}
    <div class="banner backend-banner down" role="alert" data-testid="web-held">
      Zugzwang is still open in another tab or window, so its library could not be opened here. Close it, then reload the page.
      <button class="banner-x" onclick={() => location.reload()}>Reload</button>
    </div>
  {:else if backend === 'restarting'}
    <div class="banner backend-banner" role="status">
      <span class="pulse-dot"></span> Zugzwang stopped working in this tab. Restarting…
    </div>
  {:else if backend === 'down'}
    <div class="banner backend-banner down" role="alert" data-testid="web-down">
      Zugzwang stopped working in this tab. Reload the page.
      <button class="banner-x" onclick={() => location.reload()}>Reload</button>
    </div>
  {:else if webStart.waiting}
    <div class="banner backend-banner" role="status" data-testid="web-library-wait">
      <span class="pulse-dot"></span> Opening your library: another page of Zugzwang is letting go of it…
    </div>
  {/if}
{:else if backend === 'restarting'}
  <div class="banner backend-banner" role="status">
    <span class="pulse-dot"></span> The engine backend stopped. Restarting…
  </div>
{:else if backend === 'down'}
  <div class="banner backend-banner down" role="alert">
    The engine backend stopped and could not be restarted. Quit and reopen Zugzwang.
  </div>
{/if}

<!-- UX-2 (43): the bottom notices in one column, newest last, under every modal's scrim: the first-run hint, the update
     notice (beta builds), the relabel banner -->
<NoticeStack>
  {#if !spawnError}<HintLine {route} />{/if}
  <UpdateCheck />
  <!-- UPDATE-1 (U7, U9): the rules file's banner, and the message of a site whose Sync is off -->
  <RulesNotice />
  {#if PLATFORM === 'web'}<WebEngineNotice /><MemoryNotice />{/if}
  <!-- WEB-1b C5: a newer build is deployed and this tab is busy (else it reloaded itself) -->
  {#if PLATFORM === 'web' && webUpdate.ready}
    <div class="banner" role="status" use:stacked data-testid="web-update">
      A new version of Zugzwang is ready.
      <button class="banner-x" onclick={() => location.reload()}>Reload</button>
    </div>
  {/if}
  <!-- REPORTS-1 (R4-R6): "Something went wrong." with "Send a report", the latest one -->
  <ReportLine />
  <!-- Relabel on update (BETA item 5) -->
  {#if relabel && !relabelDismissed && (relabel.state === 'running' || relabel.state === 'done' || relabel.state === 'error')}
    <div class="banner relabel" class:down={relabel.state === 'error'} role="status" use:stacked>
      {#if relabel.state === 'running'}
        <span class="pulse-dot"></span>
        Updating move labels to the new classifier: {relabel.done} of {relabel.total} games.
        A backup was taken first; you can keep using the app.
      {:else if relabel.state === 'done'}
        Move labels updated for {relabel.result?.runs ?? 0} games
        ({relabel.result?.labelsChanged ?? 0} labels changed). Backup: {relabel.result?.backup}
        <button class="banner-x" onclick={() => (relabelDismissed = true)}>Dismiss</button>
      {:else}
        Could not update move labels: {relabel.error}. Your games are unchanged where the update
        did not reach them.
        <button class="banner-x" onclick={() => (relabelDismissed = true)}>Dismiss</button>
      {/if}
    </div>
  {/if}
</NoticeStack>
{#if !touch.on}<CommandMenu />{/if}
{#if reports.dialog}<ReportDialog />{/if}
{#if sheetOpen && !touch.on}<ShortcutsSheet onclose={() => (sheetOpen = false)} />{/if}
{#if PLATFORM === 'web' && webEngine.sheet}<PhoneReviewSheet />{/if}
{#if meterOn}<FrameMeter />{/if}
<svelte:window onkeydown={onGlobalKey} />

<!-- only while the backend is up: when it is not, the backend banner above says so in the same place -->
{#if friendGameError && route === 'friend' && backend === 'up'}
  <div class="banner backend-banner down" role="alert">
    Could not open that game: {friendGameError}
    <button class="banner-x" onclick={() => (friendGameError = null)}>Dismiss</button>
  </div>
{/if}

{#if positionDialog}
  <!-- Home's door to Analyse a position: the Games popover, shown as a dialog -->
  <div class="dialog-veil" role="presentation" onclick={cancelPositionDialog}>
    <div class="dialog" role="presentation" onclick={(e) => e.stopPropagation()}>
      <PositionPopover
        onanalyse={(fen) => {
          positionDialog = false
          openFenReview(fen, 'home')
        }}
        onplay={(fen) => {
          positionDialog = false
          playFromFen(fen)
        }}
        oncancel={cancelPositionDialog}
        ongame={(id) => {
          positionDialog = false
          openImportedGame(id, 'home')
        }}
      />
    </div>
  </div>
{/if}

<style>
  .shell {
    height: 100vh;
    display: flex;
  }
  /* WEB-1c C2: on the website's phone layout every control is a touch target 44 px tall (a dense list, the engine lines'
     30 px rows, excepted; the short ones are 44 px wide in their own components: a min-width here would let a flex row squeeze a
     button below its text), and a text box's text is 16 px (iOS zooms the page on a smaller one) */
  :global(html.phone button:not(.lrow):not([data-dense])),
  :global(html.phone [role='button']:not([data-dense])),
  :global(html.phone select),
  :global(html.phone summary) {
    min-height: 44px;
  }
  /* WB10-WB12: a screen's title on a phone is 17 px semibold */
  :global(html.phone .content header h1) {
    font-size: 17px;
    font-weight: 600;
  }
  :global(html.phone label:has(> input[type='checkbox'])),
  :global(html.phone label:has(> input[type='radio'])) {
    min-height: 44px;
  }
  :global(html.phone input[type='text']),
  :global(html.phone input[type='search']),
  :global(html.phone input:not([type])),
  :global(html.phone select),
  :global(html.phone textarea) {
    font-size: 16px;
  }
  /* WEB-1 E: a phone's content ends above the bottom tabs */
  .shell.phone {
    height: calc(100dvh - var(--phone-tabs, 56px));
  }
  .shell.phone.notabs {
    height: 100dvh;
  }

  .content {
    flex: 1;
    min-width: 0;
    background: var(--bg);
    display: flex;
    flex-direction: column;
    overflow: auto;
    padding-bottom: var(--notice-clearance, 0px);   /* WEB-1 E: a bottom notice never covers the content's last row */
  }
  .screen {
    height: 100%;
    flex: 1 1 auto;
    min-height: 0;
  }
  .spawn-error {
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--loss);
    user-select: text;
  }

  /* a notice's look: the top banners and the relabel banner (in the bottom notices' column). DESIGN-1 (checker 1): and every notice a
     component draws in the column (WebEngineNotice, MemoryNotice), which App's scoped rule never reached */
  .banner,
  :global(.notice-stack .banner) {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-5);      /* UX-2 (42): was 9px 16px */
    font: var(--body);
    color: var(--text);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
  }
  .backend-banner {
    position: fixed;
    top: var(--space-4);
    left: 50%;
    transform: translateX(-50%);
    z-index: 1050;                               /* UX-2 (43): a notice, under every modal's scrim (1060) */
    animation: pop var(--motion-standard) var(--ease);
  }
  /* DESIGN-1 C4: its own "rise" entrance dropped: NoticeStack's rule (d1-rise) brings in every notice in the column, this one too */
  .banner.relabel {
    max-width: min(760px, calc(100vw - 32px));
    flex-wrap: wrap;
  }
  .banner-x,
  :global(.notice-stack .banner-x) {
    border: none;
    background: none;
    padding: 0 0 0 var(--space-2);
    color: var(--text-2);                        /* UX-2 (44): dimmer than its hover (it was --text already) */
    cursor: pointer;
    font: var(--secondary);
  }
  .banner-x:hover,
  :global(.notice-stack .banner-x:hover) {
    color: var(--text);
  }
  .banner.down,
  :global(.notice-stack .banner.down) {
    color: var(--loss);
    border-color: var(--loss);
  }

  /* ── Analyse a position, as a dialog ── */
  .dialog-veil {
    position: fixed;
    inset: 0;
    z-index: 1060;                               /* UX-2 (43): a modal, above every notice (1050) */
    display: grid;
    place-items: center;
    background: var(--scrim);
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-D): the dimming fades in, as app.css's .scrim */
  }
  /* UX-2 (37): the top banners' entrance keeps the translateX(-50%) that centres them, so they rise in place instead of sliding
     in from the side (a function list unlike the element's own is interpolated as a matrix) */
  @keyframes pop {
    from {
      opacity: 0;
      transform: translateX(-50%) translateY(8px) scale(0.98);
    }
  }
</style>
