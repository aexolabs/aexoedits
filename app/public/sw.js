// AexoEdits service worker: makes the phone app installable and opens instantly.
// Network first for everything (live data must never be stale); the cached app shell is only a fallback when the
// PC can't be reached, so the app opens and says so instead of a blank page. Never caches media or /f/ files.
const SHELL = 'aexo-shell-v1'

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(['/', '/manifest.webmanifest', '/icon-192.png'])).then(() => self.skipWaiting()))
})
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== SHELL).map(k => caches.delete(k)))).then(() => self.clients.claim()))
})
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/') || url.pathname.startsWith('/f/')) return
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok && (url.pathname === '/' || url.pathname.startsWith('/assets/'))) {
      const copy = r.clone(); caches.open(SHELL).then(c => c.put(e.request, copy))
    }
    return r
  }).catch(() => caches.match(e.request).then(m => m || caches.match('/'))))
})
