<script lang="ts">
  /** REPORTS-1 C (R5): under a failed screen's error, "Send a report" (or, once sent, "A report was sent." and "See what was sent") */
  import Button from '../ui/Button.svelte'
  import { openOffer, reports } from './reports.svelte'
  import { SEE_WHAT_WAS_SENT, SEND_A_REPORT } from './reportsModel'

  let { screen }: { screen: string } = $props()
  const o = $derived(reports.screens[screen])
</script>

{#if o}
  <div class="screen-report" data-testid="screen-report">
    {#if o.sent}<span class="sent">A report was sent.</span>{/if}
    <Button size="sm" variant="quiet" onclick={() => openOffer(o)}>{o.sent ? SEE_WHAT_WAS_SENT : SEND_A_REPORT}</Button>
  </div>
{/if}

<style>
  .screen-report {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin-top: var(--space-3);
    font: var(--secondary);
  }
  .sent {
    color: var(--text-muted);
  }
</style>
