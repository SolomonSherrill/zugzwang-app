import { mount } from 'svelte'
import 'chessground/assets/chessground.base.css'
import 'chessground/assets/chessground.cburnett.css'
import './lib/styles/fonts.css'
import './lib/styles/tokens.css'
import './app.css'
import App from './App.svelte'
import { PLATFORM } from './lib/platform'

// WEB-0 B1: on the website the core is a worker beside the page, not a process (sidecar.web.ts); the desktop is unchanged
if (PLATFORM === 'web') {
  const [{ sidecar }, { WorkerTransport }] = await Promise.all([import('./lib/api'), import('./lib/sidecar.web')])
  // WEB-1 F (WEB.md Y12): the app is the site's root page, beside the core worker, the manifest and the service worker
  const root = new URL('./', document.baseURI)
  sidecar.useTransport(new WorkerTransport(new URL('core.worker.js', root).href))
  // WEB-1 D (WEB.md Y8): installable: the manifest, and the service worker that caches the site's files (built, never in dev)
  const link = document.createElement('link')
  link.rel = 'manifest'
  link.href = new URL('manifest.webmanifest', root).href
  document.head.appendChild(link)
  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register(new URL('sw.js', root).href, { scope: root.pathname }).catch(() => {})
  }
}

const app = mount(App, {
  target: document.getElementById('app')!,
})

export default app
