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
    const r = await fetch(url, {
      method: methode,
      headers: { "Content-Type": "application/json", "X-Hub": "1", Accept: "application/json" },
      body: corps === undefined ? undefined : JSON.stringify(corps),
      credentials: "same-origin",
    });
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
      let v = "";
      try {
        const r = await fetch("/api/hub/version", { cache: "no-store", credentials: "same-origin", headers: { Accept: "application/json" } });
        if (r.ok) v = (await r.json()).version || "";
      } catch (e) { return; }
      if (!v || v === avant) return;
      if (!occupe()) { location.reload(); return; }
      propose = true;
      if (window.Commun) Commun.bandeau("recharger", { ton: "info", html: "<b>Le hub a été mis à jour.</b> Recharge quand tu as fini.",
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
      const p = $(".hub-err", c);
      if (p) { p.hidden = !m; p.textContent = m || ""; }
    });
    const premier = Object.keys(liste)[0];
    if (!premier) return;
    const zone = $(`[data-champ="${premier}"]`, form);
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
    form.hidden = true;
    res.hidden = false;
    Encre.toast(r.message);
    window.scrollTo({ top: 0, behavior: "smooth" });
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
  function nouvellePage() {
    vie.abort();
    vie = new AbortController();
    if (Encre.saisie) { Encre.saisie.forms.forEach((_e, f) => { if (!f.isConnected) Encre.saisie.forms.delete(f); }); }
    document.body.classList.remove("saisie-en-cours");
    Encre.parametres.brancher();
    page();
    aChaquePage.forEach(lancer);
  }
  function lancer(fn) { try { const r = fn(); if (r && r.catch) r.catch((e) => console.error(e)); } catch (e) { console.error(e); } }
  window.Hub = {
    api, apres, filtre, morph, personnes, cochees, erreurs, resultat, $, $$, sansAccents,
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
    filtre($("#filtre-sites"), $$(".hub-site"), "nom", $("#filtre-vide"), $$("[data-groupe]"));
    $$("[data-copier]").forEach((b) => b.addEventListener("click", () => Encre.copier(b.dataset.copier, b)));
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
    $$(".anim").forEach((el) => Encre.animerEntree(el));
    // Le logo ouvre « Mes sites » (2.6), avec le même dessin que sur chaque site (/commun/v1/rendu.js).
    if (window.Commun && document.body.dataset.compte === "1") {
      Commun.lanceur.brancher({ mesSites: () => api("GET", "/api/lanceur") });
    }
    // Une mise à jour suivie avant un changement de page : sa pastille revient (et le message de fin).
    if (window.Commun && Commun.tache) Commun.tache.reprendre();
    addEventListener("hashchange", marquer);
    veille();
    // Le hub ouvert DANS l'appli « Mes sites » (/telephone/) : on cache le lien vers l'appli (pas d'appli dans l'appli).
    try { if (window.self !== window.top && window.top.location.pathname.startsWith("/telephone")) document.documentElement.dataset.dansAppli = ""; } catch (e) { /* autre site */ }
    if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("/sw.js").catch(() => {});
    pret = true;
    enAttente.splice(0).forEach(lancer);
  });
})();
