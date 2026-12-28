// ACC-FIX C2 (WEB.md "ACC-FIX", AF6; zugzwang/core/real_guard.py is the core's half): an accuracy reaches the screen only as a
// number in 0-100, its text built twice and the two compared. Anything else shows a dash and asks for the report (REPORTS-1),
// its message in words the report's scrubbing keeps: where it was caught, what the value was (never the value itself when it has
// five digits or more), and how it relates to the value the core computed for the same place when the caller knows it.
import { offerWebview } from './reports/reports.svelte'

export const DASH = '–'

/** a number in 0-100 (finite) */
export function validAccuracy(x: unknown): x is number {
  return typeof x === 'number' && Number.isFinite(x) && x >= 0 && x <= 100
}

/** what *x* is, in words a report keeps */
export function describeValue(x: unknown): string {
  if (x === null || x === undefined) return 'no value'
  if (typeof x !== 'number') return 'not a number (' + typeof x + ')'
  if (Number.isNaN(x)) return 'not a number (NaN)'
  if (!Number.isFinite(x)) return 'infinite'
  const whole = Number.isInteger(x) ? 'a whole number' : 'a number with a fraction'
  if (x < 0) return whole + ' below the range'
  if (x > 100) return whole + ', ' + (x >= 1e6 ? 'over a million' : x >= 1e3 ? 'over a thousand' : 'just over the range')
  return 'in range'
}

/** the low 32 bits of *x* as an IEEE double, read as an unsigned integer (67.3 gives 0x33333333) */
export function lowWord(x: number): number {
  const dv = new DataView(new ArrayBuffer(8))
  dv.setFloat64(0, x, true)
  return dv.getUint32(0, true)
}

/** how a caught value relates to the value computed for the same place (the run's summary), as the core's real_guard.relation */
export function relation(bad: unknown, computed: unknown): string {
  if (!validAccuracy(computed)) return 'the computed value is ' + describeValue(computed)
  if (typeof bad !== 'number') return 'the computed value is in range'
  if (bad === computed) return 'equal to the computed value'
  const lo = lowWord(computed)
  if (bad === lo || bad === lo - 2 ** 32) return "the computed value's low 32 bits read as an integer"
  return 'another value than the computed one'
}

/** one decimal, built by arithmetic on integers (no toFixed): the fallback when toFixed's text fails its check */
export function oneDecimal(x: number): string {
  const t = Math.round(x * 10)
  return Math.floor(t / 10) + '.' + (t % 10)
}

const reported = new Set<string>()
const KEPT = 'zugzwang.accuracyReported'

function keptKeys(): string[] {
  try {
    const v = JSON.parse(globalThis.localStorage?.getItem(KEPT) ?? '[]')
    return Array.isArray(v) ? v.map(String) : []
  } catch {
    return []
  }
}

/** ask for a report once per *key* in this page's life; a *kept* key (a repaired run) is asked about once on this browser */
export function reportAccuracy(key: string, message: string, kept = false): void {
  if (reported.has(key)) return
  reported.add(key)
  if (kept) {
    const keys = keptKeys()
    if (keys.includes(key)) return
    try {
      globalThis.localStorage?.setItem(KEPT, JSON.stringify([...keys, key].slice(-200)))
    } catch {
      // storage refused: asked again on the next visit
    }
  }
  const e = new Error('ACC-FIX: ' + message)
  e.name = 'AccuracyFault'
  void offerWebview(e)          // on the line ("Something went wrong. Send a report"): a screen name would put it under a failed screen
}

/** what the core's guard said about a run's accuracies (caught on the way, or repaired at the start): reported once per run */
export function reportRunFaults(a: { runId: number; accuracyFault?: Partial<Record<string, string>> | null; summary?: Record<string, any> } | null | undefined): void {
  if (!a) return
  const caught = Object.entries(a.accuracyFault ?? {}).filter(([, w]) => w)
  if (caught.length) reportAccuracy('run ' + a.runId, 'a stored accuracy caught by the core: ' + caught.map(([s, w]) => s + ' ' + w).join('; '))
  const fixed = a.summary?.accuracyRepaired
  if (fixed && typeof fixed === 'object' && Object.keys(fixed).length) {
    reportAccuracy('repaired ' + a.runId, 'a stored accuracy repaired from the stored moves: '
      + Object.entries(fixed).map(([s, w]) => s + ' was ' + String(w)).join('; '), true)
  }
}

/** the runs the core found holding a bad stored accuracy (the Games list's and Home's `accuracyFaults`): reported once per run */
export function reportStoredFaults(faults: { run: number; why: string }[] | null | undefined, where: string): void {
  for (const f of faults ?? []) reportAccuracy('run ' + f.run, `a stored accuracy caught by the core (${where}): ${f.why}`)
}

/** the text an accuracy shows: one decimal, or a dash. A value not in 0-100 (or text toFixed built wrong) is reported, once per
 *  *where*; *computed* is the run summary's own value for the same side when the caller has it */
export function accuracyText(x: number | null | undefined, where: string, computed?: unknown, empty = DASH): string {
  if (x === null || x === undefined) return empty
  if (!validAccuracy(x)) {
    reportAccuracy(where, `an accuracy caught on the screen (${where}): ${describeValue(x)}; ${relation(x, computed)}`)
    return DASH
  }
  const s = x.toFixed(1)
  const check = oneDecimal(x)
  // the text must read as one decimal and back as the value (within the rounding); a half-way value may round either way, so the
  // two texts are not compared character by character
  if (!/^\d{1,3}\.\d$/.test(s) || !validAccuracy(Number(s)) || Math.abs(Number(s) - x) > 0.0500001) {
    reportAccuracy(where + ':text', `an accuracy's text caught on the screen (${where}): toFixed gave ${s.length} characters, ${validAccuracy(Number(s)) ? 'another reading' : describeValue(Number(s))}`)
    return validAccuracy(Number(check)) ? check : DASH
  }
  return s
}
