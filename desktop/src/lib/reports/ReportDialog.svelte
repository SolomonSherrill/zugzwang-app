<script lang="ts">
  /**
   * REPORTS-1 C (STATS.md "REPORTS-1", R5, R7): the one dialog every report is sent from. "Send a report", the sentence saying this is
   * all that is sent, the text itself (monospace, scrollable: exactly what Send posts), Send and Don't send; then "Sent. Thank you."
   * or "Not sent: <why>". A development build shows the text with Send off and "A development build never sends reports." A flag
   * (Flag this → Send to the developer) adds "Include the game's link" when the game has a page, off; ticking it rebuilds the text.
   * Esc, Don't send or a click outside closes it; Tab stays inside (focusTrap), and the focus goes back where it was.
   */
  import Button from '../ui/Button.svelte'
  import { focusTrap } from '../ui/focusTrap'
  import { closeDialog, reports, sendDialog, setIncludeLink } from './reports.svelte'
  import { DEV_NEVER, DIALOG_LEAD, DIALOG_TITLE, LINK_LABEL, LINK_SUB, SENT_LEAD, SENT_THANKS, SENT_TITLE } from './reportsModel'

  const d = $derived(reports.dialog)
  let box: HTMLElement | undefined = $state()
  const back = document.activeElement instanceof HTMLElement ? document.activeElement : null
  $effect(() => {
    box?.focus()
  })
  $effect(() => () => {
    if (back?.isConnected) back.focus({ preventScroll: true })
  })
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      closeDialog()
    }
  }
</script>

{#if d}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="scrim" onclick={closeDialog}>
    <div
      class="dialog"
      role="dialog"
      aria-modal="true"
      aria-labelledby="report-title"
      tabindex="-1"
      bind:this={box}
      data-testid="report-dialog"
      use:focusTrap
      onclick={(e) => e.stopPropagation()}
      onkeydown={key}
    >
      <h2 id="report-title">{d.viewOnly ? SENT_TITLE : DIALOG_TITLE}</h2>
      <p class="lead">{d.viewOnly ? SENT_LEAD : DIALOG_LEAD}</p>
      <!-- the text scrolls: a focus stop, so the keys scroll it too -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <pre class="text" tabindex="0" data-testid="report-text" aria-label="The report">{d.text}</pre>
      {#if d.flag && d.linkAvailable && !d.viewOnly}
        <label class="link">
          <input type="checkbox" checked={d.includeLink} disabled={d.refreshing || d.state === 'sending' || d.state === 'sent'} onchange={(e) => setIncludeLink(e.currentTarget.checked)} />
          <span><span class="label">{LINK_LABEL}</span><span class="sub">{LINK_SUB}</span></span>
        </label>
      {/if}
      <div class="foot">
        <p class="status" role="status" data-testid="report-status">
          {#if d.viewOnly}{:else if !d.canSend}{DEV_NEVER}{:else if d.state === 'sent'}{SENT_THANKS}{:else if d.state === 'failed'}<span class="err">{d.why}</span>{/if}
        </p>
        <div class="buttons">
          {#if d.viewOnly || d.state === 'sent'}
            <Button size="sm" variant="primary" onclick={closeDialog}>Close</Button>
          {:else}
            <Button size="sm" onclick={closeDialog}>Don't send</Button>
            <Button size="sm" variant="primary" disabled={!d.canSend || d.refreshing || d.state === 'sending'} onclick={sendDialog}>{d.state === 'sending' ? 'Sending…' : 'Send'}</Button>
          {/if}
        </div>
      </div>
    </div>
  </div>
{/if}

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: var(--scrim);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1060;                               /* a modal, above every notice (1050): noticeStack.ts Z_MODAL */
  }
  .dialog {
    width: min(640px, calc(100vw - 48px));
    max-height: calc(100vh - 64px);
    /* WEB-1c C2: the visible height on a phone (its toolbars excluded); the same as 100vh in the app's window */
    max-height: calc(100dvh - 64px);
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    padding: var(--space-6) var(--space-7);
    box-shadow: var(--shadow-popover);
    outline: none;
  }
  h2 {
    margin: 0;
    font: var(--heading);
  }
  .lead {
    margin: 0;
    color: var(--text-2);
    font: var(--body);
  }
  .text {
    margin: 0;
    flex: 1 1 auto;
    min-height: 80px;
    max-height: 360px;
    overflow: auto;
    padding: var(--space-3);
    background: var(--raised);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    font: 12px/1.5 var(--font-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace);
    color: var(--text);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    user-select: text;
  }
  .text:focus-visible,
  .link input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .link {
    display: flex;
    gap: var(--space-3);
    align-items: flex-start;
    font: var(--body);
    cursor: pointer;
  }
  .link input {
    margin: 3px 0 0; /* token-exempt: centres the box on its first line of text */
  }
  .link .label {
    display: block;
    color: var(--text);
  }
  .link .sub {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
  }
  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .status {
    margin: 0;
    min-width: 0;
    color: var(--text-2);
    font: var(--secondary);
  }
  .err {
    color: var(--loss);
  }
  .buttons {
    display: flex;
    gap: var(--space-3);
    flex: none;
  }
</style>
