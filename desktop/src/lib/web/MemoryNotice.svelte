<script lang="ts">
  /**
   * DESIGN-1 C5 (DS-G 2, his answer 2026-12-13): in a private window (the browser gives this site no private file system) the
   * library lives in memory: one plain line says nothing is kept after the tab closes, with Download my library beside it.
   */
  import { stacked } from '../shell/noticeStack'
  import { downloadLibrary } from './library'
  import { webStart } from './webStart.svelte'

  let closed = $state(false)
  let busy = $state(false)
  let failed = $state<string | null>(null)
  async function download() {
    busy = true
    failed = null
    try {
      await downloadLibrary()
    } catch (e) {
      failed = e instanceof Error ? e.message : String(e)
    } finally {
      busy = false
    }
  }
</script>

{#if webStart.memory && !closed}
  <div class="banner" role="status" use:stacked data-testid="web-memory">
    Nothing is kept after this tab closes.{failed ? ` The download failed: ${failed}` : ''}
    <button class="banner-x" disabled={busy} onclick={download}>{busy ? 'Preparing…' : 'Download my library'}</button>
    <button class="banner-x" aria-label="Close" onclick={() => (closed = true)}>✕</button>
  </div>
{/if}
