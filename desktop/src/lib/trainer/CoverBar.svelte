<script lang="ts">
  /**
   * TRAINER-2 C (DESIGN.md "TRAINER-2", the coverage rule; mockups T2Lobby, T2Opening, T2Train): an opening's coverage as a
   * bar: the share of games at the user's level that its learned lines cover, solid; what its lines still being learned
   * would add, lighter.
   */
  interface Props {
    covered: number
    learning?: number
    /** px, or a CSS width ("100%") */
    width?: number | string
    height?: number
  }
  let { covered, learning = 0, width = 120, height = 4 }: Props = $props()
  const pct = (x: number) => `${Math.max(0, Math.min(100, x * 100))}%`
</script>

<span class="bar" style:width={typeof width === 'number' ? `${width}px` : width} style:height="{height}px" role="img" aria-label="{Math.round(covered * 100)}% covered, {Math.round(learning * 100)}% being learned" data-testid="cover-bar"
  ><span class="on" style:width={pct(covered)}></span><span class="lg" style:width={pct(learning)}></span></span
>

<style>
  .bar {
    display: inline-flex;
    flex: none;
    border-radius: var(--radius-round);          /* a pill at any height (was height / 2 px, inline: DESIGN-1's guard) */
    background: var(--border);
    overflow: hidden;
    vertical-align: middle;
  }
  /* OPEN-6 E (P1, P2): progress is yours: the learned part solid purple, the learning part lighter */
  .on {
    background: var(--yours);
  }
  .lg {
    background: var(--yours-mid);
  }
</style>
