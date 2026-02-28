const CACHE_NAME = 'jarvis-v1';
const PRECACHE = ['/', '/style.css', '/script.js', '/orb.js'];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE_NAME)
      .then(c => c.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.pathname.startsWith('/api') || url.pathname.startsWith('/auth') ||
      url.pathname.startsWith('/chat') || url.pathname.startsWith('/agent') ||
      url.pathname.startsWith('/health') || url.pathname.startsWith('/soul') ||
      url.pathname.startsWith('/goals') || url.pathname.startsWith('/reminders') ||
      url.pathname.startsWith('/stats') || url.pathname.startsWith('/settings') ||
      url.pathname.startsWith('/debug')) return;
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok) {
        const clone = r.clone();
        caches.open(CACHE_NAME).then(c => c.put(e.request, clone));
      }
      return r;
    }).catch(() => caches.match(e.request))
  );
});
