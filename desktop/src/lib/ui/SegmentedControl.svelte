<script lang="ts" generics="T extends string">
  /** One choice of a few, as the Eval / Material / Time switch: a 1px border box, the
   *  selected segment filled with --selected (#2a2b30; UX-2 34: was --border, #222327) and text. A radiogroup; arrow keys move. */
  interface Props {
    /** title: a segment's tooltip (why it is disabled, what it does) */
    options: { value: T; label: string; disabled?: boolean; title?: string }[]
    value: T
    label: string
    onchange?: (v: T) => void
    /** UX-2 (28): the segments share the row's width (the opening page's options, a column of controls) */
    fill?: boolean
    testid?: string
  }
  let { options, value = $bindable(), label, onchange, fill = false, testid }: Props = $props()

  function pick(v: T) {
    value = v
    onchange?.(v)
  }
  function key(e: KeyboardEvent, i: number) {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    e.preventDefault()
    const enabled = options.filter((o) => !o.disabled)
    const at = enabled.findIndex((o) => o.value === options[i].value)
    const next = enabled[(at + (e.key === 'ArrowRight' ? 1 : enabled.length - 1)) % enabled.length]
    pick(next.value)
    ;(e.currentTarget as HTMLElement).parentElement
      ?.querySelector<HTMLElement>(`[data-value="${next.value}"]`)
      ?.focus()
  }
</script>

<div class="seg" class:fill role="radiogroup" aria-label={label} data-testid={testid}>
  {#each options as o, i (o.value)}
    <button
      type="button"
      role="radio"
      aria-checked={o.value === value}
      tabindex={o.value === value ? 0 : -1}
      data-value={o.value}
      disabled={o.disabled}
      title={o.title}
      onclick={() => pick(o.value)}
      onkeydown={(e) => key(e, i)}>{o.label}</button
    >
  {/each}
</div>

<style>
  .seg {
    display: inline-flex;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .seg.fill {
    display: flex;
  }
  .fill button {
    flex: 1;
  }
  button {
    white-space: nowrap;
    background: transparent;
    color: var(--text-3);
    border: 0;
    border-radius: var(--radius-board);
    padding: var(--space-1) var(--space-3);
    font: var(--secondary);
    cursor: pointer;
  }
  button:hover:not(:disabled) {
    color: var(--text);
  }
  button[aria-checked='true'] {
    background: var(--selected);                 /* UX-2 (34): tokens.css names --selected for "a selected segment" */
    color: var(--text);
  }
  button:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  /* WEB-1c C2: on the website's phone layout an option is a touch target 44 px wide too (html.phone: the website's phone only) */
  :global(html.phone) button {
    min-width: 44px;
  }
</style>
