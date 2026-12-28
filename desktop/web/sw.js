/* WEB-1 D (WEB.md Y8): the site's service worker, so the site installs and opens without the network.
 *
 * Versioned: tools/web1/site_sw.py writes VERSION (a hash of the files it lists) and PRECACHE (the site's own files: the app,
 * the core worker, Pyodide, the core, SQLite, the lite engine and the engine's loaders, the manifest and its icons) into this
 * file when the site is built. Install caches those under zugzwang-site-<VERSION>; activate removes the caches of older
 * versions and only those (the full engine's own cache is engine/engineStore.js's). Requests: a navigation goes to the network
 * first, so a new build is seen at once, and to the cached page offline; a listed file is answered from the cache, the
 * network when it is missing; everything else (the data files, Lichess and Chess.com) goes to the network as before.
 * WEB-1b C5: a listed file asked for with ?b=<build> of another build (a page of a newer build, before this worker is replaced; or
 * an old page after it) goes to the network, never to this version's cache; the network answers with the build deployed now. The
 * service worker of the builds before WEB-1b does not look at ?b=: under it, on the first load after the WEB-1b deploy, the page
 * starts core-worker.js (a name that worker does not list: tools/web0/build_web.py), but py/app.zip, sqlite/* and engine/* still
 * come from its cache until this worker replaces it (review/reports/WEB-1b.md). */
const VERSION = '__VERSION__'
const PRECACHE = __PRECACHE__
const CACHE = 'zugzwang-site-' + VERSION
const SCOPE = new URL(self.registration.scope)
const LISTED = new Set(PRECACHE.map((p) => new URL(p, SCOPE).pathname))

self.addEventListener('install', (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE)
    // revalidated with the server (an unchanged file costs a 304), so a version never keeps an older file
    await c.addAll(PRECACHE.map((p) => new Request(new URL(p, SCOPE), { cache: 'no-cache' })))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith('zugzwang-site-') && k !== CACHE) await caches.delete(k)
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', (e) => {
  const req = e.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== SCOPE.origin) return
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).catch(async () => {
      const c = await caches.open(CACHE)
      return (await c.match(req, { ignoreSearch: true })) || (await c.match(new URL('./', SCOPE).href)) || Response.error()
    }))
    return
  }
  if (!LISTED.has(url.pathname)) return
  const b = url.searchParams.get('b')
  if (b && b !== VERSION) {
    e.respondWith(fetch(req, { cache: 'no-store' }))
    return
  }
  e.respondWith((async () => {
    const c = await caches.open(CACHE)
    return (await c.match(req, { ignoreSearch: true })) || fetch(req)
  })())
})
