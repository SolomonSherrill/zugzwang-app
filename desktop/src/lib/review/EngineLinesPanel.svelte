<script lang="ts">
  /**
   * The engine lines, pinned with their depth (DESIGN.md "Review: moves"): the best line
   * expanded, the others one per row and expandable, the played move's line marked. Every
   * move of an open line is a button: clicking it plays the line onto the board up to that
   * move (exploring, UI-BUILD-3 C). Shared by the Moves tab and Analyse a position.
   */
  import type { Snippet } from 'svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import type { QualityClass } from '../ui/moveQuality'
  import { lineTokens, numberedLine } from './reviewModel'
  import { wholeTokens } from './wholeTokens'
  import type { LineRow, LinesStatus } from './engineLines'
  import { planEvidence, type CardPlan } from './cardModel'

  interface Props {
    rows: LineRow[]
    status: LinesStatus
    /** ply index of the lines' first move, for numbering */
    ply: number
    startsWhite: boolean
    depth: number | null
    /** "Depth 18 · live" for a live search */
    live?: boolean
    playedCls?: QualityClass | string | null
    onpick?: (ucis: string[]) => void
    /** EXPLAIN-1 (ruling 4): while a card is open only the top line shows, the rest behind "More lines" */
    collapsed?: boolean
    /** ANALYSIS-1 ruling 3: the analysis board's pause / resume, and whether it is paused */
    onpause?: (() => void) | null
    paused?: boolean
    /** the depth line's own words ("Depth 18 · live", "Depth 24", "Depth 16 · paused") in place of the default */
    depthText?: string | null
    /** ANALYSIS-1 ruling 8: Review's switch (Engine lines / Explorer) in the title's place */
    heading?: Snippet | null
    /** EXPLAIN-3 D (owner, 2026-12-01): the plan line of the top line (POS_PLANS on only), shown under it: the line it describes */
    plan?: CardPlan | null
  }
  let { rows, status, ply, startsWhite, depth, live = false, playedCls = null, onpick, collapsed = false, onpause = null, paused = false, depthText = null, heading = null, plan = null }: Props = $props()
  let more = $state(false)
  $effect(() => {
    void collapsed
    more = false
  })
  const shownRows = $derived(collapsed && !more ? rows.slice(0, 1) : rows)

  let expanded = $state<Set<string>>(new Set(['l0', 'v0']))
  function toggle(k: string) {
    const s = new Set(expanded)
    if (s.has(k)) s.delete(k)
    else s.add(k)
    expanded = s
  }
  const BAD = ['inaccuracy', 'mistake', 'miss', 'blunder']
  /** The line's tokens, each move with its index in the line (what a click plays up to). */
  function indexed(sans: string[]): { num?: string; san?: string; move: number }[] {
    let m = -1
    return lineTokens(ply, sans, startsWhite).map((t) => (t.san ? { ...t, move: ++m } : { ...t, move: m }))
  }
</script>

<div class="lines" aria-label="Engine lines">
  <div class="lh">
    {#if heading}{@render heading()}{:else}<span class="t">Engine lines</span>{/if}
    {#if depthText}<span class="d dt">{depthText}{#if onpause}{@render pauseBtn()}{/if}</span>
    {:else if depth}<span class="d">Depth {depth}{live ? ' · live' : ''}</span>{/if}
  </div>
  {#snippet pauseBtn()}
    <button type="button" class="pause" aria-label={paused ? 'Resume the engine' : 'Pause the engine'} title={paused ? 'Resume' : 'Pause'} onclick={onpause}
      >{#if paused}<svg width="9" height="9" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4l14 8-14 8z" fill="currentColor" /></svg>{:else}<svg width="9" height="9" viewBox="0 0 24 24" aria-hidden="true"
          ><path d="M6 4h4v16H6zM14 4h4v16h-4z" fill="currentColor" /></svg
        >{/if}</button
    >
  {/snippet}
  {#if status.kind === 'note'}
    <p class="none">{status.text}</p>
  {:else if status.kind === 'pending'}
    <p class="none"><span class="pulse-dot" aria-hidden="true"></span>Analysing this position…</p>
  {:else if status.kind === 'error'}
    <div class="state">
      <EmptyState tone="error" sentence="The engine stopped on this position." sub={status.text} action={{ label: 'Try again', run: status.retry }} />
    </div>
  {:else if status.kind === 'no-engine'}
    <div class="state">
      <EmptyState
        sentence="Live lines need Stockfish, and none was found."
        sub="You can still play moves on the board."
        action={{ label: 'Open Settings', run: status.onsettings }}
      />
    </div>
  {:else}
    {#each shownRows as l, i (l.key)}
      {@const open = expanded.has(l.key)}
      <div class="lw" class:bestw={l.best && open}>
        <button type="button" class="line" aria-expanded={open} onclick={() => toggle(l.key)}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={open ? 'var(--text-2)' : 'var(--text-3)'} stroke-width="2.2" aria-hidden="true"
            ><path d={open ? 'm6 9 6 6 6-6' : 'm9 6 6 6-6 6'} /></svg
          >
          <span class="ev" class:strong={l.best}>{l.eval}</span>
          {#if open || l.best}
            <span class="first">{numberedLine(ply, l.sans.slice(0, 1), startsWhite)}</span>
          {:else}
            {@const rest = numberedLine(ply, l.sans.slice(0, 6), startsWhite)}
            <!-- collapsed: as many whole moves as fit on the row (BETA-4 C: no move cut by an
                 ellipsis, as the mockup draws it); the title gives the line whole -->
            <span class="rest" title={rest} use:wholeTokens={rest}
              >{#each lineTokens(ply, l.sans.slice(0, 6), startsWhite) as t, i (i)}{i ? ' ' : ''}<span>{t.num ?? t.san}</span>{/each}</span
            >
          {/if}
          <span class="tag">
            {#if l.best && l.played}Best, played{:else if l.best}Best{:else if l.played}<span
                style:color={playedCls && BAD.includes(playedCls) ? `var(--q-${playedCls})` : undefined}
                >Played</span
              >{/if}
          </span>
        </button>
        {#if open}
          <div class="full">
            {#each indexed(l.sans.slice(0, 10)) as t, i (i)}
              {#if t.num}<span class="num">{t.num}</span>{:else if onpick && l.ucis.length > t.move}
                <button type="button" class="san" title="Play the line to here" onclick={() => onpick(l.ucis.slice(0, t.move + 1))}>{t.san}</button>
              {:else}<span class="san">{t.san}</span>{/if}
            {/each}
          </div>
        {/if}
        <!-- EXPLAIN-3 D: the top line's plan, under the line it describes (POS_PLANS on only) -->
        {#if l.best && i === 0 && plan}
          <p class="plan" data-testid="engine-plan" title={planEvidence(plan)}>{plan.text}</p>
        {/if}
      </div>
    {/each}
    {#if collapsed && rows.length > 1}
      <button type="button" class="more" data-testid="more-lines" aria-expanded={more} onclick={() => (more = !more)}>{more ? 'Fewer lines' : `More lines (${rows.length - 1})`}</button>
    {/if}
  {/if}
</div>

<style>
  .dt {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .pause {
    width: 22px;
    height: 22px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);            /* UX-2 (22): was 5 px */
    background: transparent;
    color: var(--text-2);
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .pause:hover {
    color: var(--text);
  }
  .pause:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .more {
    margin: var(--space-1) var(--space-3) var(--space-3);
    padding: var(--space-1) var(--space-2);
    background: none;
    border: 0;
    color: var(--yours);                         /* OPEN-6 E: a text link ("More lines") */
    font: var(--secondary);
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);
  }
  .more:hover {
    color: var(--text);
  }
  .lines {
    flex: none;
    padding: var(--space-3) var(--space-4);
    border-bottom: 1px solid var(--border);
  }
  .lh {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-3) var(--space-2);
  }
  .t {
    font-weight: 500;
  }
  .d {
    color: var(--text-3);
    font: var(--secondary);
  }
  .none {
    margin: 0;
    padding: var(--space-2) var(--space-3);
    color: var(--text-3);
    font: var(--secondary);
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .state {
    padding: var(--space-1) 0 var(--space-1);
  }
  .lw.bestw {
    border-radius: var(--radius-control);
    background: var(--surface);
  }
  .line {
    width: 100%;
    display: grid;
    grid-template-columns: 12px 44px minmax(0, 1fr) auto;
    gap: var(--space-3);
    align-items: center;
    padding: var(--space-2) var(--space-3);
    background: none;
    border: 0;
    border-radius: var(--radius-control);
    text-align: left;
    color: inherit;
    font: var(--body);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease);
  }
  /* DESIGN-1 C4 (DS-D): the lines fade in slightly as they replace "Analysing this position…" (keyed by index, so a deeper
     search's update does not fade them again; opacity only, fast, so stepping never waits) */
  .lw {
    animation: d1-soft var(--motion-fast) var(--ease);
  }
  .line:hover {
    background: var(--surface);
  }
  .line:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .ev {
    color: var(--text-2);
  }
  .ev.strong {
    color: var(--text);
    font-weight: 600;
  }
  .first {
    font-weight: 500;
  }
  .rest {
    color: var(--text-2);
    white-space: nowrap;
    overflow: hidden;
    display: flex;
    gap: 0 0.28em;
    min-width: 0;
  }
  .tag {
    color: var(--text-3);
    font: var(--secondary);
  }
  .full {
    padding: 0 var(--space-3) var(--space-3) 72px;
    line-height: 1.8;
    color: var(--chart-line);
    display: flex;
    flex-wrap: wrap;
    gap: 0 var(--space-2);
  }
  /* EXPLAIN-3 D: the plan line, under the top line's row, in the panel's secondary type, aligned with the line's moves */
  .plan {
    margin: 0;
    padding: 0 var(--space-3) var(--space-3) 72px;
    color: var(--text-2);
    font: var(--secondary);
    overflow-wrap: anywhere;
  }
  .full .num {
    color: var(--text-3);
  }
  button.san {
    padding: 0 2px; /* token-exempt: a highlight's own reach: wider, it would lie under the next move */
    margin: 0 -2px; /* token-exempt: a highlight's own reach: wider, it would lie under the next move */
    background: none;
    border: 0;
    border-radius: var(--radius-board);
    color: inherit;
    font: inherit;
    line-height: inherit;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease);
  }
  button.san:hover {
    background: var(--raised);
    color: var(--text);
  }
  button.san:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 0;
  }
</style>
