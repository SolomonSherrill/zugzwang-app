/** WEB-1b C2, C5 (WEB.md "WEB-1b", Z3, Z6): what this tab is doing that a hand-over to another tab, or a reload onto a new build,
 *  would stop. Pure: webBusy.svelte.ts reads the page's state into BusyInput. */

export type BusyKind = 'review' | 'sync' | 'import' | 'download' | 'puzzles' | 'scan' | 'practice' | 'typing'

export interface BusyInput {
  /** a review running (the jobs store's analysis) */
  analysis: boolean
  sync: boolean
  /** the coach's scan for Practice items */
  coach: boolean
  /** puzzles being fetched */
  puzzles: boolean
  /** a library or PGN import running */
  importing: boolean
  /** the full engine's download running (not read from the browser's cache) */
  engineDownload: boolean
  /** a Practice item on the board, not yet answered */
  practice: boolean
  /** text typed in a field and not sent */
  typing: boolean
}

export function busyKinds(b: BusyInput): BusyKind[] {
  const out: BusyKind[] = []
  if (b.analysis) out.push('review')
  if (b.sync) out.push('sync')
  if (b.importing) out.push('import')
  if (b.engineDownload) out.push('download')
  if (b.puzzles) out.push('puzzles')
  if (b.coach) out.push('scan')
  if (b.practice) out.push('practice')
  if (b.typing) out.push('typing')
  return out
}

/** What "Use it here" stops in the other tab, one sentence each (the notice shows them above the button) */
export const HAND_OVER: Record<BusyKind, string> = {
  review: 'The other tab is reviewing a game: using Zugzwang here stops that review. Review the game again here to finish it.',
  sync: 'The other tab is syncing your games: using Zugzwang here stops the sync. Sync again here to finish it.',
  import: 'The other tab is importing games: using Zugzwang here stops the import. Import the file again here to finish it; games already in are not added twice.',
  download: 'The other tab is downloading the review engine: using Zugzwang here stops the download. It starts again here at once (on a phone, at your next review).',
  puzzles: 'The other tab is fetching puzzles: using Zugzwang here stops it. Fetch them again here to finish.',
  scan: 'The other tab is finding Practice items in your games: using Zugzwang here stops it, and it runs again here.',
  practice: 'The other tab has a Practice item on the board: using Zugzwang here leaves it unanswered.',
  typing: 'The other tab has text typed that is not sent: using Zugzwang here loses it.',
}

/** When the other tab gave no answer (frozen in the background, or busy past the wait): said, rather than shown as idle */
export const NO_ANSWER = 'The other tab did not answer. If it is reviewing a game, syncing, importing or downloading, using Zugzwang here stops it.'

export function handOverLines(kinds: BusyKind[] | null, asked = false): string[] {
  if (kinds === null) return asked ? [NO_ANSWER] : []
  return kinds.map((k) => HAND_OVER[k]).filter(Boolean)
}

/** "Use it here" asks the other tab again: work it started since the notice was read (a kind not shown) needs another press, and
 *  so does an answer that stopped coming (the notice showed an answer, the press got none: "did not answer" has not been read) */
export function needsAnotherPress(seen: BusyKind[] | null, now: BusyKind[] | null): boolean {
  if (now === null) return seen !== null
  const s = new Set(seen ?? [])
  return now.some((k) => !s.has(k))
}

/** Text typed and not sent: a text field (or a text area, or an editable element) whose value is not its starting value */
const TEXT_TYPES = ['', 'text', 'search', 'email', 'url', 'tel', 'number', 'password']
export function typedText(doc: Pick<Document, 'querySelectorAll'>): boolean {
  const fields = doc.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('input, textarea')
  for (const f of Array.from(fields)) {
    if (f.disabled || f.readOnly) continue
    if (f.tagName === 'INPUT' && !TEXT_TYPES.includes((f.getAttribute('type') ?? '').toLowerCase())) continue
    if (f.value.trim() !== '' && f.value !== f.defaultValue) return true
  }
  for (const el of Array.from(doc.querySelectorAll<HTMLElement>('[contenteditable="true"], [contenteditable=""]'))) {
    if ((el.textContent ?? '').trim() !== '') return true
  }
  return false
}
