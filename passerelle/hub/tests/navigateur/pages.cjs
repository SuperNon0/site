/* « Changer de page sans attendre » (commun/v1/pages.js) dans un vrai navigateur. Lancé par test_pages.py :
   node pages.cjs <dossier où est l'interface commune>. Un petit site fait exprès pour être difficile : scripts qui
   écoutent tout le document, minuteries, « const » en haut d'un script, page qui plante, redirection, fichier… */
const assert = require("node:assert/strict");
const fs = require("node:fs"), http = require("node:http"), path = require("node:path");
const { chromium } = require("playwright");

const commun = process.argv[2], TYPES = { ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
/* Chaque essai a son navigateur à lui et ses réglages, dits par l'en-tête « x-essai » : ils tournent en même temps. */
const etats = new Map();              // { allume, csp, pastille, vus: [chaque demande reçue, dans l'ordre] }
const STATIQUES = {
  "/static/app.js": `(() => {
    window.departs = (window.departs || 0) + 1;
    document.addEventListener("click", (e) => { if (e.target.closest("#compte")) window.clics = (window.clics || 0) + 1; });
    addEventListener("resize", () => { window.tailles = (window.tailles || 0) + 1; });
    setInterval(() => { window.tics = (window.tics || 0) + 1; document.querySelector(".page").dataset.tic = "1"; }, 100);
    const boucle = () => { window.tours = (window.tours || 0) + 1; document.getElementById("titre").dataset.tour = "1"; requestAnimationFrame(boucle); };
    boucle();
    new MutationObserver(() => { window.mutations = (window.mutations || 0) + 1; }).observe(document.body, { attributes: true, attributeFilter: ["data-essai"] });
    document.addEventListener("DOMContentLoaded", () => { document.getElementById("titre").dataset.pret = document.querySelector("h1").textContent; });
    window.addEventListener("load", () => { document.getElementById("titre").dataset.charge = "oui"; });
    document.addEventListener("commun:pret", (e) => { window.prets = (window.prets || 0) + 1; document.getElementById("titre").dataset.contrat = e.detail.site.nom; });
    addEventListener("pagehide", () => { window.partis = (window.partis || 0) + 1; });
  })();`,
  "/static/liste.js": `(() => { const d = JSON.parse(document.getElementById("donnees").textContent); document.getElementById("liste").textContent = d.join(", "); window.listes = (window.listes || 0) + 1; })();`,
  "/static/haut.js": `const EnHaut = 1;\nwindow.haut = EnHaut;`,
  "/static/liste.css": `.page h1 { letter-spacing: 3px; }`,
  "/static/plante.js": `(() => { if (window.dejaPlante === undefined) window.dejaPlante = 1; if (window.departs > 1) document.getElementById("nulle-part").textContent = "x"; })();`,
  "/static/lent.js": `(() => { fetch("/api/lent").then((r) => r.json()).then(() => { window.arrives = (window.arrives || 0) + 1; document.getElementById("lent").textContent = "là"; }); })();`,
};
const MENUS = [["Accueil", "/", "accueil"], ["Liste", "/liste", "liste"], ["Lent", "/lent", "lent"], ["Paramètres", "/parametres", "parametres"]];
const PAGES = {
  "/": ["Accueil", `<button id="compte" type="button">Compter</button><a id="vers-ancre" href="/liste#bas">bas</a><a id="vers-fichier" href="/fichier">fichier</a><a id="vers-redirige" href="/redirige">r</a><a id="vers-haut" href="/haut">h</a><a id="vers-module" href="/module">m</a><a id="vers-plante" href="/plante">p</a><a id="vers-quitter" href="/quitter">q</a><a id="vers-routeur" href="/routeur">o</a><a id="vers-inline" href="/inline">i</a>`],
  "/liste": ["Liste", `<p id="liste"></p><p id="marge" class="haute"></p><p id="bas">Bas</p>`, `<link rel="stylesheet" href="/static/liste.css"><script type="application/json" id="donnees">["a","b"]</script><script defer src="/static/liste.js"></script>`],
  "/lent": ["Lent", `<p id="lent"></p>`, `<script defer src="/static/lent.js"></script>`],
  "/haut": ["Haut", "", `<script defer src="/static/haut.js"></script>`],
  "/module": ["Module", "", `<script type="module" src="/static/liste.css"></script>`],
  "/plante": ["Plante", "", `<script defer src="/static/plante.js"></script>`],
  "/quitter": ["Quitter", `<a id="vers-accueil" href="/">a</a><script>addEventListener("beforeunload", () => { sessionStorage.setItem("demande", "1"); });</script>`],
  "/routeur": ["Routeur", `<a id="vers-liste" href="/liste">l</a><script>addEventListener("popstate", () => { window.retours = (window.retours || 0) + 1; });</script>`],
  "/inline": ["Inline", `<p id="ici"></p><script>document.currentScript.previousElementSibling.textContent = "par le script";</script>`],
  "/parametres": ["Paramètres", `<div data-commun-parametres></div>`],
};
const page = (chemin) => {
  const [titre, corps, tete = ""] = PAGES[chemin];
  return `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${titre}</title>
<link rel="stylesheet" href="/commun/v1/commun.css?v=abc"><script src="/commun/v1/commun.js?v=abc"></script><script defer src="/static/app.js"></script>${tete}</head>
<body data-page="${chemin.slice(1) || "accueil"}"><div class="app"><div class="main"><main class="pages"><section class="page on"><div class="page-h"><h1 class="page-t" id="titre">${titre}</h1></div>${corps}</section></main></div></div></body></html>`;
};
const contrat = ({ allume, pastille }) => ({ ok: true, format: 1, kit: "1.4.0", site: { id: "essai", nom: "Essai", version: "1.0.0", hub: "" }, moi: { nom: "Noé", email: "" }, identite: { mode: "seul" },
  modules: { parametres: { actif: true, options: {} }, apparence: { actif: true, options: allume ? { pages_sans_attendre: true } : {} } }, sections: [], valeurs: {}, maintenance: { actif: false }, types: [],
  menus: MENUS.map(([nom, adresse, p]) => ({ nom, adresse, page: p, icone: "home", ...(p === "liste" && pastille ? { pastille } : {}) })) });

const serveur = http.createServer(async (q, r) => {
  const u = new URL(q.url, "http://x"), p = u.pathname;
  const etat = etats.get(q.headers["x-essai"]) || { vus: [] }, { csp } = etat;
  etat.vus.push(p);
  const rendre = (code, type, corps, plus = {}) => { r.writeHead(code, { "Content-Type": type, "Cache-Control": "no-cache", ...(csp && type.startsWith("text/html") ? { "Content-Security-Policy": csp } : {}), ...plus }); r.end(corps); };
  if (p.startsWith("/commun/v1/")) {
    const f = path.join(commun, p.slice("/commun/v1/".length));
    if (p.endsWith("marque.json")) return rendre(200, "application/json", '{"nom":"Essai","lettre":"E","mots":["Essai",""],"logo":"","hub":""}');
    return fs.existsSync(f) ? rendre(200, TYPES[path.extname(f)] || "application/octet-stream", fs.readFileSync(f), { "Cache-Control": "max-age=3600" }) : rendre(404, "text/plain", "");
  }
  if (STATIQUES[p]) return rendre(200, TYPES[path.extname(p)], STATIQUES[p], { "Cache-Control": "max-age=3600" });
  if (p === "/api/commun/contrat") return rendre(200, "application/json", JSON.stringify(contrat(etat)));
  if (p === "/api/commun/version") return rendre(200, "application/json", JSON.stringify({ version: "1.0.0", etat: "x" }));
  if (p === "/api/lent") { await new Promise((f) => setTimeout(f, 600)); return rendre(200, "application/json", "{}"); }
  if (p.startsWith("/api/")) return rendre(200, "application/json", JSON.stringify({ ok: true, sites: [], apparence: null }));
  if (p === "/redirige") { r.writeHead(302, { Location: "/liste?par=redirige" }); return r.end(); }
  if (p === "/fichier") return rendre(200, "text/html", "<p>fichier</p>", { "Content-Disposition": "attachment; filename=f.html" });
  if (PAGES[p]) return rendre(200, "text/html; charset=utf-8", page(p));
  return rendre(404, "text/plain", "");
});

(async () => {
  await new Promise((f) => serveur.listen(0, "127.0.0.1", f));
  const base = `http://127.0.0.1:${serveur.address().port}`, nav = await chromium.launch();
  /* Attendre d'ici, pas dans la page : ses minuteries sont justement arrêtées quand on change de page. */
  async function quand(p, fn, arg) {
    for (const fin = Date.now() + 5000; ;) {
      if (await p.evaluate(fn, arg).catch(() => false)) return;
      if (Date.now() > fin) throw new Error(`jamais arrivé : ${fn} ${arg || ""}`);
      await new Promise((f) => setTimeout(f, 25));
    }
  }
  /* Un contexte neuf : la 1re page apprend que c'est allumé, la 2e s'en sert. */
  async function ouvrir({ allume = true, csp = "", ...options } = {}) {
    const etat = { allume, csp, pastille: 0, vus: [] }, cle = String(etats.size);
    etats.set(cle, etat);
    const c = await nav.newContext({ viewport: { width: 1280, height: 800 }, serviceWorkers: "block", extraHTTPHeaders: { "x-essai": cle }, ...options }), p = await c.newPage(), erreurs = [];
    p.setDefaultTimeout(5000);
    p.on("pageerror", (e) => erreurs.push(e.message));
    const pret = () => quand(p, () => window.Commun && Commun.contrat && document.querySelector(".side .side-it"));
    await p.goto(base + "/"); await pret(); await p.reload(); await pret();
    await p.waitForTimeout(150);
    await p.evaluate(() => { window.temoin = 1; });         // disparaît si la page se recharge vraiment
    return { c, p, etat, erreurs, sur: () => p.evaluate(() => window.temoin === 1), menu: (x) => p.click(`.side a[data-page="${x}"]:not([hidden])`),
      titre: (t) => quand(p, (x) => document.querySelector("#titre") && document.querySelector("#titre").textContent === x, t) };
  }
  const essais = [];
  const essai = (quoi, fn, options) => essais.push([quoi, fn, options]);

  essai("la barre reste, les scripts repartent une seule fois chacun", async ({ p, sur, menu, titre, erreurs }) => {
    await p.evaluate(() => { document.querySelector(".side").temoin = 1; document.querySelector(".top").temoin = 1; });
    await menu("liste"); await titre("Liste");
    await quand(p, () => document.querySelector("#titre").dataset.charge === "oui" && document.querySelector("#titre").dataset.contrat);
    const d = await p.evaluate(() => ({ ...document.querySelector("#titre").dataset, barre: document.querySelector(".side").temoin, haut: document.querySelector(".top").temoin, hautOu: !!document.querySelector(".main > .top"),
      liste: document.querySelector("#liste").textContent, titre: document.title, on: document.querySelector(".side-it.on").dataset.page, page: document.body.dataset.page,
      espace: getComputedStyle(document.querySelector("h1")).letterSpacing, adresse: location.pathname, barres: document.querySelectorAll(".side").length + document.querySelectorAll(".tabbar").length + document.querySelectorAll(".top").length }));
    assert.ok(await sur(), "la page s'est rechargée");
    assert.equal(d.pret, "Liste"); assert.equal(d.contrat, "Essai"); assert.equal(d.barre, 1); assert.equal(d.haut, 1); assert.ok(d.hautOu);
    assert.deepEqual([d.liste, d.titre, d.on, d.page, d.adresse, d.barres], ["a, b", "Liste", "liste", "liste", "/liste", 3]);
    assert.equal(d.espace, "3px");
    await menu("accueil"); await titre("Accueil"); await menu("liste"); await titre("Liste"); await menu("accueil"); await titre("Accueil");
    await p.waitForTimeout(300);
    const r = await p.evaluate(async () => {
      const dodo = (ms) => new Promise((f) => setTimeout(f, ms)), x = {};
      window.clics = 0; document.querySelector("#compte").click(); x.clics = window.clics;
      window.tailles = 0; dispatchEvent(new Event("resize")); x.tailles = window.tailles;
      window.mutations = 0; document.body.dataset.essai = "1"; await dodo(20); x.mutations = window.mutations;
      window.tics = 0; await dodo(1000); x.tics = window.tics;
      window.tours = 0; let images = 0; const t = performance.now(); while (performance.now() - t < 400) { await new Promise((f) => requestAnimationFrame(f)); images++; } x.tours = window.tours / images;
      return { ...x, departs: window.departs, partis: window.partis, espace: getComputedStyle(document.querySelector("h1")).letterSpacing, styles: document.querySelectorAll('link[href*="liste.css"]').length };
    });
    assert.ok(await sur());
    assert.deepEqual([r.clics, r.tailles, r.mutations, r.departs, r.partis, r.styles], [1, 1, 1, 5, 4, 0]);
    assert.ok(r.tics >= 8 && r.tics <= 11, `une seule minuterie (${r.tics})`);
    assert.ok(r.tours < 1.4, `une seule boucle d'images (${r.tours})`);
    assert.notEqual(r.espace, "3px");
    assert.deepEqual(erreurs, []);
  });

  essai("Retour et Avancer : la bonne page, au même endroit", async ({ p, sur, menu, titre }) => {
    await p.addStyleTag({ content: ".haute { height: 3000px; }" });
    await menu("liste"); await titre("Liste"); await p.waitForTimeout(400);
    await p.evaluate(() => { document.querySelector("#marge").style.height = "3000px"; scrollTo(0, 900); });
    await p.waitForTimeout(100);
    await menu("lent"); await titre("Lent"); await p.waitForTimeout(400);
    assert.equal(await p.evaluate(() => scrollY), 0);
    await p.goBack(); await titre("Liste"); await p.waitForTimeout(400);
    assert.equal(await p.evaluate(() => location.pathname), "/liste");
    await p.goBack(); await titre("Accueil"); await p.goForward(); await titre("Liste");
    await p.waitForTimeout(300);
    assert.equal(await p.evaluate(() => document.querySelector(".side-it.on").dataset.page), "liste");
    assert.ok(await sur());
    await p.goBack(); await titre("Accueil"); await p.waitForTimeout(300);
    await p.click("#vers-ancre"); await titre("Liste");
    assert.equal(await p.evaluate(() => location.hash), "#bas");
  });

  essai("une réponse qui arrive après le départ ne touche plus à rien", async ({ p, sur, menu, titre, erreurs }) => {
    await menu("lent"); await titre("Lent"); await menu("accueil"); await titre("Accueil"); await p.waitForTimeout(900);
    assert.equal(await p.evaluate(() => window.arrives || 0), 0);
    await menu("lent"); await quand(p, () => document.querySelector("#lent") && document.querySelector("#lent").textContent === "là");
    assert.ok(await sur()); assert.deepEqual(erreurs, []);
  });

  essai("clics très rapides : les scripts d'une page abandonnée ne se lancent pas dans la suivante", async ({ p, sur, titre, erreurs }) => {
    await p.route("**/static/app.js*", async (r) => { await new Promise((f) => setTimeout(f, 300)); await r.continue(); });
    await p.evaluate(() => { window.departs = 0; Encre.naviguer("/liste"); });
    await titre("Liste"); await p.evaluate(() => Encre.naviguer("/lent")); await p.waitForTimeout(60); await p.evaluate(() => Encre.naviguer("/"));
    await titre("Accueil"); await p.waitForTimeout(900);
    const r = await p.evaluate(() => { window.clics = 0; document.querySelector("#compte").click(); return [window.clics, window.departs, location.pathname]; });
    assert.ok(await sur()); assert.deepEqual(r, [1, 2, "/"]); assert.deepEqual(erreurs, []);
  });

  essai("page Paramètres dessinée, « Plus » et la recherche passent aussi", async ({ p, sur, menu }) => {
    await menu("parametres");
    await p.waitForSelector(".reg-panneau");
    assert.ok(await sur());
    assert.equal(await p.evaluate(() => document.querySelectorAll("[data-commun-parametres] .reglages").length), 1);
    await p.evaluate(() => Encre.naviguer("/liste")); await quand(p, () => document.title === "Liste");
    assert.ok(await sur());
  });

  essai("redirection suivie une seule fois, script dans la page, fichier laissé au navigateur", async ({ p, etat, sur, titre, erreurs }) => {
    etat.vus.length = 0;
    await p.click("#vers-redirige"); await titre("Liste");
    assert.equal(await p.evaluate(() => location.pathname + location.search), "/liste?par=redirige");
    assert.equal(etat.vus.filter((x) => x === "/redirige").length, 1); assert.ok(await sur());
    await p.goBack(); await titre("Accueil");
    await p.click("#vers-inline"); await titre("Inline"); await p.waitForTimeout(100);
    assert.equal(await p.textContent("#ici"), "par le script"); assert.ok(await sur());
    await p.goBack(); await titre("Accueil"); await p.waitForTimeout(100);
    const [f] = await Promise.all([p.waitForEvent("download"), p.click("#vers-fichier")]);
    assert.equal(f.suggestedFilename(), "f.html"); assert.equal(await p.evaluate(() => location.pathname), "/");
    assert.deepEqual(erreurs, []);
  });

  essai("« const » en haut d'un script : la 1re fois sur place, ensuite vrai chargement", async ({ p, sur, titre, menu, erreurs }) => {
    await p.click("#vers-haut"); await titre("Haut"); await quand(p, () => window.haut === 1);
    await p.goBack(); await titre("Accueil");
    await p.click("#vers-haut"); await titre("Haut"); await quand(p, () => window.haut === 1 && window.Commun && Commun.contrat);
    await p.waitForTimeout(300);
    assert.equal(await sur(), false);
    assert.equal(await p.evaluate(() => location.pathname), "/haut");
    await menu("accueil"); await titre("Accueil");
    assert.ok(erreurs.length <= 1, erreurs.join());
  });

  essai("page qui plante : elle se recharge seule et ne passe plus par ici", async ({ p, sur, titre, menu }) => {
    await p.click("#vers-plante"); await titre("Plante"); await quand(p, () => window.temoin === undefined && window.departs === 1);
    assert.equal(await p.evaluate(() => location.pathname), "/plante");
    await quand(p, () => window.Commun && Commun.contrat && Commun.pages.actif);
    assert.match(await p.evaluate(() => localStorage.getItem("cm-pages-non")), /\/plante/);
    await p.evaluate(() => { window.temoin = 1; });
    await menu("accueil"); await titre("Accueil"); assert.ok(await sur(), "les autres pages continuent sans recharger");
    await p.click("#vers-plante"); await titre("Plante"); assert.equal(await sur(), false);
  });

  essai("module, page qui demande « Quitter ? » : vrai chargement ; saisie en cours : question dans la page", async ({ p, sur, titre }) => {
    await p.click("#vers-module"); await titre("Module"); assert.equal(await sur(), false);
    await p.goto(base + "/"); await quand(p, () => window.Commun && Commun.pages.actif); await p.evaluate(() => { window.temoin = 1; });
    await p.click("#vers-quitter"); await titre("Quitter"); assert.ok(await sur()); await p.waitForTimeout(100);
    await p.click("#vers-accueil"); await titre("Accueil");
    assert.equal(await sur(), false); assert.equal(await p.evaluate(() => sessionStorage.getItem("demande")), "1");
    await quand(p, () => window.Commun && Commun.pages.actif);
    await p.evaluate(() => { window.temoin = 1; const f = document.createElement("form"); f.innerHTML = "<input id=saisie>"; document.querySelector(".page").append(f); Encre.saisie.suivre(f, {}); });
    await p.fill("#saisie", "à garder");
    // Saisie en cours : la question se pose dans la page (l'iPhone n'affiche pas celle du navigateur).
    const questions = []; p.on("dialog", (d) => { questions.push(d.type()); d.accept(); });
    await p.click('.side a[data-page="liste"]'); await p.click(".feuille [data-non]"); await p.waitForTimeout(400); await titre("Accueil");
    assert.equal(await p.inputValue("#saisie"), "à garder");
    await p.click('.side a[data-page="liste"]'); await p.click(".feuille [data-oui]"); await titre("Liste"); assert.deepEqual(questions, []); assert.equal(await sur(), true);
  });

  essai("un site qui gère lui-même ses adresses garde son Retour", async ({ p, sur, titre }) => {
    await p.click("#vers-routeur"); await titre("Routeur"); await p.waitForTimeout(100); assert.ok(await sur());
    await p.evaluate(() => { const s = document.createElement("script"); s.textContent = 'history.pushState({ moi: 1 }, "", "/routeur?page=2")'; document.body.append(s); });
    await p.goBack(); await p.waitForTimeout(200);
    assert.equal(await p.evaluate(() => window.retours), 1); assert.ok(await sur());
    await p.goBack(); await titre("Accueil"); await p.waitForTimeout(200);
    assert.equal(await p.evaluate(() => location.pathname), "/");
  });

  essai("demande d'avance au survol, jamais sur un menu avec un nombre ; nombre relu", async ({ p, etat, sur, menu, titre }) => {
    etat.vus.length = 0; await p.hover('.side a[data-page="liste"]'); await p.waitForTimeout(250);
    assert.equal(etat.vus.filter((x) => x === "/liste").length, 1);
    await menu("liste"); await titre("Liste"); assert.equal(etat.vus.filter((x) => x === "/liste").length, 1); assert.ok(await sur());
    etat.pastille = 3; await p.reload(); await p.waitForSelector(".side .hub-n"); await menu("accueil"); await titre("Accueil");
    await p.mouse.move(700, 400); etat.vus.length = 0; await p.hover('.side a[data-page="liste"]'); await p.waitForTimeout(250);
    assert.equal(etat.vus.filter((x) => x === "/liste").length, 0);
    etat.pastille = 0; await menu("liste"); await titre("Liste"); await quand(p, () => !document.querySelector(".side .hub-n"));
  });

  essai("nouvelle version de l'interface : vrai chargement", async ({ p, sur, titre }) => {
    await p.route("**/liste", async (r) => { const x = await r.fetch(); await r.fulfill({ response: x, body: (await x.text()).replaceAll("v=abc", "v=def") }); });
    await p.click('.side a[data-page="liste"]'); await titre("Liste"); assert.equal(await sur(), false);
  });

  essai("sécurité stricte (CSP)", async ({ p, sur, menu, titre, erreurs }) => {
    const refus = []; p.on("console", (m) => { if (/Content Security Policy/.test(m.text())) refus.push(m.text()); });
    await menu("liste"); await titre("Liste"); await quand(p, () => document.querySelector("#liste").textContent === "a, b"); await menu("accueil"); await titre("Accueil"); await p.waitForTimeout(200);
    assert.ok(await sur()); assert.deepEqual(refus, []); assert.deepEqual(erreurs, []);
  }, { csp: "default-src 'self'" });
  essai("au téléphone, avec « Moins d'animations »", async ({ p, sur, titre }) => {
    await p.tap('.tabbar a[data-page="liste"]'); await titre("Liste"); await p.waitForTimeout(100); assert.ok(await sur());
    assert.equal(await p.evaluate(() => document.querySelector(".tab.on").dataset.page), "liste");
    await p.tap("[data-encre-plus]"); await p.tap(".feuille .qt[href='/parametres#apparence']");
    await titre("Paramètres"); assert.ok(await sur()); await p.waitForTimeout(400); assert.equal(await p.evaluate(() => document.querySelectorAll(".feuille, .voile").length), 0);
  }, { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: "reduce" });

  essai("l'anneau à trois couleurs", async ({ p }) => {
    const niveaux = (l, s) => p.evaluate(([x, y]) => x.map((v) => Anim.niveau(v, y)), [l, s]);
    assert.deepEqual(await niveaux([80, 50, 49, 20, 19, 0]), ["bon", "bon", "moyen", "moyen", "bas", "bas"]);
    assert.deepEqual(await niveaux([10, 15, 30], "15 30"), ["bas", "moyen", "bon"]);
    assert.deepEqual(await niveaux([74, 75, 90], "90 75"), ["bon", "moyen", "bas"]);
    assert.deepEqual(await niveaux([9, 10], "10"), ["bas", "bon"]);
    await p.evaluate(() => { const b = document.createElement("div"); b.innerHTML = '<div data-anim="anneau" data-v="80"></div><div data-anim="anneau" data-v="80" data-seuils="20 50"></div>'; document.querySelector(".page").append(...b.children); });
    const lire = () => p.evaluate(() => [...document.querySelectorAll(".an-anneau")].map((a) => [a.dataset.niveau || "", getComputedStyle(a.lastChild).stroke, a.lastChild.style.strokeDasharray]));
    await quand(p, () => document.querySelectorAll(".an-anneau").length === 2);
    const [seul, bon] = await lire(); assert.equal(seul[0], ""); assert.equal(bon[0], "bon"); assert.equal(seul[1], bon[1]);
    await p.evaluate(() => { document.querySelector("[data-seuils]").dataset.v = "35"; document.querySelector("[data-anim=anneau]").dataset.v = "10"; }); await p.waitForTimeout(700);
    const [reste, moyen] = await lire(); assert.deepEqual([reste[0], reste[1], moyen[0], moyen[2]], ["", seul[1], "moyen", "35, 100"]); assert.notEqual(moyen[1], bon[1]);
    await p.evaluate(() => { document.querySelector("[data-seuils]").dataset.seuils = "40 60"; }); await p.waitForTimeout(700);
    const bas = (await lire())[1]; assert.equal(bas[0], "bas"); assert.ok(![bon[1], moyen[1]].includes(bas[1]));
  });

  essai("éteint : rien n'est touché, tout se recharge", async ({ p, sur, menu, titre }) => {
    assert.ok(await p.evaluate(() => /native code/.test(EventTarget.prototype.addEventListener.toString()) && /native code/.test(setTimeout.toString()) && !Commun.pages.actif));
    await menu("liste"); await titre("Liste"); assert.equal(await sur(), false);
  }, { allume: false });

  /* Quatre à la fois. */
  const rates = [], reste = essais.filter(([quoi]) => !process.env.SEUL || quoi.includes(process.env.SEUL));
  await Promise.all([0, 1, 2, 3].map(async () => {
    for (let x; (x = reste.shift());) {
      const [quoi, fn, options] = x;
      let o = null;
      try { o = await ouvrir(options); await fn(o); console.log(`✓ ${quoi}`); }
      catch (e) { rates.push(quoi); console.error(`✗ ${quoi}\n${e.stack || e}`); }
      finally { if (o) await o.c.close(); }
    }
  }));
  await nav.close(); serveur.close();
  if (rates.length) process.exit(1);
})().catch((e) => { console.error(e); process.exit(1); });
