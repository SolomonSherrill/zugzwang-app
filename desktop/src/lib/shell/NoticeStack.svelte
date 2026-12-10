<script lang="ts">
  /**
   * UX-2 (43): the column the bottom notices sit in (the first-run hint, the update notice, the relabel banner): over the foot of
   * the content, centred on it (not on the window, as the hint was: FIX-1 E3), one above the other with a gap, newest last
   * (noticeStack.ts's `stacked`), so none covers another. Under every modal's scrim (z 1050 against the modals' 1060).
   */
  import { onMount, type Snippet } from 'svelte'

  let { children }: { children: Snippet } = $props()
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

<div
  class="notice-stack"
  data-testid="notice-stack"
  style:left={box ? `${box.left + box.width / 2}px` : '50%'}
  style:max-width={box ? `min(880px, ${box.width - 32}px)` : null}
>
  {@render children()}
</div>

<style>
  .notice-stack {
    position: fixed;
    bottom: var(--space-5);
    transform: translateX(-50%);
    z-index: 1050;                               /* under the modals' scrims (1060): noticeStack.ts Z_NOTICE */
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--space-3);
    width: max-content;
    max-width: calc(100vw - 32px);
    pointer-events: none;                        /* the column's empty space takes no clicks; its notices do */
  }
  .notice-stack > :global(*) {
    pointer-events: auto;
    max-width: 100%;
    box-sizing: border-box;
  }
</style>
