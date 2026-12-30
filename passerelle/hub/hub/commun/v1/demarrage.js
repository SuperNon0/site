/* =========================================================================
   Interface commune v1 — démarrage sur un site (fin de commun.js).

   - lit le contrat du site (/api/commun/contrat) : nom, version, modules, sections ;
   - dessine la page Paramètres là où la page a mis <div data-commun-parametres></div> ;
   - le logo ouvre « Mes sites » (2.6) ;
   - bandeau de maintenance ;
   - apparence gardée sur le compte (relais du site vers la Passerelle) ;
   - rechargement sans perte (1.2) : quand l'interface commune ou le site changent,
     la page se recharge toute seule si rien n'est en cours, sinon elle propose « Recharger ».
   ========================================================================= */
(() => {
  "use strict";
  const C = window.Commun, E = window.Encre;
  if (!C || !E) return;
  const VERSION_COMMUNE = "v1";
  const CLES = ["accent", "theme", "taille", "contraste", "mouvement"];

  /* ------------------------------------------------ apparence sur le compte */
  /* Le compte vient d'être relu dans cet onglet et on passe d'une page à l'autre du même site : inutile de le
     redemander au hub à chaque page. Un rechargement, ou un retour depuis un autre site, redemande toujours. */
  const CLE_LU = "cm-apparence-lue", FRAIS_MS = 120000;
  const dejaLue = () => {
    try {
      const nav = performance.getEntriesByType("navigation")[0];
      return !!nav && nav.type === "navigate" && document.referrer.startsWith(location.origin + "/")
        && Date.now() - (+sessionStorage.getItem(CLE_LU) || 0) < FRAIS_MS;
    } catch (e) { return false; }
  };
  const noterLue = (oui) => { try { if (oui) sessionStorage.setItem(CLE_LU, Date.now()); else sessionStorage.removeItem(CLE_LU); } catch (e) { /* privé */ } };
  async function apparence(k) {
    const A = E.apparence;
    if (!A || !A.prefs || !k.moi || !k.moi.email || !(k.modules.apparence || {}).actif) return;
    const garder = (p) => Object.fromEntries(CLES.filter((x) => p[x]).map((x) => [x, p[x]]));
    let envoye = 0;
    const envoyer = async (p) => {
      if (!p.t || p.t <= envoye) return;
      envoye = p.t;
      try { await C.api("PUT", "/api/commun/apparence", { ...garder(p), t: p.t }); } catch (e) { noterLue(false); /* l'appareil garde le choix, renvoyé à la page suivante */ }
    };
    document.addEventListener("encre:apparence", (e) => envoyer(e.detail));
    if (dejaLue()) return;
    try {
      const d = await C.api("GET", "/api/commun/apparence"), compte = d.apparence;
      // « Ma barre du bas » de ce site : le choix le plus récent gagne (le compte, ou cet appareil).
      const ici = C.monChoix.lire(), la = d.barre;
      if (la && Array.isArray(la.pages) && (la.t || 0) > ((ici && ici.t) || 0)) C.monChoix.poser(la);
      else if (ici && "barre" in d && (ici.t || 0) > ((la && la.t) || 0)) C.api("PUT", "/api/commun/apparence", { barre: ici }).catch(() => {});
      if (compte && (compte.t || 0) > (A.prefs.t || 0)) { envoye = compte.t; A.recevoir(compte); }
      else if ((A.prefs.t || 0) > ((compte && compte.t) || 0)) envoyer(A.prefs);
      noterLue(true);
    } catch (e) { /* Passerelle injoignable : le choix de l'appareil reste */ }
  }

  /* ------------------------------------------------ rechargement sans perte */
  const Veille = {
    empreinte: null, version: null, propose: false,
    /* Quelque chose est en cours : saisie pas enregistrée, fenêtre ouverte, champ actif, envoi. */
    occupe() {
      const a = document.activeElement;
      return (E.saisie && E.saisie.modifiee && E.saisie.modifiee())
        || (E.Couches && E.Couches.pile && E.Couches.pile.length > 0)
        || (a && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) && a.type !== "search")
        || (C.occupe || 0) > 0;
    },
    async lire() {
      let e = null, v = null;
      try {
        const r = await fetch(`/commun/${VERSION_COMMUNE}/manifeste.json`, { cache: "no-store", credentials: "same-origin" });
        if (r.ok) e = (await r.json()).empreinte || null;
      } catch (x) { /* hors ligne */ }
      // La version du site, et l'empreinte de ses modules (un module allumé ou coupé recharge aussi la page).
      // Le même appel dit si la connexion a expiré (bandeau commun « Se reconnecter »).
      const { expiree, d } = await C.connexion.verifier();
      if (d) v = d.version ? `${d.version}|${d.etat || ""}` : null;
      return { e, v, expiree };
    },
    async verifier() {
      if (document.hidden || this.propose) return;
      const { e, v, expiree } = await this.lire();
      if (expiree) return;        // ne pas recharger tout seul vers la page de connexion
      if (this.empreinte === null) { this.empreinte = e; this.version = v; return; }
      const change = (e && this.empreinte && e !== this.empreinte) || (v && this.version && v !== this.version);
      if (!change) return;
      if (!this.occupe()) { location.reload(); return; }
      this.propose = true;
      C.bandeau("recharger", { ton: "info", html: "<b>Une nouvelle version est prête.</b> Recharge quand tu as fini.",
        action: { texte: "Recharger", fn: () => location.reload() } });
    },
    demarrer() {
      this.verifier();
      setInterval(() => this.verifier(), 60000);   // et tout de suite quand on revient sur la page
      document.addEventListener("visibilitychange", () => { if (!document.hidden) this.verifier(); });
    },
  };
  C.veille = Veille;

  /* ------------------------------------------------ démarrage */
  /* Le logo de la Passerelle là où la page a mis [data-commun-marque] (marque.json, publié par le hub). */
  let marqueJson = null, logoDemande = false;
  const gardeLogo = () => { try { return localStorage.getItem("cm-logo-site") || ""; } catch (e) { return ""; } };
  async function marque() {
    const zones = E.$$("[data-commun-marque]").filter((z) => !z.childElementCount);
    if (!zones.length) return;
    try {
      marqueJson = marqueJson || fetch(`/commun/${VERSION_COMMUNE}/marque.json`, { credentials: "same-origin" }).then((r) => r.json());
      const m = await marqueJson;
      const estLogo = (t) => /^<svg class="logo"[^]*<\/svg>$/.test(t || "");
      // Sur un site, le logo du SITE (Noë, 22/12/2026) ; sur le hub, celui de la Passerelle. Gardé en mémoire pour
      // s'afficher tout de suite à la page suivante, puis rafraîchi auprès du hub.
      let logo = m.logo, image = false;
      const surHub = m.hub && new URL(m.hub).hostname === location.hostname;
      if (!surHub) {
        if (estLogo(gardeLogo())) logo = gardeLogo();
        else try { image = localStorage.getItem("cm-logo-image") === "1"; } catch (e) { /* privé */ }
      }
      const poser = (svg, ou = zones, enImage = false) => ou.forEach((z) => {
        // Le logo dessiné par le hub (SVG aux couleurs d'Encre : il suit l'accent), sinon la lettre.
        const pastille = enImage ? `<span class="marque logo-m" aria-hidden="true"><img src="/icone-192.png" alt=""></span>` : estLogo(svg)
          ? `<span class="marque logo-m" aria-hidden="true">${svg}</span>`
          : `<span class="marque" aria-hidden="true">${E.esc(m.lettre)}</span>`;
        // Sur un site : son nom à la place de « Passerelle » (donné par la barre, data-nom-site).
        const nomSite = !surHub && z.dataset.nomSite;
        z.innerHTML = nomSite ? `${pastille}<span class="wm cm-nom">${E.esc(nomSite)}</span>`
          : `${pastille}<span class="wm">${E.esc(m.mots[0])}${m.mots[1] ? `<b>${E.esc(m.mots[1])}</b>` : ""}</span>`;
        z.setAttribute("aria-label", `${nomSite || m.nom} : mes sites`);
        // Pas d'icône sur ce site : le logo dessiné, comme avant.
        if (enImage) z.querySelector(".logo-m img").addEventListener("error", () => poser(svg, [z]), { once: true });
      });
      poser(logo, zones, image);
      if (!surHub && m.hub && !logoDemande) {
        logoDemande = true;     // une fois par page : la barre peut être redessinée souvent (pastilles)
        fetch(`${m.hub}/commun/${VERSION_COMMUNE}/logo-site/${encodeURIComponent(location.hostname)}.svg`, { credentials: "omit" })
          .then((r) => (r.ok ? r.text() : ""))
          .then((svg) => {
            if (!estLogo(svg.trim())) return;
            svg = svg.trim();
            try { localStorage.setItem("cm-logo-site", svg); } catch (e) { /* privé */ }
            if (svg !== logo || image) poser(svg, E.$$("[data-commun-marque]"));      // la barre a pu changer entre-temps
          }).catch(() => {
            logoDemande = false;
            // Le hub ne répond pas, ou la sécurité du site (CSP) interdit de lui parler : l'icône du site, dessinée
            // par le hub et servie par le site lui-même. On le retient, pour l'afficher tout de suite la prochaine fois.
            if (image || estLogo(gardeLogo())) return;
            try { localStorage.setItem("cm-logo-image", "1"); } catch (e) { /* privé */ }
            poser(logo, E.$$("[data-commun-marque]"), true);
          });
      }
    } catch (e) { marqueJson = null; /* le logo reste vide, le lanceur marche quand même */ }
  }

  C.marque = marque;      // la barre l'appelle chaque fois qu'elle est redessinée (rendu.js)

  /* Ce qu'une page peut avoir : le logo, la page Paramètres. Au chargement, et après chaque changement de page sans
     recharger (pages.js) ; là, le contrat est déjà connu : le site apprend tout de suite que c'est prêt. Rend le contrat relu (promesse), ou null. */
  C.pageNeuve = () => {
    marque();
    const zone = document.querySelector("[data-commun-parametres]");
    const lu = zone && C.parametres(zone, C.sourceSite);          // elle relit le contrat : inutile de le redemander
    if (C.contrat) document.dispatchEvent(new CustomEvent("commun:pret", { detail: C.contrat }));
    return lu;
  };

  async function demarrer() {
    // Barre commune (charte 24) : la dernière connue tout de suite, sans attendre le réseau.
    const gardee = C.barre.lire();
    if (gardee && C.barre(gardee)) { C.pied(gardee); C.pages.demarrer(); }
    marque();
    C.lanceur.brancher(C.sourceSite);
    C.tache.reprendre();   // une mise à jour suivie avant le rechargement : sa pastille revient
    Veille.demarrer();
    C.tirer(() => new Promise(() => location.reload()));      // le rond tourne jusqu'à la nouvelle page
    C.horsLigne.enregistrer();
    C.horsLigne.demarrer();   // une copie montrée sans réseau : le dire
    const zone = document.querySelector("[data-commun-parametres]");
    let k = null;
    try {
      k = zone ? await C.parametres(zone, C.sourceSite) : await C.sourceSite.contrat();
    } catch (e) { /* le site garde son affichage */ }
    if (k) {
      // Le site a déclaré ses pages : le hub dessine toute la barre. Sinon le site garde la sienne.
      if (C.barre(k)) { C.barre.garder(k); C.pages.regler(k); C.pages.demarrer(); }
      else if (!(k.menus || []).length) C.barre.garder(null);
    }
    C.pied(k);        // bas de la barre : la personne, Paramètres, Aide, Se déconnecter
    if (!k) return;
    C.contrat = k;
    C.horsLigne.regler(k).catch(() => {});
    document.documentElement.dataset.communSite = (k.site && k.site.id) || "";
    const mt = k.maintenance || {};
    if (mt.actif && (k.modules.maintenance || {}).actif !== false) {
      C.bandeau("maintenance", { ton: "maintenance",
        html: `<b>Maintenance en cours.</b> ${E.esc(mt.message || "")} Tu vois le site parce que tu es admin ; les autres voient une page d'attente.` });
    }
    apparence(k);
    document.dispatchEvent(new CustomEvent("commun:pret", { detail: k }));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
