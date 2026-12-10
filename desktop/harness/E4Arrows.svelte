<script lang="ts">
  /** EXPLAIN-4 D: one figure per case: the card's sentence, then each of its boards (the move's own board; the board after
   *  the card line's first move where the card has a line) with the marks of that board and the legend, as Review shows them
   *  (cardModel.cardMarks, cardModel.legend; GameReview's legend markup). */
  import Board from '../src/lib/Board.svelte'
  import { MARK_HEX, swatchFill } from '../src/lib/board/marks'
  import type { CardMark } from '../src/lib/api'
  import { cardMarks, legend } from '../src/lib/review/cardModel'
  import cases from './e4_arrows_fixtures.json'

  type Bd = { step: number; fen: string; lastMove: string[]; marks: CardMark[]; caption: string }
  type Case = { name: string; sentence: string; boards: Bd[] }
  const q = new URLSearchParams(location.search)
  const off = q.get('off') === '1'
  const only = q.get('case')
  const shown = (cases as unknown as Case[]).filter((c) => !only || c.name === only)
  const turn = (fen: string): 'white' | 'black' => (fen.split(' ')[1] === 'w' ? 'white' : 'black')
</script>

<main>
  {#each shown as c (c.name)}
    <section data-case={c.name}>
      <h2>{c.name}</h2>
      <p class="sentence">{c.sentence}</p>
      <div class="boards">
        {#each c.boards as b (b.step)}
          {@const ms = off ? [] : cardMarks(b.marks)}
          {@const lg = legend(ms)}
          <figure data-step={b.step} data-marks={ms.length}>
            <div class="bd">
              <Board
                fen={b.fen}
                lastMove={b.lastMove as never}
                turnColor={turn(b.fen)}
                movableColor={null}
                dests={new Map()}
                check={false}
                orientation="white"
                marks={ms}
              />
            </div>
            <figcaption>{b.caption}</figcaption>
            {#if lg.length}
              <div class="legend" data-testid="card-legend">
                {#each lg as l (l.label)}
                  <span class="lg"><span class="sw {l.swatch}" class:dashed={l.label === 'check'} style:background={l.swatch === 'square' ? swatchFill('red') : l.label === 'check' ? `repeating-linear-gradient(90deg, ${MARK_HEX.yellow} 0 6px, transparent 6px 10px)` : MARK_HEX[l.color as keyof typeof MARK_HEX]}></span>{l.label}</span>
                {/each}
              </div>
            {/if}
          </figure>
        {/each}
      </div>
    </section>
  {/each}
</main>

<style>
  main {
    padding: 20px 24px;
    display: grid;
    grid-template-columns: repeat(2, 760px);
    gap: 28px;
  }
  h2 {
    margin: 0 0 4px;
    font-size: 15px;
    font-weight: 600;
    color: var(--text-1);
  }
  .sentence {
    margin: 0 0 10px;
    color: var(--text-1);
    font-size: 14px;
  }
  .boards {
    display: flex;
    gap: 20px;
  }
  figure {
    margin: 0;
    width: 360px;
  }
  .bd {
    width: 360px;
    height: 360px;
  }
  figcaption {
    margin-top: 6px;
    color: var(--text-2);
    font-size: 12.5px;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 18px;
    margin-top: 8px;
    color: var(--text-2);
    font-size: 12.5px;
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
  .sw.line.dashed {
    border-radius: 0;
  }
  .sw.square {
    width: 10px;
    height: 10px;
    border-radius: 2px;
  }
</style>
