import { describe, expect, it } from 'vitest'
import { readWebRules, RULES_URL } from './webRules'
import { rulesLines, rulesState, WEB_RELOAD_LINE } from '../rulesState.svelte'
import type { RulesStatus } from '../api'

const status = (o: Partial<RulesStatus> = {}): RulesStatus => ({
  serial: 2, source: 'shipped', key: 'current', issued: '', expires: '', fetch: '', banner: null, minVersion: null, offer: null,
  withdrawn: [], version: '0.1.0-beta.38', beta: false, web: true, belowMinimum: false,
  sites: { chesscom: { sync: true, message: '' }, lichess: { sync: true, message: '' } }, ...o,
})

describe('the rules file on the website (WEB-1 F, Y13)', () => {
  it('hands the fetched file to the core and keeps its answer for the notices', async () => {
    const asked: (string | undefined)[] = []
    const got = await readWebRules({
      get: (async (url: string) => { expect(url).toBe(RULES_URL); return new Response('{"rules": "x"}') }) as unknown as typeof fetch,
      status: async (raw) => { asked.push(raw); return status({ serial: 9 }) },
    })
    expect(asked).toEqual(['{"rules": "x"}'])
    expect(got?.serial).toBe(9)
    expect(rulesState.status?.serial).toBe(9)
  })
  it("asks the core for its own rules when the fetch fails or is refused", async () => {
    const asked: (string | undefined)[] = []
    const st = async (raw?: string) => { asked.push(raw); return status() }
    await readWebRules({ get: (async () => { throw new Error('offline') }) as unknown as typeof fetch, status: st })
    await readWebRules({ get: (async () => new Response('no', { status: 404 })) as unknown as typeof fetch, status: st })
    expect(asked).toEqual([undefined, undefined])
  })
  it('says to reload a page below the web minimum, and only on the website', () => {
    const acc = { chesscom: '', lichess: '' }
    expect(rulesLines(status({ belowMinimum: true }), acc, [])).toEqual([WEB_RELOAD_LINE])
    expect(rulesLines(status({ belowMinimum: true, web: false, beta: true }), acc, [])).toEqual([])
    expect(rulesLines(status(), acc, [])).toEqual([])
  })
})
