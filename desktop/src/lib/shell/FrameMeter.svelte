<script lang="ts">
  /**
   * BOARD-2 D2 (owner, 2026-11-29): a frame meter for the owner's own screen, on a shortcut (the sheet lists it). Frames
   * per second over the last second and its worst frame, from requestAnimationFrame. Off by default and never stored: it
   * runs only while shown, and closes with the app.
   */
  import { onMount } from 'svelte'
  import { FrameWindow } from './frameMeter'

  let text = $state('measuring…')
  let slow = $state(false)
  onMount(() => {
    const w = new FrameWindow()
    let raf = 0
    let last = 0
    const tick = (t: number) => {
      w.push(t)
      // the text changes at most four times a second, so the meter itself costs next to nothing
      if (t - last > 250) {
        last = t
        const r = w.reading()
        if (r) {
          text = `${r.fps} fps · worst ${r.worst.toFixed(1)} ms`
          slow = r.worst > 16.7
        }
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  })
</script>

<div class="meter" class:slow role="status" aria-label="Frame meter" data-testid="frame-meter">{text}</div>

<style>
  .meter {
    position: fixed;
    right: 12px;
    bottom: 12px;
    z-index: 9999;
    padding: 4px 8px;
    border-radius: var(--radius-control);
    background: rgba(12, 13, 15, 0.86);
    border: 1px solid var(--border);
    color: var(--text-2);
    font: var(--kbd);                            /* UX-2 (44): Geist, as the app; the figures tabular */
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    pointer-events: none;
  }
  .slow {
    color: var(--loss);
  }
</style>
