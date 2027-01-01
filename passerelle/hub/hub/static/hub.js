/* hub.js : le socle JavaScript du hub, au-dessus de encre.js (objet global Encre).
   Chaque module a son propre fichier (modules/<id>/static/<id>.js), chargé après
   celui-ci : il s'y sert de l'objet global Hub (api, apres, filtre, $, $$, pret). */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const sansAccents = (t) => Encre.sansAccents(t);

  /* Appel à l'API du hub. L'en-tête X-Hub prouve que l'appel vient du hub. */
  async function api(methode, url, corps) {
    let r;
    try {
      r = await fetch(url, {
        method: methode,
        headers: { "Content-Type": "application/json", "X-Hub": "1", Accept: "application/json" },
        body: corps === undefined ? undefined : JSON.stringify(corps),
        credentials: "same-origin",
      });
    } catch (e) {
      // Connexion expirée ou plus de réseau : le navigateur dit la même chose dans les deux cas.
      const perdue = window.Commun && (await Commun.connexion.verifier()).expiree;
      throw new Error(perdue ? "Ta connexion a expiré : reconnecte-toi." : "Pas de réseau : réessaie dans un instant.");
    }
    let data = {};
    try { data = await r.json(); } catch (e) { /* page HTML (session expirée…) */ }
    if (!r.ok || data.ok === false) {
      const err = new Error(data.message || (r.status === 401 || r.status === 0
        ? "Ta session a expiré : recharge la page." : `Le hub a répondu ${r.status}.`));
      err.data = data;
      throw err;
    }
    return data;
  }

  /* Message à afficher après un rechargement de page. */
  const apres = (message) => { try { sessionStorage.setItem("hub-toast", message); } catch (e) {} };
  function toastEnAttente() {
    try {
      const m = sessionStorage.getItem("hub-toast");
      if (m) { sessionStorage.removeItem("hub-toast"); Encre.toast(m); }
    } catch (e) {}
  }

  /* ------------------------------------------------------------ recherche rapide */
  function recherche() {
    let tout = [];
    try { tout = JSON.parse($("#hub-raccourcis")?.textContent || "[]"); } catch (e) {}
    Encre.recherche.raccourcis = tout.filter((r) => !r.groupe);
    const sites = tout.filter((r) => r.groupe === "Sites");
    Encre.recherche.chercher = async (q) => {
      const nq = sansAccents(q);
      return sites.filter((s) => sansAccents(`${s.titre} ${s.sous}`).includes(nq)).slice(0, 8)
        .map((s) => ({ ...s, iconeGroupe: "grid" }));
    };
  }

  /* ------------------------------------------------------------ filtre simple */
  function filtre(champ, elements, cle, vide, groupes) {
    if (!champ) return;
    champ.addEventListener("input", () => {
      const q = sansAccents(champ.value.trim());
      let n = 0;
      elements.forEach((el) => {
        const ok = !q || sansAccents(el.dataset[cle]).includes(q);
        el.hidden = !ok;
        if (ok) n++;
      });
      (groupes || []).forEach((g) => { g.hidden = !$$("[data-" + cle + "]", g).some((el) => !el.hidden); });
      if (vide) vide.hidden = n > 0;
    });
  }

  /* ------------------------------------------------------------ mettre à jour sans clignoter */
  /* Hub.morph(zone, html) : remplace le contenu de zone par html en ne touchant QUE ce qui a changé. Les éléments
     identiques restent les mêmes (une image n'est pas rechargée, une animation n'est pas rejouée, le défilement et
     le focus ne bougent pas). Sert aux pages qui se rafraîchissent seules (Sites, sur un 2e écran : rien ne doit
     clignoter, Noë 17/12/2026). */
  function morph(zone, html) {
    const neuf = document.createElement(zone.tagName);
    neuf.innerHTML = html;
    patchEnfants(zone, neuf);
  }
  function memeNoeud(a, b) {
    if (a.nodeType !== b.nodeType) return false;
    if (a.nodeType !== 1) return true;
    if (a.tagName !== b.tagName) return false;
    const ka = a.getAttribute("data-site") ?? a.id, kb = b.getAttribute("data-site") ?? b.id;
    return (ka || "") === (kb || "");
  }
  function patchNoeud(a, b) {
    if (a.nodeType === 3 || a.nodeType === 8) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
    for (const at of [...a.attributes]) if (!b.hasAttribute(at.name)) a.removeAttribute(at.name);
    for (const at of [...b.attributes]) if (a.getAttribute(at.name) !== at.value) a.setAttribute(at.name, at.value);
    // Ce que la personne a changé dans un champ ou une case ne se perd pas.
    if (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT") return;
    if (a.hasAttribute("data-anim") && !b.childNodes.length) return;     // un anneau, une courbe : dessinés par gestes.js
    patchEnfants(a, b);
  }
  function patchEnfants(a, b) {
    const vieux = [...a.childNodes], neufs = [...b.childNodes];
    let i = 0;
    for (; i < neufs.length; i++) {
      const n = neufs[i], o = vieux[i];
      if (!o) { a.appendChild(n); continue; }
      if (memeNoeud(o, n)) patchNoeud(o, n);
      else a.replaceChild(n, o);
    }
    for (; i < vieux.length; i++) vieux[i].remove();
  }

  /* ------------------------------------------------------------ rechargement tout seul */
  /* Après une mise à jour du hub, chaque page ouverte se recharge toute seule (fini Ctrl+Maj+R) :
     au retour sur l'onglet, et toutes les minutes. Si on est en train de faire quelque chose (saisie,
     fenêtre ouverte, mise à jour suivie), un bandeau propose de recharger à la place. */
  function veille() {
    const avant = document.documentElement.dataset.hubVersion;
    if (!avant) return;
    if (!window.Commun) return;
    Object.assign(Commun.connexion, { adresse: "/api/hub/version", vue: true });      // une page du hub = une personne connectée
    let propose = false;
    const occupe = () => {
      const a = document.activeElement;
      return (Encre.saisie && Encre.saisie.modifiee && Encre.saisie.modifiee())
        || (Encre.Couches && Encre.Couches.pile && Encre.Couches.pile.length > 0)
        || (a && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) && a.type !== "search")
        || (window.Commun && Commun.tache && Commun.tache.active);
    };
    const verifier = async () => {
      if (document.hidden || propose) return;
      const v = ((await Commun.connexion.verifier()).d || {}).version || "";       // montre aussi « Ta connexion a expiré »
      if (!v || v === avant) return;
      if (!occupe()) { location.reload(); return; }
      propose = true;
      Commun.bandeau("recharger", { ton: "info", html: "<b>Le hub a été mis à jour.</b> Recharge quand tu as fini.",
        action: { texte: "Recharger", fn: () => location.reload() } });
    };
    setInterval(verifier, 60000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) verifier(); });
  }

  /* ------------------------------------------------------------ morceaux partagés entre modules */
  /* Hub.personnes(zone) : à qui partager un site (comptes Authentik, sans les admins qui entrent partout).
     Sert à la création d'un site et à l'onglet Accès de sa fiche. choisir(d) rend les personnes déjà cochées. */
  function personnes(zone, choisir = () => []) {
    return api("GET", "/api/panel/acces").then((d) => {
      const coches = new Set(choisir(d)), esc = Encre.esc;
      const gens = (d.personnes || []).filter((p) => !p.admin && p.actif);
      zone.innerHTML = gens.length ? gens.map((p) => `<label class="reg-l"><span class="hub-av" aria-hidden="true">${esc(p.nom.slice(0, 1).toUpperCase())}</span>
        <span class="tx"><b>${esc(p.nom)}</b><span>${esc(p.email)}</span></span><input type="checkbox" class="sw" value="${esc(p.pk)}"${coches.has(p.pk) ? " checked" : ""}></label>`).join("")
        : `<p class="muted petit">Personne d'autre n'a encore de compte.</p>`;
    }).catch((x) => { zone.innerHTML = `<p class="muted petit">${Encre.esc(x.message)}</p>`; });
  }
  const cochees = (zone) => $$("input[type=checkbox]", zone).filter((x) => x.checked).map((x) => Number(x.value));

  /* Hub.erreurs(form, erreurs) : le message sous chaque champ, et le premier champ à corriger en vue. */
  function erreurs(form, liste = {}) {
    $$(".hub-champ[data-champ]", form).forEach((c) => {
      const m = liste[c.dataset.champ];
      c.classList.toggle("erreur", !!m);
      const p = $(".hub-err", c), champ = $(".input", c);
      if (p) { p.hidden = !m; p.textContent = m || ""; p.id = p.id || `err-${c.dataset.champ}`; }
      if (!champ || !p) return;
      if (m) { champ.setAttribute("aria-invalid", "true"); champ.setAttribute("aria-describedby", p.id); }      // dit aussi à voix haute
      else { champ.removeAttribute("aria-invalid"); champ.removeAttribute("aria-describedby"); }
    });
    // Le premier de la PAGE, de haut en bas, pas celui que le serveur a écrit en premier.
    const zone = $$(".hub-champ[data-champ]", form).find((c) => liste[c.dataset.champ]);
    const premier = zone ? zone.dataset.champ : Object.keys(liste)[0];
    if (!premier) return;
    if (zone && zone.closest("details")) zone.closest("details").open = true;
    const champ = form.elements[premier];
    if (champ && champ.focus) champ.focus();
    else if (zone) zone.scrollIntoView({ block: "center" });
  }

  /* Hub.resultat(form, r) : après « Créer » (site ou logiciel) : le prompt, la commande et le passerelle.json. */
  function resultat(form, r) {
    const res = $("#ns-resultat");
    ["message", "prompt", "commande", "passerelle_json"].forEach((k) => { $(`[data-ns="${k}"]`, res).textContent = r[k]; });
    $("[data-ns=fiche]", res).href = `/panel/sites/${r.id}`;
    $$("[data-ns-copier]", res).forEach((b) => { b.onclick = () => Encre.copier(r[b.dataset.nsCopier], b); });
    if (Encre.saisie) Encre.saisie.propre(form);
    form.hidden = true;
    res.hidden = false;
    Encre.toast(r.message);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* Hub.courbe(el, { nom, points: [[secondes, valeur ou null], …], max, texte, repere }) : une courbe dans le temps.
     Une seule mesure par dessin. Le doigt (ou la souris, ou les flèches du clavier) sur la courbe donne l'heure et la
     valeur, en haut à droite. null, ou un trou dans les mesures : la courbe s'interrompt. repere : une valeur de
     comparaison (trait pointillé), { valeur, nom }. */
  function courbe(el, { nom, points = [], max = 0, texte = (v) => String(v), repere = null }) {
    const esc = Encre.esc, bons = points.filter((p) => p[1] !== null);
    if (bons.length < 2) {
      el.innerHTML = `<div class="crb"><div class="crb-h"><b>${esc(nom)}</b></div><p class="muted petit crb-vide">Pas encore assez de mesures.</p></div>`;
      return;
    }
    const t0 = points[0][0], t1 = points[points.length - 1][0], L = 1000, H = 100;
    const pas = Math.min(...points.slice(1).map((p, i) => p[0] - points[i][0]).filter((x) => x > 0));
    const plafond = max || rond(Math.max(...bons.map((p) => p[1]), repere ? repere.valeur * 1.2 : 0));
    const x = (t) => ((t - t0) / (t1 - t0 || 1)) * L, y = (v) => H - (Math.min(v, plafond) / plafond) * H;
    const morceaux = [];
    let m = null, avant = null;
    points.forEach((p) => {
      if (p[1] === null) { m = null; return; }
      if (!m || p[0] - avant > pas * 3) morceaux.push(m = []);
      m.push(p);
      avant = p[0];
    });
    const trait = (s) => s.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("");
    const aire = (s) => `${trait(s)}L${x(s[s.length - 1][0]).toFixed(1)} ${H}L${x(s[0][0]).toFixed(1)} ${H}Z`;
    const long = t1 - t0 > 2 * 86400;
    const heure = { hour: "2-digit", minute: "2-digit" }, jour = { day: "numeric", month: "short" };
    const quand = (t, precis) => new Date(t * 1000).toLocaleString("fr-FR", long ? (precis ? { ...jour, ...heure } : jour) : heure);
    const moyenne = bons.reduce((s, p) => s + p[1], 0) / bons.length, haut = bons.reduce((a, p) => (p[1] > a[1] ? p : a));
    const resume = `moyenne ${texte(moyenne)}, plus haut ${texte(haut[1])}`;
    el.innerHTML = `<div class="crb"><div class="crb-h"><b>${esc(nom)}</b><span class="crb-v" aria-live="polite">${esc(resume)}</span></div>
      <div class="crb-z" tabindex="0" role="img" aria-label="${esc(`${nom} : ${resume} (le ${quand(haut[0], true)})`)}">
        <svg viewBox="0 0 ${L} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="crb-g" d="M0 0H${L}M0 50H${L}M0 ${H}H${L}"/>
        ${morceaux.map((s) => `<path class="crb-a" d="${aire(s)}"/><path class="crb-l" d="${trait(s)}"/>`).join("")}
        ${repere ? `<path class="crb-r" d="M0 ${y(repere.valeur).toFixed(1)}H${L}"/>` : ""}</svg>
        <span class="crb-max">${esc(texte(plafond))}</span><i class="crb-x" hidden></i><i class="crb-p" hidden></i></div>
      <div class="crb-t"><span>${esc(quand(t0))}</span><span>${esc(quand((t0 + t1) / 2))}</span><span>${esc(quand(t1))}</span></div>
      ${repere ? `<div class="crb-n"><i></i>${esc(`${repere.nom} : ${texte(repere.valeur)}`)}</div>` : ""}</div>`;
    // La courbe se dessine de gauche à droite la première fois, pas à chaque mise à jour des mesures.
    if (window.Anim && !el.dataset.crbVue) Anim.outils.joue($("svg", el), [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }], 420, { courbe: "ease-out" });
    el.dataset.crbVue = "1";
    const zone = $(".crb-z", el), v = $(".crb-v", el), croix = $(".crb-x", el), point = $(".crb-p", el);
    let ou = -1;
    const montrer = (i) => {
      ou = Math.max(0, Math.min(bons.length - 1, i));
      const p = bons[ou], gauche = `${x(p[0]) / (L / 100)}%`;
      croix.hidden = point.hidden = false;
      croix.style.left = point.style.left = gauche;
      point.style.top = `${y(p[1])}%`;
      v.innerHTML = `${esc(quand(p[0], true))} · <b>${esc(texte(p[1]))}</b>`;
    };
    const cacher = () => { ou = -1; croix.hidden = point.hidden = true; v.textContent = resume; };
    const viser = (e) => {
      const r = zone.getBoundingClientRect(), t = t0 + ((e.clientX - r.left) / r.width) * (t1 - t0);
      let i = 0;
      bons.forEach((p, k) => { if (Math.abs(p[0] - t) < Math.abs(bons[i][0] - t)) i = k; });
      montrer(i);
    };
    zone.addEventListener("pointermove", viser);
    zone.addEventListener("pointerdown", viser);
    zone.addEventListener("pointerleave", cacher);
    zone.addEventListener("blur", cacher);
    zone.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      montrer(ou < 0 ? bons.length - 1 : ou + (e.key === "ArrowRight" ? 1 : -1));
    });
  }
  /* Un plafond rond au-dessus de la plus grande valeur : 1, 2, 5, 10, 20, 50… */
  function rond(v) {
    const p = 10 ** Math.floor(Math.log10(Math.max(v, 1)));
    return [1, 2, 5, 10].map((k) => k * p).find((k) => k >= v) || 10 * p;
  }

  /* ------------------------------------------------------------ démarrage */
  /* Hub.pret(fn) : lance fn quand la page est prête (et Encre chargé), puis à CHAQUE changement de page sans
     rechargement (naviguer.js). fn repart donc d'une page neuve : ce qu'elle pose hors de la page (document, window,
     minuterie) passe par Hub.ecouter et Hub.chaque, qui l'enlèvent quand on quitte la page ; sinon tout doublerait.
     Hub.uneFois(fn) : une seule fois, au premier chargement. */
  const enAttente = [], aChaquePage = [];
  let pret = false, vie = new AbortController();
  const ecouter = (cible, type, fn, options) => cible.addEventListener(type, fn, { ...options, signal: vie.signal });
  function chaque(ms, fn) {
    const t = setInterval(fn, ms);
    vie.signal.addEventListener("abort", () => clearInterval(t));
  }
  /* Le contenu vient d'être remplacé : l'ancienne page s'arrête, la nouvelle se met en route. */
  function nouvellePage(arrivee = false) {
    vie.abort();
    vie = new AbortController();
    if (Encre.saisie) { Encre.saisie.forms.forEach((_e, f) => { if (!f.isConnected) Encre.saisie.forms.delete(f); }); }
    document.body.classList.remove("saisie-en-cours");
    Encre.parametres.brancher();
    page();
    aChaquePage.forEach(lancer);
    if (arrivee) arriver();
  }
  /* On arrive sur la page (jamais quand elle se met à jour toute seule) : titre mot à mot, cartes l'une après l'autre. */
  function arriver() {
    $$(".anim").forEach((el) => Encre.animerEntree(el));
    if (window.Anim) Anim.arrivee();
  }
  function lancer(fn) { try { const r = fn(); if (r && r.catch) r.catch((e) => console.error(e)); } catch (e) { console.error(e); } }
  window.Hub = {
    api, apres, filtre, morph, personnes, cochees, erreurs, resultat, courbe, $, $$, sansAccents,
    ecouter, chaque, nouvellePage,
    pret(fn) { aChaquePage.push(fn); if (pret) lancer(fn); else enAttente.push(fn); },
    uneFois(fn) { if (pret) lancer(fn); else enAttente.push(fn); },
    // Remplacés par naviguer.js (sans rechargement) ; sinon, un chargement normal.
    aller: (adresse) => { location.href = adresse; }, recharger: () => location.reload(), etape: () => 0,
  };

  /* Ce que toute page a, quel que soit son module. */
  function page() {
    recherche();
    toastEnAttente();
    // Un champ qu'on corrige n'est plus en rouge.
    $$("form .hub-champ[data-champ]").forEach((c) => c.addEventListener("input", () => {
      if (!c.classList.contains("erreur")) return;
      c.classList.remove("erreur");
      const p = $(".hub-err", c);
      if (p) p.hidden = true;
      $$("[aria-invalid]", c).forEach((x) => x.removeAttribute("aria-invalid"));
    }));
    $$("[data-filtres] select").forEach((s) => s.addEventListener("change", () => {
      const q = new URLSearchParams([...new FormData(s.form)].filter(([, v]) => v)).toString();
      Hub.aller(location.pathname + (q ? `?${q}` : ""));
    }));
    filtre($("#filtre-sites"), $$(".hub-site"), "nom", $("#filtre-vide"), $$("[data-groupe]"));
    $$("[data-copier]").forEach((b) => b.addEventListener("click", () => {
      Encre.copier(b.dataset.copier, b);
      if (b.dataset.copieDite) Encre.toast(b.dataset.copieDite);
    }));
    marquer();
  }
  /* Pages sœurs (Journal, Sites, Personnes) : l'entrée du menu de leur rubrique reste allumée. */
  const marquer = () => { if (Encre.nav) Encre.nav.marquer(document.body.dataset.rubrique || document.body.dataset.page); };

  document.addEventListener("DOMContentLoaded", () => {
    if (!window.Encre) return;
    page();
    // Boutons « ‹ Retour » : on revient à la page d'où l'on vient (Mises à jour, Accueil…), pas à une page fixe.
    // Le lien écrit sert seulement quand on arrive directement (favori, autre site).
    document.addEventListener("click", (e) => {
      const a = e.target.closest("a.hub-retour, a[data-retour]");
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (Hub.etape() > 0) { e.preventDefault(); history.back(); return; }     // venu d'une page du hub sans rechargement
      let ref = null;
      try { ref = document.referrer ? new URL(document.referrer) : null; } catch (x) { ref = null; }
      if (ref && ref.origin === location.origin && ref.pathname !== location.pathname && history.length > 1) {
        e.preventDefault();
        history.back();
      }
    });
    if (!(window.Anim && Anim.dejaVue && Anim.dejaVue())) $$(".anim").forEach((el) => Encre.animerEntree(el));
    // Le logo ouvre « Mes sites » (2.6), avec le même dessin que sur chaque site (/commun/v1/rendu.js).
    if (window.Commun && document.body.dataset.compte === "1") {
      Commun.lanceur.brancher({ mesSites: () => api("GET", "/api/lanceur") });
    }
    // Une mise à jour suivie avant un changement de page : sa pastille revient (et le message de fin).
    if (window.Commun && Commun.tache) Commun.tache.reprendre();
    if (window.Commun && Commun.tirer) Commun.tirer(() => new Promise((fini) => {
      // Sans recharger toute la page ; le rond s'en va quand le nouveau contenu est là (ou après 8 s).
      const page = $(".app main.pages > .page"), debut = Date.now();
      Hub.recharger();
      const t = setInterval(() => { if (!page || !page.isConnected || Date.now() - debut > 8000) { clearInterval(t); fini(); } }, 80);
    }));
    addEventListener("hashchange", marquer);
    veille();
    // Le hub ouvert DANS l'appli « Mes sites » (/telephone/) : on cache le lien vers l'appli (pas d'appli dans l'appli).
    try { if (window.self !== window.top && window.top.location.pathname.startsWith("/telephone")) document.documentElement.dataset.dansAppli = ""; } catch (e) { /* autre site */ }
    if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("/sw.js").catch(() => {});
    pret = true;
    enAttente.splice(0).forEach(lancer);
  });
})();
