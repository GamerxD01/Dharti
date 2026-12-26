/* Keeps the operator app usable with no signal: shell and fonts from cache, API always live. */
const CACHE = "dharti-app-v4";
const SHELL = [
  "/dharti/app",
  "/dharti_rental/static/src/app/app.css",
  "/dharti_rental/static/src/app/app.js",
  "/dharti_rental/static/src/fonts/fonts.css",
  "/dharti_rental/static/src/fonts/mukta-devanagari-400-normal.woff2",
  "/dharti_rental/static/src/fonts/mukta-devanagari-500-normal.woff2",
  "/dharti_rental/static/src/fonts/mukta-devanagari-700-normal.woff2",
  "/dharti_rental/static/src/fonts/mukta-latin-400-normal.woff2",
  "/dharti_rental/static/src/fonts/mukta-latin-700-normal.woff2",
  "/dharti_rental/static/src/fonts/ibm-plex-mono-latin-400-normal.woff2",
  "/dharti_rental/static/src/fonts/ibm-plex-mono-latin-500-normal.woff2",
  "/dharti_rental/static/description/icon.png",
];
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/dharti/api/")) return;
  if (url.pathname === "/dharti/app") {
    // network first so a new version shows up, cache when the field has no signal
    e.respondWith(fetch(e.request).then((r) => {
      if (r.ok && !r.redirected) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
      return r;
    }).catch(() => caches.match(e.request)));
    return;
  }
  if (SHELL.includes(url.pathname)) {
    e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request)));
  }
});
