<script lang="ts">
  /**
   * WEB-1 E: the website's first screen's curated moment (the board WB1Start's right column): the move and its label, the
   * why-now sentence, the board after the move, the engine's line and the swing, the one line "In the app: how many players
   * at your level find this", and Show another (a random one per visit). Shown only when the set has moments (moments.ts).
   */
  import Board from '../Board.svelte'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { QUALITY, isQualityClass } from '../ui/moveQuality'
  import { findLine, moverSwing, pickMoment, type Moment } from './moments'
  import { cardMarks } from '../review/cardModel'
  import { whyNowMarks } from '../review/whyNowModel'
  import { tintCovered } from '../review/moveTint'
  import { prefs } from '../prefs.svelte'
  import type { Key } from 'chessground/types'

  let { moments }: { moments: readonly Moment[] } = $props()
  // svelte-ignore state_referenced_locally
  let m = $state<Moment | null>(pickMoment(moments, null))
  const label = $derived(m && isQualityClass(m.label) ? QUALITY[m.label] : null)
  const last = $derived<[Key, Key] | null>(m ? [m.uci.slice(0, 2) as Key, m.uci.slice(2, 4) as Key] : null)
  const mover = $derived<'white' | 'black'>(m && m.fenBefore.split(' ')[1] === 'b' ? 'black' : 'white')
  // WEB-1 F (point 6): the app card's why-now marks, on the board after the move, as Review draws them
  const marks = $derived(m?.marks ? cardMarks(whyNowMarks({ key: m.id, marks: m.marks }, { position: 'after', step: 0 })) : [])
  const swing = $derived(m ? moverSwing(m) : null)
  // the move's squares in its label's colour, as Review's board (Settings › Review, "Colour the last move by its label"; WB1's blue
  // for a great move), and not where a mark covers them, as Review
  const tint = $derived(m && label && prefs.labelColour && !tintCovered(last, marks) ? m.label : null)
  const ev = (v: number | null) => (v == null ? '' : `${v > 0 ? '+' : v < 0 ? '\u2212' : ''}${Math.abs(v).toFixed(1)}`)
</script>

{#if m}
  <figure class="moment arrive" data-testid="first-moment" data-moment={m.id}>
    <div class="card">
      <div class="head">
        {#if label}<MoveQualityIcon cls={m.label} size={18} decorative />{/if}
        <span class="mv">{m.moveText}</span>
        {#if label}<span class="lab" style:color="var({label.fill})">{label.name}</span>{/if}
        {#if swing}<span class="swing" title="From the mover's side">{ev(swing[0])} → {ev(swing[1])}<span class="swho"> from the mover's side</span></span>{/if}
      </div>
      <p class="sentence">{m.sentence}</p>
      <div class="board">
        <Board fen={m.fenAfter} lastMove={last} turnColor={mover === 'white' ? 'black' : 'white'} movableColor={null} dests={new Map()}
          check={false} orientation={mover} drawable={false} coordinates={true} animationMs={0} {marks} lastMoveTint={tint}
          badge={last && label ? { square: last[1], cls: m.label } : null} />
      </div>
      {#if m.line.length}<p class="line"><span class="k">The engine's line</span> {m.line.join(' ')}</p>{/if}
      {#if findLine(m)}<p class="find" data-testid="moment-find">{findLine(m)}</p>{/if}
    </div>
    <figcaption>
      <span>{m.source}. From the app's full review.</span>
      {#if moments.length > 1}<button type="button" class="another" onclick={() => (m = pickMoment(moments, m?.id ?? null))}>Show another</button>{/if}
    </figcaption>
  </figure>
{/if}

<style>
  .moment {
    width: min(460px, 100%);
    margin: 0;
  }
  /* the board WB1Start's card: a filled panel, 16 px inside, 12 px between its parts (visual checks 1 and 2, 2026-12-12) */
  .card {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    background: var(--surface);
    padding: var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .head {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  .mv {
    font-weight: 600;
  }
  .lab {
    font-weight: 500;
  }
  .swing {
    margin-left: auto;
    color: var(--text-3);
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
  }
  /* WEB-1c C2: a touch screen shows no tooltip, so the swing says whose side it is in words there */
  .swho {
    display: none;
  }
  @media (hover: none) {
    .swho {
      display: inline;
    }
  }
  .sentence {
    margin: 0;
    font-size: 15px;
    font-weight: 500;
    line-height: 21px;
  }
  /* the board's squares are whole pixels, so the board can be a few px narrower than the card: centred in it */
  .board {
    width: 100%;
    aspect-ratio: 1;
    display: flex;
    justify-content: center;
  }
  .line,
  .find {
    margin: 0;
    font: var(--secondary);
    color: var(--text-2);
  }
  .k {
    color: var(--text-3);
  }
  figcaption {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
    margin-top: var(--space-2);
    font: var(--secondary);
    color: var(--text-3);
  }
  .another {
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
    color: var(--text);
    font: var(--secondary);
    white-space: nowrap;
    cursor: pointer;
  }
  /* DESIGN-1 C4: a ghost button's hover (ui/Button's ghost: the surface fill); the press is app.css's shared one */
  .another:hover {
    background: var(--surface);
  }
  /* WEB-1c C2: a touch target 44 px tall on a phone */
  @media (max-width: 600px), (max-height: 500px) and (pointer: coarse) {
    .another {
      min-height: 44px;
    }
  }
  /* WEB-1c C2 (the render check): a phone on its side sees the board whole (it was 424 px in a 390 px view) */
  @media (max-height: 500px) and (orientation: landscape) {
    .board {
      width: min(100%, calc(100dvh - 120px));
      margin: 0 auto;
    }
  }
</style>
