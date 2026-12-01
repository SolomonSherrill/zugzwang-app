/**
 * OPEN-3 (DESIGN.md "OPEN-3"): opening descriptions in the fake sidecar. With no `?descriptions=` nothing is approved, as in
 * the shipped bundle (every entry `approved: false` until the owner reviews it), so no screen shows one. `?descriptions=test`
 * is a test bundle where a few entries are approved: the Ruy Lopez as fetched ("From Wikipedia"), the Scandinavian Defense
 * edited ("Adapted from Wikipedia"); the Queen's Gambit Declined is in the bundle but not approved, so it is never sent. The
 * texts and revision links are the bundle's (zugzwang/assets/openings/descriptions.json, taken 2026-12-01).
 * `opening_family_at` names the family of the first position given that is a named opening, from a small table.
 */
import { Chess } from 'chess.js'
import { trainer2Handlers } from './trainer2Harness'

type Handler = (params: Record<string, unknown>) => unknown

const LICENCE = { licence: 'CC BY-SA 4.0', licenceUrl: 'https://creativecommons.org/licenses/by-sa/4.0/' }

/** the test bundle, as it would stand after a review: approved entries only leave the sidecar */
const BUNDLE: Record<string, { title: string; text: string; original: string; url: string; approved: boolean; adapted: boolean }> = {
  'Ruy Lopez': { title: "Ruy Lopez", text: "The Ruy Lopez, also called the Spanish Opening or Spanish Game, is a chess opening beginning with the moves: 1. e4 e5 2. Nf3 Nc6 3. Bb5. White develops the bishop to the active square b5 (the so-called \"Spanish bishop\"), attacking the knight that defends Black's e-pawn.", original: "The Ruy Lopez, also called the Spanish Opening or Spanish Game, is a chess opening beginning with the moves: 1. e4 e5 2. Nf3 Nc6 3. Bb5. White develops the bishop to the active square b5 (the so-called \"Spanish bishop\"), attacking the knight that defends Black's e-pawn.", url: "https://en.wikipedia.org/w/index.php?title=Ruy_Lopez&oldid=1388669450", approved: true, adapted: false },
  'Scandinavian Defense': {
    title: "Scandinavian Defense",
    text: 'The Scandinavian Defense meets 1.e4 with 1...d5 at once, striking at the centre before White can support the pawn.',
    original: "The Scandinavian Defense (or Center Counter Defense, or Center Counter Game) is a chess opening beginning with the moves: 1. e4 d5. This opening was featured in the first documented chess game with the modern queen and bishop moves, in the 15th century Catalan poem Scachs d'amor.",
    url: "https://en.wikipedia.org/w/index.php?title=Scandinavian_Defense&oldid=1383150160",
    approved: true,
    adapted: true,
  },
  // its ECO name holds "Indian Defense", a broader family's name: "more" must still open the Bogo-Indian's page
  'Bogo-Indian Defense': { title: "Bogo-Indian Defence", text: "The Bogo-Indian Defence is a chess opening characterised by the moves: 1. d4 Nf6 2. c4 e6 3. Nf3 Bb4+. The position after 1.d4 Nf6 2.c4 e6 is common.", original: "The Bogo-Indian Defence is a chess opening characterised by the moves: 1. d4 Nf6 2. c4 e6 3. Nf3 Bb4+. The position after 1.d4 Nf6 2.c4 e6 is common.", url: "https://en.wikipedia.org/w/index.php?title=Bogo-Indian_Defence&oldid=1382050400", approved: true, adapted: false },
  "Queen's Gambit Declined": { title: "Queen's Gambit Declined", text: "The Queen's Gambit Declined (or QGD) is a chess opening, a primary line of the Queen's Gambit beginning with the moves: 1. d4 d5 2. c4 e6. Instead of taking the pawn offered by White on c4 (the Queen's Gambit Accepted), Black defends the d-pawn with 2...e6 (the \"Orthodox\" Queen's Gambit Declined).", original: "The Queen's Gambit Declined (or QGD) is a chess opening, a primary line of the Queen's Gambit beginning with the moves: 1. d4 d5 2. c4 e6. Instead of taking the pawn offered by White on c4 (the Queen's Gambit Accepted), Black defends the d-pawn with 2...e6 (the \"Orthodox\" Queen's Gambit Declined).", url: "https://en.wikipedia.org/w/index.php?title=Queen's_Gambit_Declined&oldid=1382050090", approved: false, adapted: false },
}

/** named positions the test table knows: the moves, the ECO name and its family */
const NAMED: [string[], string, string, string][] = [
  [['e4', 'd5'], 'B01', 'Scandinavian Defense', 'Scandinavian Defense'],
  [['e4', 'e5', 'Nf3', 'Nc6', 'Bb5'], 'C60', 'Ruy Lopez', 'Ruy Lopez'],
  [['d4', 'd5', 'c4', 'e6'], 'D30', "Queen's Gambit Declined", "Queen's Gambit Declined"],
  [['d4', 'Nf6', 'c4', 'e6', 'Nf3', 'Bb4+'], 'E11', 'Bogo-Indian Defense', 'Bogo-Indian Defense'],
]
const epd = (fen: string) => fen.split(' ').slice(0, 4).join(' ')
const TABLE = new Map(
  NAMED.map(([moves, eco, name, family]) => {
    const c = new Chess()
    for (const m of moves) c.move(m)
    return [epd(c.fen()), { eco, name, family }] as const
  }),
)

/** OPEN-5 D (?descriptions=open5): the bundle as it will stand once the owner has reviewed OPEN-5's texts, from its real texts
 *  (zugzwang/assets/openings/descriptions.json, taken 2026-12-01): the Ruy Lopez's approved short text (long: two lines and
 *  "more"); the Queen's Gambit Declined's lead paragraph approved; the Scandinavian Defense edited short ("Adapted from
 *  Wikipedia", it fits in two lines: no "more"); the Danish Gambit Accepted borrowing its parent's paragraph, on a page added
 *  here for it (the trainer2 fixtures hold no such family: one line, 1. e4 e5 2. d4 exd4 3. c3 dxc3). */
export const OPEN5_FAMILY = 'Danish Gambit Accepted'
const OPEN5: Record<string, { title: string; text: string; url: string; adapted: boolean; credit: string; what: 'short' | 'paragraph'; borrowed: 'parent' | 'section' | null }> = {
  'Ruy Lopez': { title: 'Ruy Lopez', text: "The Ruy Lopez, also called the Spanish Opening or Spanish Game, is a chess opening beginning with the moves: 1. e4 e5 2. Nf3 Nc6 3. Bb5. White develops the bishop to the active square b5 (the so-called \"Spanish bishop\"), attacking the knight that defends Black's e-pawn.", url: "https://en.wikipedia.org/w/index.php?title=Ruy_Lopez&oldid=1388669450", adapted: false, credit: 'From Wikipedia', what: 'short', borrowed: null },
  "Queen's Gambit Declined": { title: "Queen's Gambit Declined", text: "The Queen's Gambit Declined (or QGD) is a chess opening, a primary line of the Queen's Gambit beginning with the moves: 1. d4 d5 2. c4 e6. Instead of taking the pawn offered by White on c4 (the Queen's Gambit Accepted), Black defends the d-pawn with 2...e6 (the \"Orthodox\" Queen's Gambit Declined). \"Queen's Gambit Declined\" usually refers to 2...e6; see \"Other second moves for Black\" for additional options that decline White's offered pawn.", url: "https://en.wikipedia.org/w/index.php?title=Queen's_Gambit_Declined&oldid=1382050090", adapted: false, credit: 'From Wikipedia', what: 'paragraph', borrowed: null },
  'Scandinavian Defense': { title: 'Scandinavian Defense', text: 'The Scandinavian Defense meets 1.e4 with 1...d5 at once, striking at the centre.', url: "https://en.wikipedia.org/w/index.php?title=Scandinavian_Defense&oldid=1383150160", adapted: true, credit: 'Adapted from Wikipedia', what: 'short', borrowed: null },
  [OPEN5_FAMILY]: { title: 'Danish Gambit', text: "The Danish Gambit, known as the Nordisches Gambit in German and the Noords Gambiet in Dutch (both meaning Nordic Gambit), is a chess opening that begins with the moves: 1. e4 e5 2. d4 exd4 3. c3. White will sacrifice one or two pawns for the sake of rapid development and the attack. However, with care, Black can accept one or both pawns safely, or simply decline the gambit altogether with good chances.", url: "https://en.wikipedia.org/w/index.php?title=Danish_Gambit&oldid=1380544128", adapted: false, credit: "From Wikipedia's article on the Danish Gambit", what: 'paragraph', borrowed: 'parent' },
}

/** ?descriptions=open5 wraps the handlers already chosen to add the Danish Gambit Accepted's page (?state=trainer2). */
type Emit = (event: string, data: Record<string, unknown>) => void
type EmitHandler = (params: Record<string, unknown>, emit: Emit) => unknown

export function open5Handlers(param: string | null, chosen: Record<string, EmitHandler>, scenario?: string): Record<string, EmitHandler> {
  if (param !== 'open5') return {}
  // the trainer's own handlers for the scenario (?state=trainer2's are the fake sidecar's built-ins), then those chosen
  const prev: Record<string, EmitHandler> = { ...(trainer2Handlers(scenario) as Record<string, EmitHandler>), ...chosen }
  const DGA = ['e2e4', 'e7e5', 'd2d4', 'e5d4', 'c2c3', 'd4c3']
  const out: Record<string, EmitHandler> = {
    opening_descriptions: () => ({
      ...LICENCE,
      entries: Object.fromEntries(Object.entries(OPEN5).map(([family, e]) => [family, { family, ...e, ...LICENCE }])),
    }),
  }
  const famH = prev.trainer_family
  if (famH) {
    // the lobby's fixture already lists the Danish Gambit Accepted (every family); its page is added here
    out.trainer_family = (p, emit) => {
      if (p.name !== OPEN5_FAMILY) return famH(p, emit)
      const f = famH({ ...p, name: 'Ruy Lopez', color: 'white' }, emit) as { lines: Record<string, unknown>[] } & Record<string, unknown>
      const c = new Chess()
      for (const u of DGA) c.move({ from: u.slice(0, 2), to: u.slice(2, 4) })
      const l0 = f.lines[0] ?? {}
      const line = { ...l0, eco: 'C21', name: OPEN5_FAMILY, fen: c.fen(), pgn: '1. e4 e5 2. d4 exd4 3. c3 dxc3', uci: DGA, steps: undefined,
        also: [], weight: 1 }
      return { ...f, label: OPEN5_FAMILY, color: 'white', lines: [line] }
    }
  }
  return out
}

export function open3Handlers(param: string | null): Record<string, Handler> {
  const on = param === 'test' || param === 'open5'
  return {
    opening_descriptions: () => ({
      ...LICENCE,
      entries: on
        ? Object.fromEntries(
            Object.entries(BUNDLE)
              .filter(([, e]) => e.approved)
              .map(([family, e]) => [
                family,
                { family, text: e.text, credit: e.adapted ? 'Adapted from Wikipedia' : 'From Wikipedia', adapted: e.adapted, url: e.url, title: e.title, ...LICENCE },
              ]),
          )
        : {},
    }),
    opening_family_at: (p) => {
      for (const f of (p.fens as string[]) ?? []) {
        const hit = on ? TABLE.get(epd(f)) : undefined
        if (hit) return { opening: hit }
      }
      return { opening: null }
    },
  }
}
