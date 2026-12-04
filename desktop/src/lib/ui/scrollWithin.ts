// CHECK-1 B: bring a row into view by scrolling only its nearest scrolling box. el.scrollIntoView scrolls every
// scrolling ancestor too, the screen's own main.content among them, and moved the whole screen (the top bar cut off at
// 1280×720) when a line check's result stepped the moves list.
export function scrollerOf(el: HTMLElement): HTMLElement | null {
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const oy = getComputedStyle(p).overflowY
    if ((oy === 'auto' || oy === 'scroll') && p.scrollHeight > p.clientHeight) return p
  }
  return null
}

/** Centres el in its nearest scrolling box when it is outside that box; scrolls nothing else. */
export function centreInScroller(el: HTMLElement): void {
  const box = scrollerOf(el)
  if (!box) return
  const b = box.getBoundingClientRect()
  const r = el.getBoundingClientRect()
  if (r.top >= b.top && r.bottom <= b.bottom) return
  box.scrollTop += r.top - b.top - (box.clientHeight - r.height) / 2
}
