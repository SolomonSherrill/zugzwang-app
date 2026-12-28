<script lang="ts">
  /** A keyboard hint: 11px in a 1px border-control box (design system, Keyboard). */
  interface Props {
    keys: string
    /** inside a primary button the box drops and the ink dims, as the mockups draw it */
    plain?: boolean
  }
  let { keys, plain = false }: Props = $props()
  import { touch } from '../web/touch.svelte'
</script>

<!-- WEB-1c C4: no key hints on a touch screen (the website only; touch.on is false in the app) -->
{#if !touch.on}<kbd class:plain>{keys}</kbd>{/if}

<style>
  kbd {
    font: var(--kbd);
    font-family: inherit;
    color: var(--text-3);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-board);
    padding: 0 var(--space-1);
  }
  kbd.plain {
    border: 0;
    padding: 0;
    color: inherit;
    opacity: 0.6;
  }
</style>
