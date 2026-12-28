<script lang="ts">
  /** ⌘K (ruling 9): a popover listing moves and actions the screens on view offer. */
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { commandMenu, commandsFor, type Command } from './commands.svelte'
  import { reducedMotion } from '../prefs.svelte'
  import { focusTrap } from '../ui/focusTrap'

  let query = $state('')
  let active = $state(0)
  let input: HTMLInputElement | undefined = $state()
  /** UX-1 C: where focus was when the menu opened; it goes back there when the menu closes */
  let back: HTMLElement | null = null

  const list = $derived.by(() => {
    void commandMenu.version
    return commandsFor(query)
  })
  const groups = $derived.by(() => {
    const g: { name: string; items: { c: Command; i: number }[] }[] = []
    list.forEach((c, i) => {
      let grp = g.find((x) => x.name === c.group)
      if (!grp) g.push((grp = { name: c.group, items: [] }))
      grp.items.push({ c, i })
    })
    return g
  })

  $effect(() => {
    if (commandMenu.open) {
      back = document.activeElement instanceof HTMLElement ? document.activeElement : null
      query = ''
      active = 0
      queueMicrotask(() => input?.focus())
    } else {
      // closed from outside (⌘K again): a chosen command no longer runs (menu-confirm), focus back where it was
      clearTimeout(chosenTimer)
      chosen = null
      if (back) restore()
    }
  })
  $effect(() => {
    void query
    active = 0
  })

  function restore() {
    const b = back
    back = null
    if (b?.isConnected) b.focus({ preventScroll: true })
  }
  function close() {
    clearTimeout(chosenTimer)   // DESIGN-1b (menu-confirm): Esc or a click outside during the hold runs nothing
    chosen = null
    commandMenu.open = false
    restore()
  }
  /** UX-1 C: the highlighted option stays in view as ↑ / ↓ move it through a list taller than the menu */
  function reveal() {
    queueMicrotask(() => document.getElementById(`cmd-${list[active]?.id}`)?.scrollIntoView({ block: 'nearest' }))
  }
  // DESIGN-1b (his yes, menu-confirm): the chosen row stays lit for --motion-fast (120 ms), then the menu goes and
  // the command runs, in that order as before (focus goes back first, so the command's own focus wins)
  let chosen = $state<string | null>(null)
  let chosenTimer: ReturnType<typeof setTimeout> | undefined
  function run(c: Command) {
    if (chosen !== null) return   // a second Enter or click during the hold: the command runs once
    if (!reducedMotion()) {
      chosen = c.id
      const ms = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--motion-fast')) || 0
      chosenTimer = setTimeout(() => { close(); c.run() }, ms)
      return
    }
    close()
    c.run()
  }
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()
      close()
    } else if (e.key === 'ArrowDown') {
      e.preventDefault()
      active = Math.min(list.length - 1, active + 1)
      reveal()
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      active = Math.max(0, active - 1)
      reveal()
    } else if (e.key === 'Enter' && !(e.target instanceof HTMLButtonElement)) {
      // (an option reached by Tab runs itself, as a button does)
      e.preventDefault()
      if (list[active]) run(list[active])
    }
  }
</script>

{#if commandMenu.open}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="scrim" onclick={close}>
    <!-- UX-1 C: the keys are the menu's, not only the field's (a click on a heading or the footer used to leave Esc dead), and a
         click on the menu's chrome keeps focus in the field -->
    <!-- DESIGN-1 C4: modal, as the shortcuts sheet (UX-2 41): Tab stays inside the menu (focusTrap) -->
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
    <div
      class="menu"
      role="dialog"
      aria-modal="true"
      aria-label="Command menu"
      tabindex="-1"
      use:focusTrap
      onclick={(e) => e.stopPropagation()}
      onkeydown={key}
      onmousedown={(e) => {
        if (e.target !== input) e.preventDefault()
      }}
    >
      <label class="q">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"
          ><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg
        >
        <input
          bind:this={input}
          bind:value={query}
          type="text"
          aria-label="Search moves and actions"
          aria-controls="cmd-list"
          aria-activedescendant={list[active] ? `cmd-${list[active].id}` : undefined}
          spellcheck="false"
          autocomplete="off"
        />
        <span class="hint">Moves and actions</span>
      </label>
      <div class="list" id="cmd-list" role="listbox">
        {#each groups as g (g.name)}
          <div class="group">{g.name}</div>
          {#each g.items as { c, i } (c.id)}
            <button
              type="button"
              role="option"
              id="cmd-{c.id}"
              aria-selected={i === active}
              class:active={i === active}
              class:chosen={chosen === c.id}
              onmouseenter={() => (active = i)}
              onclick={() => run(c)}
            >
              {#if c.icon}<MoveQualityIcon cls={c.icon} decorative />{/if}
              <span class="label"
                >{#if c.detail}<b>{c.label}</b> <span class="detail">{c.detail}</span>{:else}{c.label}{/if}</span
              >
              {#if c.kbd}<kbd>{c.kbd}</kbd>{:else if i === active}<kbd>↵</kbd>{/if}
            </button>
          {/each}
        {:else}
          <p class="empty">Nothing matches “{query}”.</p>
        {/each}
      </div>
      <div class="foot"><span>↑ ↓ to choose</span><span>↵ to open</span><span>Esc to close</span></div>
    </div>
  </div>
{/if}

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: var(--scrim);
    display: flex;
    justify-content: center;
    align-items: flex-start;
    padding-top: 120px;
    z-index: 1060;                               /* UX-2 (43): a modal, above every notice (1050) */
  }
  .menu {
    width: 600px;
    max-width: calc(100% - 32px);
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    overflow: hidden;
  }
  .q {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-4) var(--space-5);
    border-bottom: 1px solid var(--border);
    color: var(--text-3);
  }
  input {
    flex: 1;
    background: transparent;
    border: 0;
    color: var(--text);
    font: var(--body);
    font-size: 15px;
    outline: none;
    padding: 0;
  }
  .hint {
    font: var(--secondary);
    color: var(--text-3);
  }
  .list {
    padding: var(--space-2);
    max-height: 420px;
    overflow-y: auto;
  }
  .group {
    padding: var(--space-3) var(--space-4) var(--space-1);
    font: var(--secondary);
    color: var(--text-3);
  }
  button {
    width: 100%;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-4);
    border: 0;
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  button.active {
    background: var(--selected);                 /* UX-2 (34): the highlighted row, as a selected one */
  }
  /* DESIGN-1b (menu-confirm): the chosen row, a step brighter while it holds */
  button.chosen {
    background: var(--border-strong);
  }
  /* UX-2 (34): on --selected the hint's usual border (--border-control, the same #2a2b30) would vanish */
  button.active kbd {
    border-color: var(--border-strong);
  }
  .label {
    flex: 1;
    min-width: 0;
  }
  b {
    font-weight: 500;
  }
  .detail {
    color: var(--text-2);
  }
  kbd {
    font: var(--kbd);
    font-family: inherit;
    color: var(--text-2);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-board);
    padding: 1px var(--space-2);
  }
  .empty {
    margin: 0;
    padding: var(--space-4);
    color: var(--text-3);
  }
  .foot {
    display: flex;
    gap: var(--space-5);
    padding: var(--space-3) var(--space-5);
    border-top: 1px solid var(--border);
    font: var(--secondary);
    color: var(--text-3);
  }
</style>
