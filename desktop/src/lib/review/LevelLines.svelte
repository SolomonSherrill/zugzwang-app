<script lang="ts">
  /**
   * LEVEL-1 C (boards LV1Easy, LV2SlowDown): under the card's sentence on the user's misses, how often players at his level
   * play the better move (a bar filled to the share, then the sentence), a second line in grey ("Most players at your level
   * find this…" or what most of them play instead), and his time from the clocks. The report's moments show the same lines
   * without the time. Nothing shows without the Maia model (the sidecar sends none).
   */
  import type { LevelLines } from '../api'

  interface Props {
    level: LevelLines
    /** the report's moments: no rule above it, no time line */
    compact?: boolean
  }
  let { level, compact = false }: Props = $props()
</script>

<div class="level" class:compact data-testid="level-lines">
  <p class="lv">
    <span class="bar" aria-hidden="true"><span class="fill" style:width="{level.share}%"></span></span>
    <span class="txt" data-testid="level-line">{level.line}</span>
  </p>
  {#if level.detail}<p class="grey" data-testid="level-detail">{level.detail}</p>{/if}
  {#if !compact && level.time}<p class="grey" data-testid="level-time">{level.time}</p>{/if}
</div>

<style>
  .level {
    margin: 10px 0 0;
    padding: 10px 0 2px;
    border-top: 1px solid var(--border);
  }
  .level.compact {
    margin-top: 8px;
    padding: 0;
    border-top: 0;
  }
  p {
    margin: 0;
  }
  .lv {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
    color: var(--text);
    margin-bottom: 4px;
  }
  .bar {
    flex: none;
    width: 120px;
    height: 6px;
    border-radius: 3px;
    background: color-mix(in srgb, var(--border) 50%, var(--border-strong));  /* the boards' track, #2a2b30 */
    overflow: hidden;
  }
  .fill {
    display: block;
    height: 100%;
    background: var(--text);
  }
  .txt {
    min-width: 0;
  }
  .grey {
    color: var(--text-2);
    margin-bottom: 4px;
  }
  .level > p:last-child {
    margin-bottom: 0;
  }
</style>
