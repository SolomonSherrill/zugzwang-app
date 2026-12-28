/** WEB-1 D (WEB.md Y8): the library on this browser. Download my library (the database as one SQLite file, the app's schema),
 *  Import a library (a website's download, the app's database or one of its backups: games, standard reviews and Practice merged
 *  in, `core/library.py`), Delete everything on this browser (the database's storage, Cache Storage, the page's storage, the
 *  service worker), and `navigator.storage.persist()` asked when the first games come in. Website only. */
import { api, sidecar, type LibraryImport } from '../api'
import { callWorker } from '../sidecar.web'
import { PREFS_KEY } from '../prefs.svelte'
import { readPrefs } from '../prefsModel'
import { WEB_SENT_KEY } from './webCount'
import { webBusy } from './webBusyState.svelte'

/** What "Delete everything" keeps (WEB-1 F): the visit count's switch when it is off (the only setting kept) and the periods the
 *  count last sent; [key, value] pairs to write back */
export function keptThroughWipe(prefsRaw: string | null, sentRaw: string | null): [string, string][] {
  const out: [string, string][] = []
  if (!readPrefs(prefsRaw).countInstall) out.push([PREFS_KEY, JSON.stringify({ countInstall: false })])
  if (sentRaw) out.push([WEB_SENT_KEY, sentRaw])
  return out
}

/** zugzwang-library-YYYY-MM-DD.db, by the local calendar */
export function libraryFileName(d: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `zugzwang-library-${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}.db`
}

/** The database as one file, saved by the browser as a download. Resolves its size in bytes. */
export async function downloadLibrary(): Promise<number> {
  const r = await callWorker<{ bytes: ArrayBuffer }>('libraryExport')
  const url = URL.createObjectURL(new Blob([r.bytes], { type: 'application/vnd.sqlite3' }))
  const a = document.createElement('a')
  a.href = url
  a.download = libraryFileName()
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
  return r.bytes.byteLength
}

/** A library file the user chose, merged into this one. */
export async function importLibraryFile(f: Blob): Promise<LibraryImport> {
  webBusy.importing = true                 // WEB-1b C2, C5: work a hand-over or a reload would cut short
  try {
    const bytes = await f.arrayBuffer()
    const { path } = await callWorker<{ path: string }>('libraryPut', { bytes }, [bytes])
    const out = await api.libraryImport(path)
    if (out.games > 0) void keepLibrary()
    return out
  } finally {
    webBusy.importing = false
  }
}

/** Everything this site keeps on this browser, removed; the caller reloads the page (a new, empty library). */
export async function wipeBrowser(): Promise<void> {
  try {
    await callWorker('libraryWipe')
  } catch {
    /* no worker yet, or no storage: what is left is removed below */
  }
  try {
    await sidecar.stop()
  } catch {
    /* already stopped */
  }
  if (typeof caches !== 'undefined') for (const k of await caches.keys()) await caches.delete(k)
  try {
    const root = (await navigator.storage.getDirectory()) as unknown as {
      keys(): AsyncIterable<string>
      removeEntry(name: string, o: { recursive: boolean }): Promise<void>
    }
    const names: string[] = []
    for await (const name of root.keys()) names.push(name)
    for (const name of names) await root.removeEntry(name, { recursive: true })
  } catch {
    /* no private file system here */
  }
  try {
    // WEB-1 F (the F checker's round 2; Privacy v6): the visit count's choice and its record of the periods sent outlive the wipe, so
    // a count turned off stays off and a period already counted is not counted again
    const keep = keptThroughWipe(localStorage.getItem(PREFS_KEY), localStorage.getItem(WEB_SENT_KEY))
    localStorage.clear()
    sessionStorage.clear()
    for (const [k, v] of keep) localStorage.setItem(k, v)
  } catch {
    /* storage refused */
  }
  const idb = indexedDB as IDBFactory & { databases?: () => Promise<{ name?: string }[]> }
  if (idb.databases) for (const d of await idb.databases()) if (d.name) idb.deleteDatabase(d.name)
  if ('serviceWorker' in navigator) for (const r of await navigator.serviceWorker.getRegistrations()) await r.unregister()
}

/** Asks the browser to keep this site's storage (not cleared when space runs low). True when it is kept. */
export async function keepLibrary(): Promise<boolean> {
  const s = navigator.storage
  if (!s || !s.persist) return false
  try {
    if (await s.persisted()) return true
    return await s.persist()
  } catch {
    return false
  }
}

/** Whether the browser keeps this site's storage: true, false, or null when the browser cannot say. */
export async function libraryKept(): Promise<boolean | null> {
  try {
    return navigator.storage && navigator.storage.persisted ? await navigator.storage.persisted() : null
  } catch {
    return null
  }
}

/** The ask for keeping, made when games first come in (a sync's new games; or games already here on opening). */
export function initLibrary(): void {
  sidecar.on<{ new?: number }>('sync_done', (d) => {
    if ((d.new ?? 0) > 0) void keepLibrary()
  })
  sidecar
    .request<{ games: number }>('web_has_games')
    .then((r) => {
      if (r.games > 0) void keepLibrary()
    })
    .catch(() => {})
}
