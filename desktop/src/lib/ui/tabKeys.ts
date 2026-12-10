/**
 * UX-2 (16): roving arrow keys on ARIA tabs (WAI-ARIA tabs pattern, automatic activation). While a tab is focused, ← and →
 * select and focus the previous and next tab (wrapping), Home and End the first and last; the key is then handled
 * (preventDefault), so a screen's window handler (Review's ← → step the board) leaves it alone (ui/keyTargets alreadyHandled).
 * The selected tab is the one Tab stop: tabindex 0 on it, -1 on the others (tabIndex below).
 */
export interface TabKeyEvent {
  key: string
  currentTarget: EventTarget | null
  preventDefault(): void
  altKey?: boolean
  ctrlKey?: boolean
  metaKey?: boolean
  shiftKey?: boolean
}

/** the index of the tab this key moves to, or null when the key is not a tab key */
export function nextTab(key: string, index: number, count: number): number | null {
  if (count < 1) return null
  if (key === 'ArrowRight') return (index + 1) % count
  if (key === 'ArrowLeft') return (index - 1 + count) % count
  if (key === 'Home') return 0
  if (key === 'End') return count - 1
  return null
}

/** a tab's keydown: selects and focuses the neighbour the key names; returns whether it handled the key */
export function tabKeys<T>(e: TabKeyEvent, values: readonly T[], current: T, select: (v: T) => void): boolean {
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return false
  const next = nextTab(e.key, Math.max(0, values.indexOf(current)), values.length)
  if (next === null) return false
  e.preventDefault()
  select(values[next])
  const list = (e.currentTarget as HTMLElement | null)?.closest?.('[role="tablist"]')
  list?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus()
  return true
}

/** the roving tabindex: the selected tab is the one Tab stop */
export const tabIndex = (selected: boolean): number => (selected ? 0 : -1)
