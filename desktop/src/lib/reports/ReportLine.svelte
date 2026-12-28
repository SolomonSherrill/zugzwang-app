<script lang="ts">
  /**
   * REPORTS-1 C (STATS.md "REPORTS-1", R4-R6): the quiet line in the notices' column when something went wrong: "Something went
   * wrong." with "Send a report", or, with the switch on, "Something went wrong. A report was sent." with "See what was sent"; one
   * at a time (the latest), dismissed with ✕.
   */
  import Button from '../ui/Button.svelte'
  import { stacked } from '../shell/noticeStack'
  import { dismissLine, openOffer, reports } from './reports.svelte'
  import { LINE_OFFER, LINE_SENT, SEE_WHAT_WAS_SENT, SEND_A_REPORT } from './reportsModel'
</script>

{#if reports.line}
  {@const o = reports.line}
  {#key o.text}
    <div class="report-line" role="status" data-testid="report-line" use:stacked>
      <span class="text">{o.sent ? LINE_SENT : LINE_OFFER}</span>
      <Button size="sm" onclick={() => openOffer(o)}>{o.sent ? SEE_WHAT_WAS_SENT : SEND_A_REPORT}</Button>
      <button type="button" class="x" aria-label="Dismiss" title="Dismiss" onclick={dismissLine}>✕</button>
    </div>
  {/key}
{/if}

<style>
  /* as the first-run hint (welcome/HintLine.svelte): the notices' column's look */
  .report-line {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    box-sizing: border-box;
    padding: var(--space-3) var(--space-3) var(--space-3) var(--space-4);
    font: var(--secondary);
    color: var(--text);
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
  }
  .text {
    min-width: 0;
    color: var(--text-2);
  }
  .report-line :global(.btn) {
    flex: none;
    color: var(--text);
  }
  .x {
    flex: none;
    border: none;
    background: none;
    padding: var(--space-1) var(--space-1);
    color: var(--text-3);
    font-size: 12px;
    line-height: 1;
    cursor: pointer;
  }
  .x:hover {
    color: var(--text);
  }
  .x:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  /* WEB-1c C2: on the website's phone layout the dismiss button is a touch target 44 px each way */
  :global(html.phone) .x {
    min-width: 44px;
    min-height: 44px;
  }
</style>
