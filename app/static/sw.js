// GST Saathi service worker: the app shell opens instantly and offline; business data never goes into the cache.
// UI files: network first (a new release shows up at once), the cached copy when offline.
// /api and /health: network only, so invoices, customers and answers are never served stale or kept on the device.
const CACHE = 'saathi-shell-v3';
const SHELL = ['/', '/static/css/app.css', '/static/js/app.js', '/static/js/core.js',
  ...['ask', 'bills', 'customers', 'dashboard', 'import', 'invoices', 'products', 'reference', 'returns', 'settings'].map(p => `/static/js/pages/${p}.js`),
  '/static/manifest.webmanifest', '/static/icons/icon-192.png', '/static/icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/health' || url.pathname === '/sw.js') return;
  const key = e.request.mode === 'navigate' ? '/' : e.request;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok && r.type === 'basic') {
      const copy = r.clone();
      caches.open(CACHE).then(c => c.put(key, copy));
    }
    return r;
  }).catch(() => caches.match(key).then(hit => hit || Response.error())));
});
