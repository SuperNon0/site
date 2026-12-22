/* Service worker du hub : l'appli s'installe sur l'écran d'accueil.
   Toujours le réseau d'abord, même pour les fichiers du design : le cache ne sert que hors ligne.
   (Avant, le cache passait en premier et une vieille copie de hub.js cassait les pages après une mise à jour.) */
const VERSION = "hub-1.33.2";
const STATIQUES = ["/static/encre/encre.css", "/static/encre/encre.js",
  "/static/encre/polices.css", "/static/hub.css", "/static/hub.js"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(STATIQUES)).catch(() => {}));
  self.skipWaiting();
});
/* Seulement ses propres vieux caches : celui de l'appli « Mes sites » (tel-…) n'est pas à lui. */
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((k) => k.startsWith("hub-") && k !== VERSION).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (!url.pathname.startsWith("/static/")) return;   // pages et /api : toujours le réseau
  e.respondWith(
    fetch(e.request).then((r) => {
      if (r.ok) { const copie = r.clone(); caches.open(VERSION).then((c) => c.put(url.pathname, copie)); }
      return r;
    }).catch(() => caches.match(url.pathname).then((enCache) => enCache || Response.error()))
  );
});
