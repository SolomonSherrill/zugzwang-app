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
  // WEB-1 E (REPORTS-1's gap 1: the quiet line covered Home's last row at 1440x940): while a notice shows, the content keeps
  // the column's height clear at its foot (--notice-clearance on main.content's padding), so the last row scrolls above it
  let stack: HTMLDivElement | undefined = $state()
  function clearance() {
    if (!stack) return
    const h = stack.getBoundingClientRect().height
    const bottom = parseFloat(getComputedStyle(stack).bottom) || 0
    document.documentElement.style.setProperty('--notice-clearance', h > 0 ? `${Math.ceil(h + bottom + 8)}px` : '0px')
  }
  onMount(() => {
    measure()
    addEventListener('resize', measure)
    const ro = new ResizeObserver(clearance)
    if (stack) ro.observe(stack)
    clearance()
    return () => {
      removeEventListener('resize', measure)
      ro.disconnect()
      document.documentElement.style.removeProperty('--notice-clearance')
    }
  })
</script>

<div
  bind:this={stack}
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
    animation: d1-rise var(--motion-standard) var(--ease);   /* DESIGN-1 (DS-D): toasts and notices slide in */
    max-width: 100%;
    box-sizing: border-box;
  }
  /* WEB-1c C2 (the render check): on the website's phone layout the notices sit above the tabs (and the phone Review's bottom bar,
     the same height), not over them */
  :global(html.phone) .notice-stack {
    bottom: calc(var(--phone-tabs, 56px) + var(--space-3) + env(safe-area-inset-bottom));
  }
</style>
