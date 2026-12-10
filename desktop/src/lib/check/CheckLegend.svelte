<script lang="ts">
  // CHECK-1 B3: the legend under the board for a check's marks (boards CK1, CK2), on Analysis; Review shows the same
  // items in its card legend
  import { MARK_HEX, swatchFill, type MarkColor } from '../board/marks'
  import { checkLegend } from './checkModel'

  let { marks, barpad = false }: { marks: { kind: string; color: string }[]; barpad?: boolean } = $props()
  const items = $derived(checkLegend(marks))
</script>

{#if items.length}
  <div class="legend" class:barpad data-testid="card-legend">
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
    gap: 6px 18px;
    margin-top: 10px;
    color: var(--text-2);
    font: var(--secondary);
  }
  .legend.barpad {
    padding-left: 36px;
  }
  .lg {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  .sw.line {
    width: 16px;
    height: 4px;
    border-radius: 2px;
  }
  .sw.square {
    width: 10px;
    height: 10px;
    border-radius: 2px;
  }
</style>
