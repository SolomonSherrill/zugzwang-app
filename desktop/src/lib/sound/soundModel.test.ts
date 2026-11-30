import { readFileSync, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { EVENT_FILE, SOUND_SETS, WOOD_FILE, soundFile } from './soundModel'
import { correctMoveSound, endSound, moveSound } from './events'

const pub = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'public')

describe('sounds (BOARD-1 D2)', () => {
  it('each event plays its file from the chosen set; None plays nothing', () => {
    expect(soundFile('sfx', 'capture')).toBe('/sounds/sfx/Capture.mp3')
    expect(soundFile('none', 'move')).toBeNull()
    expect(soundFile('unknown', 'move')).toBe('/sounds/wood/move-3.wav')
  })
  it('Wood (FIX-B11 D): the owner\'s picks, no sound at the start', () => {
    expect(SOUND_SETS[0].id).toBe('wood')
    expect(soundFile('wood', 'move')).toBe('/sounds/wood/move-3.wav')
    expect(soundFile('wood', 'promote')).toBe('/sounds/wood/promote-c.wav')
    expect(soundFile('wood', 'check')).toBe('/sounds/wood/check-b.wav')
    expect(soundFile('wood', 'illegal')).toBe('/sounds/wood/illegal-e.wav')
    expect(soundFile('wood', 'start')).toBeNull()
    expect(soundFile('piano', 'start')).toBe('/sounds/piano/NewChallenge.mp3')
  })
  it('Wood\'s made files are byte for byte the ones the owner picked (DESIGN.md "Owner rulings, 2026-11-30")', () => {
    const picked: Record<string, string> = {
      'castle-c.wav': '5e8b65e121cb3380d1abfc61370ee5e74094838263ecfd8de3efed76817bd2ec',
      'promote-c.wav': 'bc3ba5e690d1fe5c51b54ff6bd98bd6ddb107a2acf48668fe0a4e846a6834597',
      'check-b.wav': 'e7572cba24807932a9e46a43f4e89eac2691a96fdf6e8d35282797ad6109d84f',
      'illegal-e.wav': 'd0dae1636b65ab788ccd8026b1124b5cdbf6064d74c1ca7a800b86dc06dd67ab',
    }
    for (const [f, h] of Object.entries(picked))
      expect(createHash('sha256').update(readFileSync(resolve(pub, 'sounds', 'wood', f))).digest('hex'), f).toBe(h)
  })
  it('a correct move: its own sound, "right" only for the last', () => {
    expect(correctMoveSound('Qxd5', false)).toBe('capture')
    expect(correctMoveSound('d5', false)).toBe('move')
    expect(correctMoveSound('Qa5', true)).toBe('right')
  })
  it('every file every set plays ships, and the licence file names its SHA-256', () => {
    const lic = readFileSync(resolve(pub, 'licenses', 'sounds.txt'), 'utf8')
    for (const f of Object.values(WOOD_FILE)) {
      if (!f) continue
      const p = resolve(pub, 'sounds', 'wood', f)
      expect(existsSync(p), p).toBe(true)
      expect(lic).toContain(`sounds/wood/${f}`)
      expect(lic).toContain(createHash('sha256').update(readFileSync(p)).digest('hex'))
    }
    for (const s of SOUND_SETS.filter((x) => x.id !== 'wood'))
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
