// BG60Day Service Worker — v3
const CACHE_NAME = 'bg60day-v3';
const AUDIO_CACHE = 'bg60day-audio-v1';
const AUDIO_CACHE_LIMIT = 300; // clips (~10MB) — keeps 187MB of audio from filling the origin quota

const PRECACHE = [
  '/',
  '/index.html',
  '/manifest.json',
  '/icons/icon-192x192.png',
  '/icons/icon-512x512.png',
];

// Install: precache the shell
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
      Promise.all(keys.filter(k => k !== CACHE_NAME && k !== AUDIO_CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

// Trim the audio cache to the newest AUDIO_CACHE_LIMIT entries
function trimAudioCache() {
  return caches.open(AUDIO_CACHE).then(cache =>
    cache.keys().then(keys => {
      if (keys.length <= AUDIO_CACHE_LIMIT) return;
      return Promise.all(keys.slice(0, keys.length - AUDIO_CACHE_LIMIT).map(k => cache.delete(k)));
    })
  );
}

// Fetch strategy:
//  - Audio: cache first (capped LRU-ish audio cache)
//  - Icons/fonts: cache first
//  - HTML and everything else: network first, cache fallback, then offline shell
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  if (event.request.method !== 'GET') return;

  if (url.pathname.startsWith('/audio/')) {
    event.respondWith(
      caches.open(AUDIO_CACHE).then(cache =>
        cache.match(event.request).then(cached => {
          if (cached) return cached;
          return fetch(event.request).then(response => {
            if (response.ok) {
              cache.put(event.request, response.clone());
              trimAudioCache();
            }
            return response;
          });
        })
      )
    );
    return;
  }

  if (url.pathname.startsWith('/fonts/') || url.pathname.startsWith('/icons/')) {
    event.respondWith(
      caches.match(event.request).then(cached =>
        cached || fetch(event.request).then(response => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
          }
          return response;
        })
      )
    );
    return;
  }

  event.respondWith(
    fetch(event.request)
      .then(response => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        }
        return response;
      })
      .catch(() =>
        caches.match(event.request).then(cached => {
          if (cached) return cached;
          // Offline fallback: cached homepage for navigations, real error otherwise
          if (event.request.mode === 'navigate') {
            return caches.match('/index.html').then(home =>
              home || new Response('Offline — please reconnect to load this page.', {
                status: 503,
                headers: { 'Content-Type': 'text/plain' },
              })
            );
          }
          return new Response('', { status: 504 });
        })
      )
  );
});
