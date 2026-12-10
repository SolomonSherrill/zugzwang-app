<script lang="ts">
  /**
   * UX-2 C, "This is my game" (DESIGN.md "UX-2" C): a real switch (role="switch", aria-checked; Space and Enter toggle it,
   * as a button), and, while it is on with no side known, the small inline question "Which side was yours?" with White and
   * Black. Used by Analyse a position and Import PGN (before the game goes) and by Review's header (changeable at any time).
   * Drawn as Settings' switch (friends/Switch.svelte: 28 x 16, the knob right and light when on), its label before it.
   */
  import type { Color } from '../api'

  interface Props {
    checked: boolean
    /** on, and no name says which side was his: ask (the question stays, the side chosen pressed, so he can change it) */
    asking?: boolean
    /** the side chosen in the question (pressed) */
    side?: Color | null
    disabled?: boolean
    onchange: (v: boolean) => void
    onside?: (c: Color) => void
  }
  let { checked, asking = false, side = null, disabled = false, onchange, onside }: Props = $props()
</script>

<div class="mine" data-testid="mine">
  <button type="button" class="sw" role="switch" aria-checked={checked} {disabled} data-testid="mine-switch" onclick={() => onchange(!checked)}>
    <span class="label">This is my game</span>
    <span class="track" class:on={checked} aria-hidden="true"><span class="knob"></span></span>
  </button>
  {#if asking}
    <div class="ask" role="group" aria-label="Which side was yours?" data-testid="mine-side">
      <span class="q">Which side was yours?</span>
      {#each ['white', 'black'] as const as c (c)}
        <button type="button" class="side" aria-pressed={side === c} {disabled} onclick={() => onside?.(c)}>{c === 'white' ? 'White' : 'Black'}</button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .mine {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px 12px;
    min-width: 0;
  }
  .sw {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 2px 0;
    background: none;
    border: 0;
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
    white-space: nowrap;
  }
  .sw:hover:not(:disabled) {
    color: var(--text);
  }
  .sw:disabled {
    cursor: default;
    opacity: 0.6;
  }
  .sw:hover:not(:disabled) .track:not(.on) .knob {
    background: var(--text-2);
  }
  .sw:focus-visible,
  .side:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 2px;
    border-radius: 4px;
  }
  .track {
    flex: none;
    width: 28px;
    height: 16px;
    border-radius: 8px;
    background: var(--selected);
    position: relative;
  }
  .knob {
    position: absolute;
    left: 2px;
    top: 2px;
    width: 12px;
    height: 12px;
    border-radius: 6px;
    background: var(--text-3);
  }
  .track.on {
    background: var(--text);
  }
  .track.on .knob {
    left: auto;
    right: 2px;
    background: var(--bg);
  }
  .ask {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font: var(--secondary);
    white-space: nowrap;
  }
  .q {
    color: var(--text-2);
  }
  .side {
    font: var(--secondary);
    padding: 2px 8px;
    border-radius: var(--radius-control);
    border: 1px solid var(--border-control);
    background: transparent;
    color: var(--text-2);
    cursor: pointer;
  }
  .side:hover:not(:disabled) {
    color: var(--text);
  }
  .side[aria-pressed='true'] {
    background: var(--selected);
    color: var(--text);
  }
</style>
