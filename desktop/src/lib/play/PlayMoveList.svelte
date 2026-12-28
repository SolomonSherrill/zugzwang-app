<script lang="ts">
  /**
   * Play's move list (BOARD-1 C1, R9PlayFull), against Stockfish and a friend: the board's full height, one pair per row,
   * 34 px rows, 15 px moves, a hairline between rows; the move shown marked (the latest while live) and kept in view.
   * A click shows that position (C3); the latest returns to live.
   */
  import type { MoveRow } from './playModel'

  interface Props {
    rows: MoveRow[]
    /** the position shown (moves played; the last is live) */
    shown: number
    onselect?: (position: number) => void
  }
  let { rows, shown, onselect }: Props = $props()

  let box: HTMLElement | undefined = $state()
  $effect(() => {
    void rows.length
    const p = shown
    if (!box) return
    const el = box.querySelector<HTMLElement>(`[data-pos="${p}"]`)
    if (!el) {
      box.scrollTop = box.scrollHeight
      return
    }
    const b = box.getBoundingClientRect()
    const r = el.getBoundingClientRect()
    if (r.top < b.top || r.bottom > b.bottom) el.scrollIntoView({ block: 'nearest' })
  })
</script>

<div class="moves" role="grid" aria-label="Moves" bind:this={box} data-testid="play-moves">
  {#each rows as r (r.number)}
    <div class="mrow" role="row">
      <span class="num" role="rowheader">{r.number}.</span>
      {#each [r.white, r.black] as c, k (k)}
        {#if c}
          {@const sel = shown === c.ply + 1}
          <button type="button" role="gridcell" class="cell" class:sel aria-selected={sel} data-pos={c.ply + 1} onclick={() => onselect?.(c.ply + 1)}>{c.san}</button>
        {:else}
          <span class="cell empty" role="gridcell">{k === 0 ? '…' : ''}</span>
        {/if}
      {/each}
    </div>
  {/each}
</div>

<style>
  .moves {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: var(--space-3) var(--space-4);
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  .mrow {
    display: grid;
    grid-template-columns: 40px minmax(0, 1fr) minmax(0, 1fr);
    align-items: center;
    gap: var(--space-1);
    min-height: 34px;
    font-size: 15px;
    border-bottom: 1px solid var(--divider);
  }
  .num {
    color: var(--text-3);
    padding-left: var(--space-3);
    font-variant-numeric: tabular-nums;
  }
  .cell {
    padding: var(--space-1) var(--space-3);
    border-radius: var(--radius-control);
    background: transparent;
    border: 0;
    color: var(--text);
    font: inherit;
    font-size: 15px;
    text-align: left;
    cursor: pointer;
  }
  .cell:hover {
    background: var(--raised);
  }
  .cell.sel {
    background: var(--selected);
    box-shadow: inset 0 0 0 1px var(--border-strong);
    font-weight: 600;
  }
  .cell.empty {
    color: var(--text-3);
    cursor: default;
  }
  .cell.empty:hover {
    background: transparent;
  }
</style>
