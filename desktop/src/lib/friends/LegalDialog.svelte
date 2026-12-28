<script lang="ts">
  /** The Privacy policy or the Terms of use (FRIENDS.md ruling L4), as the app ships them
   *  (src/assets/legal/, kept identical to the repository's legal/ by tests/test_friends_legal.py).
   *  Version 1, approved 2026-11-22 (ruling L7). */
  import Button from '../ui/Button.svelte'
  import privacyText from '../../assets/legal/PRIVACY.md?raw'
  import termsText from '../../assets/legal/TERMS.md?raw'
  interface Props {
    doc: 'privacy' | 'terms'
    onclose: () => void
  }
  let { doc, onclose }: Props = $props()
  const TEXT = { privacy: privacyText, terms: termsText }
  const TITLE = { privacy: 'Privacy policy', terms: 'Terms of use' }
  const text = $derived(TEXT[doc])
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') onclose()
  }
  /** UX-1 C (friends#6, settings#7): the dialog is modal (aria-modal), so it takes the focus when it opens, keeps Tab
   *  inside it (the Close button and the text, which scrolls by keyboard), and gives the focus back when it closes */
  function modal(node: HTMLElement) {
    const back = document.activeElement as HTMLElement | null
    queueMicrotask(() => node.focus())
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab') return
      const els = [...node.querySelectorAll<HTMLElement>('button:not(:disabled), [tabindex="0"]')]
      if (!els.length) return
      const first = els[0]
      const last = els[els.length - 1]
      if (e.shiftKey && (document.activeElement === first || document.activeElement === node)) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }
    node.addEventListener('keydown', onTab)
    return {
      destroy() {
        node.removeEventListener('keydown', onTab)
        if (back && back !== document.body && back.isConnected) queueMicrotask(() => back.focus())
      },
    }
  }
</script>

<svelte:window onkeydown={key} />
<div class="veil" role="presentation" onclick={onclose}>
  <div class="dialog" role="dialog" aria-modal="true" aria-label={TITLE[doc]} tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={() => {}} use:modal>
    <header>
      <h2>{TITLE[doc]}</h2>
      <Button variant="quiet" onclick={onclose}>Close</Button>
    </header>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
    <pre tabindex="0">{text}</pre>
  </div>
</div>

<style>
  .veil {
    position: fixed;
    inset: 0;
    z-index: 1060;                               /* UX-2 (43): a modal, above every notice (1050) */
    display: grid;
    place-items: center;
    background: var(--scrim);
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-D): the dimming fades in, as app.css's .scrim */
  }
  .dialog {
    width: min(720px, calc(100vw - 64px));
    max-height: calc(100vh - 96px);
    display: flex;
    flex-direction: column;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    outline: none;
  }
  header {
    flex: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-4) 0 var(--space-6);
    height: 48px;
    border-bottom: 1px solid var(--border);
  }
  h2 {
    margin: 0;
    font: var(--body-strong);
  }
  pre {
    margin: 0;
    padding: var(--space-5) var(--space-6) var(--space-6);
    overflow: auto;
    white-space: pre-wrap;
    font: var(--body);
    color: var(--text-2);
    user-select: text;
  }
  pre:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
</style>
