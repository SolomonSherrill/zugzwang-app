/**
 * LEVEL-1 C: without the Maia model none of "players at your level" shows; the report offers its download ONCE, with its
 * size, as Spar does ("The first game downloads the humanlike model (91 MB, once)."). Once he downloads it or says "Not
 * now", the offer never comes back (kept in localStorage). Only on a report with a moment of his that missed a better move,
 * and only where Maia can run (on in this build, able to run on this computer) with the standard model not installed.
 */
import type { MaiaStatus, ReportMoment } from '../api'
import { maiaSize } from '../maia/maiaModel'

export const LEVEL_OFFER_KEY = 'zugzwang-level-offer'
const MISSES = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

export function levelOfferDone(store: Pick<Storage, 'getItem'> | undefined = globalThis.localStorage): boolean {
  try {
    return !!store?.getItem(LEVEL_OFFER_KEY)
  } catch {
    return false
  }
}

export function markLevelOffer(how: 'downloaded' | 'declined', store: Pick<Storage, 'setItem'> | undefined = globalThis.localStorage) {
  try {
    store?.setItem(LEVEL_OFFER_KEY, how)
  } catch {
    /* private mode: the offer may come again */
  }
}

/** The offer's sentence, or null when it is not to be shown. */
export function levelOfferLine(st: MaiaStatus | null, moments: ReportMoment[], done: boolean): string | null {
  if (done || !st || !st.enabled || !st.available) return null
  const m = st.models.find((x) => x.id === st.defaultId)
  if (!m || m.installed) return null
  if (!moments.some((x) => x.yours === true && MISSES.has(x.classification) && x.bestSan && x.bestSan !== x.san)) return null
  return `See how often players at your level find the moves you missed: download the humanlike model (${maiaSize(m.bytes)}, once).`
}
