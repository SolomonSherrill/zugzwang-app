/** WEB-1b C5: the update rule's state and its checks (webUpdateModel.ts has the rule). Website only. */
import { busyNow } from './webBusy.svelte'
import { CHECK_EVERY_MS, decide, newer, parseDeployed, readBuild, type UpdateStep } from './webUpdateModel'

export const webUpdate = $state({ ready: false })

let current: string | null = null
let started = false

/** The page's build (read once, from its index.html) */
export function pageBuild(): string | null {
  if (current === null && typeof document !== 'undefined') current = readBuild(document)
  return current
}

async function deployedBuild(): Promise<string | null> {
  try {
    const r = await fetch(new URL('version.json?t=' + Date.now(), document.baseURI).href, { cache: 'no-store', credentials: 'omit' })
    if (!r.ok) return null
    return parseDeployed(r.headers.get('content-type'), await r.text())
  } catch {
    return null
  }
}

/** Is a newer build deployed? (asked before the core worker's restart: WorkerTransport's beforeRespawn) */
export async function newerDeployed(): Promise<boolean> {
  return newer(pageBuild(), await deployedBuild())
}

export async function checkForUpdate(): Promise<UpdateStep> {
  const step = decide(pageBuild(), await deployedBuild(), busyNow())
  if (step === 'reload') location.reload()
  else if (step === 'bar') webUpdate.ready = true
  return step
}

/** Once, at the page's start: the checks (in view again, the timer, a file of this build missing) */
export function initWebUpdate(): void {
  if (started || !pageBuild()) return
  started = true
  setInterval(() => void checkForUpdate(), CHECK_EVERY_MS)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void checkForUpdate()
  })
  // a file of this build no longer on the site (a newer build replaced it): Vite's event for a module it could not load
  addEventListener('vite:preloadError', () => void checkForUpdate())
}
