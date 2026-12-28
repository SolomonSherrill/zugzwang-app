<script lang="ts">
  /**
   * The explorer (ANALYSIS-1; DESIGN.md "Owner rulings, 2026-11-29 (ANALYSIS-1 ...)", rulings 4, 5 and 8; mockups A1Explore
   * and A1ReviewExplorer): three sources, Elite / Your level / Your games; each row a move with its games, how often and
   * White · Draw · Black; a row plays its move. Your level says which band and where it came from, and the user can change
   * the speed and the band. A source whose file is not downloaded offers the download (only on a click, never in the
   * background), with progress. In Review the move this game played next is marked "this game".
   */
  import { onDestroy, onMount } from 'svelte'
  import { api, sidecar, type ExplorerResult, type ExplorerSource, type ExplorerStatus } from '../api'
  import { prefs, setPref } from '../prefs.svelte'
  import { bandOptions, mb, needed, shape } from './explorerModel'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { tabIndex, tabKeys } from '../ui/tabKeys'
  import type { LineRow } from '../review/engineLines'

  interface Props {
    fen: string
    /** the move this game played next (Review): marked "this game" */
    mark?: string | null
    onplay: (uci: string) => void
    /** Analysis: the opening at the board's position in the trainer; false when no opening is named on the way to it,
     *  null when the lookup failed */
    ontrain?: (() => Promise<boolean | null> | void) | null
    /** the panel's own heading row ("Explorer"); Review puts its switch there instead */
    title?: boolean
    /** ANALYSIS-2 B6: the engine's top lines for this position (no extra search): their evals on the rows they start
     *  with, Review's "best" icon on the first */
    engineRows?: LineRow[] | null
  }
  let { fen, mark = null, onplay, ontrain = null, title = true, engineRows = null }: Props = $props()
  // the engine's top three lines only (Review adds the played move's own row when it is not among them: check-B round 1)
  const engineBy = $derived(
    new Map((engineRows ?? []).filter((r) => r.key !== 'played' && r.ucis.length).slice(0, 3).map((r) => [r.ucis[0], r])),
  )

  const SOURCES: { value: ExplorerSource; label: string }[] = [
    { value: 'elite', label: 'Elite' },
    { value: 'level', label: 'Your level' },
    { value: 'games', label: 'Your games' },
  ]
  const source = $derived(prefs.explorerSource as ExplorerSource)
  const speed = $derived(prefs.explorerSpeed || null)
  const band = $derived(prefs.explorerBand >= 0 ? prefs.explorerBand : null)

  let status = $state<ExplorerStatus | null>(null)
  let res = $state<ExplorerResult | null>(null)
  let failed = $state<string | null>(null)
  let expanded = $state(false)
  let version = $state(0)
  let downloadError = $state<string | null>(null)
  let trainNote = $state<string | null>(null)
  /** DESIGN-1 C4: the note's timer, cleared by a second note so the new one keeps its full 4 s */
  let trainNoteTimer: ReturnType<typeof setTimeout> | undefined
  async function train() {
    if (!ontrain) return
    const ok = await ontrain()
    if (ok === false || ok === null) {
      trainNote = ok === false ? 'No named opening leads to this position.' : 'The opening could not be looked up; try again.'
      clearTimeout(trainNoteTimer)
      trainNoteTimer = setTimeout(() => (trainNote = null), 4000)
    }
  }

  /** answers by source, speed, band and position, shared by every panel while the app runs */
  const cache: Map<string, ExplorerResult> = ((globalThis as unknown as { __zzExplorerCache?: Map<string, ExplorerResult> })
    .__zzExplorerCache ??= new Map())

  async function refreshStatus() {
    try {
      status = await api.explorerStatus(speed, band)
    } catch (e) {
      failed = e instanceof Error ? e.message : String(e)
    }
  }
  $effect(() => {
    void speed
    void band
    void refreshStatus()
  })

  let seq = 0
  let timer: ReturnType<typeof setTimeout> | null = null
  /** UX-1 C (review#21): the position a lookup failed on, so a failure shows even while the last position's rows are kept */
  let failedKey: string | null = $state(null)
  /** UX-2 (21): the position the shown answer belongs to; the last position's rows are not shown while the next is looked up */
  let resKey: string | null = $state(null)
  const curKey = $derived(`${source}|${speed ?? ''}|${band ?? ''}|${fen}`)
  $effect(() => {
    const key = `${source}|${speed ?? ''}|${band ?? ''}|${fen}`
    void version
    expanded = false
    // UX-2 B review (the gates' "gap 3" timeout): every new position supersedes the lookup before it, a cached one too. A cache
    // hit used to leave the last lookup live, so its late answer (another position's) replaced this one's rows: with item 21's
    // hiding that left "Looking up this position…" up for good; before it, the wrong position's rows
    const my = ++seq
    if (timer) clearTimeout(timer)
    timer = null
    const hit = cache.get(key)
    if (hit) {
      res = hit
      resKey = key
      return
    }
    // stepping fast through a game asks once it settles
    timer = setTimeout(() => {
      api
        .explorerLookup(fen, source, speed, band)
        .then((r) => {
          if (!r.missing?.length && !r.pending) cache.set(key, r)
          if (my === seq) {
            res = r
            resKey = key
            failed = null
          }
        })
        .catch((e: unknown) => {
          if (my === seq) {
            failed = e instanceof Error ? e.message : String(e)
            failedKey = key
          }
        })
    }, 40)
  })

  const placement = $derived(res?.placement ?? status?.placement ?? null)
  const need = $derived(needed(source, status, source === 'level' ? placement : null))
  /** the answer for this position only (UX-2, 21): null while it is looked up, so the last position's rows go */
  const current = $derived(res && resKey === curKey ? res : null)
  const shown = $derived(current && !current.missing?.length && !current.pending ? shape(current, mark, 6, expanded) : null)
  const job = $derived(status?.job ?? null)

  /** DESIGN-1 C4: Download is disabled while its request starts (a double click asked twice), until the job or an error arrives */
  let starting = $state(false)
  function download() {
    if (starting) return
    starting = true
    downloadError = null
    api
      .explorerDownload(need.ids)
      .then(() => refreshStatus())
      .catch((e: unknown) => (downloadError = e instanceof Error ? e.message : String(e)))
      .finally(() => (starting = false))
  }
  const onProgress = (d: Record<string, unknown>) => {
    if (status) status = { ...status, job: d as unknown as ExplorerStatus['job'] }
  }
  const onDone = () => {
    for (const k of [...cache.keys()]) if (!k.startsWith('games|')) cache.delete(k)
    void refreshStatus().then(() => version++)
  }
  const onError = (d: Record<string, unknown>) => {
    downloadError = String(d.message ?? 'The download failed.')
    void refreshStatus()
  }
  const onGames = () => {
    for (const k of [...cache.keys()]) if (k.startsWith('games|')) cache.delete(k)
    version++
  }
  onMount(() => {
    sidecar.on('explorer_progress', onProgress)
    sidecar.on('explorer_done', onDone)
    sidecar.on('explorer_error', onError)
    sidecar.on('explorer_games_ready', onGames)
  })
  onDestroy(() => {
    if (timer) clearTimeout(timer)
    clearTimeout(trainNoteTimer)
    sidecar.off('explorer_progress', onProgress)
    sidecar.off('explorer_done', onDone)
    sidecar.off('explorer_error', onError)
    sidecar.off('explorer_games_ready', onGames)
  })
  const SPEED_LABEL: Record<string, string> = { bullet: 'Bullet', blitz: 'Blitz', rapid: 'Rapid', classical: 'Classical' }
</script>

<div class="explorer" aria-label="Explorer">
  {#if title}<div class="sh"><span class="t">Explorer</span></div>{/if}
  <div class="bar">
    <div class="tabs" role="tablist" aria-label="Explorer source">
      {#each SOURCES as s (s.value)}
        <!-- UX-2 (16): roving arrow keys while a source is focused -->
        <button type="button" role="tab" aria-selected={s.value === source} tabindex={tabIndex(s.value === source)} onclick={() => setPref('explorerSource', s.value)}
          onkeydown={(e) => tabKeys(e, SOURCES.map((x) => x.value), source, (v) => setPref('explorerSource', v))}>{s.label}</button>
      {/each}
    </div>
    {#if ontrain}
      <button type="button" class="quiet" onclick={train} title="The opening named at this position (or the last one named on the way to it), in the trainer">Train this opening</button>
    {/if}
  </div>

  {#if trainNote}<p class="note" role="status">{trainNote}</p>{/if}
  {#if source === 'level' && placement}
    <!-- ANALYSIS-2 B1 (17:28): a small band picker showing the band; where it came from in its tooltip -->
    <div class="place">
      <select
        class="band"
        aria-label="Level"
        title={placement.source}
        value={String(prefs.explorerBand)}
        onchange={(e) => setPref('explorerBand', Number((e.currentTarget as HTMLSelectElement).value))}
      >
        {#each bandOptions() as o (o.band)}<option value={String(o.band)}>{o.band === -1 ? placement.label : o.label}</option>{/each}
      </select>
      <select
        class="band"
        aria-label="Speed"
        title="The speed of the games counted"
        value={prefs.explorerSpeed}
        onchange={(e) => setPref('explorerSpeed', (e.currentTarget as HTMLSelectElement).value)}
      >
        <option value="">{SPEED_LABEL[placement.mostPlayed]} (your most played)</option>
        {#each placement.speeds as s (s)}<option value={s}>{SPEED_LABEL[s]}</option>{/each}
      </select>
    </div>
  {/if}

  {#if failed && (!res || failedKey === curKey)}
    <p class="note">The explorer could not answer: {failed}</p>
  {:else if need.ids.length}
    <div class="dl">
      {#if job}
        <p>Downloading {mb(job.total)}… {Math.floor((100 * job.done) / Math.max(1, job.total))}%</p>
        <div class="prog" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.floor((100 * job.done) / Math.max(1, job.total))}>
          <span style:width="{(100 * job.done) / Math.max(1, job.total)}%"></span>
        </div>
        <button type="button" class="quiet" onclick={() => void api.explorerCancel().catch((e: unknown) => (downloadError = e instanceof Error ? e.message : String(e)))}>Cancel</button>
      {:else}
        <p>
          {source === 'elite' ? 'The elite explorer' : `Your level (${need.ids.length} file${need.ids.length === 1 ? '' : 's'})`} is a {mb(need.bytes)} download,
          once.
        </p>
        <button type="button" class="primary" disabled={starting} onclick={download}>Download</button>
        {#if downloadError}<p class="err">{downloadError}</p>{/if}
      {/if}
    </div>
  {:else if current?.pending}
    <p class="note"><span class="pulse-dot" aria-hidden="true"></span>Your games are being indexed; they show here when that is done.</p>
  {:else if shown}
    {#if !shown.rows.length}
      <p class="note">{source === 'games' ? 'None of your games reached this position.' : 'No games from this position in this data.'}</p>
    {:else}
      <div class="grid" role="table" aria-label="Moves from this position">
        <div class="hrow" role="row">
          <span role="columnheader">Move</span><span role="columnheader" class="r">Games</span><span role="columnheader" class="r">How often</span><span
            role="columnheader" title="White · Draw · Black"><span class="hfull">White · Draw · Black</span><span class="hshort" aria-hidden="true">W · D · B</span></span
          >
        </div>
        {#each shown.rows as r (r.uci)}
          {@const eng = engineBy.get(r.uci)}
          <button type="button" class="row" class:here={r.mark} role="row" title="Play {r.san}" data-uci={r.uci} onclick={() => onplay(r.uci)}>
            <span class="san"
              >{#if eng?.best}<span class="best" data-best="1"><MoveQualityIcon cls="best" /></span>{/if}<span class="mv">{r.san}</span>{#if eng}<span class="ev" data-eval={eng.eval}>{eng.eval}</span>{/if}{#if r.mark}<span class="tag"
                  >this game</span
                >{/if}</span
            >
            <span class="r">{r.games}</span>
            <span class="r">{r.share}</span>
            {@render wdb(r.wdb)}
          </button>
        {/each}
        {#if shown.more}
          <button type="button" class="more" onclick={() => (expanded = true)}>{shown.more}</button>
        {/if}
        {#if shown.all}
          <div class="row all" role="row">
            <span class="dim">All</span><span class="r">{shown.all.games}</span><span class="r">100%</span>{@render wdb(shown.all.wdb)}
          </div>
        {/if}
      </div>
    {/if}
  {:else if !current}
    <!-- UX-1 C (review#21): the first answer on its way; UX-2 (21): and every later one (the last rows hidden meanwhile) -->
    <p class="note" role="status"><span class="pulse-dot" aria-hidden="true"></span>Looking up this position…</p>
  {/if}
</div>

{#snippet wdb(p: [number, number, number])}
  <span class="wdb" role="img" aria-label="White {p[0]} %, draw {p[1]} %, Black {p[2]} %" title="White {p[0]} % · Draw {p[1]} % · Black {p[2]} %">
    {#if p[0]}<span class="w" style:width="{p[0]}%">{p[0] >= 18 ? p[0] + '%' : ''}</span>{/if}
    {#if p[1]}<span class="d" style:width="{p[1]}%">{p[1] >= 18 ? p[1] + '%' : ''}</span>{/if}
    {#if p[2]}<span class="b" style:width="{p[2]}%">{p[2] >= 18 ? p[2] + '%' : ''}</span>{/if}
  </span>
{/snippet}

<style>
  .explorer {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .sh {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--space-3);
  }
  .t {
    font: var(--body-strong);
  }
  .bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    margin-bottom: var(--space-3);
  }
  .tabs {
    display: flex;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);            /* UX-2 (22): was 7 px; as ui/SegmentedControl, 6 outside, 4 inside */
  }
  .tabs button {
    border: 0;
    border-radius: var(--radius-board);
    padding: var(--space-1) var(--space-3);
    font: var(--secondary);
    background: transparent;
    color: var(--text-2);
    white-space: nowrap;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .tabs button:hover:not([aria-selected='true']) {
    color: var(--text);                           /* UX-1 C: a hover */
  }
  .tabs button[aria-selected='true'] {
    background: var(--selected);
    color: var(--text);
    font-weight: 500;
  }
  .tabs button:focus-visible,
  .row:focus-visible,
  .quiet:focus-visible,
  .more:focus-visible,
  .primary:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .quiet {
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text-2);
    font: var(--secondary);
    padding: var(--space-1) var(--space-3);
    cursor: pointer;
    white-space: nowrap;
    transition: color var(--motion-fast) var(--ease);
  }
  .quiet:hover {
    color: var(--text);
  }
  .primary {
    background: var(--primary);
    color: var(--primary-ink);
    border: 1px solid var(--primary);
    border-radius: var(--radius-control);
    font: var(--body-strong);
    padding: var(--space-1) var(--space-4);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);
  }
  /* DESIGN-1 C4: ui/Button's primary hover and disabled look */
  .primary:hover:not(:disabled) {
    background: var(--primary-hover);
    border-color: var(--primary-hover);
  }
  .primary:disabled {
    background: var(--raised);
    color: var(--disabled-control);
    border-color: var(--raised);
    cursor: default;
  }
  .band {
    appearance: none;
    background: transparent
      url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%239a9ba1' stroke-width='1.4'/%3E%3C/svg%3E")
      no-repeat right 6px center;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text-2);
    font: var(--secondary);
    padding: var(--space-1) var(--space-6) var(--space-1) var(--space-2);
    max-width: 60%;
    text-overflow: ellipsis;
    cursor: pointer;
  }
  .band:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .best {
    display: inline-flex;
    vertical-align: -3px;
    margin-right: var(--space-1);
  }
  .ev {
    margin-left: var(--space-1);
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--text-3);
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
  }
  .place {
    display: flex;
    align-items: baseline;
    gap: var(--space-3);
    font: var(--secondary);
    color: var(--text-3);
    margin: 0 0 var(--space-2) var(--space-1);
    min-width: 0;
  }
  /* TRAINER-2 E2: the table measures its own width; at 380 px or less (Review's panel at about 412 px or less; the divider
     allows 320) the move column takes more of the row, the bars' header reads "W · D · B" (the full words as its title) and the
     tag is tighter, so that "this game" is not clipped and the header stays on one line at 320 px too
     (review/scratch/ui/trainer2/review_explorer.out, Chromium and WebKit) */
  .grid {
    container-type: inline-size;
    /* DESIGN-1 C4 (DS-D): an answer's rows fade in slightly as they replace "Looking up this position…" (opacity only, fast) */
    animation: d1-soft var(--motion-fast) var(--ease);
  }
  .hshort {
    display: none;
  }

  .hrow,
  .row {
    display: grid;
    /* ANALYSIS-2 B6: the move cell holds the "best" icon, the eval and "this game" too (visual-check, review-explorer 1).
       OPEN-2 E2: narrower gaps and padding, so that in Review's 420 px panel "this game" is not clipped and the header
       stays on one line ("White · Draw · Black" included); checked by reviewExplorer.browser.test.ts */
    grid-template-columns: minmax(0, 1.25fr) 49px 56px minmax(0, 1fr);
    gap: var(--space-1);
    align-items: center;
    padding: 0 var(--space-2);
  }
  .hrow > :last-child {
    text-align: center;          /* OPEN-2 E2: over its bars, clear of "How often" (visual-check review-explorer 2, 3) */
  }
  .hrow {
    white-space: nowrap;
    padding-bottom: var(--space-1);
    font: var(--kbd);                                /* UX-2 (22): was 11.5 px; the scale's 11 */
    color: var(--text-3);
  }
  .row {
    width: 100%;
    min-height: 30px;
    border: 0;
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text-2);
    font: var(--body);
    text-align: left;
    cursor: pointer;
    box-sizing: border-box;
    transition: background-color var(--motion-fast) var(--ease);
  }
  button.row:hover {
    background: var(--surface);                       /* DESIGN-1b (his yes): the marked row is --raised, so hovering it shows too */
  }
  .row.here {
    background: var(--raised);
    box-shadow: inset 2px 0 0 var(--border-strong);   /* OPEN-6 E: the game's move is data, not yours (was the focus token) */
  }
  .row.all {
    cursor: default;
    margin-top: var(--space-1);
    border-top: 1px solid var(--border);
    border-radius: 0;
  }
  .r {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .san {
    font-weight: 500;
    color: var(--text);
    white-space: nowrap;
    display: flex;
    align-items: center;
    min-width: 0;
    overflow: hidden;
  }
  .tag {
    flex-shrink: 0;
    font: var(--kbd);                                /* UX-2 (22): was 10.5 px; the scale's 11 */
    color: var(--text-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-board);
    padding: 0 var(--space-1);
    margin-left: var(--space-1);
  }
  .dim {
    color: var(--text-3);
  }
  .more {
    background: none;
    border: 0;
    text-align: left;
    padding: var(--space-1) var(--space-3) var(--space-1);
    font: var(--secondary);
    color: var(--yours);                         /* OPEN-6 E: a text link ("N more") */
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);
  }
  .more:hover {
    color: var(--text);
  }
  .wdb {
    display: flex;
    height: 18px;
    border-radius: var(--radius-board);
    overflow: hidden;
    box-shadow: inset 0 0 0 1px var(--track);
    min-width: 0;
  }
  .wdb span {
    font: var(--kbd);                                /* UX-2 (22): was 10.5 px; the scale's 11 */
    font-weight: 500;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }
  /* UX-2 (22): the bar's colours are tokens (--wdb-*); (14) the draw figure white, 4.83:1 on its grey (was #f4f4f5, 4.40:1) */
  .wdb .w {
    background: var(--wdb-white);
    color: var(--wdb-white-ink);
  }
  .wdb .d {
    background: var(--wdb-draw);
    color: var(--wdb-draw-ink);
  }
  .wdb .b {
    background: var(--raised);
    color: var(--wdb-black-ink);
  }
  .note {
    font: var(--secondary);
    color: var(--text-3);
    margin: var(--space-2) var(--space-1);
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .dl {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    font: var(--secondary);
    color: var(--text-2);
  }
  .dl p {
    margin: 0;
  }
  .err {
    color: var(--loss);
  }
  .prog {
    width: 100%;
    height: 4px;
    border-radius: var(--radius-round);
    background: var(--border);
    overflow: hidden;
  }
  .prog span {
    display: block;
    height: 100%;
    background: var(--yours);                    /* FIX-1 F7: work in progress is yours again (the accent; reverses OPEN-6 E 29, COACH-3 21) */
  }
  @container (max-width: 380px) {
    .hrow,
    .row {
      grid-template-columns: minmax(0, 1fr) 49px 56px 52px;
      gap: 3px; /* token-exempt: at 320 px "this game" is whole only with 3 px (reviewExplorer.browser.test.ts) */
      padding: 0 3px; /* token-exempt: at 320 px "this game" is whole only with 3 px (reviewExplorer.browser.test.ts) */
    }
    .hfull {
      display: none;
    }
    .hshort {
      display: inline;
    }
    .tag {
      padding: 0 3px; /* token-exempt: at 320 px "this game" is whole only with 3 px (reviewExplorer.browser.test.ts) */
      margin-left: 3px; /* token-exempt: at 320 px "this game" is whole only with 3 px (reviewExplorer.browser.test.ts) */
    }
    .best {
      margin-right: 3px; /* token-exempt: at 320 px "this game" is whole only with 3 px (reviewExplorer.browser.test.ts) */
    }
  }</style>
