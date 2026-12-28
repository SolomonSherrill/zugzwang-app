<script lang="ts">
  /**
   * POLISH-1 D: Review's Report tab while the game opens, as ReportTab draws it (its CSS for these parts copied): the
   * headline and its line, the meta line, the chart's head and box (EvalChart's 380 x 134), the accuracy table's
   * columns, Accuracy and the three phases, each value a placeholder. The moments list below is not drawn: it only
   * grows the panel downwards.
   */
  import Placeholder from '../ui/Placeholder.svelte'
  import SegmentedControl from '../ui/SegmentedControl.svelte'

  interface Props {
    /** the meta line's height last time (it wraps with the game's details and the panel's width) */
    metaH?: number | null
  }
  let { metaH = null }: Props = $props()
  let mode = $state<'eval' | 'material'>('eval')
</script>

<!-- UX-1 C: inert, so the drawn switch below is neither a Tab stop nor clickable while it is only a placeholder -->
<div class="report" aria-hidden="true" inert>
  <div class="head">
    <h1><Placeholder w="78%" /></h1>
    <p class="sub"><Placeholder w="60%" /></p>
    <div class="meta" style:height={metaH ? `${metaH}px` : undefined}><span><Placeholder w="64px" /></span><span><Placeholder w="80px" /></span><span><Placeholder w="56px" /></span><span><Placeholder w="60px" /></span></div>
  </div>
  <figure>
    <div class="chart-head">
      <SegmentedControl label="Chart" bind:value={mode} options={[{ value: 'eval', label: 'Eval' }, { value: 'material', label: 'Material' }]} />
      <span class="hint">Click to jump</span>
    </div>
    <svg class="chart" viewBox="0 0 380 134" width="100%"><rect x="0" y="8" width="380" height="104" rx="3" fill="var(--raised)" /></svg>
  </figure>
  <div class="acc">
    <div class="cols"><span></span><span><Placeholder w="36px" /></span><span><Placeholder w="36px" /></span></div>
    <dl>
      <div class="row top"><dt>Accuracy</dt><dd class="big"><Placeholder w="36px" /></dd><dd class="big"><Placeholder w="36px" /></dd></div>
      {#each ['Opening', 'Middlegame', 'Endgame'] as label (label)}
        <div class="row phase"><dt>{label}</dt><dd><Placeholder w="24px" /></dd><dd><Placeholder w="24px" /></dd></div>
      {/each}
    </dl>
  </div>
</div>

<style>
  /* ReportTab.svelte's, for the parts drawn here */
  .report {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  h1 {
    margin: 0;
    font: var(--heading);
    line-height: 1.4;
  }
  .sub {
    margin: var(--space-1) 0 0;
    color: var(--text-2);
  }
  .meta {
    margin-top: var(--space-1);
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-4);
    color: var(--text-3);
    font: var(--secondary);
  }
  figure {
    margin: 0;
  }
  .chart-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--space-3);
  }
  .hint {
    color: var(--text-3);
    font: var(--secondary);
  }
  .chart {
    display: block;
  }
  .cols,
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 60px 60px;
  }
  .cols {
    padding-bottom: var(--space-1);
    color: var(--text-3);
    font: var(--secondary);
  }
  .cols span {
    text-align: right;
  }
  dl {
    margin: 0;
  }
  dd {
    margin: 0;
    text-align: right;
  }
  .row {
    padding: var(--space-1) 0;
    align-items: baseline;
  }
  .row.top {
    padding: var(--space-2) 0;
    border-top: 1px solid var(--border);
  }
  .row.top dt {
    font-weight: 500;
  }
  .row.phase dt {
    color: var(--text-2);
    padding-left: var(--space-4);
  }
  .big {
    font: var(--heading);                            /* UX-2 (22): as the Report's figure (was 17 px / 500) */
  }
</style>
