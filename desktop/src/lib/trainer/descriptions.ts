/** OPEN-3 (DESIGN.md "OPEN-3"): the opening descriptions the owner approved, read once from the sidecar and kept.
 *  An opening with no approved description has no entry: it shows its figures only. */
import { api, type OpeningDescription } from '../api'

let cache: Promise<Record<string, OpeningDescription>> | null = null

export function openingDescriptions(): Promise<Record<string, OpeningDescription>> {
  if (!cache) {
    cache = api
      .openingDescriptions()
      .then((r) => r.entries ?? {})
      .catch(() => {
        cache = null // try again next time
        return {}
      })
  }
  return cache
}

/** The approved description of a family, or null (none, or not approved). */
export async function descriptionFor(family: string | null | undefined): Promise<OpeningDescription | null> {
  if (!family) return null
  return (await openingDescriptions())[family] ?? null
}

/** Tests: forget what was read. */
export function forgetDescriptions(): void {
  cache = null
}
