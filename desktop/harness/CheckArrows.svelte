<script lang="ts">
  /** FIX-1 G3 (FIXPLAN FIX1-ARROWHEAD): a check's dashed arrow on boards of several sizes, each board one arrow (a diagonal,
   *  a file, the long diagonal, a knight's L) on an empty board, for g3Arrowhead.ts to measure along the arrow. ?size=N&arrow=K
   *  shows one board. */
  import Board from '../src/lib/Board.svelte'
  import type { Mark } from '../src/lib/board/marks'
  import type { Key } from 'chessground/types'

  const q = new URLSearchParams(location.search)
  export const SIZES = [320, 457, 520, 611, 688]
  export const ARROWS: [Key, Key][] = [['h4', 'e1'], ['e8', 'e1'], ['a1', 'h8'], ['d6', 'e8'], ['g1', 'e2']]
  const sizes = q.get('size') ? [Number(q.get('size'))] : SIZES
  const arrows = q.get('arrow') ? [ARROWS[Number(q.get('arrow'))]] : ARROWS
  const EMPTY = '8/8/8/8/8/8/8/8 w - - 0 1'
  const marks = (a: [Key, Key]): Mark[] => [{ kind: 'arrow', from: a[0], to: a[1], color: 'yellow', dashed: true }]
</script>

<main>
  {#each sizes as s (s)}
    {#each arrows as a (a.join(''))}
      <figure style:width="{s}px" data-size={s} data-arrow={a.join('')}>
        <Board fen={EMPTY} lastMove={null} turnColor="white" movableColor={null} dests={new Map()} check={false} orientation="white" coordinates={false} marks={marks(a)} />
      </figure>
    {/each}
  {/each}
</main>

<style>
  main {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    padding: 12px;
    align-items: flex-start;
  }
  figure {
    margin: 0;
  }
</style>
