import { describe, expect, it } from 'vitest'
import { lineSplitter } from './lineSplit'

// LEVEL-1 D1: realMain.ts handed the client each stdout chunk as it came, so a reply larger than one pipe read (a game's
// review, a big status) arrived as pieces that are not JSON, and the client dropped them: the request never resolved.
describe('the real harness passes the client whole lines only', () => {
  it('joins a reply split across chunks into one line', () => {
    const got: string[] = []
    const feed = lineSplitter((l) => got.push(l))
    const reply = JSON.stringify({ id: 7, result: { text: 'x'.repeat(200_000) } })
    feed(reply.slice(0, 65_536))
    feed(reply.slice(65_536, 131_072))
    feed(reply.slice(131_072) + '\n')
    expect(got).toHaveLength(1)
    expect(JSON.parse(got[0])).toEqual({ id: 7, result: { text: 'x'.repeat(200_000) } })
  })
  it('splits a chunk holding several lines, and keeps a trailing part for the next chunk', () => {
    const got: string[] = []
    const feed = lineSplitter((l) => got.push(l))
    feed('{"event":"a","data":{}}\n{"id":1,"res')
    expect(got).toEqual(['{"event":"a","data":{}}'])
    feed('ult":{}}\n')
    expect(got).toEqual(['{"event":"a","data":{}}', '{"id":1,"result":{}}'])
  })
})
