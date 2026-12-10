/**
 * UX-2 (41): a modal dialog keeps Tab and Shift+Tab inside it, as the shortcuts sheet does: from its last control Tab goes to
 * its first, from its first Shift+Tab to its last, and a Tab from anywhere outside it (the page, after a click on nothing)
 * comes back into it. Esc, a click outside and the focus going back stay the dialog's own.
 */

const TABBABLE = 'button, [href], input, select, textarea, [tabindex]'

/** the controls Tab stops at inside `root`, in order (enabled, not tabindex -1, drawn) */
export function tabbables(root: HTMLElement): HTMLElement[] {
  return [...root.querySelectorAll<HTMLElement>(TABBABLE)].filter((e) => {
    if ((e as HTMLButtonElement).disabled || e.tabIndex < 0 || e.closest('[inert]')) return false
    const r = e.getBoundingClientRect()
    return r.width > 0 || r.height > 0
  })
}

/** where a Tab (or Shift+Tab) from `active` should go, or null to let the browser move it (a stop between the ends) */
export function trapTarget<T>(items: T[], active: T | null, inside: boolean, shift: boolean): T | null {
  if (!items.length) return null
  const first = items[0]
  const last = items[items.length - 1]
  if (!inside || active === null) return shift ? last : first
  if (shift && active === first) return last
  if (!shift && active === last) return first
  if (!items.includes(active)) return shift ? last : first   // a focused element Tab skips (the dialog's own box)
  return null
}

/** Svelte action: Tab stays inside `node` while it is mounted */
export function focusTrap(node: HTMLElement): { destroy(): void } {
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'Tab' || e.defaultPrevented) return
    const items = tabbables(node)
    const active = document.activeElement instanceof HTMLElement ? document.activeElement : null
    // another dialog opened over this one (⌘K) keeps its own keys
    if (active && !node.contains(active) && active.closest('[role="dialog"]')) return
    const to = trapTarget(items, active, !!active && node.contains(active), e.shiftKey)
    if (to) {
      e.preventDefault()
      to.focus()
    } else if (!items.length) {
      e.preventDefault()
      node.focus()
    }
  }
  document.addEventListener('keydown', onKey, true)
  return { destroy: () => document.removeEventListener('keydown', onKey, true) }
}
