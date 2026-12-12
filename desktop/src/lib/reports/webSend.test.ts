import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { sendFromWeb } from './webSend'

const TEXT = '{"report": "error"}'
afterEach(() => vi.restoreAllMocks())

describe('a report sent from the website (WEB-1 F, Y13b)', () => {
  it('posts the text, as it is, where the core answers, after the core has checked it', async () => {
    vi.spyOn(api, 'reportSend').mockResolvedValue({ ok: false, post: 'https://api.zugzwangapp.com/v1/reports' } as { ok: boolean })
    const calls: [string, RequestInit | undefined][] = []
    const got = await sendFromWeb(TEXT, (async (u: string, i?: RequestInit) => { calls.push([u, i]); return new Response('{"ok": true}') }) as unknown as typeof fetch)
    expect(got).toEqual({ ok: true })
    expect(calls).toHaveLength(1)
    expect(calls[0][0]).toBe('https://api.zugzwangapp.com/v1/reports')
    expect(calls[0][1]?.body).toBe(TEXT)
    expect(calls[0][1]?.credentials).toBe('omit')
  })
  it("sends nothing when the core refuses the text, and says the app's words when the server does not take it", async () => {
    vi.spyOn(api, 'reportSend').mockRejectedValueOnce(new Error('Not sent: this is not a report Zugzwang makes (x).'))
    let posted = 0
    const post = (async () => { posted++; return new Response('', { status: 429 }) }) as unknown as typeof fetch
    await expect(sendFromWeb(TEXT, post)).rejects.toThrow('not a report')
    expect(posted).toBe(0)
    vi.spyOn(api, 'reportSend').mockResolvedValue({ ok: false, post: 'https://x/v1/reports' } as { ok: boolean })
    await expect(sendFromWeb(TEXT, post)).rejects.toThrow('too many reports')
    await expect(sendFromWeb(TEXT, (async () => new Response('', { status: 503 })) as unknown as typeof fetch)).rejects.toThrow('answered 503')
    await expect(sendFromWeb(TEXT, (async () => { throw new TypeError('cors') }) as unknown as typeof fetch)).rejects.toThrow('could not be reached')
  })
})
