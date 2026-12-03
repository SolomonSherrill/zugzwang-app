<script lang="ts">
  /**
   * FIX-1 E3 (owner, 2026-12-02): the first time a section opens (Coach, Openings, Analysis, Insights, Puzzles), one line
   * saying what it is for and the one thing to try, dismissed for good with "Got it". New installs only (the welcome
   * turns them on), and again after "Show me around again". Floating over the foot of the content (centred on it, not on
   * the window), as the app's other notices, so no screen's layout moves for it.
   */
  import { onMount } from 'svelte'
  import Button from '../ui/Button.svelte'
  import { dismissHint, hints } from './welcome.svelte'
  import { hintFor } from './welcomeModel'

  interface Props {
    route: string
  }
  let { route }: Props = $props()
  const hint = $derived(hintFor(route, hints.now))
  // the content's box (right of the sidebar or rail), read again when the window resizes
  let box = $state<{ left: number; width: number } | null>(null)
  function measure() {
    const r = document.querySelector('main.content')?.getBoundingClientRect()
    box = r ? { left: r.left, width: r.width } : null
  }
  onMount(() => {
    measure()
    addEventListener('resize', measure)
    return () => removeEventListener('resize', measure)
  })
</script>

{#if hint}
  <div
    class="hint"
    role="note"
    data-testid="hint"
    data-route={hint.route}
    style:left={box ? `${box.left + box.width / 2}px` : '50%'}
    style:max-width={box ? `min(880px, ${box.width - 32}px)` : null}
  >
    <span class="text">{hint.text} <span class="try">{hint.tryText}</span></span>
    <Button size="sm" onclick={() => dismissHint(hint.route)}>Got it</Button>
  </div>
{/if}

<style>
  .hint {
    position: fixed;
    bottom: 16px;
    transform: translateX(-50%);
    z-index: 1050;
    display: flex;
    align-items: center;
    gap: var(--space-4);
    width: max-content;
    max-width: calc(100vw - 32px);
    box-sizing: border-box;
    padding: 8px 8px 8px 14px;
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
