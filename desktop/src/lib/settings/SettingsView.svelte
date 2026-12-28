<script lang="ts">
  /**
   * Settings, rebuilt (UI-BUILD-2 E1; DESIGN.md "Settings", rulings 17 and 20; mockup
   * design/mockups/MinimalSettings.html): Accounts, Game sync, Engine, Opening book,
   * Appearance, then the existing features the mockup leaves out (About; "Fix game colours" left Settings with FIX-B6 CR1: the repair runs by itself when a username is added or changed) at the
   * foot in the same language. Every figure is read from sync_status, engine_status,
   * books_status or the last-sync stamps; a part with no data is not drawn.
   */
  import Placeholder from '../ui/Placeholder.svelte'
  import { onDestroy, onMount } from 'svelte'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import { accounts, saveAccounts, validateUsername } from '../settings.svelte'
  import { lastSynced, markSynced } from '../gamesFilter.svelte'
  import { pickEngine } from '../pick'
  import { registerCommands } from '../shell/commands.svelte'
  import {
    sidecar,
    api,
    type EngineStatus,
    type SyncDoneEvent,
    type SyncErrorEvent,
    type SyncProgressEvent,
    type SyncStatus,
    type SyncWarningEvent,
  } from '../api'
  import { addSyncWarning, syncWarningLines, type SyncWarning } from '../syncWarnings'
  import { RunGuard } from '../background/runGuard'
  import {
    DEPTH_LINE,
    WEB_DEPTH_LINE,
    SOURCE_NAME,
    attentionLine,
    checkLine,
    checksAnswered,
    checksFailed,
    checksStarted,
    connected,
    engineSource,
    engineTitle,
    finishedText,
    importedLine,
    progressFraction,
    progressText,
    waitingLine,
    type CheckState,
    type Source,
  } from './settingsModel'
  import BookSection from './BookSection.svelte'
  import HumanlikeSection from './HumanlikeSection.svelte'
  import AppearanceSection from './AppearanceSection.svelte'
  import BoardPlaySection from './BoardPlaySection.svelte'
  import ReviewPrefsSection from './ReviewPrefsSection.svelte'
  import SoundSection from './SoundSection.svelte'
  import AboutSection from './AboutSection.svelte'
  import FriendsSection from './FriendsSection.svelte'
  import BackupsSection from './BackupsSection.svelte'
  import LibrarySection from './LibrarySection.svelte'
  import LineChecksSection from './LineChecksSection.svelte'
  import { tour } from '../welcome/welcome.svelte'
  import { SHOW_FRIENDS, SHOW_LINE_CHECK } from '../build'
  import { PLATFORM, capabilities, type SettingsSection } from '../platform'
  import { jobs } from '../background/jobs.svelte'
  import { phone } from '../web/phone.svelte'
  import { tick } from 'svelte'
  /** WEB-0 B1: the sections this platform has (lib/platform.ts); the desktop has every one */
  const has = (s: SettingsSection): boolean => capabilities.settings.includes(s)
  /** the order the sections are drawn in: the website's list as platform.ts gives it; the desktop's as this file has them */
  const FILE_ORDER: SettingsSection[] = ['accounts', 'sync', 'library', 'engine', 'book', 'appearance', 'boardPlay', 'review', 'sound', 'friends', 'maia', 'backups', 'tour', 'about']
  const sectionOrder: SettingsSection[] = PLATFORM === 'web' ? capabilities.settings : FILE_ORDER

  // ── WEB-1c C2 (WB11): on a phone, Settings is a list of its sections, each its own page ──
  const TITLE: Record<SettingsSection, string> = {
    accounts: 'Accounts', sync: 'Game sync', library: 'Your library', engine: 'Engine', book: 'Opening book',
    appearance: 'Appearance', boardPlay: 'Board and play', review: 'Review', sound: 'Sound', friends: 'Friends',
    maia: 'Humanlike model', backups: 'Backups', tour: 'Getting started', about: 'About',
  }
  const GROUPS: SettingsSection[][] = [['accounts', 'sync', 'library'], ['appearance', 'boardPlay', 'review', 'sound'], ['tour', 'about']]
  const phoneGroups = $derived.by(() => {
    const shownHere = sectionOrder.filter((k) => k !== 'friends' || SHOW_FRIENDS)
    const grouped = GROUPS.map((g) => g.filter((k) => shownHere.includes(k))).filter((g) => g.length)
    const rest = shownHere.filter((k) => !GROUPS.flat().includes(k))
    return rest.length ? [...grouped, rest] : grouped
  })
  let page = $state<SettingsSection | null>(null)
  const shown = $derived<SettingsSection[]>(phone.on ? (page ? [page] : []) : sectionOrder)
  async function openPage(k: SettingsSection | null) {
    page = k
    await tick()
    document.querySelector<HTMLElement>('.settings')?.scrollTo?.({ top: 0 })
  }
  /** a section's row: what it holds now, in a few words */
  function rowSub(k: SettingsSection): string {
    if (k === 'accounts') {
      const named = [accounts.chesscom && `Chess.com: ${accounts.chesscom}`, accounts.lichess && `Lichess: ${accounts.lichess}`].filter(Boolean)
      return named.length ? named.join(' · ') : 'Add your usernames'
    }
    if (k === 'sync') return (status && sources.length ? importedLine(status, sources, lastSynced) : null) ?? 'Bring in new games'
    return ({
      library: 'Kept in this browser · download a copy', engine: 'Stockfish', book: 'Book moves and the trainer',
      appearance: 'Theme and board', boardPlay: 'How moves are made and shown', review: 'What Review shows and how',
      sound: 'Move sounds', friends: 'Your handle and chat', maia: 'The humanlike model', backups: 'Copies to go back to',
      tour: 'The short tour again', about: 'Version, privacy, counts and reports',
    } as Record<string, string>)[k] ?? ''
  }

  interface Props {
    onnav?: (route: 'games') => void
  }
  let { onnav }: Props = $props()

  // ── accounts: a draft, saved on Save ────────────────────────────────────────
  let chesscom = $state(accounts.chesscom)
  let lichess = $state(accounts.lichess)
  let saved = $state(false)
  let chesscomInput: HTMLInputElement | undefined = $state()
  const errors = $derived({ chesscom: validateUsername(chesscom), lichess: validateUsername(lichess) })
  const valid = $derived(errors.chesscom === null && errors.lichess === null)
  const dirty = $derived(lichess.trim() !== accounts.lichess || chesscom.trim() !== accounts.chesscom)
  function save() {
    if (!valid || !dirty) return
    saveAccounts(lichess, chesscom)
    lichess = accounts.lichess
    chesscom = accounts.chesscom
    saved = true
    void refreshSync()
    void checkSaved()
  }

  // ── the username check (UI-BUILD-3 G, ruling 5): after the save, never before it ──
  let checks = $state<Record<Source, CheckState | null>>({ chesscom: null, lichess: null })
  // the names the checks are about: a field edited since shows no stale answer
  let checkedNames = $state({ chesscom: '', lichess: '' })
  let checkToken = 0
  async function checkSaved() {
    const names = { chesscom: accounts.chesscom, lichess: accounts.lichess }
    const token = ++checkToken
    const started = checksStarted(names)
    checks = started
    checkedNames = names
    if (!started.chesscom && !started.lichess) return
    try {
      const reply = await api.checkUsernames(names)
      if (token === checkToken) checks = checksAnswered(started, reply)
    } catch (e) {
      if (token === checkToken) checks = checksFailed(started, e instanceof Error ? e.message : String(e))
    }
  }
  const lines = $derived({
    chesscom: chesscom.trim() === checkedNames.chesscom ? checkLine('chesscom', checkedNames.chesscom, checks.chesscom) : null,
    lichess: lichess.trim() === checkedNames.lichess ? checkLine('lichess', checkedNames.lichess, checks.lichess) : null,
  })

  // ── game sync ───────────────────────────────────────────────────────────────
  let status = $state<SyncStatus | null>(null)
  let statusError = $state<string | null>(null)
  type Phase = 'idle' | 'running' | 'finished' | 'failed'
  let phase = $state<Phase>('idle')
  let progress = $state<SyncProgressEvent | null>(null)
  let runDone = $state<SyncDoneEvent[]>([])
  let runErrors = $state<string[]>([])
  let warnings = $state<SyncWarning[]>([])
  let cancelError = $state<string | null>(null)
  const sources = $derived(connected(accounts))
  // COACH-2 D (ruling CB2): a status never revives a run whose end was announced, and one saying nothing runs closes
  // a card still showing one
  const guard = new RunGuard()
  const canSync = $derived(
    sources.length > 0 && !dirty && phase !== 'running' && !guard.live(status ? { running: status.syncing, run: status.run } : null),
  )

  async function refreshSync() {
    const asked = guard.ask()
    try {
      status = await api.syncStatus()
      statusError = null
      const v = guard.verdict({ running: status.syncing, run: status.run }, asked, phase === 'running')
      if (v === 'revive') {
        guard.started()
        phase = 'running'
        // WEB-1 E (the checker's round 11): Settings opened during a review run started in Games knows it from the job store
        webReview = PLATFORM === 'web' && (jobs.now.sync?.kind === 'analyse' || jobs.now.sync?.phase === 'analyzing')
      } else if (v === 'close' && phase === 'running') {
        phase = runErrors.length ? 'failed' : 'finished'
        progress = null
      }
    } catch (e) {
      statusError = e instanceof Error ? e.message : String(e)
    }
  }

  /** WEB-1 C: a sync reads each account's games from its last completed sync on; *full* checks the whole history */
  async function syncNow(full = false) {
    if (!canSync) return
    webReview = false                                  // a sync, never a review (WEB-1 E, the checker's round 12)
    runDone = []
    runErrors = []
    warnings = []
    cancelError = null
    progress = { phase: 'fetching', done: 0, total: 0 }
    phase = 'running'
    guard.started()
    try {
      await api.startSync(accounts.lichess, accounts.chesscom, full === true)
    } catch (e) {
      runErrors = [e instanceof Error ? e.message : String(e)]
      phase = 'failed'
      progress = null
    }
  }

  /** UX-1 C settings#17: a cancel the backend refused is said under the progress, not left as an unhandled rejection */
  function cancelSync() {
    cancelError = null
    api.cancelSync().catch((e) => (cancelError = e instanceof Error ? e.message : String(e)))
  }

  const label = (s: string) => SOURCE_NAME[s as Source] ?? ''
  // WEB-1 E (the checker's round 10): on the website an "analyzing" run is a review the user started in Games, not a sync
  let webReview = $state(false)
  $effect(() => {
    if (PLATFORM === 'web' && phase === 'running' && jobs.now.sync?.kind === 'analyse') webReview = true
  })
  const onProgress = (d: SyncProgressEvent) => {
    if (phase !== 'running') guard.started()
    if (phase !== 'running') webReview = PLATFORM === 'web' && d.phase === 'analyzing'
    progress = d
    phase = 'running'
  }
  const onDone = (d: SyncDoneEvent) => {
    runDone = [...runDone, d]
    if (d.source === 'lichess' || d.source === 'chesscom') markSynced(d.source)
    void refreshSync()
  }
  const onError = (d: SyncErrorEvent) => {
    runErrors = [...runErrors, d.source ? `${label(d.source)}: ${d.message}` : d.message]
  }
  const onWarning = (d: SyncWarningEvent) => (warnings = addSyncWarning(warnings, d))
  const onFinished = (d?: { run?: number }) => {
    guard.end(d?.run)
    if (phase === 'running') phase = runErrors.length ? 'failed' : 'finished'
    progress = null
    void refreshSync()
  }
  const onCancelled = (d?: { run?: number }) => {
    guard.end(d?.run)
    phase = 'idle'
    progress = null
  }

  // ── engine ──────────────────────────────────────────────────────────────────
  let engine = $state<EngineStatus | null>(null)
  let engineError = $state<string | null>(null)
  let picking = $state(false)
  let pickError = $state<string | null>(null)
  let pickNote = $state<string | null>(null)
  let pickFail = $state<string | null>(null)
  async function refreshEngine() {
    try {
      engine = await api.engineStatus()
      engineError = null
    } catch (e) {
      engineError = e instanceof Error ? e.message : String(e)
    }
  }
  async function chooseEngine() {
    // UX-1 C settings#18: "Checking…" does not open the picker again
    if (picking) return
    pickError = null
    pickNote = null
    pickFail = null
    // UX-1 C settings#17: a picker that fails to open is said, not left as an unhandled rejection
    let path: string | null
    try {
      path = await pickEngine()
    } catch (e) {
      pickFail = `The file picker did not open: ${e instanceof Error ? e.message : String(e)}`
      return
    }
    if (path === null) return
    picking = true
    try {
      const res = await api.setStockfishPath(path)
      await refreshEngine()
      // find_stockfish ranks the bundled binary ahead of a saved pick (CLAUDE.md), so say so
      // rather than show a choice that analysis will not use.
      if (engine?.path && engine.path !== res.path)
        pickNote = `Saved ${res.name || path}. The bundled Stockfish comes first while it is present, so analysis keeps using it.`
    } catch (e) {
      pickError = e instanceof Error ? e.message : String(e)
    } finally {
      picking = false
    }
  }

  let off: (() => void) | null = null
  const onEngineReady = () => void refreshEngine()
  onMount(() => {
    sidecar.on('sync_progress', onProgress)
    sidecar.on('sync_done', onDone)
    sidecar.on('sync_error', onError)
    sidecar.on('sync_warning', onWarning)
    sidecar.on('sync_finished', onFinished)
    sidecar.on('sync_cancelled', onCancelled)
    void refreshSync()
    void refreshEngine()
    // POLISH-1 D: the sidecar answers before Stockfish is up; its version is read again once `ready` says it is
    sidecar.on('ready', onEngineReady)
    off = registerCommands('settings', () => [
      ...(canSync ? [{ id: 'settings-sync', group: 'Actions', label: 'Sync now', run: () => syncNow() },
        { id: 'settings-sync-all', group: 'Actions', label: 'Check all games', run: () => syncNow(true) }] : []),
      { id: 'settings-engine', group: 'Actions', label: 'Use a different Stockfish binary', run: chooseEngine },
    ])
  })
  onDestroy(() => {
    sidecar.off('sync_progress', onProgress)
    sidecar.off('sync_done', onDone)
    sidecar.off('sync_error', onError)
    sidecar.off('sync_warning', onWarning)
    sidecar.off('sync_finished', onFinished)
    sidecar.off('sync_cancelled', onCancelled)
    sidecar.off('ready', onEngineReady)
    off?.()
  })

</script>

<div class="settings" class:phone={phone.on} class:web={PLATFORM === 'web'}>
  <header>
    {#if phone.on && page}
      <button type="button" class="pback" onclick={() => openPage(null)}>‹ Settings</button>
      <h1>{TITLE[page]}</h1>
    {:else}
      <h1>Settings</h1>
    {/if}
  </header>

  <main class:ppage={phone.on && !!page}>
    {#snippet sec_accounts()}
    {#if has('accounts')}
      <section aria-labelledby="s-accounts">
        <div class="lead">
          <h2 id="s-accounts">Accounts</h2>
          <p>Your usernames, so your games can be imported.</p>
        </div>
        <div class="body">
          <label class="acct">
            <span class="name">Chess.com</span>
            <input
              bind:this={chesscomInput}
              type="text"
              spellcheck="false"
              autocomplete="off"
              placeholder="Username"
              bind:value={chesscom}
              oninput={() => (saved = false)}
              onkeydown={(e) => e.key === 'Enter' && save()}
            />
            <span class="state" aria-live="polite">
              {#if errors.chesscom}<span class="err">{errors.chesscom}</span>
              {:else if lines.chesscom}<span class="check {lines.chesscom.tone}" title={lines.chesscom.detail}>{lines.chesscom.text}{#if lines.chesscom.detail}<span class="checkd">{lines.chesscom.detail}</span>{/if}</span>{/if}
            </span>
          </label>
          <label class="acct">
            <span class="name">Lichess</span>
            <input
              type="text"
              spellcheck="false"
              autocomplete="off"
              placeholder="Username"
              bind:value={lichess}
              oninput={() => (saved = false)}
              onkeydown={(e) => e.key === 'Enter' && save()}
            />
            <span class="state" aria-live="polite">
              {#if errors.lichess}<span class="err">{errors.lichess}</span>
              {:else if lines.lichess}<span class="check {lines.lichess.tone}" title={lines.lichess.detail}>{lines.lichess.text}{#if lines.lichess.detail}<span class="checkd">{lines.lichess.detail}</span>{/if}</span>{/if}
            </span>
          </label>
          <div class="row-actions">
            <Button disabled={!valid || !dirty} onclick={save}>Save</Button>
            {#if saved && !dirty}<span class="note">Saved</span>{:else if dirty && valid}<span class="note">Not saved yet</span>{/if}
          </div>
        </div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_sync()}
    {#if has('sync')}
      <section aria-labelledby="s-sync">
        <div class="lead">
          <h2 id="s-sync">Game sync</h2>
          <p>{PLATFORM === 'web' ? 'Brings in new games. You choose which to review.' : 'Imports new games and analyses them.'}</p>
        </div>
        <div class="body">
          {#if sources.length === 0}
            <EmptyState
              sentence="No account to sync yet."
              sub={phone.on ? 'Add your Chess.com or Lichess username in Accounts.' : 'Add your Chess.com or Lichess username above, then Save.'}
              action={{ label: 'Add a username', run: () => (phone.on ? void openPage('accounts').then(() => chesscomInput?.focus()) : chesscomInput?.focus()) }}
            />
          {:else if statusError && !status}
            <EmptyState
              tone="error"
              sentence="Your sync status could not be read."
              sub={statusError}
              action={{ label: 'Try again', run: refreshSync }}
            />
          {:else if !status}
            <!-- POLISH-1 D: the sync row as it will stand, its two lines placeholders -->
            <div class="sync-row" data-testid="skeleton" data-section="sync" role="status" aria-busy="true" aria-label="Reading your games">
              <div>
                <div class="strong"><Placeholder w="240px" /></div>
                <div class="sub"><Placeholder w="320px" /></div>
              </div>
              <Button variant="primary" disabled>Sync now</Button>
            </div>
          {:else}
            <!-- DESIGN-1 C4 (DS-D): the row fades in slightly as it replaces its skeleton -->
            <div class="sync-row arrive" data-section="sync">
              <div>
                <div class="strong">{waitingLine(status, sources)}</div>
                <div class="sub">{importedLine(status, sources, lastSynced)}</div>
              </div>
              <!-- one primary per screen: with no engine, choosing one is it (the app's; the website's sync needs none: WEB-1c C2) -->
              <div class="sync-actions">
                <!-- WEB-1 C: the whole history, for a game a sync from the last one did not bring in -->
                <Button variant="ghost" disabled={!canSync || phase === 'running'} onclick={() => syncNow(true)} title="Fetch every game of your accounts again, not only those since the last sync">Check all games</Button>
                <Button variant={PLATFORM !== 'web' && engine && !engine.ok ? 'ghost' : 'primary'} disabled={!canSync} onclick={() => syncNow()}>Sync now</Button>
              </div>
            </div>
            {#if dirty}<p class="quiet">Save your usernames before syncing.</p>{/if}
            <!-- WEB-1c C2: no tooltips on a touch screen: Check all games says what it does in words there -->
            {#if phone.on}<p class="quiet">Check all games fetches every game of your accounts again, not only those since the last sync.</p>{/if}
            {#if attentionLine(status, sources)}<p class="quiet">{attentionLine(status, sources)}</p>{/if}
            {#if phase === 'running'}
              <EmptyState
                sentence={webReview && !progress ? 'Reviewing games at depth 14…' : progressText(progress)}
                sub={PLATFORM !== 'web' ? 'You can keep using the app; new games appear as they are analysed.' : webReview || progress?.phase === 'analyzing' ? 'You can keep using the site; each game\'s review appears as it finishes.' : 'You can keep using the site; new games appear as they come in.'}
                progress={progressFraction(progress)}
                action={{ label: 'Cancel', run: cancelSync }}
              />
              {#if cancelError}<p class="quiet err">The {webReview ? 'review' : 'sync'} could not be cancelled: {cancelError}</p>{/if}
            {:else if phase === 'finished'}
              <EmptyState
                sentence={webReview && runDone.every((d) => !d.new && !d.analyzed) ? 'Review finished: no game was reviewed.' : finishedText(runDone)}
                sub={syncWarningLines(warnings, label).join(' ') || null}
                action={{ label: 'Open Games', run: () => onnav?.('games') }}
              />
            {:else if phase === 'failed'}
              <EmptyState
                tone="error"
                sentence={webReview ? 'The review stopped.' : 'The sync stopped.'}
                sub={[...runErrors, ...syncWarningLines(warnings, label)].join(' ')}
                action={webReview ? { label: 'Open Games', run: () => onnav?.('games') } : { label: 'Try again', run: () => syncNow() }}
              />
            {/if}
          {/if}
          <p class="quiet">{PLATFORM === 'web' ? WEB_DEPTH_LINE : DEPTH_LINE}</p>
        </div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_library()}
    {#if has('library')}
      <section aria-labelledby="s-library">
        <div class="lead">
          <h2 id="s-library">Your library</h2>
          <p>Your games, reviews and Practice, kept in this browser.</p>
        </div>
        <div class="body"><LibrarySection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_engine()}
    {#if has('engine')}
      <section aria-labelledby="s-engine">
        <div class="lead">
          <h2 id="s-engine">Engine</h2>
          <p>Stockfish plays your games and analyses them.</p>
        </div>
        <div class="body">
          {#if engineError && !engine}
            <EmptyState
              tone="error"
              sentence="The engine's status could not be read."
              sub={engineError}
              action={{ label: 'Try again', run: refreshEngine }}
            />
          {:else if !engine}
            <!-- POLISH-1 D: the engine row as it will stand -->
            <div class="engine" data-section="engine" role="status" aria-busy="true" aria-label="Looking for Stockfish">
              <div>
                <div class="strong dotted"><span class="dot" aria-hidden="true"></span><Placeholder w="120px" /></div>
                <div class="sub"><Placeholder w="200px" /></div>
              </div>
              <Button size="sm" disabled>Use a different binary</Button>
            </div>
          {:else if !engine.ok}
            <EmptyState
              tone="error"
              sentence="Stockfish was not found, so play and analysis are off."
              sub="Choose a Stockfish binary on this computer; it is checked before it is used."
              action={{ label: picking ? 'Checking…' : 'Choose a Stockfish binary', run: chooseEngine, primary: true }}
            />
          {:else}
            <div class="engine arrive" data-section="engine">
              <div>
                <div class="strong dotted"><span class="dot win" aria-hidden="true"></span>{engineTitle(engine)}</div>
                <div class="sub" title={engine.path ?? ''}>{engineSource(engine)}</div>
              </div>
              <Button size="sm" disabled={picking} onclick={chooseEngine}>{picking ? 'Checking…' : 'Use a different binary'}</Button>
            </div>
          {/if}
          {#if pickError}
            <EmptyState
              tone="error"
              sentence="That file is not a usable Stockfish."
              sub={pickError}
              action={{ label: 'Choose another', run: chooseEngine }}
            />
          {/if}
          {#if pickNote}<p class="quiet">{pickNote}</p>{/if}
          {#if pickFail}<p class="quiet err">{pickFail}</p>{/if}
        </div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_book()}
    {#if has('book')}
      <section aria-labelledby="s-book">
        <div class="lead">
          <h2 id="s-book">Opening book</h2>
          <p>Labels book moves and runs the opening trainer. Downloads from GitHub.</p>
        </div>
        <div class="body"><BookSection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_appearance()}
    {#if has('appearance')}
      <section aria-labelledby="s-appearance">
        <div class="lead">
          <h2 id="s-appearance">Appearance</h2>
          <p>How the board looks everywhere in the app.</p>
        </div>
        <div class="body"><AppearanceSection /></div>
      </section>
    {/if}
    {/snippet}

    <!-- UX-2 B (the read's 56, decided): the ruled order (Accounts, Game sync, Engine, Opening book, Appearance), then the
         sections added since, in the order they had among themselves -->
    {#snippet sec_boardPlay()}
    {#if has('boardPlay')}
      <section aria-labelledby="s-board-play">
        <div class="lead">
          <h2 id="s-board-play">Board and play</h2>
          <p>{PLATFORM === 'web' ? 'How you move pieces and what the board shows, in Review, Practice and Puzzles.' : 'How you move pieces and what the board shows, in Play, Review, Puzzles and the trainer.'}</p>
        </div>
        <div class="body"><BoardPlaySection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_review()}
    {#if has('review')}
      <section aria-labelledby="s-review">
        <div class="lead">
          <h2 id="s-review">Review</h2>
          <p>What Review shows as you step through a game.</p>
        </div>
        <div class="body"><ReviewPrefsSection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_sound()}
    {#if has('sound')}
      <section aria-labelledby="s-sound">
        <div class="lead">
          <h2 id="s-sound">Sound</h2>
          <p>Move sounds in Play, Review, Puzzles and the trainer.</p>
        </div>
        <div class="body"><SoundSection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_friends()}
    {#if SHOW_FRIENDS && has('friends')}
      <section aria-labelledby="s-friends">
        <div class="lead">
          <h2 id="s-friends">Friends</h2>
          <p>Your handle, what friends can see, and chat.</p>
        </div>
        <div class="body"><FriendsSection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_maia()}
    {#if has('maia')}
      <section aria-labelledby="s-maia">
        <div class="lead">
          <h2 id="s-maia">Humanlike model</h2>
          <p>Maia-3 plays the coach in Spar and Play's Humanlike opponent. Downloads from GitHub.</p>
        </div>
        <div class="body"><HumanlikeSection /></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_backups()}
    {#if has('backups')}
      <section aria-labelledby="s-backups">
        <div class="lead">
          <h2 id="s-backups">Backups</h2>
          <p>Copies of your games and their analysis, to go back to.</p>
        </div>
        <div class="body"><BackupsSection />{#if SHOW_LINE_CHECK}<LineChecksSection />{/if}</div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_tour()}
    {#if has('tour')}
      <section aria-labelledby="s-tour">
        <div class="lead">
          <h2 id="s-tour">Getting started</h2>
          <p>The walkthrough, and the one-line hints in each section.</p>
        </div>
        <div class="body"><div><Button size="sm" onclick={() => tour.show()}>Show me around again</Button></div></div>
      </section>
    {/if}
    {/snippet}

    {#snippet sec_about()}
    {#if has('about')}
      <section aria-labelledby="s-about" class="last">
        <div class="lead">
          <h2 id="s-about">About</h2>
          <p>This build, its files and its licences.</p>
        </div>
        <div class="body"><AboutSection /></div>
      </section>
    {/if}
    {/snippet}

    <!-- WEB-1 E: the sections in the platform's order (the website's is the prompt's: Accounts, Game sync, Appearance, Board
         and play, Review, Sound, Getting started, Your library, About); the desktop's stays the file's order above -->
    {#if phone.on && !page}
      <!-- WEB-1c C2 (WB11): the sections as a list, in groups; each row opens its own page -->
      <nav class="plist" aria-label="Settings sections">
        {#each phoneGroups as grp, gi (gi)}
          <div class="pgroup">
            {#each grp as k (k)}
              <button type="button" class="prow" data-testid={`settings-row-${k}`} onclick={() => openPage(k)}>
                <span class="ptext"><span class="pt">{TITLE[k]}</span><span class="ps">{rowSub(k)}</span></span>
                <span class="chev" aria-hidden="true">›</span>
              </button>
            {/each}
          </div>
        {/each}
      </nav>
    {/if}
    {#each shown as k (k)}
      {#if k === 'accounts'}{@render sec_accounts()}
      {:else if k === 'sync'}{@render sec_sync()}
      {:else if k === 'library'}{@render sec_library()}
      {:else if k === 'engine'}{@render sec_engine()}
      {:else if k === 'book'}{@render sec_book()}
      {:else if k === 'appearance'}{@render sec_appearance()}
      {:else if k === 'boardPlay'}{@render sec_boardPlay()}
      {:else if k === 'review'}{@render sec_review()}
      {:else if k === 'sound'}{@render sec_sound()}
      {:else if k === 'friends'}{@render sec_friends()}
      {:else if k === 'maia'}{@render sec_maia()}
      {:else if k === 'backups'}{@render sec_backups()}
      {:else if k === 'tour'}{@render sec_tour()}
      {:else if k === 'about'}{@render sec_about()}
      {/if}
    {/each}
  </main>
</div>

<style>
  .settings {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    overflow-y: auto;
  }
  header {
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    padding: 0 var(--space-5) 0 var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  main {
    padding: var(--space-1) var(--space-8) var(--space-8);
    max-width: 900px;
    width: 100%;
    box-sizing: border-box;
  }
  section {
    display: grid;
    grid-template-columns: 240px minmax(0, 1fr);
    gap: var(--space-8); /* UX-2 B (58): 32 px snapped to the scale's largest step */
    padding: var(--space-7) 0;
    border-bottom: 1px solid var(--border);
  }
  section.last {
    border-bottom: 0;
  }
  h2 {
    margin: 0;
    font: var(--body-strong);
  }
  .lead p {
    margin: var(--space-1) 0 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .body {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .acct {
    display: grid;
    /* the third column is the mockup's 140px widened for the username check's longer lines
       (UI-BUILD-3 G): "No Chess.com player named …" on one line */
    grid-template-columns: 140px minmax(0, 1fr) 200px;
    align-items: center;
    gap: var(--space-4);
  }
  .name {
    color: var(--text-2);
  }
  input {
    font: var(--body);
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-3); /* UX-2 B (58): 6 px 10 px → 6 px 8 px */
    color: var(--text);
    user-select: text;
    min-width: 0;
  }
  input::placeholder {
    color: var(--text-3);
  }
  input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .state {
    font: var(--secondary);
  }
  .err {
    color: var(--loss);
  }
  /* The check's answer (as the mockup's "Found"): secondary text after a 6px dot, green when
     found, red when the site has no such player, grey when it could not be asked; none while
     checking. */
  /* WEB-1 E (C9's touch list): the reason behind "Couldn't reach … to check" was in the tooltip only */
  .checkd {
    color: var(--text-3);
  }
  .check {
    display: inline-flex;
    align-items: baseline;
    gap: var(--space-2);
    color: var(--text-2);
  }
  .check::before {
    content: '';
    flex: none;
    width: 6px;
    height: 6px;
    border-radius: var(--radius-round);
    transform: translateY(-1px);
    background: var(--draw);
  }
  .check.found::before {
    background: var(--win);
  }
  .check.missing::before {
    background: var(--loss);
  }
  .check.checking,
  .check.unreachable {
    color: var(--text-3);
  }
  .check.checking::before {
    display: none;
  }
  .row-actions {
    display: flex;
    align-items: center;
    gap: var(--space-4);
  }
  .note,
  .quiet {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .sync-row,
  .engine {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .engine {
    padding: var(--space-3) var(--space-4); /* UX-2 B (58): 10 px 12 px → 8 px 12 px */
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .strong {
    font-weight: 500;
  }
  .sub {
    color: var(--text-3);
    font: var(--secondary);
  }
  .dotted {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .dot {
    width: 6px;
    height: 6px;
    border-radius: var(--radius-round);
    flex: none;
  }
  .dot.win {
    background: var(--win);
  }
  .sync-actions {
    display: flex;
    gap: var(--space-3);
    align-items: center;
    flex-shrink: 0;
  }
  /* ── WEB-1c C2 (WB11): Settings on a phone: a list of sections, each its own page; one column inside a page, each label
     above a box the page's width (16 px text, so phones do not zoom), the username check under its box, buttons the page's
     width and 48 px tall ── */
  .settings.phone header {
    padding: 0 var(--space-4);
    gap: var(--space-2);
  }
  .pback {
    flex: none;
    min-height: 44px;
    padding: 0 var(--space-2) 0 0;
    background: transparent;
    border: 0;
    color: var(--text-2);
    font: var(--body);
    font-size: 15px;
    cursor: pointer;
  }
  .settings.phone main {
    padding: var(--space-4) var(--space-4) var(--space-8);
    max-width: none;
  }
  /* WB11: a section's own page has 16 px sides, the list 14 */
  .settings.phone main.ppage {
    padding-left: var(--space-5);
    padding-right: var(--space-5);
  }
  .plist {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .pgroup {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    background: var(--surface);
    overflow: hidden;
  }
  .prow {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    width: 100%;
    min-height: 57px;
    padding: var(--space-2) var(--space-5);
    background: transparent;
    border: 0;
    border-bottom: 1px solid var(--border);
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  /* above the phone's touch rule (html.phone button: 44 px), which this selector outranks */
  .settings.phone .plist .prow {
    min-height: 57px;
  }
  .pgroup .prow:last-child {
    border-bottom: 0;
  }
  .ptext {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .pt {
    font-size: 15px;
  }
  .ps {
    color: var(--text-3);
    font-size: 12.5px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .chev {
    flex: none;
    color: var(--text-3);
    font-size: 18px;
  }
  .settings.phone section {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
    padding: 0;
    border-bottom: 0;
  }
  .settings.phone .lead h2 {
    display: none;
  }
  .settings.phone .lead p {
    margin: 0;
    font-size: 14px;
  }
  /* WEB-1c C2 (the checker's round 1): the website in a narrow window that is not a phone (a tablet at 768 px): the account row's three
     columns left the box no width (B3's cause): label, box and check stacked, the section's columns too */
  @media (max-width: 900px) {
    .settings.web section {
      grid-template-columns: minmax(0, 1fr);
    }
    .settings.web .acct {
      grid-template-columns: minmax(0, 1fr);
      gap: var(--space-2);
    }
    .settings.web .acct input {
      font-size: 16px;
    }
  }
  .settings.phone .acct {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: var(--space-2);
  }
  .settings.phone .acct input {
    box-sizing: border-box;
    width: 100%;
    height: 46px;
    padding: 0 var(--space-4);
    font-size: 16px;
    border-radius: var(--radius-panel);
  }
  .settings.phone .state:empty {
    display: none;
  }
  .settings.phone .row-actions {
    flex-direction: column;
    align-items: stretch;
  }
  /* WB11: the sync's status in its own card on a phone, the buttons under it */
  .settings.phone .sync-row > div:first-child {
    padding: var(--space-5);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    background: var(--surface);
  }
  .settings.phone .sync-row .strong {
    font-size: 17px;
  }
  /* Sync now first, then Check all games (WB11) */
  .settings.phone .sync-actions {
    flex-direction: column-reverse;
    align-items: stretch;
  }
  .settings.phone .row-actions :global(button),
  .settings.phone .sync-actions :global(button),
  .settings.phone .body > div > :global(button) {
    width: 100%;
    min-height: 48px;
  }
  .settings.phone .sync-row,
  .settings.phone .engine {
    flex-direction: column;
    align-items: stretch;
    gap: var(--space-3);
  }
</style>
