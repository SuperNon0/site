/* hub.js : le socle JavaScript du hub, au-dessus de encre.js (objet global Encre).
   Chaque module a son propre fichier (modules/<id>/static/<id>.js), chargé après
   celui-ci : il s'y sert de l'objet global Hub (api, apres, filtre, $, $$, pret). */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const sansAccents = (t) => (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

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

  /* ------------------------------------------------------------ démarrage */
  /* Hub.pret(fn) : lance fn quand la page est prête (et Encre chargé). */
  const enAttente = [];
  let pret = false;
  function lancer(fn) { try { const r = fn(); if (r && r.catch) r.catch((e) => console.error(e)); } catch (e) { console.error(e); } }
  window.Hub = {
    api, apres, filtre, morph, $, $$, sansAccents,
    pret(fn) { if (pret) lancer(fn); else enAttente.push(fn); },
  };

  document.addEventListener("DOMContentLoaded", () => {
    if (!window.Encre) return;
    recherche();
    toastEnAttente();
    filtre($("#filtre-sites"), $$(".hub-site"), "nom", $("#filtre-vide"), $$("[data-groupe]"));
    $$("[data-copier]").forEach((b) => b.addEventListener("click", () => Encre.copier(b.dataset.copier, b)));
    // Boutons « ‹ Retour » : on revient à la page d'où l'on vient (Mises à jour, Accueil…), pas à une page fixe.
    // Le lien écrit sert seulement quand on arrive directement (favori, autre site).
    document.addEventListener("click", (e) => {
      const a = e.target.closest("a.hub-retour, a[data-retour]");
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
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
    // Pages sœurs (Journal, Sites, Personnes) : l'entrée du menu de leur rubrique reste allumée.
    const rub = document.body.dataset.rubrique;
    if (rub && Encre.nav) {
      Encre.nav.marquer(rub);
      addEventListener("hashchange", () => Encre.nav.marquer(rub));
    }
    veille();
    // Le hub ouvert DANS l'appli « Mes sites » (/telephone/) : on cache le lien vers l'appli (pas d'appli dans l'appli).
    try { if (window.self !== window.top && window.top.location.pathname.startsWith("/telephone")) document.documentElement.dataset.dansAppli = ""; } catch (e) { /* autre site */ }
    if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("/sw.js").catch(() => {});
    pret = true;
    enAttente.splice(0).forEach(lancer);
  });
})();
