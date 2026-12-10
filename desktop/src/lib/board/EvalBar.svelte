<script lang="ts">
  /**
   * The eval bar (BOARD-1 B7, R9EvalBar), on every screen that shows one: 26 px, radius 4, base #2A2B30 (--border-control),
   * White's share #EDEDEF (--text) from White's end (it follows Flip); no centre line, no light edge; the number at the
   * winning side's end, centred, 11 px, weight 500, #C9C9CF (--chart-line) on the dark part and #3A3B42 (--track) on the
   * light (UX-2 B: the tokens, not copies of their values); mate as "M3"; the tooltip "Black +4.2
   * at depth 14". The height moves over 420 ms cubic-bezier(.2,.8,.2,1), not at all under reduced motion.
   */
  import { evalBarView, type EvalValue } from './evalBar'
  import { reducedMotion } from '../prefs.svelte'

  interface Props {
    value: EvalValue | null
    orientation: 'white' | 'black'
  }
  let { value, orientation }: Props = $props()
  const v = $derived(evalBarView(value, orientation))
  const still = $derived(reducedMotion())
</script>

<div
  class="evalbar"
  class:still
  role="img"
  aria-label={v.label}
  title={v.title}
  data-testid="eval-bar"
  data-winner={v.winner}
  data-at={v.at}
  data-white={v.white.toFixed(3)}
>
  <span class="white" class:fromtop={orientation === 'black'} style:height="{v.white * 100}%"></span>
  {#if v.text}
    <span class="num" class:top={v.at === 'top'} style:color={v.ink} aria-hidden="true">{v.text}</span>
  {/if}
</div>

<style>
  .evalbar {
    position: relative;
    width: 26px;
    flex: none;
    border-radius: 4px;
    overflow: hidden;
    background: var(--border-control);
  }
  .white {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    background: var(--text);
    transition: height 420ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .white.fromtop {
    bottom: auto;
    top: 0;
  }
  .still .white {
    transition: none;
  }
  .num {
    position: absolute;
    left: 0;
    width: 100%;
    bottom: 6px;
    display: flex;
    justify-content: center;
    font-size: 11px;
    font-weight: 500;
    line-height: 1;
    font-variant-numeric: normal;
    letter-spacing: 0;
    pointer-events: none;
  }
  .num.top {
    bottom: auto;
    top: 6px;
  }
</style>
