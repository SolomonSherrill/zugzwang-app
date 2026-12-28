<script lang="ts">
  /**
   * OPEN-6 C4, C5 (DESIGN.md "OPEN-6"; drawing O6Explore): the openings as a gallery, by the colour played (scores compare
   * only within a colour), with "At your level" and "You" scores, the search, the sorts and saving to the repertoire. With
   * Find one (from Your repertoire's Not covered yet) it shows the openings passing through that position, in that colour.
   */
  import type { Color, ExploreOpening, ExplorePayload, OpeningDescription } from '../api'
  import MiniBoard from './MiniBoard.svelte'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import {
    exploreShown, exploreSort, gamesText, levelScore, scoreText, yourScore,
    type ExploreSort, type FirstMove,
  } from './repertoireModel'

  interface Props {
    data: ExplorePayload
    descriptions: Record<string, OpeningDescription>
    color: Color
    /** Find one: the position the openings pass through, with its text ("1…c6 after 1.e4") */
    at?: { uci: string[]; text: string } | null
    onclearat?: () => void
    oncolor: (c: Color) => void
    onopen: (o: ExploreOpening, color: Color) => void
    onsave: (o: ExploreOpening, color: Color, save: boolean) => void
    /** "Your level" not downloaded: start its download (only on a click), and how far it is */
    ondownload?: () => void
    downloading?: { done: number; total: number } | null
    downloadError?: string | null
  }
  let {
    data, descriptions, color, at = null, onclearat = () => {}, oncolor, onopen, onsave, ondownload = () => {},
    downloading = null, downloadError = null,
  }: Props = $props()

  let first = $state<FirstMove>('all')
  let query = $state('')
  let sort = $state<ExploreSort>('played')
  let info = $state(false)

  const shown = $derived(
    exploreSort(exploreShown(data.families, { color, first, query, at: at?.uci ?? null }), sort, color, data.youMin),
  )
  const firsts: [FirstMove, string][] = [['all', 'All'], ['e4', '1.e4'], ['d4', '1.d4'], ['other', 'Other']]
  const sorts: [ExploreSort, string][] = [['played', 'Most played'], ['score', 'Best score'], ['yours', 'Your results'], ['name', 'Name']]
  const sortOptions = $derived(
    sorts.map(([value, label]) => {
      const off = value === 'score' && !data.levelInstalled
      return { value, label, disabled: off, title: off ? 'Needs the "Your level" explorer files: Download, under this bar' : undefined }
    }),
  )
  const COLOURS: { value: Color; label: string }[] = [{ value: 'white', label: 'White' }, { value: 'black', label: 'Black' }]
  const levelText = $derived(
    data.placement?.label || 'the games at your level',
  )
  function closeInfo(e: MouseEvent) {
    if (!(e.target as HTMLElement).closest?.('.info')) info = false
  }
</script>

<svelte:window onclick={closeInfo} onkeydown={(e) => e.key === 'Escape' && (info = false)} />

<div class="ex" data-testid="explore">
  <div class="bar" data-section="bar">
    <span class="lab">Play as</span>
    <!-- UX-2 (28): the shared segmented control (ui/SegmentedControl: one choice of a few, a radiogroup) -->
    <SegmentedControl label="Play as" value={color} options={COLOURS} onchange={oncolor} />
    {#if !at}
      <SegmentedControl label="First move" bind:value={first} options={firsts.map(([value, label]) => ({ value, label }))} />
    {:else}
      <span class="chip" data-testid="find-chip">After {at.text}<button type="button" aria-label="Show every opening" onclick={onclearat}>×</button></span>
    {/if}
    <input type="search" placeholder="Name, ECO or moves" aria-label="Find an opening" bind:value={query} />
    <span class="grow"></span>
    <span class="lab">Sort</span>
    <SegmentedControl label="Sort" bind:value={sort} options={sortOptions} />
    <span class="info">
      <button type="button" class="i" aria-label="What the scores mean" aria-expanded={info} onclick={() => (info = !info)}>ⓘ</button>
      {#if info}
        <div class="pop" role="note" data-testid="scores-info">
          <p><b>At your level:</b> how the side that chooses the opening scores (wins plus half the draws) in {levelText},
            your level as the app places you, over the games that played its defining moves.</p>
          <p><b>You:</b> your own score with it in that colour, from your games of the last {Math.round(data.windowDays / 30.4)} months;
            shown from {data.youMin} games.</p>
          <p>Who chooses an opening differs too, so a score is a guide, not a verdict.</p>
        </div>
      {/if}
    </span>
  </div>
  {#if !data.levelInstalled}
    <p class="note" data-testid="level-missing">
      {#if downloading}
        Downloading the "Your level" files… {Math.floor((100 * downloading.done) / Math.max(1, downloading.total))}%
      {:else}
        The scores "At your level" come from the "Your level" explorer files ({levelText}), not downloaded yet.
        <button type="button" class="dl" onclick={ondownload}>Download</button>
        {#if downloadError}<span class="err">{downloadError}</span>{/if}
      {/if}
    </p>
  {/if}
  <div class="grid" data-testid="explore-grid">
    {#each shown as o (o.name)}
      {@const lv = levelScore(o, color)}
      {@const you = yourScore(o, color, data.youMin)}
      {@const text = descriptions[o.name]?.card ?? descriptions[o.name]?.text ?? ''}
      <article class="card" data-testid="explore-card">
        <button type="button" class="open" aria-label="{o.name}: open it as {color === 'white' ? 'White' : 'Black'}" onclick={() => onopen(o, color)}>
          <MiniBoard moves={o.uci} flip={color === 'black'} label="The position after {o.moves}" />
          <span class="name">{o.name}</span>
          <span class="mv">{o.moves}</span>
          {#if text}<span class="desc">{text}</span>{/if}
        </button>
        <span class="fill"></span>
        {#if lv !== null || you !== null}
          <div class="scores">
            {#if lv !== null && o.level}
              <div class="sc" data-testid="score-level"><span class="k">At your level</span><span class="v">{scoreText(lv)}</span><span class="k">{gamesText(o.level.games)}</span></div>
            {/if}
            {#if you !== null}
              <div class="sc" data-testid="score-you"><span class="k">You</span><span class="v">{scoreText(you)}</span><span class="k">{gamesText(o.you[color].games)}</span></div>
            {/if}
          </div>
        {/if}
        <div class="foot">
          <span class="k">{o.lines === null ? '' : `${o.lines} ${o.lines === 1 ? 'line' : 'lines'}`}</span>
          <button type="button" class="save" aria-pressed={o.saved[color]} data-testid="save"
            aria-label={o.saved[color] ? 'In your repertoire: remove it' : 'Save to your repertoire'}
            title={o.saved[color] ? 'In your repertoire' : 'Save to your repertoire'}
            onclick={() => onsave(o, color, !o.saved[color])}
            ><svg width="14" height="14" viewBox="0 0 24 24" fill={o.saved[color] ? 'currentColor' : 'none'} stroke="currentColor" stroke-width="1.7" aria-hidden="true"
              ><path d="M6 3.5h12v17l-6-4.2-6 4.2z"></path></svg
            ></button>
        </div>
      </article>
    {:else}
      <p class="none">{query ? `No opening matches “${query}”.` : at ? 'No opening the trainer has passes through this position.' : 'No opening here.'}</p>
    {/each}
  </div>
</div>

<style>
  .ex {
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .bar {
    display: flex;
    align-items: center;
    gap: var(--space-4);
    margin-bottom: var(--space-4);
  }
  .lab,
  .k,
  .mv,
  .note,
  .none {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    color: var(--text-3);
  }
  .grow {
    flex: 1;
  }
  /* UX-1 C: hover as the shared segmented control (ui/SegmentedControl) and Button's ghost */
  .chip button:hover,
  .i:hover,
  .save:hover:not([aria-pressed='true']) {
    color: var(--text);
  }
  .dl:hover {
    background: var(--surface);
  }
  input {
    width: 222px;
    padding: var(--space-1) var(--space-3);
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
  }
  button:focus-visible,
  input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-1) var(--space-1) var(--space-1) var(--space-3);
    border: 1px solid var(--border-strong);      /* OPEN-6 E: a filter is not yours (was the accent) */
    background: var(--raised);
    border-radius: var(--radius-control);        /* UX-2 (30): was 7px */
    font: var(--secondary);
    white-space: nowrap;
  }
  .chip button {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    border: 0;
    background: transparent;
    color: var(--text-2);
    cursor: pointer;
    padding: 0 var(--space-2);
  }
  .info {
    position: relative;
  }
  .i {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    border: 0;
    background: transparent;
    color: var(--text-3);
    cursor: pointer;
    font: var(--body);                           /* UX-2 (30): was 14px */
    padding: var(--space-1);
  }
  .pop {
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-D): a popover fades in, as the role="dialog" ones (app.css) */
    position: absolute;
    right: 0;
    top: 26px;
    z-index: 20;
    width: 320px;
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: var(--space-3) var(--space-4);
    color: var(--text-2);
    font: var(--secondary);
  }
  .pop p {
    margin: 0 0 var(--space-2);
  }
  .pop p:last-child {
    margin: 0;
  }
  .pop b {
    color: var(--text);
    font-weight: 500;
  }
  .note {
    margin: calc(-1 * var(--space-1)) 0 var(--space-4);
    font: var(--secondary);
  }
  .dl {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    margin-left: var(--space-2);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text);
    font: var(--secondary);
    padding: var(--space-1) var(--space-3);
    cursor: pointer;
  }
  .err {
    margin-left: var(--space-3);
    color: var(--loss);
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
    gap: var(--space-4);
  }
  .card {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);          /* UX-2 (30): was 10px */
    background: var(--surface);
    padding: var(--space-3);
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .card:hover {
    background: var(--selected);
  }
  /* UX-1 C: never text-3 on selected (tokens.css, README Colour): text-2 while the card is hovered */
  .card:hover .k,
  .card:hover .mv {
    color: var(--text-2);
  }
  .open {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    text-align: left;
    border: 0;
    padding: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
    min-width: 0;
  }
  .name {
    margin-top: var(--space-3);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    font-weight: 600;
  }
  .mv {
    margin-top: 1px;
    font-size: 12px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .desc {
    margin: var(--space-1) 0 0;
    font: var(--secondary);                      /* UX-2 (30): was 12.5px */
    line-height: 1.45;
    color: var(--text-2);
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .fill {
    flex: 1;
  }
  .scores {
    margin-top: var(--space-3);
    padding-top: var(--space-3);
    border-top: 1px solid var(--border);
    display: flex;
    gap: var(--space-3);
  }
  .sc {
    line-height: 1.45;
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .sc .k {
    font: var(--secondary);                      /* UX-2 (30): was 11.5px */
    line-height: inherit;
    font-variant-numeric: tabular-nums;
  }
  .v {
    font-size: 15px;
    font-weight: 600;
    line-height: 1.3;
  }
  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    margin-top: var(--space-3);
    padding-top: var(--space-3);
    border-top: 1px solid var(--border);
    font-size: 12px;
  }
  .save {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    display: flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 26px;
    border-radius: var(--radius-control);
    border: 1px solid var(--border-control);
    background: transparent;
    color: var(--text-2);
    flex: none;
    cursor: pointer;
  }
  /* OPEN-6 E: saved is yours */
  .save[aria-pressed='true'] {
    color: var(--yours);
    border-color: var(--yours-mid);
    background: var(--yours-soft);
  }
  .none {
    grid-column: 1 / -1;
    margin: 0;
    padding: var(--space-5) 0;
  }
</style>
