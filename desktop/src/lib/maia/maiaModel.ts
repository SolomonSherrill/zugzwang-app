/** COACH-3 C: the humanlike model's words, kept apart from the store so they are testable without the sidecar. */
import type { MaiaModel, MaiaStatus } from '../api'

/** Sizes as the manifest gives them, in decimal megabytes: 90,756,674 bytes is "91 MB". */
export function maiaSize(bytes: number): string {
  return `${Math.round(bytes / 1e6)} MB`
}

/** The approved sentence beside the larger model's download (owner, 2026-12-01, "i agree on both maia descriptions"). */
export const LARGER_MODEL_SENTENCE =
  'The larger Maia model is a 311 MB download and uses about 300 MB of memory while it plays, about 200 MB more than the standard one. Each of its moves takes about three times as long: a few hundredths of a second on a recent Mac, up to about a third of a second on an older computer.'

/** Which model is the standard one and which the larger, by the manifest. */
export function standardAndLarger(st: MaiaStatus): { standard: MaiaModel | null; larger: MaiaModel | null } {
  if (!st.enabled) return { standard: null, larger: null }
  const standard = st.models.find((m) => m.id === st.defaultId) ?? null
  const larger = st.models.filter((m) => m.id !== st.defaultId).sort((a, b) => b.bytes - a.bytes)[0] ?? null
  return { standard, larger }
}

/** The line under the rows: which model plays. */
export function playsLine(st: MaiaStatus): string {
  if (!st.enabled) return 'The humanlike model is off in this build.'
  const { standard, larger } = standardAndLarger(st)
  if (st.plays && larger && st.plays === larger.id && standard?.installed)
    return 'The larger model plays while it is installed; remove it to play the standard one again.'
  if (st.plays) return `${st.models.find((m) => m.id === st.plays)?.label ?? st.plays} plays Spar and Humanlike games.`
  return 'Not downloaded yet: the first Spar or Humanlike game downloads the standard model.'
}

/** The sentence a game shows when the download stopped: cancelled (refused) or failed. */
export function downloadFailed(message: string): string {
  return /cancel/i.test(message)
    ? 'The humanlike model was not downloaded (the download was cancelled).'
    : `The humanlike model could not be downloaded: ${message}`
}

/** "The first game downloads the humanlike model (91 MB, once)." while none is installed; null otherwise. */
export function firstGameLine(st: MaiaStatus | null): string | null {
  if (!st || !st.enabled || !st.available || st.plays) return null
  const m = st.models.find((x) => x.id === st.defaultId)
  return m ? `The first game downloads the humanlike model (${maiaSize(m.bytes)}, once).` : null
}

/** While the first game's download runs: "Downloading the humanlike model: 45 of 91 MB". */
export function jobLine(job: { id: string; done: number; total: number } | null): string | null {
  if (!job) return null
  if (!job.total) return 'Downloading the humanlike model…'
  return `Downloading the humanlike model: ${Math.round(job.done / 1e6)} of ${maiaSize(job.total)}`
}
