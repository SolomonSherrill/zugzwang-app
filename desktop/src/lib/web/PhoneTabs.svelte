<script lang="ts">
  /**
   * WEB-1 E: the website's sections on a phone, as labelled tabs at the bottom (the sidebar's rail needs hover for its names;
   * C9's touch list): the platform's sections (platform.ts) and Settings.
   */
  import { capabilities } from '../platform'

  let { active, onnav }: { active: string; onnav: (r: string) => void } = $props()
  const tabs = [...capabilities.nav, { route: 'settings', label: 'Settings' }]
</script>

<nav class="tabs" aria-label="Sections" data-testid="phone-tabs">
  {#each tabs as t (t.route)}
    <button type="button" class:on={active === t.route} aria-current={active === t.route ? 'page' : undefined} onclick={() => onnav(t.route)}>{t.label}</button>
  {/each}
</nav>

<style>
  .tabs {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    height: var(--phone-tabs, 56px);
    display: flex;
    background: var(--sidebar);
    border-top: 1px solid var(--border);
    padding-bottom: env(safe-area-inset-bottom);
    z-index: 1040;
  }
  button {
    flex: 1;
    min-width: 0;
    background: transparent;
    border: 0;
    color: var(--text-2);
    font: var(--secondary);
    font-size: 13px;
    cursor: pointer;
  }
  button.on {
    color: var(--text);
    font-weight: 600;
    box-shadow: inset 0 2px 0 var(--yours);
  }
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
</style>
