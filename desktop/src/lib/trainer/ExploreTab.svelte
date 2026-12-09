<script lang="ts">
  /**
   * OPEN-6 C4, C5 (DESIGN.md "OPEN-6"; drawing O6Explore): the openings as a gallery, by the colour played (scores compare
   * only within a colour), with "At your level" and "You" scores, the search, the sorts and saving to the repertoire. With
   * Find one (from Your repertoire's Not covered yet) it shows the openings passing through that position, in that colour.
   */
  import type { Color, ExploreOpening, ExplorePayload, OpeningDescription } from '../api'
  import MiniBoard from './MiniBoard.svelte'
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
    <div class="seg" role="group" aria-label="Play as">
      {#each [['white', 'White'], ['black', 'Black']] as [v, l] (v)}
        <button type="button" aria-pressed={color === v} onclick={() => oncolor(v as Color)}>{l}</button>
      {/each}
    </div>
    {#if !at}
      <div class="seg" role="group" aria-label="First move">
        {#each firsts as [v, l] (v)}
          <button type="button" aria-pressed={first === v} onclick={() => (first = v)}>{l}</button>
        {/each}
      </div>
    {:else}
      <span class="chip" data-testid="find-chip">After {at.text}<button type="button" aria-label="Show every opening" onclick={onclearat}>×</button></span>
    {/if}
    <input type="search" placeholder="Name, ECO or moves" aria-label="Find an opening" bind:value={query} />
    <span class="grow"></span>
    <span class="lab">Sort</span>
    <div class="seg" role="group" aria-label="Sort">
      {#each sorts as [v, l] (v)}
        <button type="button" aria-pressed={sort === v} disabled={v === 'score' && !data.levelInstalled}
          title={v === 'score' && !data.levelInstalled ? 'Needs the "Your level" explorer files: Download, under this bar' : undefined}
          onclick={() => (sort = v)}>{l}</button>
      {/each}
    </div>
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
    gap: 12px;
    margin-bottom: 14px;
  }
  .lab,
  .k,
  .mv,
  .note,
  .none {
    color: var(--text-3);
  }
  .grow {
    flex: 1;
  }
  .seg {
    display: flex;
    gap: 2px;
    padding: 2px;
    border: 1px solid var(--border-control);
    border-radius: 7px;
  }
  .seg button {
    background: transparent;
    border: 0;
    border-radius: 5px;
    padding: 3px 9px;
    font: var(--secondary);
    color: var(--text-2);
    white-space: nowrap;
    cursor: pointer;
  }
  .seg button[aria-pressed='true'] {
    background: var(--border-control);
    color: var(--text);
    font-weight: 500;
  }
  .seg button:disabled {
    color: var(--text-3);
    opacity: 0.6;
    cursor: default;
  }
  /* UX-1 C: hover as the shared segmented control (ui/SegmentedControl) and Button's ghost */
  .seg button:hover:not(:disabled):not([aria-pressed='true']),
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
    padding: 4px 10px;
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
    gap: 6px;
    padding: 3px 4px 3px 10px;
    border: 1px solid var(--border-strong);      /* OPEN-6 E: a filter is not yours (was the accent) */
    background: var(--raised);
    border-radius: 7px;
    font: var(--secondary);
    white-space: nowrap;
  }
  .chip button {
    border: 0;
    background: transparent;
    color: var(--text-2);
    cursor: pointer;
    padding: 0 6px;
  }
  .info {
    position: relative;
  }
  .i {
    border: 0;
    background: transparent;
    color: var(--text-3);
    cursor: pointer;
    font-size: 14px;
    padding: 2px;
  }
  .pop {
    position: absolute;
    right: 0;
    top: 26px;
    z-index: 20;
    width: 320px;
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: 10px 12px;
    color: var(--text-2);
    font: var(--secondary);
  }
  .pop p {
    margin: 0 0 6px;
  }
  .pop p:last-child {
    margin: 0;
  }
  .pop b {
    color: var(--text);
    font-weight: 500;
  }
  .note {
    margin: -4px 0 14px;
    font: var(--secondary);
  }
  .dl {
    margin-left: 6px;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text);
    font: var(--secondary);
    padding: 2px 8px;
    cursor: pointer;
  }
  .err {
    margin-left: 8px;
    color: var(--loss);
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
    gap: 14px;
  }
  .card {
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
    padding: 10px;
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
    margin-top: 9px;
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
    margin: 5px 0 0;
    line-height: 1.45;
    color: var(--text-2);
    font-size: 12.5px;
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
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--border);
    display: flex;
    gap: 10px;
  }
  .sc {
    line-height: 1.45;
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .sc .k {
    font-size: 11.5px;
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
    gap: 8px;
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--border);
    font-size: 12px;
  }
  .save {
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
    padding: 16px 0;
  }
</style>
