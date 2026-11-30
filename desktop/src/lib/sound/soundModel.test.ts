import { readFileSync, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { EVENT_FILE, SOUND_SETS, soundFile } from './soundModel'
import { endSound, moveSound } from './events'

const pub = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'public')

describe('sounds (BOARD-1 D2)', () => {
  it('each event plays its file from the chosen set; None plays nothing', () => {
    expect(soundFile('sfx', 'capture')).toBe('/sounds/sfx/Capture.mp3')
    expect(soundFile('none', 'move')).toBeNull()
    expect(soundFile('wood', 'move')).toBe('/sounds/piano/Move.mp3')
  })
  it('every file every set plays ships, and the licence file names its SHA-256', () => {
    const lic = readFileSync(resolve(pub, 'licenses', 'sounds.txt'), 'utf8')
    for (const s of SOUND_SETS)
      for (const f of new Set(Object.values(EVENT_FILE))) {
        const p = resolve(pub, 'sounds', s.id, f + '.mp3')
        expect(existsSync(p), p).toBe(true)
        const h = createHash('sha256').update(readFileSync(p)).digest('hex')
        expect(lic).toContain(`sounds/${s.id}/${f}.mp3`)
        expect(lic).toContain(h)
      }
  })
  it('a move sounds by its SAN; the end by the result as the user saw it', () => {
    expect(moveSound('O-O')).toBe('castle')
    expect(moveSound('exd8=Q+')).toBe('promote')
    expect(moveSound('Qxf7#')).toBe('check')
    expect(moveSound('Nxe5')).toBe('capture')
    expect(moveSound('e4')).toBe('move')
    expect(endSound('1-0', 'white')).toBe('end-win')
    expect(endSound('1-0', 'black')).toBe('end-loss')
    expect(endSound('1/2-1/2', 'black')).toBe('end-draw')
  })
})
