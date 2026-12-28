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
    max-height: calc(3em + 3px);              /* two lines, plus the room below (box-sizing is border-box) */
    overflow: hidden;
    /* UX-2: room for the credit's focus ring (2 px at a 1 px offset) inside the clip, at the right and bottom where the credit
       sits; the negative margins keep the text's width and the box's place as they were (the 3 px under the second line
       fall in the third line's half-leading, where no glyph reaches) */
    padding: 0 var(--space-1) var(--space-1) 0;
    margin: 0 calc(-1 * var(--space-1)) calc(-1 * var(--space-1)) 0;
  }
  .clamp::before {
    content: '';
    float: right;
    height: calc(100% - 1.5em);
  }
  .tail {
    float: right;
    clear: both;
    margin-left: var(--space-1);
    display: inline-flex;
    align-items: baseline;
    gap: var(--space-1);
  }
  .ell {
    color: var(--text-2);
  }
  .sep {
    color: var(--text-3);
    margin: 0 var(--space-1);
  }
  .tail .sep {
    margin: 0;
  }
  .credit,
  .more {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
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
  /* UX-2 (UX-1's next pass): the credit link's focus ring, the app's (app.css's button:focus-visible); "more" and "less" are
     buttons and have it already */
  .credit:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
    border-radius: 2px; /* token-exempt: a focus ring hugging inline text keeps 2 px */
  }
</style>
