import { describe, expect, it } from 'vitest'
import type { MaiaStatus } from '../api'
import { LARGER_MODEL_SENTENCE, downloadFailed, firstGameLine, jobLine, maiaSize, playsLine } from './maiaModel'

const models = [
  { id: '23m', label: 'Maia-3 23M', bytes: 90_756_674, sha256: '', url: '', default: true, licence: '', installed: false },
  { id: '79m', label: 'Maia-3 79M', bytes: 311_459_394, sha256: '', url: '', default: false, licence: '', installed: false },
]
function status(over: Partial<{ available: boolean; plays: string | null; installed: string[] }> = {}): MaiaStatus {
  const inst = over.installed ?? []
  return {
    enabled: true, available: over.available ?? true, reason: over.available === false ? 'The humanlike model needs macOS 14 or later on a Mac with Apple silicon.' : null,
    plays: over.plays ?? null, models: models.map((m) => ({ ...m, installed: inst.includes(m.id) })), defaultId: '23m',
    runtime: null, job: null, last: null,
  }
}

describe('the humanlike model (COACH-3 C)', () => {
  it('gives sizes as the manifest does', () => {
    expect(maiaSize(90_756_674)).toBe('91 MB')
    expect(maiaSize(311_459_394)).toBe('311 MB')
  })
  it('says the first game downloads the standard model, only while none is installed', () => {
    expect(firstGameLine(status())).toBe('The first game downloads the humanlike model (91 MB, once).')
    expect(firstGameLine(status({ installed: ['23m'], plays: '23m' }))).toBeNull()
    expect(firstGameLine(status({ available: false }))).toBeNull()
    expect(firstGameLine({ enabled: false })).toBeNull()
  })
  it('keeps the approved sentence for the larger model word for word', () => {
    expect(LARGER_MODEL_SENTENCE).toBe(
      'The larger Maia model is a 311 MB download and uses about 300 MB of memory while it plays, about 200 MB more than the standard one. Each of its moves takes about three times as long: a few hundredths of a second on a recent Mac, up to about a third of a second on an older computer.',
    )
  })
  it('says which model plays', () => {
    expect(playsLine(status())).toMatch(/^Not downloaded yet/)
    expect(playsLine(status({ installed: ['23m'], plays: '23m' }))).toBe('Maia-3 23M plays Spar and Humanlike games.')
    expect(playsLine(status({ installed: ['23m', '79m'], plays: '79m' }))).toMatch(/^The larger model plays while it is installed/)
  })
  it('words the download and its end', () => {
    expect(jobLine(null)).toBeNull()
    expect(jobLine({ id: '23m', done: 45_000_000, total: 90_756_674 })).toBe('Downloading the humanlike model: 45 of 91 MB')
    expect(downloadFailed('cancelled')).toMatch(/cancelled/)
    expect(downloadFailed('HTTP 404')).toBe('The humanlike model could not be downloaded: HTTP 404')
  })
})
