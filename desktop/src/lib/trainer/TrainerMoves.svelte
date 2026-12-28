<script lang="ts">
  /**
   * OPEN-6 D2 (T3Train): the trainer's move list, as Play's and Review's: the moves played so far, one pair a row, the
   * position shown marked (the opponent's last move while it is your move); a click looks at that position. A wrong move
   * shows red with the line's move beside it, a hinted move a small "hint". No accent colour: move lists are never "yours".
   */
  import type { MoveRowT } from './open6Model'

  interface Props {
    rows: MoveRowT[]
    /** the position shown: plies played (the last is the live one) */
    shown: number
    onselect?: (position: number) => void
  }
  let { rows, shown, onselect }: Props = $props()
</script>

<div class="tmoves" role="grid" aria-label="Moves played" data-testid="trainer-moves">
  {#each rows as r (r.number)}
    <div class="mrow" role="row">
      <span class="num" role="rowheader">{r.number}.</span>
      {#each [r.white, r.black] as c, k (k)}
        {#if c}
          {@const sel = shown === c.ply + 1}
          <button type="button" role="gridcell" class="cell" class:sel aria-selected={sel} data-pos={c.ply + 1} title={c.wrong ? `${c.wrong}, then the line's ${c.san}${c.hint ? ' (hint)' : ''}` : undefined} onclick={() => onselect?.(c.ply + 1)}
            >{#if c.wrong}<span class="wrong" data-testid="move-wrong" title="Your move, not the line's">{c.wrong}</span>{' '}{/if}{c.san}{#if c.hint}<span class="hint" data-testid="move-hint">hint</span>{/if}</button
          >
        {:else}
          <span class="cell empty" role="gridcell">{k === 0 ? '…' : ''}</span>
        {/if}
      {/each}
    </div>
  {/each}
</div>

<style>
  .tmoves {
    display: grid;
    gap: var(--space-1) 0;
    font-variant-numeric: tabular-nums;
  }
  .mrow {
    display: grid;
    grid-template-columns: 30px minmax(0, 96px) minmax(0, 96px);   /* T3Train: the cells hug the moves */
    gap: var(--space-1) var(--space-3);
    align-items: center;
  }
  .num {
    color: var(--text-3);
  }
  .cell {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    padding: var(--space-1) var(--space-2);
    border: 0;
    border-radius: var(--radius-board);
    background: transparent;
    color: var(--text-2);
    font: inherit;
    text-align: left;
    cursor: pointer;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .cell:hover {
    background: var(--raised);
  }
  .cell.sel {
    background: var(--selected);
    color: var(--text);
    font-weight: 500;
  }
  .cell.empty {
    color: var(--text-3);
    cursor: default;
  }
  .cell.empty:hover {
    background: transparent;
  }
  .wrong {
    color: var(--loss);
    text-decoration: line-through;
  }
  .hint {
    margin-left: var(--space-2);
    color: var(--text-3);
    font-size: 11px;
  }
</style>
