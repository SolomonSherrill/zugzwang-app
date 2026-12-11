<script lang="ts">
  /** UPDATE-1 (U7, U9): the rules file's banner and, for a site the user syncs, the message its switch carries when it is off. A
   *  line in the bottom notices' column (shell/NoticeStack.svelte); Dismiss hides that text for this session. Plain text only: the
   *  sidecar refused any address outside our domain before the file was kept (zugzwang/core/rules.py check_text). */
  import { rulesLines, rulesState } from './rulesState.svelte'
  import { accounts } from './settings.svelte'
  import { stacked } from './shell/noticeStack'
  import Button from './ui/Button.svelte'

  const lines = $derived(rulesLines(rulesState.status, accounts, rulesState.dismissed))
</script>

{#each lines as line (line)}
  <div class="rules-line" role="status" use:stacked>
    <span>{line}</span>
    <Button variant="quiet" size="sm" onclick={() => rulesState.dismissed.push(line)}>Dismiss</Button>
  </div>
{/each}

<style>
  .rules-line {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    max-width: min(680px, calc(100vw - 32px));
    padding: var(--space-3) var(--space-4);
    font: var(--body);
    color: var(--text);
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
  }
  .rules-line :global(.btn) {
    flex: none;
  }
</style>
