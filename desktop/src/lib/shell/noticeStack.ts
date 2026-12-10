/**
 * UX-2 (43): the bottom notices (the first-run hint, the update notice, the relabel banner) share one column, newest last. Each
 * notice's root element takes `use:stacked`: when it appears it gets the next order number, so a flex column draws it below
 * those already shown, whatever its place in the markup. The column itself is NoticeStack.svelte.
 */
let seq = 0

/** the order number for a notice appearing now: higher than every one given before */
export function nextOrder(): number {
  seq += 1
  return seq
}

/** Svelte action: the notice's place in the stack, fixed when it appears */
export function stacked(node: HTMLElement): void {
  node.style.order = String(nextOrder())
}

/** z-index layers (UX-2 43): every notice draws under a modal's scrim */
export const Z_NOTICE = 1050
export const Z_MODAL = 1060
