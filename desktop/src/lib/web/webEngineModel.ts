/** WEB-1 B2, B5 (WEB.md Y3, Y6): the website's engine, its pure rules (tested in webEngineModel.test.ts).
 *
 *  - **A phone** is a device with a coarse pointer whose screen's shorter side is under 600 CSS px. A phone downloads the full
 *    engine at its first Review, after the sheet ("Reviewing on a phone"); a computer when its first games come in (D3).
 *  - **The lite fallback** (D4) reviews with the lite engine (the board, the graph and the engine's lines, no labels) when the full
 *    engine cannot run here: its download was refused ("Review without it" on the sheet) or failed, or the tab was lost during a
 *    full review (seen on reopening: a review marked as running, with no `pagehide` before the page went). */

export const PHONE_SHORT_SIDE = 600

export interface Device {
  coarse: boolean
  screenW: number
  screenH: number
}

export function isPhone(d: Device): boolean {
  return d.coarse && Math.min(d.screenW, d.screenH) < PHONE_SHORT_SIDE
}

/** What the page keeps (localStorage) about the engine */
export interface Kept {
  /** "Don't show this again" on the phone sheet */
  sheetOff: boolean
  /** why the full engine is not used on this device: 'refused' | 'failed' | 'lost'; null to use it */
  fallback: 'refused' | 'failed' | 'lost' | null
  /** a full review marked as running (its run id) and whether the page went away normally since */
  reviewing: number | null
  leftNormally: boolean
}

export const KEYS = {
  sheetOff: 'zz.web.phoneSheetOff',
  fallback: 'zz.web.engineFallback',
  reviewing: 'zz.web.reviewing',
  left: 'zz.web.leftNormally',
} as const

export function readKept(get: (k: string) => string | null): Kept {
  const fb = get(KEYS.fallback)
  const r = get(KEYS.reviewing)
  return {
    sheetOff: get(KEYS.sheetOff) === '1',
    fallback: fb === 'refused' || fb === 'failed' || fb === 'lost' ? fb : null,
    reviewing: r && /^\d+$/.test(r) ? Number(r) : null,
    leftNormally: get(KEYS.left) === '1',
  }
}

/** On opening the page: a full review marked as running whose page did not leave normally was lost with the tab. */
export function lostOnOpen(k: Kept): boolean {
  return k.reviewing !== null && !k.leftNormally
}

export type BeforeReview = 'full' | 'lite' | 'sheet'

/** Before a review: which engine, or the phone's sheet first */
export function beforeReview(o: { phone: boolean; fullLoaded: boolean; kept: Kept }): BeforeReview {
  if (o.kept.fallback) return 'lite'
  if (o.fullLoaded || !o.phone || o.kept.sheetOff) return 'full'
  return 'sheet'
}

/** A computer starts the download when games come in; a phone never before its first Review */
export function startOnGames(o: { phone: boolean; kept: Kept }): boolean {
  return !o.phone && o.kept.fallback === null
}

/** The full engine's download as Pages serves it (brotli), measured in WEB-0b C3 (review/reports/WEB-0b.md): 74,828,854 bytes on
 *  the wire for the 112,992,459-byte file. */
export const FULL_DOWNLOAD_BYTES = 74828854

/** "75 MB": the download's size for the sheet (decimal megabytes, as phones show storage) */
export function sizeLabel(bytes: number | null): string {
  if (!bytes || bytes <= 0) return 'about 75 MB'
  return Math.round(bytes / 1e6) + ' MB'
}

/** The fallback's line in Review (the prompt's words) */
export const FALLBACK_LINE = "This device couldn't run the full review. Open this game on a computer or in the app."
