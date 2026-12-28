<script lang="ts">
  /**
   * WEB-1b C2 (WEB.md "WEB-1b", Z3): "Zugzwang is open in another tab." with "Use it here", as WhatsApp Web does: the whole page,
   * in a tab that does not have the library (it started no core), or over the app in a tab whose library another tab took. It asks
   * the tab that has the library what it is doing (a BroadcastChannel) and says what the hand-over stops there (webBusyModel.ts's
   * sentences); "Use it here" asks again, and work started since the notice was read needs a second press ("Use it here anyway").
   * No answer is said too, never shown as an idle tab: the button waits for the first question's answer (at most 800 ms), so a
   * press never comes before what the other tab said, or that it said nothing, is on the screen.
   */
  import { onMount } from 'svelte'
  import { askOwner, libraryOwner, ownerNotice } from './libraryOwner.svelte'
  import { handOverLines, needsAnotherPress } from './webBusyModel'

  const lines = $derived(handOverLines(ownerNotice.busy, ownerNotice.asked && !ownerNotice.asking))
  let again = $state(false)
  let pressing = $state(false)
  onMount(() => {
    void askOwner()
  })
  async function use() {
    pressing = true
    const seen = ownerNotice.busy
    const now = await askOwner()
    pressing = false
    if (needsAnotherPress(seen, now)) {
      again = true
      return
    }
    libraryOwner.takeOver()
  }
</script>

<div class="other-tab" role="dialog" aria-modal="true" aria-labelledby="other-tab-title" data-testid="other-tab">
  <div class="card">
    <h1 id="other-tab-title">Zugzwang is open in another tab.</h1>
    <p>Zugzwang works in one tab at a time, so your library stays in one piece. Use it here, and the other tab lets go of it.</p>
    {#each lines as line (line)}
      <p class="warn" role="status">{line}</p>
    {/each}
    <button type="button" class="primary" data-testid="use-it-here" onclick={use} disabled={pressing || ownerNotice.asking || !ownerNotice.asked}>{again ? 'Use it here anyway' : 'Use it here'}</button>
  </div>
</div>

<style>
  .other-tab {
    position: fixed;
    inset: 0;
    z-index: 1070;
    display: grid;
    place-items: center;
    padding: var(--space-7);
    background: var(--bg);
  }
  .card {
    max-width: 460px;
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
    text-align: center;
    align-items: center;
  }
  h1 {
    margin: 0;
    font: var(--heading);
    color: var(--text);
  }
  p {
    margin: 0;
    font: var(--body);
    color: var(--text-2);
  }
  p.warn {
    color: var(--text);
  }
  .primary {
    margin-top: var(--space-3);
    padding: var(--space-3) var(--space-5);
    border: none;
    border-radius: var(--radius-control);
    background: var(--primary);
    color: var(--primary-ink);
    font: var(--body);
    font-weight: 600;
    cursor: pointer;
  }
  .primary:hover:not(:disabled) {
    background: var(--primary-hover);
  }
  .primary:disabled {
    /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    background: var(--raised);
    color: var(--disabled-control);
    cursor: default;
  }
  /* WEB-1c C2: a touch target 44 px tall on a phone (this screen stands before the app's shell, so the media query) */
  @media (max-width: 600px), (max-height: 500px) and (pointer: coarse) {
    button {
      min-height: 44px;
    }
  }
</style>
