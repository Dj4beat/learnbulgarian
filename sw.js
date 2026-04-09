// BG60Day Service Worker — v1
const CACHE_NAME = 'bg60day-v1';

// Core pages to pre-cache on install
const PRECACHE = [
  '/index.html',
  '/manifest.json',
  '/module01.html',
  '/module02.html',
  '/module03.html',
  '/exam-b1.html',
  '/media.html',
  '/feedback.html',
  '/icons/icon-192x192.png',
  '/icons/icon-512x512.png'
];

// Add all 60 day pages
for (let d = 1; d <= 60; d++) {
  PRECACHE.push('/day' + String(d).padStart(2, '0') + '.html');
}

// Install: pre-cache core pages
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

// Activate: clean old caches
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

// Fetch strategy:
//  - HTML: network first, fall back to cache (so updates appear immediately)
//  - Audio/fonts/icons: cache first, fall back to network (static assets)
//  - Everything else: network first with cache fallback
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);

  // Only handle same-origin requests
  if (url.origin !== self.location.origin) return;

  // Audio files: cache first (large, rarely change)
  if (url.pathname.startsWith('/audio/') || url.pathname.startsWith('/fonts/') || url.pathname.startsWith('/icons/')) {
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
    return;
  }

  // HTML and everything else: network first
  event.respondWith(
    fetch(event.request)
      .then(response => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
