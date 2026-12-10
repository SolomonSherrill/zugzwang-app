/** UX-2 (27): one name for "play this position against Stockfish": "Play from here", everywhere (decided; DESIGN.md "UX-2") */
/// <reference types="node" />
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// fileURLToPath, not URL.pathname: on Windows .pathname is /D:/… and join() makes D:\D:\… (beta.35's first Windows run, BETA.md)
const src = fileURLToPath(new URL('../../', import.meta.url))
const svelte = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? svelte(join(dir, e.name)) : e.name.endsWith('.svelte') ? [join(dir, e.name)] : []))

describe('UX-2 (27): "Play from here"', () => {
  it('no screen says "Play it out vs Stockfish" or "Play it vs Stockfish"', () => {
    // what a screen shows: a button's or a command's text (comments may name the old words)
    const hits = svelte(src).filter((f) => /(>|label: ['"`])\s*Play it( out)? vs Stockfish/.test(readFileSync(f, 'utf8')))
    expect(hits).toEqual([])
  })
  it("the trainer's buttons and Analyse a position's say Play from here", () => {
    const tl = readFileSync(join(src, 'lib/trainer/TrainerLine.svelte'), 'utf8')
    expect(tl.match(/onplayfen\(.*?\)\}>Play from here<\/Button>/g)?.length).toBe(5)
    expect(readFileSync(join(src, 'lib/games/PositionPopover.svelte'), 'utf8')).toContain('onclick={play}>Play from here</button>')
  })
})
