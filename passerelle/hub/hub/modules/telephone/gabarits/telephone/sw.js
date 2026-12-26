/* Service worker de l'appli « Mes sites » (/telephone/).
   But : l'écran s'affiche TOUT DE SUITE. La page est gardée sur le téléphone et montrée sans attendre ;
   la nouvelle version est chargée en douce et servira à la prochaine ouverture.
   Une réponse de connexion (redirection vers Authentik) n'est jamais gardée. */
const VERSION = "tel-{{ version }}";
const PAGE = "/telephone/";
const FICHIERS = [
  "/static/encre/encre.css?v={{ version }}", "/static/encre/encre.js?v={{ version }}",
  "/commun/v1/anim.css?v={{ version }}", "/commun/v1/anim.js?v={{ version }}", "/commun/v1/gestes.js?v={{ version }}",
  "/static/encre/polices.css?v={{ version }}", "/static/m/telephone/telephone.css?v={{ version }}",
  "/static/m/telephone/telephone.js?v={{ version }}", "/static/encre/polices/archivo-latin.woff2",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => Promise.all([
    c.addAll(FICHIERS).catch(() => {}),
    fetch(PAGE, { credentials: "include" }).then((r) => garder(c, r)).catch(() => {}),
  ])));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(
    cles.filter((k) => k.startsWith("tel-") && k !== VERSION).map((k) => caches.delete(k)))));
  self.clients.claim();
});

function garder(cache, r) {
  if (r && r.ok && !r.redirected && r.type === "basic") return cache.put(PAGE, r.clone());
  return Promise.resolve();
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname === PAGE && !url.searchParams.has("connexion")) {
    // La page : celle gardée d'abord, puis mise à jour en arrière-plan.
    const frais = fetch(e.request).then((r) => caches.open(VERSION).then((c) => garder(c, r)).then(() => r));
    e.waitUntil(frais.catch(() => {}));
    e.respondWith(caches.match(PAGE).then((garde) => garde || frais));
    return;
  }
  if (url.pathname.startsWith("/static/") || (url.pathname.startsWith("/commun/v1/") && url.searchParams.has("v"))) {
    // Le style et les polices : gardés, avec leur numéro de version dans l'adresse.
    e.respondWith(caches.match(e.request).then((garde) => garde || fetch(e.request).then((r) => {
      if (r.ok && url.searchParams.has("v")) { const copie = r.clone(); caches.open(VERSION).then((c) => c.put(e.request, copie)); }
      return r;
    })));
  }
});
