<script lang="ts">
  import type { Snippet } from 'svelte'
  import Kbd from './Kbd.svelte'

  /**
   * primary: the one filled action per screen. ghost: 1px border-control, text-2 (the
   * default). quiet: no border, text-3, for low-weight actions. pressed: a ghost held on
   * (raised fill, border-strong). danger: a destructive action (Delete account, Remove friend,
   * Block; FRIENDS.md ruling S4): --loss text on the --danger-border outline; never Accept / Decline.
   * Every variant keeps the 2px focus ring.
   */
  interface Props {
    variant?: 'primary' | 'ghost' | 'quiet' | 'danger'
    pressed?: boolean
    disabled?: boolean
    kbd?: string
    size?: 'sm' | 'md'
    title?: string
    ariaLabel?: string
    ariaExpanded?: boolean
    ariaHaspopup?: 'dialog' | 'menu' | 'true'
    type?: 'button' | 'submit'
    /** data-testid on the button (UX-2: Check my line's buttons, which tests find by it) */
    testid?: string
    onclick?: (e: MouseEvent) => void
    children: Snippet
  }
  let {
    variant = 'ghost',
    pressed = false,
    disabled = false,
    kbd,
    size = 'md',
    title,
    ariaLabel,
    ariaExpanded,
    ariaHaspopup,
    type = 'button',
    testid,
    onclick,
    children,
  }: Props = $props()
</script>

<button
  {type}
  class="btn {variant} {size}"
  class:pressed
  {disabled}
  {title}
  aria-label={ariaLabel}
  aria-pressed={variant === 'ghost' && pressed ? true : undefined}
  aria-expanded={ariaExpanded}
  aria-haspopup={ariaHaspopup}
  data-testid={testid}
  {onclick}
>
  {@render children()}
  {#if kbd}<Kbd keys={kbd} plain={variant === 'primary'} />{/if}
</button>

<style>
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
    font: var(--body);
    border-radius: var(--radius-control);
    white-space: nowrap;
    cursor: pointer;
    transition:
      background-color var(--motion-fast) var(--ease),
      color var(--motion-fast) var(--ease),
      border-color var(--motion-fast) var(--ease);
  }
  .md {
    padding: var(--space-1) var(--space-3);
  }
  .primary.md {
    padding: var(--space-2) var(--space-4);
  }
  .sm {
    padding: var(--space-1) var(--space-3);
    font: var(--secondary);
  }
  .primary {
    background: var(--primary);
    color: var(--primary-ink);
    border: 1px solid var(--primary);
    font-weight: 500;
    gap: var(--space-3);
  }
  .primary:hover:not(:disabled) {
    background: var(--primary-hover);            /* UX-2 (39): a token, 1.41:1 against --primary (was raw white, 1.17:1) */
    border-color: var(--primary-hover);
  }
  .ghost {
    background: transparent;
    color: var(--text-2);
    border: 1px solid var(--border-control);
  }
  .ghost:hover:not(:disabled) {
    color: var(--text);
    background: var(--surface);
  }
  .ghost.pressed {
    background: var(--raised);
    color: var(--text);
    border-color: var(--border-strong);
  }
  .quiet {
    background: transparent;
    border: 1px solid transparent;
    color: var(--text-3);
  }
  .quiet:hover:not(:disabled) {
    color: var(--text);
  }
  .danger {
    background: transparent;
    color: var(--loss);
    border: 1px solid var(--danger-border);
  }
  .danger:hover:not(:disabled) {
    background: var(--surface);
    border-color: var(--loss);
  }
  .btn:disabled {
    cursor: default;
    color: var(--disabled-control);
    border-color: var(--border);
    background: transparent;
  }
  .primary:disabled {
    background: var(--raised);
    color: var(--disabled-control);
    border-color: var(--raised);
  }
  .btn:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
</style>
