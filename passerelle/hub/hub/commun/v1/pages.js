/* =========================================================================
   Interface commune v1 : changer de page sans attendre, sur les SITES (choix de Noë, 28/12/2026).

   Comme dans une appli : la barre reste, seul le contenu change (moteur : naviguer.js, le même que le hub).
   Le site n'a rien à écrire. Ses propres scripts repartent à chaque page, comme après un vrai chargement :
   ce que la page d'avant avait posé hors de son contenu (écoutes sur document et window, minuteries, connexions
   ouvertes) est enlevé, puis les scripts de la nouvelle page sont relancés, avec leur « DOMContentLoaded ».

   Réglé site par site dans le panel (fiche du site → Paramètres), éteint au départ. Éteint : ce fichier ne touche à rien.
   Au moindre doute, chargement normal, et on s'en souvient : Commun.pages.raison dit pourquoi. Une erreur JavaScript juste
   après un changement : la page se recharge normalement, et ne passe plus par ici jusqu'à la prochaine version du site.
   ========================================================================= */
(() => {
  "use strict";
  const C = window.Commun, E = window.Encre;
  if (!C || !E || !C.navigation) return;
  const h = document.documentElement;
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const lireCle = (cle) => { try { return localStorage.getItem(cle); } catch (e) { return null; } };
  const garder = (cle, v) => { try { if (v === null) localStorage.removeItem(cle); else localStorage.setItem(cle, v); } catch (e) { /* stockage coupé : chargement normal */ } };

  /* Allumé ou pas : dit par le contrat du site (le réglage du panel), gardé sur l'appareil, lu avant tout le reste. */
  const CLE = "cm-pages", CLE_NON = "cm-pages-non", ECHECS_MAX = 4, REFUS_MAX = 3, SURVEILLE_MS = 4000, SCRIPTS_MS = 250;
  let nav = null, refus = false, contrat = 0;
  const P = C.pages = {
    actif: false, raison: "",
    regler(k) {
      const x = k && k.modules && k.modules.apparence, oui = !!(x && x.options && x.options.pages_sans_attendre);
      contrat = Date.now();
      garder(CLE, oui ? "1" : null);
      if (!oui) { P.actif = false; garder(CLE_NON, null); return; }
      // Une nouvelle version du site, ou de l'interface commune : on redonne sa chance à tout.
      const v = `${(k.site || {}).version || ""}|${commun(document)}`;
      if (non.v !== v) { non = { ...VIDE(), v }; noter(); if (nav) P.actif = true; }
      if (nav) verifierScripts();           // allumé à l'instant : à partir de la prochaine page
    },
    demarrer() { /* éteint : rien (remplacé plus bas) */ },
  };
  const executable = (s) => !s.type || /^(module|text\/javascript|application\/javascript)$/i.test(s.type.trim());
  const duCommun = (s) => /^(https?:\/\/[^/]+)?\/commun\/v\d+\//.test(s.getAttribute("src") || s.getAttribute("href") || "");
  /* L'interface commune d'une page : ses adresses portent l'empreinte. Différente = un vrai chargement. */
  const commun = (doc) => $$('script[src], link[rel="stylesheet"]', doc).filter(duCommun).map((x) => x.getAttribute("src") || x.getAttribute("href")).join(" ");
  /* Ce qui ne marche pas ici : pages et scripts (avec pourquoi), pages refusées à la suite, plantages. */
  const VIDE = () => ({ v: "", pages: {}, scripts: {}, refus: 0, plantes: 0 });
  let non = VIDE();
  try { const g = JSON.parse(lireCle(CLE_NON) || "null"); if (g && g.pages && g.scripts) non = { ...non, ...g }; } catch (e) { /* illisible : on repart de zéro */ }
  const noter = () => garder(CLE_NON, JSON.stringify(non));
  const encore = () => non.plantes < ECHECS_MAX && non.refus < REFUS_MAX;       // sinon ce site n'y arrive pas : on n'essaie plus pour rien

  if (lireCle(CLE) !== "1") return;
  const refuser = (raison) => { P.raison = raison; refus = true; };
  const moi = document.currentScript;
  if (document.readyState !== "loading" || !moi) { refuser("commun.js n'est pas chargé dans l'en-tête, sans « defer »"); return; }
  if ($$("script").some((s) => s !== moi && executable(s) && !duCommun(s))) { refuser("un script du site est chargé avant commun.js"); return; }

  /* ------------------------------------------------ la vie d'une page */
  /* Tout ce que les scripts du site posent hors du contenu, pour l'enlever en partant. L'interface commune, elle, reste :
     ses minuteries n'arrivent pas ici (elle garde les vraies fonctions, voir modules/commun/__init__.py), et ses écoutes
     sont reconnues à l'adresse du fichier qui appelle. */
  const nouvelleVie = () => ({ ecoutes: [], minuteurs: new Set(), images: new Set(), fermer: [], fini: false });
  let vie = nouvelleVie(), relance = null;          // relance : les « DOMContentLoaded » demandés pendant qu'on relance les scripts
  const DEBUTS = ["DOMContentLoaded", "readystatechange", "load", "pageshow"];
  const ajouter = EventTarget.prototype.addEventListener;
  function appelCommun() {
    // Ligne 0 : ici ; ligne 1 : l'écoute remplacée ; ligne 2 : celui qui l'appelle. Inconnu : on ne touche à rien.
    // « <anonymous>:1:5 » : un script écrit dans la page, relancé par nous (sans adresse) ; « (<anonymous>) » : le navigateur.
    const l = (new Error().stack || "").split("\n").filter((x) => /:\/\/|<anonymous>:\d/.test(x))[2];
    return !l || /\/commun\/v\d+\//.test(l);
  }
  /* Ce qui survit à un changement de page : la fenêtre, le document, la barre. Le reste part avec le contenu. */
  const DURENT = [window, document, h, window.visualViewport, window.screen && screen.orientation, navigator.connection, navigator.serviceWorker, window.navigation].filter(Boolean);
  const reste = (c) => DURENT.includes(c) || c === document.body || c instanceof MediaQueryList
    || (c instanceof Element && (c.matches(".app") || !!c.closest(".side, .top, .tabbar")));
  const capture = (o) => (typeof o === "object" && o ? !!o.capture : !!o);
  EventTarget.prototype.addEventListener = function (type, fn, options) {
    const cible = this === undefined || this === null ? window : this;
    if (fn && reste(cible) && !appelCommun()) {
      if (relance && DEBUTS.includes(type) && (cible === document || cible === window)) { relance.push({ cible, type, fn }); return undefined; }
      vie.ecoutes.push({ cible, type, fn, capture: capture(options) });
    }
    return ajouter.call(cible, type, fn, options);
  };
  const enlever = EventTarget.prototype.removeEventListener;
  EventTarget.prototype.removeEventListener = function (type, fn, options) {
    const cible = this === undefined || this === null ? window : this;
    if (reste(cible)) vie.ecoutes = vie.ecoutes.filter((x) => x.cible !== cible || x.fn !== fn || x.type !== type || x.capture !== capture(options));
    return enlever.call(cible, type, fn, options);
  };
  const vrai = { setTimeout: window.setTimeout, setInterval: window.setInterval, requestAnimationFrame: window.requestAnimationFrame, fetch: window.fetch };
  window.setTimeout = function (f, ms, ...a) {
    const v = vie, t = vrai.setTimeout.call(window, typeof f === "function" ? () => { v.minuteurs.delete(t); f(...a); } : f, ms);
    v.minuteurs.add(t);
    return t;
  };
  window.setInterval = function (f, ms, ...a) { const t = vrai.setInterval.call(window, f, ms, ...a); vie.minuteurs.add(t); return t; };
  window.requestAnimationFrame = function (f) {
    const v = vie, t = vrai.requestAnimationFrame.call(window, (x) => { v.images.delete(t); f(x); });
    v.images.add(t);
    return t;
  };
  /* Une réponse qui arrive après le départ ne va nulle part, comme quand la page n'existe plus. */
  window.fetch = function (...a) {
    const v = vie, jamais = new Promise(() => {});
    return vrai.fetch.apply(window, a).then((r) => (v.fini ? jamais : r), (e) => (v.fini ? jamais : Promise.reject(e)));
  };
  for (const [nom, arret] of [["MutationObserver", "disconnect"], ["IntersectionObserver", "disconnect"], ["ResizeObserver", "disconnect"],
    ["EventSource", "close"], ["WebSocket", "close"], ["BroadcastChannel", "close"]]) {
    const Vrai = window[nom];
    if (Vrai) window[nom] = class extends Vrai { constructor(...a) { super(...a); vie.fermer.push(() => this[arret]()); } };
  }
  /* Un site qui change lui-même l'adresse (?page=2) a son propre Retour : on le laisse faire. */
  let routeur = false;
  for (const nom of ["pushState", "replaceState"]) {
    const Vrai = history[nom].bind(history);
    history[nom] = (etat, titre, adresse) => {
      const avant = location.pathname + location.search;
      Vrai(etat, titre, adresse);
      if (location.pathname + location.search === avant || appelCommun()) return;
      if (nom === "pushState") routeur = true; else if (nav) nav.noter(location.pathname + location.search);
    };
  }
  const appeler = ({ cible, type, fn }) => {
    try { const ev = new Event(type); if (typeof fn === "function") fn.call(cible, ev); else fn.handleEvent(ev); }
    catch (e) { if (window.reportError) reportError(e); else console.error(e); }
  };
  const PROPRES = ["load", "scroll", "resize", "hashchange", "popstate", "message", "focus", "blur", "keydown", "keyup", "click", "pagehide", "beforeunload", "visibilitychange", "readystatechange"];
  function finirVie() {
    const v = vie;
    v.ecoutes.filter((x) => x.type === "pagehide" || x.type === "unload").forEach(appeler);     // « je m'en vais » : la page garde ce qu'elle doit
    v.fini = true;
    v.ecoutes.forEach((x) => enlever.call(x.cible, x.type, x.fn, x.capture));
    v.minuteurs.forEach((t) => { clearTimeout(t); clearInterval(t); });
    v.images.forEach((t) => cancelAnimationFrame(t));
    v.fermer.forEach((f) => { try { f(); } catch (e) { /* déjà fermé */ } });
    for (const c of [window, document, document.body]) for (const n of PROPRES) if (c[`on${n}`]) c[`on${n}`] = null;
    vie = nouvelleVie();
  }

  /* ------------------------------------------------ ce que le serveur avait mis dans la page */
  const ATTRIBUTS_COMMUNS = /^(lang|style|data-(accent|theme|taille|contraste|mouvement|ombres|integre|hote|an-page|commun-site|encre-.*|accent-defaut))$/;
  const CLASSES_COMMUNES = /^(integre|dans-telephone)$/;
  const attributs = (el) => [...el.attributes].filter((a) => !ATTRIBUTS_COMMUNS.test(a.name))
    .map((a) => `${a.name}=${a.name === "class" ? a.value.split(/\s+/).filter((c) => c && !CLASSES_COMMUNES.test(c)).sort().join(" ") : a.value}`).filter((x) => x !== "class=").sort().join("|");
  const attributsHtml = attributs(h);
  const cleStyle = (el) => `${el.localName}|${el.getAttribute("href") || el.textContent}|${el.media || ""}`;
  const feuilles = (tete) => $$('link[rel="stylesheet"], style', tete);
  let posesTete = [], posesCorps = [];              // éléments écrits par le serveur (pas par un script) : ce sont eux qu'on remplace
  ajouter.call(document, "readystatechange", () => {
    if (document.readyState !== "interactive") return;            // juste avant les scripts « defer »
    posesTete = feuilles(document.head);
    posesCorps = [...document.body.children];
  }, { once: true });
  /* Ce que l'interface commune pose dans <body> : jamais enlevé. */
  const GARDES = ".app, .tabbar, template#commun-plus, #toasts, .voile, .feuille, .palette, .pop, .bulle, .cm-t-pile, .cm-tirer, .an-fil, .an-fete, .an-defs";

  /* ------------------------------------------------ les scripts du site */
  /* « const » ou « class » tout en haut d'un script (hors d'une fonction) : le navigateur refuse de le lancer deux fois. */
  function declareEnHaut(texte) {
    const lignes = texte.split("\n").filter((l) => l.trim());
    const bord = Math.min(...lignes.map((l) => /^\s*/.exec(l)[0].length), 1e6);
    return lignes.some((l) => /^\s*/.exec(l)[0].length === bord && /^\s*(const|let|class)\s/.test(l));
  }
  const nom = (src) => (src || "").split(/[?#]/)[0].split("/").pop();
  async function verifierScripts() {
    let change = false;
    for (const s of $$("script[src]")) {
      const src = s.getAttribute("src");
      if (duCommun(s) || !executable(s) || src in non.scripts) continue;
      try {
        const u = new URL(src, location.href);
        if (u.origin !== location.origin) { non.scripts[src] = "un script qui vient d'un autre site"; change = true; continue; }
        const t = await (await fetch(u, { cache: "force-cache", credentials: "same-origin" })).text();       // déjà chez nous : rien n'est retéléchargé
        non.scripts[src] = declareEnHaut(t) ? `« const », « let » ou « class » tout en haut de ${nom(src)}` : "";
        change = true;
      } catch (e) { /* hors ligne : plus tard */ }
    }
    if (change) noter();
    const mauvais = $$("script[src]").map((s) => non.scripts[s.getAttribute("src")]).find(Boolean);
    if (mauvais) P.raison = mauvais;
  }
  /* Pourquoi cette page ne peut pas être posée sans recharger ; "" si elle peut. */
  function empechement(doc) {
    if (![doc, document].every((d) => $(".app", d) && $(".app", d).parentElement === d.body)) return "la page n'a pas la structure commune (.app dans <body>)";
    if (!commun(doc) || commun(doc) !== commun(document)) return "l'interface commune a changé";
    if (attributs(doc.documentElement) !== attributsHtml) return "les attributs de <html> changent d'une page à l'autre";
    if ($('base, meta[http-equiv="refresh" i], meta[http-equiv="Content-Security-Policy" i]', doc)) return "une balise qui demande un vrai chargement (base, refresh, CSP)";
    for (const s of $$("script", doc)) {
      if (!executable(s) || duCommun(s)) continue;
      const src = s.getAttribute("src");
      if (s.type.trim().toLowerCase() === "module") return `un script de type « module » (${nom(src) || "dans la page"})`;
      if (s.hasAttribute("nonce")) return "un script avec « nonce »";
      if (src) { if (non.scripts[src]) return non.scripts[src]; continue; }
      if (declareEnHaut(s.textContent)) return "« const », « let » ou « class » tout en haut d'un script de la page";
      if (/document\.write/.test(s.textContent)) return "un script qui utilise document.write";
    }
    return "";
  }
  /* Les nouveaux styles sont chargés AVANT de montrer la page. */
  async function lire(doc, u) {
    const pourquoi = empechement(doc);
    if (pourquoi) { P.raison = pourquoi; non.pages[u.pathname] = pourquoi; non.refus += 1; P.actif = encore(); noter(); return null; }
    if (non.refus) { non.refus = 0; noter(); }
    $$(".side, .top, .tabbar, template#commun-plus", doc).forEach((x) => x.remove());          // la barre est celle du hub, déjà là
    const voulus = feuilles(doc.head), ici = new Map(posesTete.map((el) => [cleStyle(el), el])), gardes = [];
    const attendre = voulus.map((el) => {
      const deja = ici.get(cleStyle(el));
      if (deja) { gardes.push(deja); return null; }
      const neuf = document.importNode(el, true);
      gardes.push(neuf);
      const pret = neuf.localName === "link" ? new Promise((f) => { neuf.onload = neuf.onerror = f; setTimeout(f, 3000); }) : null;
      document.head.append(neuf);
      return pret;
    });
    await Promise.all(attendre);
    // Clics très rapides : les scripts de la page d'avant finissent d'abord, sinon ils se lanceraient dans la nouvelle.
    if (!(await Promise.race([enRoute.then(() => true), new Promise((f) => setTimeout(f, 3000))]))) return null;
    return { doc, u, gardes };
  }

  function poser({ doc, u, gardes }) {
    finirVie();
    surveiller(u);
    const app = $(".app"), side = $(".side", app), top = $(".top"), bandeaux = $$(".cm-bandeau"), y = side ? side.scrollTop : 0;
    // L'en-tête : le titre, les styles, les données (JSON) de la page.
    if (document.title !== doc.title) document.title = doc.title;
    posesTete.forEach((el) => { if (!gardes.includes(el)) el.remove(); });
    posesTete = gardes;
    const donnees = (d) => $$("script", d.head).filter((s) => !executable(s));
    donnees(document).forEach((s) => s.remove());
    document.head.append(...donnees(doc).map((s) => document.importNode(s, true)));
    // Le corps : ses attributs, son contenu ; la barre et ce que l'interface commune a ouvert ne bougent pas.
    const corps = document.body, neuf = doc.body;
    [...corps.attributes].forEach((a) => { if (!neuf.hasAttribute(a.name)) corps.removeAttribute(a.name); });
    [...neuf.attributes].forEach((a) => corps.setAttribute(a.name, a.value));
    const appNeuve = $(".app", neuf), dehors = (racine) => [...racine.children].filter((x) => x !== $(".app", racine));
    [...corps.children].forEach((x) => { if (x !== app && (posesCorps.includes(x) || !x.matches(GARDES)) && !x.matches(".tabbar, template#commun-plus")) x.remove(); });
    [...app.childNodes].forEach((x) => { if (x !== side) x.remove(); });
    app.className = appNeuve.className;
    app.append(...[...appNeuve.childNodes].map((x) => document.importNode(x, true)));
    const autour = appNeuve.parentElement === neuf ? dehors(neuf) : [], avant = autour.filter((x) => x.compareDocumentPosition(appNeuve) & 4);
    posesCorps = autour.map((x) => document.importNode(x, true));
    posesCorps.forEach((x, i) => { if (avant.includes(autour[i])) app.before(x); else corps.append(x); });
    if (top) ($(".main", app) || app).prepend(top);
    if (side) side.scrollTop = y;
    const zone = bandeaux.length && C.bandeau.zone();
    if (zone) zone.prepend(...bandeaux);
    if (E.saisie) E.saisie.forms.forEach((_e, f) => { if (!f.isConnected) E.saisie.forms.delete(f); });
    scripts = $$("script", doc.head).concat($$("script", corps)).filter((s) => executable(s) && !duCommun(s));
  }
  let scripts = [], enRoute = Promise.resolve();

  /* Relance les scripts de la page, dans l'ordre d'un vrai chargement, puis leurs « DOMContentLoaded ». */
  async function lancer() {
    const v = vie, liste = scripts, tard = (s) => s.src && (s.defer || s.async);
    scripts = [];
    relance = [];
    let attente = [];
    for (const s of [...liste.filter((x) => !tard(x)), ...liste.filter(tard)]) {
      const n = document.createElement("script"), src = s.getAttribute("src");
      [...s.attributes].forEach((a) => { if (a.name !== "defer" && a.name !== "async") n.setAttribute(a.name, a.value); });
      n.async = false;                      // chargés ensemble, lancés dans l'ordre
      if (src) attente.push(new Promise((f) => { n.onload = f; n.onerror = () => { echec(`${nom(src)} ne se charge pas`); f(); }; }));
      else { await Promise.all(attente); attente = []; if (v !== vie) return; n.textContent = s.textContent; }
      if (s.ownerDocument === document && s.isConnected) s.replaceWith(n);
      else { document.head.append(n); if (src) attente[attente.length - 1].then(() => n.remove()); else n.remove(); }
    }
    await Promise.all(attente);
    if (v !== vie) return;                  // déjà reparti ailleurs
    const debuts = relance;
    relance = null;
    for (const type of DEBUTS) {
      debuts.filter((x) => x.type === type).forEach(appeler);
      const propre = type === "load" ? window.onload : type === "readystatechange" ? document.onreadystatechange : null;
      if (propre) appeler({ cible: type === "load" ? window : document, type, fn: propre });
    }
  }
  function apres(arrivee) {
    const v = vie, prets = enRoute = lancer();
    const suite = prets.then(() => {
      if (v !== vie) return;
      E.parametres.brancher();
      const lu = C.pageNeuve();
      marquer();
      if (arrivee && window.Anim && Anim.arrivee) Anim.arrivee();
      relire(lu);
    });
    // L'écran est figé pendant l'effet de page : les scripts ont un petit moment pour dessiner, pas plus.
    return Promise.race([suite, new Promise((f) => setTimeout(f, SCRIPTS_MS))]);
  }
  const marquer = () => C.barre.marquer();
  /* Les nombres du menu (3 messages en attente) viennent du contrat du site : relu seulement quand ça sert. */
  function relire(lu) {
    const pastilles = C.contrat && (C.contrat.menus || []).some((m) => m.pastille);
    if (!C.contrat || (!lu && !pastilles && Date.now() - contrat < 60000)) return;
    (lu || C.sourceSite.contrat()).then((k) => { if (!k) return; C.contrat = k; if (C.barre(k)) { C.barre.garder(k); C.pied(k); } P.regler(k); }).catch(() => {});
  }

  /* ------------------------------------------------ garde-fou */
  let page = null, jusqua = 0;
  function surveiller(u) { page = u; jusqua = Date.now() + SURVEILLE_MS; }
  function echec(pourquoi, src = "") {
    if (!page || Date.now() > jusqua) return false;
    P.raison = pourquoi;
    if (src && $$("script[src]").some((s) => s.src === src)) $$("script[src]").filter((s) => s.src === src).forEach((s) => { non.scripts[s.getAttribute("src")] = pourquoi; });
    else non.pages[page.pathname] = pourquoi;
    non.plantes += 1;
    P.actif = encore();
    noter();
    console.info(`Interface commune : cette page se recharge en entier (${pourquoi})`);
    jusqua = 0;
    if (!(E.saisie && E.saisie.modifiee())) location.reload();
    return true;
  }
  const etranger = (f) => /^(chrome|moz|safari-web)-extension:/.test(f || "");
  ajouter.call(window, "error", (e) => {
    if (e.target !== window || etranger(e.filename) || /ResizeObserver loop/.test(e.message || "")) return;
    if (echec(e.message || "erreur JavaScript", e.filename)) e.stopImmediatePropagation();
  }, true);
  // Un appel raté (réseau coupé) n'est pas la faute du changement de page.
  const reseau = (x) => /failed to fetch|networkerror|load failed|abort/i.test(String((x && (x.message || x.name)) || x));
  ajouter.call(window, "unhandledrejection", (e) => { if (!reseau(e.reason) && echec(String((e.reason && e.reason.message) || e.reason || "erreur JavaScript"))) e.stopImmediatePropagation(); }, true);
  ajouter.call(document, "securitypolicyviolation", (e) => { if (e.disposition === "enforce" && !etranger(e.sourceFile)) echec(`la sécurité de la page (CSP) refuse ${e.effectiveDirective}`); }, true);

  /* ------------------------------------------------ mise en route (demarrage.js, une fois la barre dessinée) */
  P.demarrer = () => {
    if (nav || refus) return;
    if (!$(".app") || !$(".app").dataset.communBarre) return;
    if (!E.Couches.actif) { refuser("le site gère lui-même ses adresses (data-encre-sans-retour)"); return; }
    P.actif = encore();
    nav = C.navigation({
      dehors: /^\/(api|static|commun|mcp|deconnexion|logout|sante|statut|outpost\.goauthentik\.io)(\/|$)|\.[a-z0-9]{2,5}$/i,
      possible: (u) => P.actif && !routeur && !(u.pathname in non.pages),
      suivreRedirection: true,
      avance: ".side a[href], .tabbar a[href]",
      // Au survol, jamais une page qui a un nombre à côté (l'ouvrir peut le remettre à zéro) ; au toucher, si.
      sansAvance: (_u, lien) => !!(lien && ("sansAvance" in lien.dataset || $(".hub-n, .hub-pastille", lien))),
      // La page demande elle-même « Quitter ? » : un vrai chargement, le navigateur pose la question.
      retenir: () => !!window.onbeforeunload || vie.ecoutes.some((x) => x.type === "beforeunload"),
      auSite: (e, id) => routeur && (!e.state || !e.state.p || e.state.p === id),
      lire, poser, apres, marquer,
    });
    verifierScripts();
  };
})();
