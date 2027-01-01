/* Service worker commun des sites (interface commune v1), servi par le kit sous /sw.js.
   Le réseau d'abord : le cache ne sert que hors ligne (une vieille copie ne casse jamais une page).
   Les pages et /api passent toujours par le réseau.

   « Ouvrir sans réseau » (29/12/2026), allumé site par site : la page l'enregistre alors sous /sw.js?hors-ligne=1
   (horsligne.js). Lui seul garde la dernière page d'accueil et ses fichiers, dans un cache à part (HL), et les montre quand
   le réseau manque. Sans ce paramètre, rien de tout ça ne tourne. */
const VERSION = "commun-v1", HL = "hors-ligne-v1";
const ALLUME = new URL(self.location.href).searchParams.has("hors-ligne");
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  const gardes = ALLUME ? [VERSION, HL] : [VERSION];
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((k) => !gardes.includes(k)).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (ALLUME && horsLigne(e, url)) return;
  if (!url.pathname.startsWith("/commun/") && !url.pathname.startsWith("/static/")) return;
  if (url.pathname.endsWith("/manifeste.json")) return;   // sert à voir qu'une nouvelle interface est là
  e.respondWith(
    fetch(e.request).then((r) => {
      if (r.ok) { const copie = r.clone(); caches.open(VERSION).then((c) => c.put(url.pathname, copie)); }
      return r;
    }).catch(() => caches.match(url.pathname).then((enCache) => enCache || Response.error()))
  );
});

/* ------------------------------------------------ ouvrir sans réseau */
const ACCUEIL = "/", FICHE = "/__commun-hors-ligne";       // la fiche : à qui est la copie
const LENT_MS = 8000, SUITE_MS = 20000, FICHIERS_MAX = 200;
const DEHORS = /^\/(api|static|commun|mcp|sante|statut|\.well-known)(\/|$)|\.[a-z0-9]{2,12}$/i;
const SORTIE = /^\/(outpost\.goauthentik\.io|deconnexion|logout)(\/|$)/;
let montree = 0;                    // quand la copie vient d'être montrée : ses fichiers viennent d'elle aussi, sans attendre
const ouvrir = () => caches.open(HL);
const effacer = () => caches.delete(HL);
const copie = () => ouvrir().then((c) => c.match(ACCUEIL));

/* Rend vrai si la demande est traitée ici (ou laissée exprès au navigateur). */
function horsLigne(e, url) {
  const r = e.request;
  if (r.mode === "navigate") {
    if (SORTIE.test(url.pathname)) { e.waitUntil(effacer()); return true; }     // connexion ou déconnexion : on repart de zéro
    if (DEHORS.test(url.pathname)) return true;
    e.respondWith(page(e, url));
    return true;
  }
  if (url.pathname === ACCUEIL && /^text\/html/.test(r.headers.get("Accept") || "")) {     // « Changer de page sans attendre »
    const reseau = fetch(r);
    e.waitUntil(reseau.then((x) => garder(x.clone(), url)).catch(() => {}));
    e.respondWith(reseau);
    return true;
  }
  if (url.pathname.endsWith("/manifeste.json")) return false;
  if (!/^\/(commun|static)\//.test(url.pathname) && !["style", "script", "image", "font"].includes(r.destination)) return false;
  e.respondWith(fichier(e, url));
  return true;
}
async function page(e, url) {
  const reseau = fetch(e.request);
  const suite = reseau.then((r) => { montree = 0; return url.pathname === ACCUEIL ? garder(r.clone(), url) : null; }).catch(() => {});
  e.waitUntil(suite);
  try {
    // Un réseau qui ne répond pas (parking, campagne) : on n'attend pas sans fin quand on a une copie.
    const r = await Promise.race([reseau, new Promise((f) => setTimeout(f, LENT_MS))]);
    if (r) return r;
  } catch (x) { /* pas de réseau */ }
  const gardee = await copie();
  if (!gardee) return reseau;
  montree = Date.now();
  // Seul l'accueil est gardé : les autres pages y ramènent, plutôt que l'erreur du navigateur (sans bouton Retour en appli).
  return url.pathname === ACCUEIL ? gardee : Response.redirect(ACCUEIL, 302);
}
/* La page d'accueil telle que le serveur vient de l'envoyer. Renvoyé vers la connexion, ou refusé : la copie s'en va. */
async function garder(r, url) {
  if (r.type === "opaqueredirect" || r.status === 401 || r.status === 403) return effacer();
  const autres = [...url.searchParams.keys()].filter((k) => k !== "passerelle_integre");       // « /?page=2 » n'est pas l'accueil
  if (r.status !== 200 || r.redirected || autres.length || !/^text\/html/.test(r.headers.get("Content-Type") || "")) return null;
  const t = Date.parse(r.headers.get("Date") || "") || Date.now(), html = await r.text();
  if (!/<html[\s>]/i.test(html)) return null;
  const entetes = new Headers(r.headers);
  ["Content-Encoding", "Content-Length"].forEach((n) => entetes.delete(n));
  // La page saura qu'elle est une copie, et de quand (horsligne.js), avant de s'afficher.
  const marquee = new Response(html.replace(/<html(?=[\s>])/i, `<html data-cm-copie="${t}"`), { status: 200, headers: entetes });
  return (await ouvrir()).put(ACCUEIL, marquee);
}
async function fichier(e, url) {
  const chercher = async () => {
    const c = await ouvrir();
    return (await c.match(e.request)) || (await caches.match(url.pathname, { cacheName: VERSION })) || c.match(e.request, { ignoreSearch: true });
  };
  if (Date.now() - montree < SUITE_MS) { const g = await chercher(); if (g) return g; }
  let r;
  try { r = await fetch(e.request); } catch (x) { return (await chercher()) || Response.error(); }
  if (r.ok) {
    const a = r.clone(), b = r.clone(), commun = /^\/(commun|static)\//.test(url.pathname);
    e.waitUntil((async () => {
      if (commun) await (await caches.open(VERSION)).put(url.pathname, a);
      const c = await ouvrir();
      if (await c.match(e.request)) await c.put(e.request, b);          // seulement ce que l'accueil utilise
    })().catch(() => {}));
  }
  return r;
}
/* La page dit qui est connecté et, sur l'accueil, les fichiers dont elle s'est servie. */
self.addEventListener("message", (e) => {
  if (ALLUME && e.data && e.data.commun === "hors-ligne") e.waitUntil(tenir(e.data).catch(() => {}));
});
async function tenir({ qui, fichiers }) {
  const fiche = await (await ouvrir()).match(FICHE), avant = fiche ? await fiche.json() : null;
  if (!avant || avant.qui !== qui) await effacer();                     // un autre compte : rien de l'ancien ne reste
  const c = await ouvrir();
  await c.put(FICHE, new Response(JSON.stringify({ qui })));
  if (!(await c.match(ACCUEIL)))
    await garder(await fetch(ACCUEIL, { credentials: "same-origin", redirect: "manual", cache: "no-store", headers: { Accept: "text/html" } }), new URL(ACCUEIL, location.origin));
  if (!Array.isArray(fichiers)) return;
  const voulus = new Set(fichiers.slice(0, FICHIERS_MAX).map((x) => new URL(x, location.origin)).filter((u) => u.origin === location.origin).map((u) => u.href));
  const deja = new Set((await c.keys()).map((r) => r.url));
  const toujours = [ACCUEIL, FICHE].map((x) => new URL(x, location.origin).href);
  await Promise.all([...deja].filter((u) => !voulus.has(u) && !toujours.includes(u)).map((u) => c.delete(u)));
  await Promise.all([...voulus].filter((u) => !deja.has(u)).map(async (u) => {
    const r = await fetch(u, { credentials: "same-origin" }).catch(() => null);
    if (r && r.ok && !r.redirected) await c.put(u, r);
  }));
}
