<script lang="ts">
  /**
   * FIX-1 E3 (owner, 2026-12-02): the first time a section opens (Coach, Openings, Analysis, Insights, Puzzles), one line
   * saying what it is for and the one thing to try, dismissed for good with "Got it". New installs only (the welcome
   * turns them on), and again after "Show me around again". Floating over the foot of the content (centred on it, not on
   * the window), as the app's other notices, so no screen's layout moves for it: UX-2 (43) puts it in the notices' column
   * (shell/NoticeStack.svelte), which places it.
   */
  import Button from '../ui/Button.svelte'
  import { stacked } from '../shell/noticeStack'
  import { dismissHint, hints } from './welcome.svelte'
  import { hintFor } from './welcomeModel'

  interface Props {
    route: string
  }
  let { route }: Props = $props()
  const hint = $derived(hintFor(route, hints.now))
</script>

{#if hint}
  <div class="hint" role="note" data-testid="hint" data-route={hint.route} use:stacked>
    <span class="text">{hint.text} <span class="try">{hint.tryText}</span></span>
    <Button size="sm" onclick={() => dismissHint(hint.route)}>Got it</Button>
  </div>
{/if}

<style>
  .hint {
    display: flex;
    align-items: center;
    gap: var(--space-4);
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
  /* the one thing to try: the line's action, the brighter half */
  .try {
    color: var(--text);
  }
  .hint :global(.btn) {
    flex: none;
    color: var(--text); /* the line's one control, as bright as its action */
  }
</style>
