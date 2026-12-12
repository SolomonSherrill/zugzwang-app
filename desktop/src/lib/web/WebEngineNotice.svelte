<script lang="ts">
  /**
   * WEB-1 B2 (WEB.md Y3): the full engine's download, in the notice stack while it runs ("Downloading the review engine: 34 of
   * 75 MB"), and its failure with a way to try again. Nothing once it is ready, or when it came from the browser's cache.
   */
  import { stacked } from '../shell/noticeStack'
  import { tryFullAgain, webEngine } from './webEngine.svelte'

  const mb = (b: number) => Math.round(b / 1e6)
</script>

{#if webEngine.kind === 'full' && webEngine.phase === 'download' && !webEngine.cached}
  <div class="banner" role="status" use:stacked data-testid="web-engine-download">
    <span class="pulse-dot"></span>
    Downloading the review engine{webEngine.total ? `: ${mb(webEngine.loaded)} of ${mb(webEngine.total)} MB` : '…'}. It is kept in this
    browser, so this happens once.
  </div>
{:else if webEngine.kind === 'full' && webEngine.phase === 'failed'}
  <div class="banner down" role="status" use:stacked data-testid="web-engine-failed">
    The review engine could not be loaded{webEngine.message ? ` (${webEngine.message})` : ''}. Reviews use the quick engine: no move labels.
    <button class="banner-x" onclick={tryFullAgain}>Try again</button>
  </div>
{/if}
