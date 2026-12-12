<script lang="ts">
  /**
   * Home, rebuilt (UI-BUILD C; DESIGN.md "Home", rulings 8, 10, 12): the continue strip, three
   * figures, the latest game with a moment to retry, ratings per time control with their
   * 30-day change, recent games. Every figure is read from home_summary, sync_status and the
   * latest game's report; a part with no data is not drawn.
   */
  import { onDestroy, onMount } from 'svelte'
  import type { Key } from 'chessground/types'
  import Board from '../Board.svelte'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import ChartReadout from '../ui/ChartReadout.svelte'
  import { dayKey, dayText } from '../ui/readoutModel'
  import { api, type GameDetail, type GameReport, type HomeRating, type HomeSummary, type ReportMoment, type SyncStatus } from '../api'
  import { registerCommands } from '../shell/commands.svelte'
  import { jobs } from '../background/jobs.svelte'
  import { moveLabel, swingWords } from '../review/reviewModel'
  import { alreadyHandled } from '../ui/keyTargets'
  import {
    SPEED_NAME, changeText, dayWord, openingFamily, readLayout, resultSentence, retryMoment, saveLayout, shortTimeControl,
    sparkCoords, sparkline, type HomeLayout,
    sampleText,
  } from './homeModel'
  import { PLATFORM } from '../platform'

  interface Props {
    showTrain: boolean
    /** WEB-0 B1: what the platform offers (capabilities); the desktop offers both */
    canPlay?: boolean
    canAnalyse?: boolean
    onnav: (route: 'play' | 'games' | 'trainer' | 'settings') => void
    onanalyze: () => void
    /** UX-1 C: "Import PGN" opens Games' Import PGN popover (App); without it, the Games list */
    onimport?: () => void
    onopen: (gameId: number) => void
    onopenat: (gameId: number, ply: number, action: 'try' | 'best') => void
    /** OPEN-2: the trainer's Review (the lines due) */
    onreview?: () => void
  }
  let { showTrain, canPlay = true, canAnalyse = true, onnav, onanalyze, onimport, onopen, onopenat, onreview = () => {} }: Props = $props()
  /** OPEN-2 (ruling 22c: "Home may show 'due'"): Review's queue length, the lobby's count; the card only when it is > 0 */
  let due = $state(0)

  let summary = $state<HomeSummary | null>(null)
  let error = $state<string | null>(null)
  let sync = $state<SyncStatus | null>(null)
  let latestGame = $state<GameDetail | null>(null)
  /** UX-2 (33): get_game failed: the mini board's place says so instead of shimmering forever */
  let latestFailed = $state(false)
  let latestReport = $state<GameReport | null>(null)

  /** POLISH-1 D: what Home drew last time; its skeleton draws the same sections and rows */
  const predicted: HomeLayout = readLayout()
  let syncKnown = $state(false)
  let dueKnown = $state(false)
  let reportKnown = $state(false)
  /** R9Loading: words only after 3 s */
  let slow = $state(false)

  async function load() {
    error = null
    // POLISH-1 D: each section fills in when its own answer comes; none waits for another's. The sidecar answers in the
    // order asked, so the summary goes first and the due count last (its first count builds the trainer's family
    // index, 1.3–2.4 s measured 2026-11-30, once per sidecar).
    const summaryP = api.homeSummary(PLATFORM === 'web')
    api.syncStatus().then((s) => (sync = s)).catch(() => (sync = null)).finally(() => (syncKnown = true))
    try {
      summary = await summaryP
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
      return
    }
    const latest = summary.recent[0]
    if (latest) {
      latestFailed = false
      api.getGame(latest.id).then((g) => (latestGame = g)).catch(() => {
        latestGame = null
        latestFailed = true
      })
      api.gameReport(latest.id)
        .then((r) => (latestReport = r))
        .catch(() => (latestReport = null))
        .finally(() => (reportKnown = true))
    } else reportKnown = true
    if (showTrain) api.trainerDue().then((d) => (due = d.count)).catch(() => (due = 0)).finally(() => (dueKnown = true))
    else dueKnown = true
  }

  // POLISH-1 D: once every section has its answer, remember the layout for the next open's skeleton
  $effect(() => {
    if (!summary || !syncKnown || !dueKnown || !reportKnown) return
    saveLayout({
      pending: pending > 0,
      due: showTrain && due > 0,
      latest: summary.recent.length > 0,
      moment: moment !== null,
      accs: (summary.recent[0]?.accuracy ?? null) !== null,
      ratings: ratings.length,
      recent: summary.recent.length,
    })
  })

  const latest = $derived(summary?.recent[0] ?? null)
  const moment = $derived<ReportMoment | null>(
    latestReport && latestReport.analysed ? retryMoment(latestReport.moments.shown) : null,
  )
  const miniFen = $derived.by(() => {
    if (!latestGame) return null
    const p = moment ? moment.ply : latestGame.plies.length
    return p === 0 ? latestGame.startFen : latestGame.plies[p - 1].fen
  })
  const miniLast = $derived.by((): [Key, Key] | null => {
    if (!latestGame) return null
    const p = moment ? moment.ply : latestGame.plies.length
    if (p === 0) return null
    const u = latestGame.plies[p - 1].uci
    return [u.slice(0, 2) as Key, u.slice(2, 4) as Key]
  })
  const pending = $derived(sync ? (sync.chesscom?.pending ?? 0) + (sync.lichess?.pending ?? 0) : 0)
  let resuming = $state(false)
  /** UX-1 C: why "Analyse now" did not start (it used to fail without a word) */
  let resumeError = $state<string | null>(null)
  /** UX-2 (40): the count read again, after a failed start and when the analysis it started ends */
  function recount() {
    api.syncStatus().then((s) => (sync = s)).catch(() => {})
  }
  async function resume() {
    resuming = true
    resumeError = null
    try {
      await api.analyzePending()
    } catch (e) {
      resuming = false
      resumeError = e instanceof Error ? e.message : String(e)
      recount()
    }
  }
  // UX-2 (40): "Started" lasts while the analysis runs (the jobs store's sync job, kind analyse); when it ends (finished,
  // cancelled or failed) the button comes back and the count is read again, so the strip says what is left
  let sawRun = false
  $effect(() => {
    const running = jobs.now.sync !== null
    if (!resuming) {
      sawRun = false
      return
    }
    if (running) sawRun = true
    else if (sawRun) {
      sawRun = false
      resuming = false
      recount()
    }
  })

  const ratings = $derived<HomeRating[]>([...(summary?.ratings ?? []), ...(summary?.puzzles ? [summary.puzzles] : [])])
  const fmt = (n: number) => n.toLocaleString('en-US')
  const OUTCOME = { win: 'Won', loss: 'Lost', draw: 'Drawn' }

  function onKey(e: KeyboardEvent) {
    if (alreadyHandled(e)) return   // B6: a key a focused control handled is not the screen's
    if (e.metaKey || e.ctrlKey || e.altKey) return
    if ((e.key === 'n' || e.key === 'N') && canPlay) onnav('play')
    else if ((e.key === 't' || e.key === 'T') && moment && latest) onopenat(latest.id, moment.ply, 'try')
    else return
    e.preventDefault()
  }
  let off: (() => void) | null = null
  let slowTimer: ReturnType<typeof setTimeout> | null = null
  onMount(() => {
    slowTimer = setTimeout(() => (slow = summary === null && error === null), 3000)
    void load()
    off = registerCommands('home', () => [
      ...(canPlay ? [{ id: 'home-new', group: 'Actions', label: 'New game', kbd: 'N', run: () => onnav('play') }] : []),
      ...(moment && latest
        ? [{ id: 'home-try', group: 'Actions', label: `Try ${moveLabel(moment.ply, moment.san ?? '')} again`, kbd: 'T', run: () => onopenat(latest.id, moment!.ply, 'try') }]
        : []),
    ])
  })
  onDestroy(() => {
    off?.()
    if (slowTimer) clearTimeout(slowTimer)
  })
</script>

<svelte:window onkeydown={onKey} />

<div class="home">
  <header>
    <h1>Home{#if slow && !summary}<span class="slow" role="status">Still loading your games…</span>{/if}</h1>
    <div class="actions">
      {#if canAnalyse}<Button variant="quiet" onclick={onanalyze}>Analyse a position</Button>{/if}
      <Button variant="quiet" onclick={() => (onimport ? onimport() : onnav('games'))}>Import PGN</Button>
      {#if showTrain}<Button variant="quiet" onclick={() => onnav('trainer')}>Train</Button>{/if}
      {#if canPlay}
        <span class="div" aria-hidden="true"></span>
        <Button variant="primary" kbd="N" onclick={() => onnav('play')}>New game</Button>
      {/if}
    </div>
  </header>

  <!-- POLISH-1 D: while loading, Home's own layout with each value a placeholder in its place (data-testid="skeleton");
       the strips and the number of rows are last open's (homeModel.readLayout) -->
  <main aria-busy={!summary && !error} data-testid={!summary && !error ? 'skeleton' : undefined}>
    {#if error}
      <EmptyState tone="error" sentence="Home could not load your games." sub={error} action={{ label: 'Try again', run: load }} />
    {:else if summary && summary.games === 0}
      <EmptyState
        sentence="No games yet."
        sub={PLATFORM === 'web' ? 'Give your Chess.com or Lichess username in Settings to bring in your games.' : 'Connect a Chess.com or Lichess account to sync your games, or play one against Stockfish.'}
        action={{ label: 'Connect an account', run: () => onnav('settings'), primary: true }}
      />
    {:else}
      <!-- WEB-1 E: the website reviews by choice (Games' Review now and Review several…, which say the count and the
           time), so Home does not offer to analyse every waiting game at once -->
      {#if PLATFORM !== 'web' && (syncKnown ? pending > 0 : predicted.pending)}
        <div class="continue" data-section="pending">
          <span class="grow">
            <span class="cap">Continue where you left off</span>
            {#if syncKnown}
              <span class="what"><span class="n">{fmt(pending)}</span> synced {pending === 1 ? 'game' : 'games'} waiting for analysis</span>
            {:else}
              <span class="what"><Placeholder w="260px" /></span>
            {/if}
            {#if resumeError}<span class="err" role="alert">Analysis could not start: {resumeError}</span>{/if}
          </span>
          <Button disabled={resuming || !syncKnown} onclick={resume}>{resuming ? 'Started' : 'Analyse now'}</Button>
        </div>
      {/if}

      {#if showTrain && (dueKnown ? due > 0 : predicted.due)}
        <div class="continue due" data-testid={dueKnown ? 'home-due' : undefined} data-section="due">
          <span class="grow">
            <span class="cap">Openings</span>
            {#if dueKnown}
              <span class="what"><span class="n yours">{fmt(due)}</span> {due === 1 ? 'line' : 'lines'} due for review</span>
            {:else}
              <span class="what"><Placeholder w="180px" /></span>
            {/if}
          </span>
          <Button disabled={!dueKnown} onclick={onreview}>Review</Button>
        </div>
      {/if}

      <dl class="figures" data-section="figures">
        <div>
          <dt>Games</dt>
          <dd class="metric">{#if summary}{fmt(summary.games)}{:else}<Placeholder w="72px" />{/if}</dd>
          <dd class="sub">{#if summary}{fmt(summary.analysed)} {PLATFORM === 'web' ? 'reviewed' : 'analysed'}{:else}<Placeholder w="84px" />{/if}</dd>
        </div>
        <div>
          <dt>Average accuracy</dt>
          <dd class="metric">{#if !summary}<Placeholder w="56px" /><span class="pct ghost" aria-hidden="true">%</span>{:else if summary.avgAccuracy !== null}{Math.round(summary.avgAccuracy)}<span class="pct">%</span>{:else}–{/if}</dd>
          <dd class="sub" data-testid="accuracy-sample">{#if summary}{sampleText(summary.accuracyGames ?? summary.analysed, summary.figureMin ?? 1, PLATFORM === 'web' ? 'reviewed game' : 'analysed game')}{:else}<Placeholder w="120px" />{/if}</dd>
        </div>
        <div>
          <dt>Win rate</dt>
          <dd class="metric">{#if !summary}<Placeholder w="72px" /><span class="pct ghost" aria-hidden="true">%</span>{:else if summary.winRate !== null}{summary.winRate.toFixed(1)}<span class="pct">%</span>{:else}–{/if}</dd>
          <dd class="sub" data-testid="winrate-sample">{#if summary}{sampleText(summary.winRateGames ?? summary.games, summary.figureMin ?? 1, PLATFORM === 'web' ? 'reviewed game' : 'game')}{PLATFORM === 'web' ? '' : ', not counting games played here'}{:else}<Placeholder w="120px" />{/if}</dd>
        </div>
      </dl>

      <div class="pair">
        {#if summary ? latest : predicted.latest}
          <section class="card latest" aria-labelledby="latest-h" data-section="latest">
            <div class="ch">
              <h2 id="latest-h">Latest game</h2>
              <button type="button" class="link" disabled={!latest} onclick={() => latest && onopen(latest.id)}>Open review</button>
            </div>
            <div class="lbody">
              <div class="mini" class:failed={latestFailed}>
                {#if latestFailed}
                  <p class="mini-fail" data-testid="mini-fail">Board unavailable</p>
                {:else if miniFen && latest}
                  <Board
                    fen={miniFen}
                    lastMove={miniLast}
                    turnColor={miniFen.split(' ')[1] === 'b' ? 'black' : 'white'}
                    movableColor={null}
                    dests={new Map()}
                    check={false}
                    orientation={latest.playerColor === 'black' ? 'black' : 'white'}
                    coordinates={false}
                  />
                {:else}
                  <div class="mini-ph" aria-hidden="true"></div>
                {/if}
              </div>
              <div class="ltext">
                <div>
                  {#if latest}
                    <div class="meta">
                      {[dayWord(latest.playedAt), shortTimeControl(latest.timeControl), openingFamily(latest.openingName)].filter(Boolean).join(', ')}
                    </div>
                    {#if resultSentence(latest)}<div class="res" title={resultSentence(latest)}>{resultSentence(latest)}</div>{/if}
                  {:else}
                    <div class="meta"><Placeholder w="180px" /></div>
                    <div class="res"><Placeholder w="220px" /></div>
                  {/if}
                </div>
                {#if latest ? latest.accuracy !== null : predicted.accs}
                  <div class="accs">
                    {#if latest && latest.accuracy !== null}
                      <div><div class="cap">You</div><div class="acc">{latest.accuracy.toFixed(1)}</div></div>
                      {#if latest.opponentAccuracy !== null}
                        <div class="oppacc"><div class="cap name" title={latest.opponent}>{latest.opponent}</div><div class="acc opp">{latest.opponentAccuracy.toFixed(1)}</div></div>
                      {/if}
                    {:else}
                      <div><div class="cap">You</div><div class="acc"><Placeholder w="40px" /></div></div>
                      <div class="oppacc"><div class="cap name"><Placeholder w="72px" /></div><div class="acc opp"><Placeholder w="40px" /></div></div>
                    {/if}
                  </div>
                {/if}
                {#if moment && latest}
                  <div class="retry">
                    <div class="cap">Retry a moment</div>
                    <div class="mrow">
                      <span class="mv">{moveLabel(moment.ply, moment.san ?? '')}</span>
                      <MoveQualityIcon cls={moment.classification} />
                      <span class="sw">{swingWords(moment)}</span>
                    </div>
                    <div class="acts">
                      <Button variant="primary" kbd="T" onclick={() => onopenat(latest.id, moment!.ply, 'try')}>Try it</Button>
                      <Button onclick={() => onopenat(latest.id, moment!.ply, 'best')}>Show the best move</Button>
                    </div>
                  </div>
                {:else if !reportKnown && predicted.moment}
                  <div class="retry" aria-hidden="true">
                    <div class="cap">Retry a moment</div>
                    <div class="mrow"><span class="mv"><Placeholder w="160px" /></span></div>
                    <div class="acts">
                      <Button variant="primary" kbd="T" disabled>Try it</Button>
                      <Button disabled>Show the best move</Button>
                    </div>
                  </div>
                {/if}
              </div>
            </div>
          </section>
        {/if}

        <section class="card ratings" aria-labelledby="ratings-h" data-section="ratings">
          <div class="ch"><h2 id="ratings-h">Ratings</h2><span class="hint">Last 30 days</span></div>
          {#if !summary}
            {#if predicted.ratings}
              <ul aria-hidden="true">
                {#each Array(predicted.ratings) as _, i (i)}
                  <li>
                    <span class="rn"><span class="name"><Placeholder w="64px" /></span><span class="plat"><Placeholder w="48px" /></span></span>
                    <svg width="96" height="24" viewBox="0 0 96 24"><rect x="0" y="11" width="96" height="2" rx="1" fill="var(--skeleton-shine)" /></svg>
                    <span class="rv"><Placeholder w="40px" /></span>
                    <span class="rc"><Placeholder w="36px" /></span>
                  </li>
                {/each}
              </ul>
            {:else}
              <p class="none"><Placeholder w="220px" /></p>
            {/if}
          {:else if ratings.length}
            <ul>
              {#each ratings as r (r.platform + r.speed)}
                {@const ch = changeText(r.change)}
                {@const values = r.series.map((p) => p.rating)}
                {@const xy = sparkCoords(values)}
                <li>
                  <span class="rn"><span class="name">{SPEED_NAME[r.speed]}</span><span class="plat">{r.platform}</span></span>
                  {#if xy.length}
                    <ChartReadout
                      points={xy.map(([x, y]) => ({ x, y }))}
                      vw={96}
                      vh={24}
                      placement="above"
                      label={(i) => ({ title: dayText(r.series[i].t), value: String(r.series[i].rating) })}
                      keyboard={{ label: `${SPEED_NAME[r.speed]} rating, last 30 days`, keys: r.series.map((p) => dayKey(p.t)) }}
                    >
                      <svg width="96" height="24" viewBox="0 0 96 24" aria-hidden="true"
                        ><polyline points={sparkline(values)} fill="none" stroke="var(--chart-line)" stroke-width="1.5" stroke-linejoin="round" /></svg
                      >
                    </ChartReadout>
                  {:else}
                    <svg width="96" height="24" viewBox="0 0 96 24" aria-hidden="true"></svg>
                  {/if}
                  <span class="rv">{r.rating}</span>
                  <span class="rc" class:up={r.newPeak || (r.change ?? 0) > 0} class:down={!r.newPeak && (r.change ?? 0) < 0}
                    >{#if r.newPeak}↑ New peak{:else if ch}{ch}{/if}</span
                  >
                </li>
              {/each}
            </ul>
          {:else}
            <p class="none">No rated games in the last 30 days.</p>
          {/if}
        </section>
      </div>

      <section aria-labelledby="recent-h" data-section="recent">
        <div class="rh"><h2 id="recent-h">Recent games</h2><button type="button" class="link" onclick={() => onnav('games')}>All games</button></div>
        <div class="table">
          <div class="thead" aria-hidden="true">
            <span>Result</span><span>Opponent</span><span>Opening</span><span>Time</span><span class="r">Accuracy</span><span class="r">Date</span><span></span>
          </div>
          <ul>
            {#if summary}
              {#each summary.recent as g (g.id)}
                <li>
                  <button type="button" class="row" onclick={() => onopen(g.id)}>
                    <span class="out"><span class="dot {g.outcome ?? 'none'}" aria-hidden="true"></span>{g.outcome ? OUTCOME[g.outcome] : g.result}</span>
                    <span class="opp" title={g.opponent ?? 'Unknown'}>{g.opponent ?? 'Unknown'}</span>
                    <span class="muted ell">{g.openingName ? (g.openingEco ? `${g.openingName} (${g.openingEco})` : g.openingName) : ''}</span>
                    <span class="muted">{shortTimeControl(g.timeControl) ?? ''}</span>
                    <span class="r">{g.accuracy !== null ? g.accuracy.toFixed(1) : ''}</span>
                    <span class="r date">{dayWord(g.playedAt)}</span>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-3)" stroke-width="2" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
                  </button>
                </li>
              {/each}
            {:else}
              {#each Array(predicted.recent) as _, i (i)}
                <li aria-hidden="true">
                  <div class="row ph-row">
                    <span class="out"><Placeholder w="48px" /></span>
                    <span class="opp"><Placeholder w="70%" /></span>
                    <span class="muted ell"><Placeholder w="80%" /></span>
                    <span class="muted"><Placeholder w="36px" /></span>
                    <span class="r"><Placeholder w="32px" /></span>
                    <span class="r date"><Placeholder w="44px" /></span>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-3)" stroke-width="2" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
                  </div>
                </li>
              {/each}
            {/if}
          </ul>
        </div>
      </section>
    {/if}
  </main>
</div>

<style>
  .home {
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
    justify-content: space-between;
    gap: 16px;
    padding: 0 16px 0 28px;
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .actions {
    display: flex;
    align-items: center;
    gap: 2px;
  }
  .div {
    width: 1px;
    height: 18px;
    background: var(--border);
    margin: 0 8px;
  }
  main {
    padding: var(--space-7) var(--space-8) var(--space-8);
    display: flex;
    flex-direction: column;
    gap: var(--space-7);
    max-width: 1140px;
    width: 100%;
    box-sizing: border-box;
  }
  .continue {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: var(--space-4) var(--space-5);      /* UX-2 (42): was 11px 16px */
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .cap {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
  }
  .what {
    display: block;
    font-weight: 500;
  }
  .n {
    color: var(--text-2);
    font-weight: 400;
  }
  .err {
    display: block;
    color: var(--loss);
    font: var(--secondary);
  }
  .n.yours {
    color: var(--yours);                         /* OPEN-6 E: lines due, waiting for you */
  }
  .figures {
    margin: 0;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .figures > div {
    padding: 16px 20px;
  }
  .figures > div + div {
    border-left: 1px solid var(--border);
  }
  dt {
    color: var(--text-3);
    font: var(--secondary);
  }
  dd {
    margin: 0;
  }
  .metric {
    margin-top: 6px;
    font: var(--metric);
    letter-spacing: var(--metric-letter-spacing);
  }
  .pct {
    font-size: 15px;
    color: var(--text-2);
  }
  .sub {
    margin-top: 2px;
    color: var(--text-2);
    font: var(--secondary);
  }
  .pair {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-7);
  }
  .card {
    min-width: 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .latest {
    flex: 3 1 460px;
  }
  .ratings {
    flex: 2 1 320px;
  }
  /* One column below 1248 px wide (DESIGN.md fifth rulings, 2; UI-BUILD-4 C): where the 1140 px
     column would narrow (1140 + the page padding, 56, + the icon rail, 52). The smallest window
     (1280) never reaches it; a browser can. */
  @media (max-width: 1247.98px) {
    .pair {
      flex-direction: column;
    }
    .latest,
    .ratings {
      flex: none;
    }
  }
  .ch {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 16px;
    border-bottom: 1px solid var(--border);
  }
  h2 {
    margin: 0;
    font-size: 13px;
    font-weight: 500;
  }
  .link {
    background: none;
    border: 0;
    padding: 0;
    color: var(--yours);                         /* OPEN-6 E: a text link */
    font: var(--secondary);
    cursor: pointer;
  }
  .link:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  .link:hover:not(:disabled) {
    color: var(--text);
  }
  .hint {
    color: var(--text-3);
    font: var(--secondary);
  }
  .lbody {
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
    padding: 16px;
  }
  .mini {
    width: 208px;
    flex: none;
  }
  /* UX-2 (33): the board collapses to its line */
  .mini.failed {
    width: auto;
  }
  .mini-fail {
    margin: 0;
    font: var(--secondary);
    color: var(--text-3);
  }
  .ltext {
    flex: 1 1 200px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: var(--space-4);                         /* UX-2 (42): was 14px */
  }
  .meta {
    color: var(--text-3);
    font: var(--secondary);
  }
  /* BETA-6 (ruling S7): a long name ends in "…", the whole sentence in a tooltip */
  .res {
    margin-top: 2px;
    font-size: 15px;
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .oppacc {
    min-width: 0;
    max-width: 160px;
  }
  .cap.name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .accs {
    display: flex;
    gap: 24px;
  }
  /* BETA-6 layout check (WebKit): the figure's line as tall as its glyphs, so it no longer reaches 2 px into "You" */
  .acc {
    /* UX-2 (42), checker round 1: kept as drawn (18 px, 500). No type token fits: --heading is a screen's one headline (Home's
       two figures would use it twice) and --metric is 24 px */
    font-size: 18px;
    font-weight: 500;
    line-height: 1.3;
  }
  .acc.opp {
    color: var(--text-2);
  }
  .retry {
    margin-top: auto;
    border-top: 1px solid var(--border);
    padding-top: 12px;
  }
  .retry .cap {
    margin-bottom: 4px;
  }
  .mrow {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: var(--space-3);               /* UX-2 (42): was 10px */
  }
  .mv {
    font-weight: 500;
  }
  .sw {
    color: var(--text-2);
  }
  .acts {
    display: flex;
    gap: 6px;
  }
  /* POLISH-1 D: the mini board's place while the latest game loads (the board is square, .mini's width) */
  .mini-ph {
    width: 100%;
    aspect-ratio: 1;
    border-radius: var(--radius-board);
    background: var(--skeleton);
  }
  /* the "%" a percentage will carry: its smaller font sets the metric line's height (3 px) */
  .pct.ghost {
    visibility: hidden;
  }
  .row.ph-row {
    cursor: default;
  }
  .row.ph-row:hover {
    background: none;
  }
  h1 .slow {
    margin-left: 12px;
    color: var(--text-3);
    font: var(--secondary);
  }
  .ratings ul,
  .table ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .ratings li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 96px 48px 70px;
    align-items: center;
    gap: 12px;
    padding: var(--space-4) var(--space-5);      /* UX-2 (42): was 11px 16px */
  }
  .ratings li + li {
    border-top: 1px solid var(--divider);
  }
  .rn .name {
    display: block;
    font-weight: 500;
  }
  .plat {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
  }
  .rv {
    text-align: right;
    font-size: 15px;
    font-weight: 500;
  }
  .rc {
    text-align: right;
    font: var(--secondary);
    color: var(--text-3);
  }
  .rc.up {
    color: var(--win);
  }
  .rc.down {
    color: var(--loss);
  }
  .none {
    margin: 0;
    padding: 14px 16px;
    color: var(--text-3);
  }
  .rh {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: 10px;
  }
  .table {
    /* a block: Tailwind's `table` utility would make it display: table, shrink-to-fit (BETA-4 C) */
    display: block;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .thead,
  .row {
    display: grid;
    grid-template-columns: 88px minmax(0, 1.3fr) minmax(0, 2fr) 64px 72px 64px 16px;
    gap: 12px;
    align-items: center;
  }
  .thead {
    padding: 8px 16px;
    color: var(--text-3);
    font: var(--secondary);
  }
  .row {
    width: 100%;
    padding: 10px 16px;
    background: none;
    border: 0;
    border-top: 1px solid var(--divider);
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  .row:hover {
    background: var(--surface);
  }
  .row:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
  .out {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .dot {
    width: 7px;
    height: 7px;
    border-radius: 4px;
    background: var(--draw);
  }
  .dot.win {
    background: var(--win);
  }
  .dot.loss {
    background: var(--loss);
  }
  .opp {
    font-weight: 500;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .muted {
    color: var(--text-2);
  }
  .ell {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .r {
    text-align: right;
  }
  .date {
    color: var(--text-3);
  }
</style>
