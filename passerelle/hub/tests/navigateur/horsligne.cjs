/* « Ouvrir sans réseau » (commun/v1/horsligne.js et sw.js) dans un vrai navigateur. Lancé par test_pages.py :
   node horsligne.cjs <dossier où est l'interface commune>. Chaque essai a son serveur ; « couper » l'arrête pour de bon. */
const assert = require("node:assert/strict");
const fs = require("node:fs"), http = require("node:http"), path = require("node:path");
const { chromium } = require("playwright");

const commun = process.argv[2], TYPES = { ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
const dodo = (ms) => new Promise((f) => setTimeout(f, ms));

/* Un site : etat = { allume, qui (null : la connexion renvoie ailleurs), pages (sans attendre), lent, vus }. */
async function site(etat) {
  const serveur = http.createServer(async (q, r) => {
    const p = new URL(q.url, "http://x").pathname;
    etat.vus.push(p);
    const rendre = (code, type, corps, plus = {}) => { r.writeHead(code, { "Content-Type": type, "Cache-Control": "no-cache", ...plus }); r.end(corps); };
    if (p === "/sw.js") return rendre(200, "text/javascript", fs.readFileSync(path.join(commun, "sw.js")), { "Service-Worker-Allowed": "/" });
    if (p.endsWith("marque.json")) return rendre(200, "application/json", '{"nom":"Essai","lettre":"E","mots":["Essai",""],"logo":"","hub":""}');
    if (p.startsWith("/commun/v1/")) {
      const f = path.join(commun, p.slice("/commun/v1/".length));
      return fs.existsSync(f) ? rendre(200, TYPES[path.extname(f)] || "application/octet-stream", fs.readFileSync(f)) : rendre(404, "text/plain", "");
    }
    if (etat.lent && !p.startsWith("/api/")) return undefined;            // le réseau est là, mais rien n'arrive
    if (p === "/static/app.js") return rendre(200, "text/javascript", 'document.getElementById("js").textContent = "script lancé";');
    if (p === "/assets/style.css") return rendre(200, "text/css", "h1 { letter-spacing: 3px; }");
    if (p === "/photos/a.png") return rendre(200, "image/png", PNG);
    if (p === "/ailleurs") return rendre(200, "text/html", "<p>connexion</p>");
    if (!etat.qui) { r.writeHead(302, { Location: "/ailleurs" }); return r.end(); }
    if (p === "/api/commun/contrat") return rendre(200, "application/json", JSON.stringify({ ok: true, format: 1, site: { id: "essai", nom: "Essai", version: "1.0.0", hub: "" },
      moi: { nom: etat.qui, email: `${etat.qui}@exemple.fr` }, identite: { mode: "plusieurs" }, sections: [], valeurs: {}, maintenance: { actif: false }, types: [],
      modules: { apparence: { actif: true, options: { hors_ligne: etat.allume, pages_sans_attendre: etat.pages } } },
      menus: [["Accueil", "/", "accueil"], ["Liste", "/liste", "liste"]].map(([nom, adresse, page]) => ({ nom, adresse, page, icone: "home" })) }));
    if (p === "/api/commun/version") return rendre(200, "application/json", '{"version":"1.0.0","etat":"x"}');
    if (p.startsWith("/api/")) return rendre(200, "application/json", '{"ok":true,"sites":[],"apparence":null}');
    if (p !== "/" && p !== "/liste") return rendre(404, "text/plain", "");
    const titre = p === "/" ? `Accueil de ${etat.qui}, ${etat.plein} km` : "Liste";
    return rendre(200, "text/html; charset=utf-8", `<!doctype html>\n<html lang="fr"><head><meta charset="utf-8"><title>${titre}</title><link rel="stylesheet" href="/commun/v1/commun.css?v=abc"><script src="/commun/v1/commun.js?v=abc"></script>
<link rel="stylesheet" href="/assets/style.css"><script defer src="/static/app.js?v=1"></script></head><body data-page="${p === "/" ? "accueil" : "liste"}"><div class="app"><div class="main"><main class="pages"><section class="page on"><h1>${titre}</h1><p id="js"></p><img id="photo" src="/photos/a.png" alt=""><form><input id="saisie"></form></section></main></div></div></body></html>`,
      { "Content-Security-Policy": "default-src 'self'; img-src 'self' data:" });
  });
  const ouvrir = (port) => new Promise((f) => serveur.listen(port, "127.0.0.1", f));
  await ouvrir(0);
  const { port } = serveur.address();
  return { base: `http://127.0.0.1:${port}`, couper: () => new Promise((f) => { serveur.close(f); serveur.closeAllConnections(); }), rallumer: () => ouvrir(port) };
}

(async () => {
  const nav = await chromium.launch(), essais = [];
  const essai = (quoi, fn, options) => essais.push([quoi, fn, options]);
  async function preparer({ telephone, ...plus } = {}) {
    const etat = { allume: true, pages: false, qui: "noe", plein: 100, lent: false, vus: [], ...plus }, s = await site(etat);
    const c = await nav.newContext(telephone ? { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } : {});
    const o = { c, etat, ...s, erreurs: [] };
    o.quand = async (fn, arg) => {
      for (const fin = Date.now() + 12000; ;) {
        if (await o.p.evaluate(fn, arg).catch(() => false)) return;
        if (Date.now() > fin) throw new Error(`jamais arrivé : ${fn} ${arg || ""}`);
        await dodo(40);
      }
    };
    o.neuf = async () => { if (o.p) await o.p.close(); o.p = await c.newPage(); o.p.on("pageerror", (e) => o.erreurs.push(e.message)); };
    o.titre = () => o.p.textContent("h1");
    o.gardee = () => o.p.evaluate(async () => { const r = await (await caches.open("hors-ligne-v1")).match("/"); return r ? r.text() : ""; });
    o.fiche = () => o.p.evaluate(async () => { const r = await (await caches.open("hors-ligne-v1")).match("/__commun-hors-ligne"); return r ? (await r.json()).qui : ""; });
    /* L'accueil est ouvert avec le réseau, et tout ce qu'il faut est gardé. */
    o.garder = async () => {
      await o.neuf(); await o.p.goto(o.base + "/");
      await o.quand(async () => { const c = await caches.open("hors-ligne-v1"); return !!(await c.match("/")) && !!(await c.match("/photos/a.png")) && !!(await c.match("/assets/style.css")); });
    };
    return o;
  }
  const bandeau = () => document.querySelector("#cm-b-copie") && document.querySelector("#cm-b-copie").textContent;

  essai("ouvert à froid sans réseau : la page, son style, ses scripts, ses images, la barre, le bandeau", async (o) => {
    await o.garder(); await o.neuf(); await o.couper();
    await o.p.goto(o.base + "/"); await o.quand(bandeau);
    const d = await o.p.evaluate(() => ({ h1: document.querySelector("h1").textContent, js: document.querySelector("#js").textContent, espace: getComputedStyle(document.querySelector("h1")).letterSpacing,
      photo: document.querySelector("#photo").naturalWidth, barre: document.querySelectorAll(".side .side-it").length > 1, bandeau: document.querySelector("#cm-b-copie").textContent, marque: document.documentElement.hasAttribute("data-cm-copie") }));
    assert.equal(d.h1, "Accueil de noe, 100 km"); assert.equal(d.js, "script lancé"); assert.equal(d.espace, "3px"); assert.equal(d.photo, 1); assert.ok(d.barre); assert.equal(d.marque, false);
    assert.match(d.bandeau, /Pas de réseau\. Page gardée à \d\d:\d\d/);
    assert.deepEqual(o.erreurs, []);
    if (process.env.CAPTURE) await o.p.screenshot({ path: process.env.CAPTURE });
  }, { telephone: true });

  essai("la copie est la dernière page vue, et une autre page ramène à l'accueil", async (o) => {
    await o.garder(); o.etat.plein = 250; await o.p.reload();
    await o.quand(async () => /250 km/.test(await (await (await caches.open("hors-ligne-v1")).match("/")).text()));
    await o.neuf(); await o.couper();
    await o.p.goto(o.base + "/liste"); await o.quand(bandeau);
    assert.equal(await o.titre(), "Accueil de noe, 250 km"); assert.equal(new URL(o.p.url()).pathname, "/");
  });

  essai("le réseau revient : la vraie page revient seule, jamais pendant une saisie", async (o) => {
    await o.garder(); await o.neuf(); await o.couper();
    await o.p.goto(o.base + "/"); await o.quand(bandeau);
    await o.p.focus("#saisie"); o.etat.plein = 300; await o.rallumer();
    await o.p.evaluate(() => dispatchEvent(new Event("online")));
    await o.quand(() => /revenu/.test(document.querySelector("#cm-b-copie").textContent));
    assert.equal(await o.titre(), "Accueil de noe, 100 km");
    await o.p.evaluate(() => { document.activeElement.blur(); dispatchEvent(new Event("online")); });
    await o.quand(() => /300 km/.test(document.querySelector("h1").textContent) && !document.querySelector("#cm-b-copie"));
  });

  essai("un réseau qui ne répond pas : la copie après 8 secondes", async (o) => {
    await o.garder(); await o.neuf(); o.etat.lent = true;
    const t = Date.now(); await o.p.goto(o.base + "/", { timeout: 20000 }); const mis = Date.now() - t;
    assert.ok(mis >= 7500 && mis < 12000, `${mis} ms`); assert.equal(await o.titre(), "Accueil de noe, 100 km");
  });

  essai("un autre compte : rien de l'ancien ne reste", async (o) => {
    await o.garder(); assert.equal(await o.fiche(), "noe@exemple.fr");
    o.etat.qui = "lea"; await o.p.goto(o.base + "/liste");               // pas par l'accueil, exprès
    await o.quand(async () => { const r = await (await caches.open("hors-ligne-v1")).match("/"); return r && /Accueil de lea/.test(await r.text()); });
    assert.equal(await o.fiche(), "lea@exemple.fr"); assert.ok(!/noe/.test(await o.gardee()));
  });

  essai("connexion expirée : renvoyé ailleurs, la copie s'efface", async (o) => {
    await o.garder(); o.etat.qui = null; await o.p.goto(o.base + "/");
    assert.equal(new URL(o.p.url()).pathname, "/ailleurs");
    await o.quand(async () => !(await (await caches.open("hors-ligne-v1")).match("/")));
    await o.neuf(); await o.couper(); await assert.rejects(o.p.goto(o.base + "/"));
  });

  essai("« Se déconnecter » efface la copie et prévient les autres sites", async (o) => {
    await o.garder();
    await o.p.evaluate(() => { const a = document.createElement("a"); a.href = "https://hub.exemple/deconnexion"; a.id = "sortir"; a.addEventListener("click", (e) => e.preventDefault()); document.body.append(a); a.click(); });
    await o.quand(async () => !(await caches.has("hors-ligne-v1")));
    assert.match(await o.p.evaluate(() => document.cookie), /cm-sortie=\d{13}/);
  });

  essai("déconnecté depuis un autre site : la copie ne se montre pas, elle s'efface", async (o) => {
    await o.garder(); await o.c.addCookies([{ name: "cm-sortie", value: String(Date.now() + 1000), url: o.base }]);
    await o.neuf(); await o.couper(); await o.p.goto(o.base + "/").catch(() => {}); await dodo(1500);
    assert.ok(!/Accueil/.test(await o.p.evaluate(() => document.body.innerText).catch(() => "")));
    await o.rallumer(); await o.p.goto(o.base + "/ailleurs"); assert.equal(await o.gardee(), "");
  });

  essai("éteint au départ, rien n'est gardé ; éteint après coup, tout s'efface", async (o) => {
    await o.neuf(); await o.p.goto(o.base + "/"); await o.quand(() => window.Commun && Commun.contrat); await dodo(2500);
    const etat = () => o.p.evaluate(async () => ({ sw: (await navigator.serviceWorker.getRegistration()).active.scriptURL.replace(location.origin, ""), copie: await caches.has("hors-ligne-v1") }));
    assert.deepEqual(await etat(), { sw: "/sw.js", copie: false });
    o.etat.allume = true; await o.garder(); assert.equal((await etat()).sw, "/sw.js?hors-ligne=1");
    o.etat.allume = false; await o.p.reload();
    await o.quand(async () => !(await caches.has("hors-ligne-v1")) && (await navigator.serviceWorker.getRegistration()).active.scriptURL.endsWith("/sw.js"));
    await o.neuf(); await o.couper(); await assert.rejects(o.p.goto(o.base + "/"));
  }, { allume: false });

  essai("avec « Changer de page sans attendre » : la copie suit, et la vraie page n'est jamais remplacée par elle", async (o) => {
    await o.garder(); await o.p.reload(); await o.quand(() => window.Commun && Commun.pages.actif);
    await o.p.evaluate(() => { window.temoin = 1; });
    await o.p.click('.side a[data-page="liste"]'); await o.quand(() => document.title === "Liste");
    o.etat.plein = 400; await o.p.click('.side a[data-page="accueil"]'); await o.quand(() => /400 km/.test(document.querySelector("h1").textContent));
    assert.equal(await o.p.evaluate(() => window.temoin), 1);
    await o.quand(async () => /400 km/.test(await (await (await caches.open("hors-ligne-v1")).match("/")).text()));
    await o.couper(); await o.p.click('.side a[data-page="liste"]'); await o.quand(bandeau);
    assert.equal(await o.titre(), "Accueil de noe, 400 km");
  }, { pages: true });

  /* Cinq à la fois. */
  const rates = [], reste = essais.filter(([quoi]) => !process.env.SEUL || quoi.includes(process.env.SEUL));
  await Promise.all([0, 1, 2, 3, 4].map(async () => {
    for (let x; (x = reste.shift());) {
      const [quoi, fn, options] = x;
      let o = null;
      try { o = await preparer(options); await fn(o); console.log(`✓ ${quoi}`); }
      catch (e) { rates.push(quoi); console.error(`✗ ${quoi}\n${e.stack || e}`); }
      finally { if (o) { await o.c.close(); await o.couper().catch(() => {}); } }
    }
  }));
  await nav.close();
  process.exit(rates.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
