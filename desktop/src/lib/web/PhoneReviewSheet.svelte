<script lang="ts">
  /**
   * WEB-1 B2 (WEB.md Y3, D3): "Reviewing on a phone", before a phone's first Review downloads the full engine. The download's
   * size, what a review costs a phone, and the choice: download and review, review without it (the lite fallback: the board,
   * the graph and the engine's lines, no labels), or not now; "Don't show this again".
   */
  import { answerSheet } from './webEngine.svelte'
  import { FULL_DOWNLOAD_BYTES, sizeLabel } from './webEngineModel'

  let dont = $state(false)
  let box: HTMLElement | undefined = $state()
  $effect(() => {
    box?.focus()
  })
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') answerSheet('cancel', false)
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="scrim" onclick={() => answerSheet('cancel', false)}>
  <div
    class="sheet"
    role="dialog"
    aria-modal="true"
    aria-labelledby="phone-sheet-title"
    tabindex="-1"
    bind:this={box}
    data-testid="phone-review-sheet"
    onclick={(e) => e.stopPropagation()}
    onkeydown={key}
  >
    <h2 id="phone-sheet-title">Reviewing on a phone</h2>
    <p>
      A review runs Stockfish 18 on this phone. It downloads once ({sizeLabel(FULL_DOWNLOAD_BYTES)}), then stays in this browser.
    </p>
    <p>
      Each game takes about half a minute of full work for the phone, so it uses battery and may warm up. Keep this tab open
      until the review ends.
    </p>
    <label class="dont"><input type="checkbox" bind:checked={dont} /> Don't show this again</label>
    <div class="actions">
      <button type="button" class="primary" onclick={() => answerSheet('full', dont)}>Download and review</button>
      <button type="button" onclick={() => answerSheet('lite', dont)}>Review without it</button>
      <button type="button" class="quiet" onclick={() => answerSheet('cancel', false)}>Not now</button>
    </div>
    <p class="small">Without it: the board, the graph and the engine's lines, but no move labels.</p>
  </div>
</div>

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: var(--scrim);
    display: flex;
    align-items: flex-end;
    justify-content: center;
    z-index: 1060;
  }
  .sheet {
    width: min(480px, 100vw);
    max-height: calc(100vh - 32px);
    overflow-y: auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel) var(--radius-panel) 0 0;
    padding: var(--space-6) var(--space-6) calc(20px + env(safe-area-inset-bottom, 0px));
    box-shadow: var(--shadow-popover);
    outline: none;
  }
  h2 {
    margin: 0 0 var(--space-3);
    font: var(--heading);
  }
  p {
    margin: 0 0 var(--space-3);
    color: var(--text-2);
  }
  .small {
    font-size: 13px;
    color: var(--text-3);
    margin: var(--space-3) 0 0;
  }
  .dont {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-height: 44px;
    color: var(--text-2);
  }
  .actions {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .actions button {
    min-height: 44px;
    border-radius: var(--radius-board);
    border: 1px solid var(--border-strong);
    background: transparent;
    color: var(--text);
    font: inherit;
    cursor: pointer;
  }
  .actions .primary {
    background: var(--primary);
    border-color: var(--primary);
    color: var(--primary-ink); /* DESIGN-1 (DS-C): was --on-accent, never defined, so white on the near-white primary (1.1:1) */
  }
  .actions .quiet {
    border-color: transparent;
    background: transparent;
    color: var(--text-2);
  }
</style>
