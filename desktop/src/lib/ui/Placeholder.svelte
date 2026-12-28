<script lang="ts">
  /**
   * POLISH-1 D (owner, 2026-12-01: "shouldn't a skeleton look like what the page is gonna display though?"): one value
   * not loaded yet, drawn inside the element that will hold it. It holds an invisible glyph in the parent's font, so its
   * line is exactly as tall as the value's will be and nothing moves when the value arrives; the shimmer bar is drawn
   * over the middle of that line. The shimmer is Skeleton's (1.2 s; none under reduced motion).
   */
  interface Props {
    /** the bar's width: a CSS length ("64px", "60%") */
    w?: string
  }
  let { w = '60%' }: Props = $props()
</script>

<span class="ph" style:width={w} aria-hidden="true">0</span>

<style>
  .ph {
    display: inline-block;
    position: relative;
    max-width: 100%;
    /* no overflow: hidden, which would put an inline-block's baseline at its bottom edge and grow the line */
    color: transparent;
    user-select: none;
  }
  .ph::before {
    content: '';
    position: absolute;
    left: 0;
    right: 0;
    top: 20%;
    bottom: 20%;
    border-radius: var(--radius-board);
    background: linear-gradient(90deg, var(--raised) 0%, var(--skeleton-shine) 50%, var(--raised) 100%);
    background-size: 200% 100%;
    animation: shimmer var(--motion-loop) var(--ease) infinite;
  }
  @keyframes shimmer {
    0% {
      background-position: 100% 0;
    }
    100% {
      background-position: -100% 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .ph::before {
      animation: none;
    }
  }
</style>
