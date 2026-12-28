import { mount } from 'svelte'
import 'chessground/assets/chessground.base.css'
import 'chessground/assets/chessground.cburnett.css'
import './lib/styles/fonts.css'
import './lib/styles/tokens.css'
import './app.css'
import App from './App.svelte'
import { PLATFORM } from './lib/platform'

const target = document.getElementById('app')!
// DESIGN-1 (DS-D): on touch, pressed states. iOS Safari draws :active only while a touch listener is on the page.
document.addEventListener('touchstart', () => {}, { passive: true })
let otherTab = false

// WEB-0 B1: on the website the core is a worker beside the page, not a process (sidecar.web.ts); the desktop is unchanged
if (PLATFORM === 'web') {
  const [{ sidecar }, { WorkerTransport }, owner, update, start, engine] = await Promise.all([
    import('./lib/api'),
    import('./lib/sidecar.web'),
    import('./lib/web/libraryOwner.svelte'),
    import('./lib/web/webUpdate.svelte'),
    import('./lib/web/webStart.svelte'),
    import('./lib/web/webEngine.svelte'),
  ])
  // WEB-1 F (WEB.md Y12): the app is the site's root page, beside the core worker, the manifest and the service worker
  const root = new URL('./', document.baseURI)
  // WEB-1b C2 (WEB.md "WEB-1b", Z3): one tab owns the library; a page that cannot take it starts no core and shows the notice
  const claim = await owner.libraryOwner.claim()
  otherTab = claim === 'other'
  if (owner.libraryOwner.tookOver()) engine.markLeftNormally()
  if (!otherTab) {
    // WEB-1b C5: the worker's address carries the page's build, so neither the browser's cache nor another build's service worker
    // hands this page another build's core (sw.js); core-worker.js is the same file as core.worker.js under a name the service
    // worker of the builds before WEB-1b does not list (tools/web0/build_web.py says why)
    const build = update.pageBuild()
    const workerUrl = new URL('core-worker.js' + (build ? '?b=' + build : ''), root).href
    // WEB-1b C4: before the core's one restart, a newer build deployed reloads the page instead
    const beforeRespawn = async () => {
      if (await update.newerDeployed()) {
        engine.markLeftNormally()
        location.reload()
        return false
      }
      return true
    }
    sidecar.useTransport(new WorkerTransport(workerUrl, start.onWorkerStatus, beforeRespawn))
    update.initWebUpdate()
  }
  // WEB-1b C3 (Z4): a page left (a link, Back, a closed tab) lets go of the library at once: its core ends and the lock is
  // released, so the next page never finds it held; a page brought back from the back-forward cache reloads, taking it again
  addEventListener('pagehide', () => {
    if (otherTab) return                       // this page started no core
    void sidecar.stop()                        // with or without Web Locks ('unsupported'): the core ends, the files are let go
    owner.libraryOwner.release()
  })
  addEventListener('pageshow', (e) => {
    if (e.persisted) location.reload()
  })
  // WEB-1 D (WEB.md Y8): installable: the manifest, and the service worker that caches the site's files (built, never in dev)
  const link = document.createElement('link')
  link.rel = 'manifest'
  link.href = new URL('manifest.webmanifest', root).href
  document.head.appendChild(link)
  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register(new URL('sw.js', root).href, { scope: root.pathname }).catch(() => {})
  }
}

// DESIGN-1 (checker 1, 9): the page that stands in for the app in another tab has no App to set reduced motion: set here, once
if (otherTab) {
  const { reducedMotion } = await import('./lib/prefs.svelte')
  document.documentElement.toggleAttribute('data-reduce-motion', reducedMotion())
}

const app = otherTab
  ? mount((await import('./lib/web/OtherTab.svelte')).default, { target })
  : mount(App, { target })

export default app
