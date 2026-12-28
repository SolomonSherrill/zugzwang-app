<script lang="ts">
  // CHECK-1 B3: the legend under the board for a check's marks (boards CK1, CK2), on Analysis; Review shows the same
  // items in its card legend
  import { MARK_HEX, swatchFill, type MarkColor } from '../board/marks'
  import { checkLegend } from './checkModel'

  let { marks, barpad = false }: { marks: { kind: string; color: string }[]; barpad?: boolean } = $props()
  const items = $derived(checkLegend(marks))
</script>

{#if items.length}
  <!-- DESIGN-1 C4 (DS-D): fades in with the result whose marks it names (app.css .arrive) -->
  <div class="legend arrive" class:barpad data-testid="card-legend">
    {#each items as l (l.label)}
      <span class="lg"
        ><span class="sw {l.swatch}" style:background={l.swatch === 'square' ? swatchFill(l.color as MarkColor) : MARK_HEX[l.color as keyof typeof MARK_HEX]}></span>{l.label}</span
      >
    {/each}
  </div>
{/if}

<style>
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin-top: var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
  }
  .legend.barpad {
    padding-left: 36px;
  }
  .lg {
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
  }
  .sw.line {
    width: 16px;
    height: 4px;
    border-radius: var(--radius-round);
  }
  .sw.square {
    width: 10px;
    height: 10px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
  }
</style>
