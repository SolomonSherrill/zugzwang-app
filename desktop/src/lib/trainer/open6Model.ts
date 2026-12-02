/**
 * OPEN-6 D (DESIGN.md "OPEN-6" D; T3Opening, T3Train): the opening's page without the line block, and training with a move
 * list. Pure: tested in Node (open6Model.test.ts).
 */
import type { Color, TrainerSchedule } from '../api'
import { dueWhen, itemText, pctText, shortName, type OpeningItem } from './trainerModel'

/** "0% covered" and "of games at your level" (or "of strong players' games" without "Your level"), apart: the headline */
export function coverParts(p: { covered: number }, levelInstalled = true): { head: string; rest: string } {
  return { head: `${pctText(p.covered)} covered`, rest: levelInstalled ? 'of games at your level' : "of strong players' games" }
}

/** The bar's tooltip: "0% covered, 5.3% being learned". */
export function barTitle(p: { covered: number; coveredLearning: number }): string {
  return `${pctText(p.covered)} covered${p.coveredLearning > 0 ? `, ${pctText(p.coveredLearning)} being learned` : ''}`
}

/** "Next: Berlin Defense (due)": the next line's short name and what it is (due, new, learning). */
export function nextParts(
  item: OpeningItem,
  lines: Parameters<typeof itemText>[1],
  family: string,
  color: Color,
): { name: string; tag: string } {
  const name = shortName(family, item.name)
  if (item.mode === 'review') return { name, tag: 'due' }
  const l = lines.find((x) => x.eco === item.eco && x.name === item.name)
  return { name, tag: l?.schedule?.[color]?.state === 'learning' ? 'learning' : 'new' }
}

/** The ⓘ by "Lines, most played first": what a line is (was the line block's note). */
export function linesInfo(color: Color, replies: 'level' | 'elite' = 'level'): string {
  const opp = color === 'white' ? "Black's" : "White's"
  return `Each line runs past its name to the main theory: your moves are what elite players play, ${opp} are ${
    replies === 'level' ? 'the most common at your level' : 'what strong players play'
  }. The name's other names show when you point at a line.`
}

/** A row's state: nothing while the line is new; Learning, Due (with when), Learned. */
export function rowState(s: TrainerSchedule): { word: string; when: string } | null {
  if (s.state === 'new') return null
  if (s.state === 'due') return { word: 'Due', when: dueWhen(s) }
  return { word: s.state === 'learning' ? 'Learning' : 'Learned', when: '' }
}

/** T3Train's header: "Reviewing the Ruy Lopez" (Learning, Testing), and the line with its state ("due since 30 Nov"). */
export function trainHeader(
  mode: 'review' | 'learn' | 'test',
  family: string,
  lineName: string,
  s: TrainerSchedule,
): { title: string; name: string; state: string } {
  const verb = mode === 'review' ? 'Reviewing' : mode === 'learn' ? 'Learning' : 'Testing'
  const state = s.state === 'due' ? `due ${dueWhen(s)}` : s.state
  return { title: `${verb} the ${family}`, name: lineName || family, state }
}

export interface MoveCell {
  /** the ply's index in the run (0 = the run's first move) */
  ply: number
  san: string
  /** a wrong move tried first (red, the line's move beside it) */
  wrong?: string
  /** a hint was shown for it */
  hint?: boolean
}
export interface MoveRowT {
  number: number
  white: MoveCell | null
  black: MoveCell | null
}

/** The run's moves in rows of a pair, numbered from the run's first position (*startFen*: its move number and side). */
export function moveRows(sans: string[], startFen: string | undefined, marks: Record<number, { wrong?: string; hint?: boolean }>): MoveRowT[] {
  const parts = (startFen ?? 'x w - - 0 1').split(' ')
  const blackFirst = parts[1] === 'b'
  let number = Number(parts[5] ?? 1) || 1
  const rows: MoveRowT[] = []
  let row: MoveRowT | null = null
  sans.forEach((san, ply) => {
    const white = blackFirst ? ply % 2 === 1 : ply % 2 === 0
    const cell: MoveCell = { ply, san, ...(marks[ply]?.wrong ? { wrong: marks[ply].wrong } : {}), ...(marks[ply]?.hint ? { hint: true } : {}) }
    if (white || !row) {
      row = { number, white: null, black: null }
      rows.push(row)
      number += 1
    }
    if (white) row.white = cell
    else row.black = cell
  })
  return rows
}
