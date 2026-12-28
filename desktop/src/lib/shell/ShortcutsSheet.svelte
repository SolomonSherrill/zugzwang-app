<script lang="ts">
  /**
   * The shortcuts sheet (BOARD-1 C8): "?" anywhere opens it, Esc or a click outside closes it. Generated from the one
   * registry the key handlers use (shortcuts.ts), so it lists what the keys do.
   */
  import { sheet } from './shortcuts'

  interface Props {
    onclose: () => void
  }
  let { onclose }: Props = $props()
  const groups = sheet()
  let box: HTMLElement | undefined = $state()
  let closeBtn: HTMLButtonElement | undefined = $state()
  // UX-1 C: focus goes back where it was when the sheet closes
  const back = document.activeElement instanceof HTMLElement ? document.activeElement : null
  $effect(() => {
    box?.focus()
  })
  $effect(() => () => {
    if (back?.isConnected) back.focus({ preventScroll: true })
  })
  /** UX-1 C: the sheet is modal, so Tab stays in it (its one control is Esc) */
  function trap(e: KeyboardEvent) {
    if (e.key !== 'Tab') return
    e.preventDefault()
    closeBtn?.focus()
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="scrim" onclick={onclose}>
  <div
    class="sheet"
    role="dialog"
    aria-modal="true"
    aria-label="Keyboard shortcuts"
    tabindex="-1"
    bind:this={box}
    data-testid="shortcuts-sheet"
    onclick={(e) => e.stopPropagation()}
    onkeydown={trap}
  >
    <div class="head">
      <h2>Keyboard shortcuts</h2>
      <button type="button" class="close" aria-label="Close" bind:this={closeBtn} onclick={onclose}>Esc</button>
    </div>
    <div class="cols">
      {#each groups as g (g.screen)}
        {#if g.items.length}
          <section>
            <h3>{g.screen}</h3>
            {#each g.items as it, i (i)}
              <div class="row"><kbd>{it.keys}</kbd><span>{it.does}</span></div>
            {/each}
          </section>
        {/if}
      {/each}
    </div>
  </div>
</div>

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: var(--scrim);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1060;                               /* UX-2 (43): a modal, above every notice (1050) */
  }
  .sheet {
    width: min(880px, calc(100vw - 48px));
    max-height: calc(100vh - 32px);              /* DESIGN-1b: as many rows in view as before the 4 px rows (was 100vh - 64px) */
    overflow-y: auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    padding: var(--space-6) var(--space-7);
    box-shadow: var(--shadow-popover);           /* UX-2 (44): the shared shadow (was its own, 0 12px 40px at 0.45) */
    outline: none;
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--space-4);
  }
  h2 {
    margin: 0;
    font: var(--heading);
  }
  .close {
    background: transparent;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-board);
    color: var(--text-3);
    font: var(--kbd);
    padding: 1px var(--space-2);
    cursor: pointer;
  }
  .close:hover {
    color: var(--text);
  }
  .cols {
    columns: 2 320px;
    column-gap: var(--space-8);
  }
  section {
    break-inside: avoid;
    margin-bottom: var(--space-4);
  }
  h3 {
    margin: 0 0 var(--space-2);
    font-size: 12px;
    font-weight: 600;
    color: var(--text-3);
    text-transform: none;
  }
  .row {
    display: grid;
    /* UX-1 C: a key label wider than 96 px ("Right-drag, or A + drag") widens its own column instead of running over the words */
    grid-template-columns: minmax(96px, max-content) minmax(0, 1fr);
    gap: var(--space-3);
    align-items: baseline;
    padding: var(--space-1) 0;
  }
  kbd {
    font: var(--kbd);
    font-family: inherit;
    color: var(--text-2);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-board);
    padding: 0 var(--space-1);
    justify-self: start;
    white-space: nowrap;
  }
  .row span {
    color: var(--text);
  }
</style>
