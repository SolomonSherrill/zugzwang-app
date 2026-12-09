/**
 * UX-1 C settings#6: Settings' inline confirmations (Backups' Restore, Line checks' Delete all, Friends' Delete account) by
 * keyboard. Opened, the focus moves to the confirmation's last button (Cancel, Keep it: the safe one); Esc closes it;
 * closed, the focus goes back to the button that opened it.
 */

/** the last button inside `box` (the safe choice of a confirmation) */
export function focusLastButton(box: HTMLElement | null | undefined): void {
  const all = box?.querySelectorAll('button')
  all?.[all.length - 1]?.focus()
}

/** the first button inside `el` (a row whose one button opened the confirmation) */
export function focusFirstButton(el: HTMLElement | null | undefined): void {
  el?.querySelector('button')?.focus()
}

/** An action: Esc inside the node calls `close` (and goes no further, so nothing behind it answers the same key). */
export function escCloses(node: HTMLElement, close: () => void) {
  let run = close
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'Escape') return
    e.preventDefault()
    e.stopPropagation()
    run()
  }
  node.addEventListener('keydown', onKey)
  return {
    update(next: () => void) {
      run = next
    },
    destroy() {
      node.removeEventListener('keydown', onKey)
    },
  }
}
