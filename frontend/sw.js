/* ============================================================
   J.A.R.V.I.S Service Worker
   - Caches the app shell for instant offline loading
   - Network-first for all API calls (never cache API)
   ============================================================ */

const CACHE_NAME = 'jarvis-shell-v1';
const SHELL_ASSETS = [
    '/',
    '/static/style.css',
    '/static/script.js',
];

// Install: cache shell assets
self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache => cache.addAll(SHELL_ASSETS))
    );
    self.skipWaiting();
});

// Activate: remove old caches
self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys =>
            Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
        )
    );
    self.clients.claim();
});

// Fetch strategy:
//  - API calls (/chat, /agent, /voice, /auth, /health, etc.) → network only
//  - Everything else → cache-first, fallback to network
self.addEventListener('fetch', event => {
    const url = new URL(event.request.url);

    // Skip non-GET and API endpoints
    if (event.request.method !== 'GET') return;
    if (['/chat', '/agent', '/voice', '/auth', '/health', '/soul',
         '/settings', '/reminders', '/stats', '/docs'].some(p => url.pathname.startsWith(p))) {
        return; // let the browser handle it normally (network)
    }

    event.respondWith(
        caches.match(event.request).then(cached => {
            if (cached) return cached;
            return fetch(event.request).then(response => {
                if (response.ok) {
                    const clone = response.clone();
                    caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
                }
                return response;
            });
        })
    );
});
