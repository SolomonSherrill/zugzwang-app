/**
 * FIX-1 G1: the A key's pure rules (aKey.svelte.ts holds the state). Tested in Node (aKeyModel.test.ts).
 */

/** The A key, whatever the modifiers do to its character (Option+A on a Mac types "å"): its position, or its letter. */
export function aKeyMatches(e: Pick<KeyboardEvent, 'code' | 'key'>): boolean {
  return e.code === 'KeyA' || e.key === 'a' || e.key === 'A'
}

/** A key press meant for a text field, not the board. */
export function isTypingTarget(t: EventTarget | null): boolean {
  const el = t as (HTMLElement & { isContentEditable?: boolean }) | null
  if (!el || typeof el.tagName !== 'string') return false
  return !!el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)
}
