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
  $effect(() => {
    box?.focus()
  })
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
  >
    <div class="head">
      <h2>Keyboard shortcuts</h2>
      <button type="button" class="close" aria-label="Close" onclick={onclose}>Esc</button>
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
    background: rgba(8, 8, 10, 0.55);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 100;
  }
  .sheet {
    width: min(880px, calc(100vw - 48px));
    max-height: calc(100vh - 64px);
    overflow-y: auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px 24px;
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.45);
    outline: none;
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
  }
  h2 {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
  }
  .close {
    background: transparent;
    border: 1px solid var(--border-strong, #2a2b30);
    border-radius: 5px;
    color: var(--text-3);
    font-size: 11px;
    padding: 1px 6px;
    cursor: pointer;
  }
  .cols {
    columns: 2 320px;
    column-gap: 32px;
  }
  section {
    break-inside: avoid;
    margin-bottom: 16px;
  }
  h3 {
    margin: 0 0 6px;
    font-size: 12px;
    font-weight: 600;
    color: var(--text-3);
    text-transform: none;
  }
  .row {
    display: grid;
    grid-template-columns: 96px minmax(0, 1fr);
    gap: 10px;
    align-items: baseline;
    padding: 3px 0;
  }
  kbd {
    font-family: inherit;
    font-size: 11px;
    color: var(--text-2);
    border: 1px solid var(--border-strong, #2a2b30);
    border-radius: 4px;
    padding: 0 5px;
    justify-self: start;
    white-space: nowrap;
  }
  .row span {
    color: var(--text);
  }
</style>
