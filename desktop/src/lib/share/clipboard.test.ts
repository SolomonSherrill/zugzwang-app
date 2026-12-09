import { afterEach, describe, expect, it, vi } from 'vitest'
import { copyText } from './clipboard'

/** UX-1 C (review#14): Review and Analysis copy as Share does: the clipboard, then the selection's copy */
function fakeDocument(execResult: boolean) {
  const ta = { value: '', style: {} as Record<string, string>, setAttribute: vi.fn(), select: vi.fn(), remove: vi.fn() }
  const doc = {
    createElement: vi.fn(() => ta),
    body: { appendChild: vi.fn() },
    execCommand: vi.fn(() => execResult),
  }
  vi.stubGlobal('document', doc)
  return { doc, ta }
}

describe('copyText', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('writes the clipboard when it accepts', async () => {
    const writeText = vi.fn(() => Promise.resolve())
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const { doc } = fakeDocument(true)
    expect(await copyText('8/8/8/8/8/8/8/8 w - - 0 1')).toBe(true)
    expect(writeText).toHaveBeenCalledWith('8/8/8/8/8/8/8/8 w - - 0 1')
    expect(doc.execCommand).not.toHaveBeenCalled()
  })

  it("falls back to the selection's copy when the clipboard refuses", async () => {
    vi.stubGlobal('navigator', { clipboard: { writeText: () => Promise.reject(new Error('refused')) } })
    const { doc, ta } = fakeDocument(true)
    expect(await copyText('1. e4')).toBe(true)
    expect(doc.execCommand).toHaveBeenCalledWith('copy')
    expect(ta.value).toBe('1. e4')
    expect(ta.remove).toHaveBeenCalled()
  })

  it('says false when neither works, so the screen can say so', async () => {
    vi.stubGlobal('navigator', {})
    fakeDocument(false)
    expect(await copyText('1. e4')).toBe(false)
  })
})
