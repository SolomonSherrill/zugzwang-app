<script lang="ts">
  /**
   * FIX-1 E1 and E2 (owner, 2026-12-02): the welcome screen on a new install (no account linked, no games) and the
   * walkthrough while the games analyse.
   *
   * Welcome: a Chess.com and/or Lichess username, checked as Settings checks it (check_usernames; a name its site has
   * no player by stops Continue, a site that cannot be reached does not). Continue saves the names and starts the sync
   * (newest games first, as Settings' Sync now); Skip goes Home. Then three or four cards (reports; the coach; openings;
   * playing), each with Try it, skippable at any card, with the sync's progress. The latest game's report opens as soon
   * as it is analysed: at once when the cards are done or skipped, or from the progress line's button while they are on
   * view (decided for the owner: a card is not cut off mid-read). Try it leaves the walkthrough for that section.
   * "Show me around again" (Settings, ⌘K) opens the cards alone (mode 'tour').
   */
  import { onDestroy, onMount } from 'svelte'
  import Button from '../ui/Button.svelte'
  import {
    api,
    sidecar,
    type SyncDoneEvent,
    type SyncErrorEvent,
    type SyncProgressEvent,
  } from '../api'
  import { saveAccounts, validateUsername } from '../settings.svelte'
  import { markSynced } from '../gamesFilter.svelte'
  import { checkLine, checksAnswered, checksFailed, checksStarted, connected, type CheckState, type Source } from '../settings/settingsModel'
  import { markWelcomed } from './welcome.svelte'
  import { tourCards, tourProgressText, type TourRoute } from './welcomeModel'

  interface Props {
    mode: 'welcome' | 'tour'
    showTrainer: boolean
    showFriends: boolean
    onnav: (route: 'home' | TourRoute) => void
    onopen: (gameId: number) => void
  }
  let { mode, showTrainer, showFriends, onnav, onopen }: Props = $props()

  // svelte-ignore state_referenced_locally
  let step = $state<'form' | 'cards' | 'wait'>(mode === 'welcome' ? 'form' : 'cards')
  // svelte-ignore state_referenced_locally
  const cards = tourCards({ trainer: showTrainer, friends: showFriends })
  let at = $state(0)

  // ── the form ────────────────────────────────────────────────────────────────
  let chesscom = $state('')
  let lichess = $state('')
  let busy = $state(false)
  let checks = $state<Record<Source, CheckState | null>>({ chesscom: null, lichess: null })
  let checked = $state({ chesscom: '', lichess: '' })
  const errors = $derived({ chesscom: validateUsername(chesscom), lichess: validateUsername(lichess) })
  const canContinue = $derived(!busy && errors.chesscom === null && errors.lichess === null && (chesscom.trim() !== '' || lichess.trim() !== ''))
  const lines = $derived({
    chesscom: chesscom.trim() === checked.chesscom ? checkLine('chesscom', checked.chesscom, checks.chesscom) : null,
    lichess: lichess.trim() === checked.lichess ? checkLine('lichess', checked.lichess, checks.lichess) : null,
  })
  let sources = $state<Source[]>([])

  async function go() {
    if (!canContinue) return
    busy = true
    const names = { chesscom: chesscom.trim(), lichess: lichess.trim() }
    const started = checksStarted(names)
    checks = started
    checked = names
    try {
      checks = checksAnswered(started, await api.checkUsernames(names))
    } catch (e) {
      checks = checksFailed(started, e instanceof Error ? e.message : String(e))
    }
    if (checks.chesscom?.status === 'not_found' || checks.lichess?.status === 'not_found') {
      busy = false
      return
    }
    saveAccounts(names.lichess, names.chesscom)
    markWelcomed('continued')
    sources = connected(names)
    syncing = true
    progress = null
    step = 'cards'
    try {
      await api.startSync(names.lichess, names.chesscom)
    } catch (e) {
      syncError = e instanceof Error ? e.message : String(e)
      syncing = false
    }
  }
  function skip() {
    markWelcomed('skipped')
    onnav('home')
  }

  // ── the sync's progress, and the latest game once it is analysed ─────────────
  let syncing = $state(false)
  let progress = $state<SyncProgressEvent | null>(null)
  let syncError = $state<string | null>(null)
  let ended = $state(false)
  let ready = $state<number | null>(null)
  let none = $state(false)
  let asking = false
  async function checkLatest(final = false) {
    if (ready !== null || asking) return
    asking = true
    try {
      const g = (await api.listGames(1)).games[0]
      if (g?.analyzed) ready = g.id
      else if (final && !g) none = true
    } catch {
      /* asked again at the next progress */
    } finally {
      asking = false
    }
  }
  const onProgress = (d: SyncProgressEvent) => {
    syncing = true
    progress = d
    if (d.phase === 'analyzing' && d.done > 0) void checkLatest()
  }
  const onDone = (d: SyncDoneEvent) => {
    if (d.source === 'lichess' || d.source === 'chesscom') markSynced(d.source)
    void checkLatest()
  }
  const onError = (d: SyncErrorEvent) => (syncError = d.message)
  const onFinished = () => {
    syncing = false
    ended = true
    void checkLatest(true)
  }

  /** the cards are done (or skipped): the report at once if it is ready, else the wait for it (the replay goes Home) */
  function finishCards() {
    if (mode === 'tour' && !syncing) return onnav('home')
    if (ready !== null) return onopen(ready)
    if (ended && none) return onnav('home')
    step = 'wait'
  }
  function tryIt(r: TourRoute) {
    onnav(r)
  }
  $effect(() => {
    if (step === 'wait' && ready !== null) onopen(ready)
  })

  const fraction = $derived(progress && progress.phase === 'analyzing' && progress.total ? Math.min(1, progress.done / progress.total) : null)
  const progressLine = $derived(
    syncError
      ? `The sync stopped: ${syncError}`
      : none
        ? 'No games were found for these usernames yet.'
        : syncing || ready === null
          ? tourProgressText(progress, sources)
          : 'Your games are analysed.',
  )

  onMount(() => {
    sidecar.on('sync_progress', onProgress)
    sidecar.on('sync_done', onDone)
    sidecar.on('sync_error', onError)
    sidecar.on('sync_finished', onFinished)
  })
  onDestroy(() => {
    sidecar.off('sync_progress', onProgress)
    sidecar.off('sync_done', onDone)
    sidecar.off('sync_error', onError)
    sidecar.off('sync_finished', onFinished)
  })
</script>

{#snippet progressBlock(inside: boolean)}
  <div class="progress" class:inside data-testid={inside ? 'wait-progress' : 'tour-progress'} role="status">
    <div class="row">
      <span class="line" class:err={syncError !== null}>{progressLine}</span>
      {#if ready !== null}<Button onclick={() => onopen(ready!)}>Open your latest game</Button>{/if}
    </div>
    {#if syncing && !syncError && !none}
      <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={fraction === null ? undefined : Math.round(fraction * 100)}>
        <span class:indeterminate={fraction === null} style:width={fraction === null ? '30%' : `${Math.round(fraction * 100)}%`}></span>
      </div>
    {/if}
  </div>
{/snippet}

<div class="welcome" data-testid="welcome" data-step={step}>
  {#if step === 'form'}
    <div class="panel" data-testid="welcome-form">
      <h1>Welcome to Zugzwang</h1>
      <p class="lede">Add your Chess.com or Lichess username, or both. Your games are brought in and analysed, newest first.</p>
      <label class="acct">
        <span class="name">Chess.com</span>
        <!-- svelte-ignore a11y_autofocus -->
        <input type="text" spellcheck="false" autocomplete="off" placeholder="Username" autofocus bind:value={chesscom}
          onkeydown={(e) => e.key === 'Enter' && go()} />
        <span class="state" class:empty={!errors.chesscom && !lines.chesscom} aria-live="polite">
          {#if errors.chesscom}<span class="err">{errors.chesscom}</span>
          {:else if lines.chesscom}<span class="check {lines.chesscom.tone}" title={lines.chesscom.detail}>{lines.chesscom.text}</span>{/if}
        </span>
      </label>
      <label class="acct">
        <span class="name">Lichess</span>
        <input type="text" spellcheck="false" autocomplete="off" placeholder="Username" bind:value={lichess}
          onkeydown={(e) => e.key === 'Enter' && go()} />
        <span class="state" class:empty={!errors.lichess && !lines.lichess} aria-live="polite">
          {#if errors.lichess}<span class="err">{errors.lichess}</span>
          {:else if lines.lichess}<span class="check {lines.lichess.tone}" title={lines.lichess.detail}>{lines.lichess.text}</span>{/if}
        </span>
      </label>
      <div class="actions">
        <Button variant="primary" disabled={!canContinue} onclick={go}>{busy ? 'Checking…' : 'Continue'}</Button>
        <Button variant="quiet" onclick={skip}>Skip</Button>
      </div>
      <p class="quiet">You can change these later in Settings.</p>
    </div>
  {:else if step === 'cards'}
    {@const card = cards[at]}
    <div class="panel" data-testid="tour" data-card={card.id}>
      <div class="count">{at + 1} of {cards.length}</div>
      <h2>{card.title}</h2>
      <p class="lede">{card.text}</p>
      <div class="actions">
        {#if at < cards.length - 1}
          <Button variant="primary" onclick={() => (at += 1)}>Next</Button>
        {:else}
          <Button variant="primary" onclick={finishCards}>Done</Button>
        {/if}
        <Button onclick={() => tryIt(card.route)}>Try it</Button>
        <Button variant="quiet" onclick={finishCards}>Skip</Button>
      </div>
      <div class="dots" aria-hidden="true">
        {#each cards as c, i (c.id)}<span class:on={i === at}></span>{/each}
      </div>
    </div>
    {#if syncing || ended || syncError}{@render progressBlock(false)}{/if}
  {:else}
    <div class="panel" data-testid="welcome-wait">
      <h2>{syncError ? 'The sync stopped' : 'Analysing your latest game'}</h2>
      <p class="lede">{syncError ?? 'Its report opens as soon as it is ready.'}</p>
      {#if !syncError}{@render progressBlock(true)}{/if}
      <div class="actions">
        <Button onclick={() => onnav('home')}>Go Home</Button>
      </div>
    </div>
  {/if}
</div>

<style>
  .welcome {
    min-height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: var(--space-4);
    padding: var(--space-7) var(--space-6);
    box-sizing: border-box;
  }
  .panel {
    width: min(560px, 100%);
    box-sizing: border-box;
    padding: var(--space-6);
    background: transparent;                     /* UX-2 (36): a border on --bg, as every other panel (was --surface) */
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  h1,
  h2 {
    margin: 0;
    font: var(--heading);
    color: var(--text);
  }
  .lede {
    margin: 0;
    color: var(--text-2);
  }
  .count {
    font: var(--secondary);
    color: var(--text-3);
  }
  .acct {
    display: grid;
    grid-template-columns: 90px minmax(0, 1fr);
    grid-template-rows: auto auto;
    column-gap: var(--space-4);
    row-gap: 4px;
    align-items: center;
  }
  .acct .state {
    grid-column: 2;
    font: var(--secondary);
  }
  .acct .state.empty {
    display: none;
  }
  .name {
    color: var(--text-2);
  }
  input {
    font: var(--body);
    background: var(--bg);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: 6px 10px;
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
  .err {
    color: var(--loss);
  }
  .check {
    display: inline-flex;
    align-items: baseline;
    gap: 6px;
    color: var(--text-2);
  }
  .check::before {
    content: '';
    flex: none;
    width: 6px;
    height: 6px;
    border-radius: 3px;
    transform: translateY(-1px);
    background: var(--draw);
  }
  .check.found::before {
    background: var(--win);
  }
  .check.missing::before {
    background: var(--loss);
  }
  .check.checking::before {
    display: none;
  }
  .actions {
    display: flex;
    gap: var(--space-2);
    flex-wrap: wrap;
  }
  .quiet {
    margin: 0;
    font: var(--secondary);
    color: var(--text-3);
  }
  .dots {
    display: flex;
    gap: 6px;
  }
  .dots span {
    width: 6px;
    height: 6px;
    border-radius: 3px;
    background: var(--text-3);
  }
  .dots span.on {
    width: 16px;
    background: var(--text);
  }
  .progress {
    width: min(560px, 100%);
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    gap: 8px;
    font: var(--secondary);
    color: var(--text-2);
  }
  .progress.inside {
    width: 100%;
  }
  .progress .row {
    display: flex;
    align-items: center;
    gap: var(--space-4);
    min-height: 24px;
  }
  .progress .line {
    flex: 1 1 auto;
    min-width: 0;
  }
  .bar {
    height: 4px;
    border-radius: 2px;
    background: var(--raised);                   /* UX-2 (42): every progress track on --raised (was --border-strong) */
    overflow: hidden;
  }
  .bar span {
    display: block;
    height: 100%;
    background: var(--yours); /* FIX-1 F7: work in progress is yours */
    transition: width 120ms linear;
  }
  .bar span.indeterminate {
    animation: slide 1.4s ease-in-out infinite;
  }
  @keyframes slide {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(340%);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .bar span.indeterminate {
      animation: none;
    }
  }
</style>
