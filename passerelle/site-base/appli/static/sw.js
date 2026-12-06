/* Service worker minimal : l'appli s'installe sur l'écran d'accueil.
   Toujours le réseau d'abord ; le cache ne sert que hors ligne. Monter VERSION à chaque version du site. */
const VERSION = "site-base-0.1.0";
const STATIQUES = ["/static/encre/encre.css", "/static/encre/encre.js", "/static/encre/polices.css",
  "/static/site.css", "/static/site.js"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(STATIQUES)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((k) => k !== VERSION).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || !url.pathname.startsWith("/static/")) return;
  e.respondWith(
    fetch(e.request).then((r) => {
      if (r.ok) { const copie = r.clone(); caches.open(VERSION).then((c) => c.put(url.pathname, copie)); }
      return r;
    }).catch(() => caches.match(url.pathname).then((enCache) => enCache || Response.error()))
  );
});
