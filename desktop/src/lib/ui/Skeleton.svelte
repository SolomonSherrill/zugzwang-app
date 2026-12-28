<script lang="ts">
  /**
   * The one loading placeholder (BOARD-1 C10, R9Loading), used wherever a screen's open measured over 300 ms on a copy of
   * the owner's database (review/scratch/board1/open_times.out): soft placeholders with a 1.2 s shimmer (still under
   * reduced motion), words only after 3 s ("Still opening this game…"), and no bar (a bar only with a real total,
   * which the screen shows itself).
   */
  import { onDestroy } from 'svelte'

  interface Props {
    /** what the placeholder stands for: a board and lines (a game), rows (a list), bars (a chart) */
    shape?: 'game' | 'list' | 'chart' | 'board'
    /** said after 3 s */
    words: string
    rows?: number
  }
  let { shape = 'list', words, rows = 6 }: Props = $props()
  let late = $state(false)
  const t = setTimeout(() => (late = true), 3000)
  onDestroy(() => clearTimeout(t))
  const widths = [70, 95, 85, 40, 90, 60, 80, 50]
</script>

<div class="sk" role="status" aria-live="polite" aria-busy="true" aria-label={late ? words : 'Loading'} data-testid="skeleton" data-shape={shape}>
  {#if shape === 'board'}
    <div class="board full">
      {#each Array(64) as _, i (i)}<span class:alt={(Math.floor(i / 8) + i) % 2 === 1}></span>{/each}
    </div>
  {:else if shape === 'game'}
    <div class="game">
      <div class="board">
        {#each Array(64) as _, i (i)}<span class:alt={(Math.floor(i / 8) + i) % 2 === 1}></span>{/each}
      </div>
      <div class="lines">
        {#each widths.slice(0, 4) as w, i (i)}<span class="line" class:big={i === 0} style:width="{w}%"></span>{/each}
      </div>
    </div>
  {:else if shape === 'chart'}
    <div class="bars">
      {#each [40, 65, 52, 80, 35, 58, 70, 45] as h, i (i)}<span style:height="{h}%"></span>{/each}
    </div>
  {:else}
    <div class="rows">
      {#each Array(rows) as _, i (i)}<span class="line" style:width="{widths[i % widths.length]}%"></span>{/each}
    </div>
  {/if}
  {#if late && words}<p class="words" data-testid="skeleton-words">{words}</p>{/if}
</div>

<style>
  .sk {
    padding: var(--space-7);
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .line,
  .bars span {
    display: block;
    border-radius: var(--radius-control);
    background: linear-gradient(90deg, var(--raised) 0%, var(--skeleton-shine) 50%, var(--raised) 100%);
    background-size: 200% 100%;
    animation: shimmer var(--motion-loop) var(--ease) infinite;
  }
  .line {
    height: 12px;
    margin: var(--space-3) 0;
  }
  .line.big {
    height: 16px;
  }
  .rows {
    display: flex;
    flex-direction: column;
  }
  .game {
    display: flex;
    gap: var(--space-5);
  }
  .board {
    display: grid;
    grid-template-columns: repeat(8, 1fr);
    width: min(320px, 40%);
    aspect-ratio: 1;
    border-radius: var(--radius-board);
    overflow: hidden;
    flex: none;
  }
  .board.full {
    width: 100%;
  }
  .board span {
    background: var(--skeleton);
  }
  .board span.alt {
    background: var(--selected);
  }
  .game .lines {
    flex: 1;
  }
  .bars {
    display: flex;
    align-items: flex-end;
    gap: var(--space-3);
    height: 150px;
  }
  .bars span {
    flex: 1;
    border-radius: var(--radius-board) var(--radius-board) 0 0;
  }
  .words {
    margin: 0;
    color: var(--text-2);
  }
  @keyframes shimmer {
    0% {
      background-position: 100% 0;
    }
    100% {
      background-position: -100% 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .line,
    .bars span {
      animation: none;
    }
  }
</style>
