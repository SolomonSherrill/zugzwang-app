/** WEB-1b C2, C5: the page's state that webBusyModel.ts reads (what a hand-over or a reload would stop). The Practice session
 *  and the imports set their flags here; the jobs store and the engine's state are read as they are. Website only. */
import { jobs } from '../background/jobs.svelte'
import { busyKinds, typedText, type BusyKind } from './webBusyModel'
import { webBusy } from './webBusyState.svelte'
import { webEngine } from './webEngine.svelte'

export function busyNow(): BusyKind[] {
  const j = jobs.now
  return busyKinds({
    analysis: !!j.analysis,
    sync: !!j.sync,
    coach: !!j.coach,
    puzzles: !!j.puzzles,
    importing: webBusy.importing,
    engineDownload: webEngine.kind === 'full' && webEngine.phase === 'download' && !webEngine.cached,
    practice: webBusy.practice,
    typing: typeof document !== 'undefined' && typedText(document),
  })
}
