<script lang="ts">
  /** OPEN-3, OPEN-5 (DESIGN.md ruling 22d, amended by "OPEN-5"): an approved opening description on the opening's page.
   *  Two lines, then "more", which expands it in place to the whole text, ending with its credit: a link to the article's
   *  revision the text came from; "less" folds it back. A text that fits in two lines shows no "more". Folded, the credit
   *  stays in view at the end of the second line, after "… more" (or, for a text that fits, right after it) (CC BY-SA 4.0 attribution): "From Wikipedia", "Adapted from
   *  Wikipedia" where the owner edited it, or for a borrowed text the article it came from ("From Wikipedia's article on the
   *  Danish Gambit"). The tail floats into the second line's end (a float pushed down by a spacer as tall as the box less a
   *  line), so the two lines are the whole height. */
  import { openUrl } from '@tauri-apps/plugin-opener'
  import type { OpeningDescription } from '../api'

  interface Props {
    d: OpeningDescription
  }
  let { d }: Props = $props()

  let open = $state(false)
  /** the folded text runs past its two lines */
  let over = $state(false)
  let txt: HTMLParagraphElement | undefined = $state()

  $effect(() => {
    void d.text
    open = false
  })
  // measured folded, again whenever the column's width changes
  $effect(() => {
    const el = txt
    if (!el) return
    const measure = () => {
      over = el.scrollHeight > el.clientHeight + 1
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  })

  const tip = $derived(`${d.title} on Wikipedia, the revision this text came from (${d.licence})`)
  function follow(e: MouseEvent) {
    e.preventDefault()
    openUrl(d.url).catch(() => window.open(d.url, '_blank', 'noopener'))
  }
</script>

<div class="desc-box" data-testid="opening-description" data-state={open ? 'expanded' : 'folded'} data-what={d.what ?? 'short'}>
  {#if open}
    <p class="txt"
      ><span class="body">{d.text}</span>
      <a class="credit" href={d.url} title={tip} onclick={follow}>{d.credit}</a><span class="sep" aria-hidden="true">·</span
      ><button type="button" class="more" aria-expanded="true" onclick={() => (open = false)}>less</button></p
    >
  {:else}
    <div class="fold">
      {#if over}
        <p class="txt clamp" bind:this={txt}
          ><span class="tail"
            ><span class="ell" aria-hidden="true">…</span><button type="button" class="more" aria-expanded="false" onclick={() => (open = true)}>more</button
            ><span class="sep" aria-hidden="true">·</span><a class="credit" href={d.url} title={tip} onclick={follow}>{d.credit}</a></span
          ><span class="body">{d.text}</span></p
        >
      {:else}
        <!-- it fits: the credit follows the text; should the credit itself push it to a third line, it folds as above -->
        <p class="txt clamp" bind:this={txt}><span class="body">{d.text}</span> <a class="credit" href={d.url} title={tip} onclick={follow}>{d.credit}</a></p>
      {/if}
    </div>
  {/if}
</div>

<style>
  .txt {
    margin: 0;
    color: var(--text-2);
    font: var(--secondary);
    line-height: 1.5;
  }
  /* folded: two lines at most; the tail (… more · credit) floats to the end of the last line shown */
  .fold {
    display: flex;
  }
  .clamp {
    max-height: 3em;
    overflow: hidden;
  }
  .clamp::before {
    content: '';
    float: right;
    height: calc(100% - 1.5em);
  }
  .tail {
    float: right;
    clear: both;
    margin-left: 2px;
    display: inline-flex;
    align-items: baseline;
    gap: 5px;
  }
  .ell {
    color: var(--text-2);
  }
  .sep {
    color: var(--text-3);
    margin: 0 5px;
  }
  .tail .sep {
    margin: 0;
  }
  .credit,
  .more {
    color: var(--yours);                         /* OPEN-6 E (P2): text links */
    font: var(--secondary);
    text-decoration: underline;
    text-decoration-color: var(--yours-mid);
    text-underline-offset: 2px;
  }
  .tail .credit,
  .txt > .credit {
    white-space: nowrap;
  }
  .more {
    flex: none;
    background: none;
    border: 0;
    padding: 0;
    cursor: pointer;
  }
  .credit:hover,
  .more:hover {
    color: var(--text);
  }
</style>
