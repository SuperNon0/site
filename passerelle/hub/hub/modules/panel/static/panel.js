/* panel.js : tableau de bord et fiche d'un site (module panel). Se sert de Hub (hub.js) et d'Encre. */
(() => {
  "use strict";
  const { api, $, $$ } = window.Hub;
  const ic = (n, c = "") => Encre.ic(n, c);
  const LOURDES = {
    mettre_a_jour: { t: "Mettre à jour", d: "Sauvegarde d'abord, puis le nouveau code de GitHub. Si le site ne redémarre pas en 2 minutes, il revient tout seul à la version d'avant, avec ses données." },
    revenir: { t: "Revenir à la version précédente", d: "Remet le code d'avant la dernière mise à jour (une sauvegarde est faite d'abord)." },
    redemarrer: { t: "Redémarrer", d: "Le site est coupé quelques secondes." },
  };

  const siteDe = (el) => el.closest("[data-site]");

  /* Lire le « Quoi de neuf » avant d'installer. S'il ne se charge pas, on le dit au lieu de faire comme s'il n'y avait rien.
     Rend le contenu, "" (rien à lire), ou null si la personne renonce. */
  async function lireNotes(btn, lire, titre) {
    for (;;) {
      let contenu = null;
      await Encre.occupe(btn, async () => { try { contenu = await lire(); } catch (e) { return false; } return true; });   // raté : la question juste après
      if (contenu !== null) return contenu;
      const choix = await new Promise((resolve) => {
        let c = null;
        const f = Encre.feuille({ titre: Encre.esc(titre), surFermer: () => resolve(c), html: `<div class="conf"><p class="msg">Impossible de lire le « Quoi de neuf ».</p>
          <div class="bts"><button type="button" class="btn" data-c="quand-meme">Continuer sans lire</button><button type="button" class="btn pri" data-c="encore">Réessayer</button></div></div>` });
        f.el.addEventListener("click", (e) => { const b = e.target.closest("[data-c]"); if (b) { c = b.dataset.c; f.fermer(); } });
      });
      if (choix !== "encore") return choix ? "" : null;
    }
  }

  /* ------------------------------------------------------------ suivre un ordre en direct */
  function suivre(id, titre) {
    const f = Encre.feuille({ titre: Encre.esc(titre || "Avancement"), large: true,
      html: `<p class="statut" data-etat>En attente de l'agent…</p><pre class="maj-journal" data-journal></pre><div data-res></div>` });
    let fini = false, rates = 0;
    const debut = Date.now();
    f.el.querySelector("[data-etat]").setAttribute("role", "status");
    const dire = (texte, ton = "") => {
      const e = f.el.querySelector("[data-etat]");
      e.className = "statut" + ton;
      if (e.textContent !== texte) e.textContent = texte;
    };
    const tour = async () => {
      if (f.ferme || fini) return;
      try {
        const { ordre: o } = await api("GET", `/api/panel/ordres/${id}`);
        const j = f.el.querySelector("[data-journal]");
        const bas = j.scrollTop + j.clientHeight >= j.scrollHeight - 8;
        j.textContent = o.journal || "";
        if (bas) j.scrollTop = j.scrollHeight;
        rates = 0;
        const tarde = o.etat === "attente" && Date.now() - debut > 60000;
        dire({ attente: tarde ? "L'agent ne répond pas : l'ordre partira dès son retour." : "En attente de l'agent…", envoye: "Reçu par l'agent…", en_cours: "En cours…",
          fini: "Terminé.", echec: "Échec : " + (o.message || "voir le déroulé") }[o.etat] || o.etat, o.etat === "fini" ? " ok" : o.etat === "echec" ? " err" : "");
        if (o.etat === "fini" || o.etat === "echec") {
          fini = true;
          if (o.action === "journal_service" && o.resultat && o.resultat.journal) j.textContent = o.resultat.journal;
          rafraichir();
          return;
        }
      } catch (err) { if (++rates >= 2) dire("Connexion au hub perdue, nouvel essai…", " err"); }
      setTimeout(tour, 1500);
    };
    tour();
  }

  async function ordonner(site, action, params = {}, btn = null) {
    const nom = site.dataset.nom;
    const info = action === "mettre_a_jour" && site.dataset.genre === "logiciel"
      ? { t: "Mettre à jour", d: "Le logiciel télécharge sa nouvelle version et redémarre tout seul sur le PC." }
      : LOURDES[action];
    if (action === "mettre_a_jour" && window.Commun && Commun.lireAvant) {
      // Lire le « Quoi de neuf » de la nouvelle version avant de l'installer (24/12/2026).
      const contenu = await lireNotes(btn, async () => {
        const e = await api("GET", `/api/panel/sites/${site.dataset.site}/maj`);
        return e.dispo && e.dispo.etat === "nouveau" ? Commun.notes(e.dispo) : "";
      }, `Mettre à jour ${nom} ?`);
      if (contenu === null) return;
      if (!(await Commun.lireAvant({ titre: `Mettre à jour ${nom} ?`, contenu, message: info.d }))) return;
    } else if (info && !(await Encre.confirmer(info.d, { titre: `${info.t} : ${nom}`, ok: info.t }))) return;
    await Encre.occupe(btn, async () => {
      try {
        const r = await api("POST", `/api/panel/sites/${site.dataset.site}/ordres`, { action, params });
        if ((action === "mettre_a_jour" || action === "revenir") && window.Commun) {
          // La même fenêtre que sur le site lui-même : réductible en pastille, page rechargée à la fin.
          Commun.tache.suivre({ titre: `${action === "revenir" ? "Retour" : "Mise à jour"} · ${nom}`, url: `/api/panel/sites/${site.dataset.site}/maj` });
          rafraichir();
          return;
        }
        suivre(r.ordre, `${info ? info.t : "Journal du service"} · ${nom}`);
        rafraichir();
      } catch (e) { Encre.toastErr(e); }
    });
  }

  /* ------------------------------------------------------------ maintenance */
  async function maintenance(site, allumer, btn = null) {
    const nom = site.dataset.nom;
    if (!allumer) {
      await Encre.occupe(btn, async () => {
        try {
          await api("PUT", `/api/panel/sites/${site.dataset.site}/maintenance`, { actif: false });
          Encre.toast(`${nom} : maintenance finie`);
        } catch (e) { Encre.toastErr(e); }
      });
      rafraichir();
      return;
    }
    const f = Encre.feuille({ titre: `Maintenance · ${Encre.esc(nom)}`, html: `
      <form class="form">
        <label class="lbl" for="pn-m-msg">Message affiché sur le site <button type="button" class="q" data-t="Pendant la maintenance" data-d="Un bandeau sur le site, aucune alerte de panne, et « Tout mettre à jour » le saute." aria-label="Aide">?</button></label>
        <input class="input" id="pn-m-msg" maxlength="200" placeholder="Le site est en maintenance : il revient très vite.">
        <span class="lbl">Fin automatique</span>
        <div class="seg" role="group" aria-label="Durée">
          <button type="button" data-min="30">30 min</button><button type="button" data-min="60" class="on">1 h</button>
          <button type="button" data-min="240">4 h</button><button type="button" data-min="0">Jamais</button></div>
        <div class="conf"><div class="bts"><button type="button" class="btn" data-fermer>Annuler</button>
          <button type="submit" class="btn pri">Mettre en maintenance</button></div></div>
      </form>` });
    let minutes = 60;
    f.el.querySelector(".seg").addEventListener("click", (e) => {
      const b = e.target.closest("[data-min]");
      if (!b) return;
      minutes = Number(b.dataset.min);
      $$(".seg button", f.el).forEach((x) => x.classList.toggle("on", x === b));
    });
    f.el.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      await Encre.occupe(e.submitter, async () => {
        try {
          await api("PUT", `/api/panel/sites/${site.dataset.site}/maintenance`,
            { actif: true, minutes, message: f.el.querySelector("#pn-m-msg").value });
          f.fermer();
          Encre.toast(`${nom} : en maintenance`);
          rafraichir();
        } catch (err) { Encre.toastErr(err); }
      });
    });
  }

  /* ------------------------------------------------------------ rafraîchir sans recharger */
  /* Si le hub ne répond plus (3 essais ratés, une quinzaine de secondes), la page le dit : un « En ligne » d'il y a une
     heure ne doit jamais passer pour vrai. */
  let enCours = false, rates = 0, derniere = Date.now();
  const heure = (t) => { const d = new Date(t); return `${d.getHours()} h ${String(d.getMinutes()).padStart(2, "0")}`; };
  function contact(zone, ok) {
    if (ok) { rates = 0; derniere = Date.now(); } else rates += 1;
    const perdu = rates >= 3, b = $("[data-pn-perdu]");
    zone.classList.toggle("pn-perdu", perdu);
    if (!perdu) { if (b) b.remove(); return; }
    if (b) return;
    zone.insertAdjacentHTML("beforebegin", `<div class="bandeau-c hub-bandeau-err" data-pn-perdu role="status">${ic("alert", "s18")}<span>Plus de nouvelles du hub depuis ${heure(derniere)} : ce qui suit date de ce moment. Nouvel essai tout seul…</span></div>`);
  }
  async function rafraichir() {
    const zone = $("[data-pn-rafraichir]");
    if (!zone || enCours || document.hidden || Encre.Couches.ouvertes) return;
    enCours = true;
    let attente;
    try {
      const { html, pareil, vu } = await Promise.race([api("GET", `${zone.dataset.pnRafraichir}?vu=${zone.dataset.vu || ""}`),
        new Promise((_r, non) => { attente = setTimeout(() => non(new Error("trop long")), 10000); })]);
      if (zone.isConnected && !pareil && !Encre.Couches.ouvertes) {
        Hub.morph(zone, html);      // seulement ce qui a changé : rien ne clignote (2e écran)
        zone.dataset.vu = vu;
      }
      contact(zone, true);
    } catch (e) { if (zone.isConnected) contact(zone, false); }
    clearTimeout(attente);
    enCours = false;
  }

  /* Recherche rapide → « Tout mettre à jour » (/panel#tout) : ouvre la question, rien ne part sans un oui. */
  function raccourciTout() {
    if (location.hash !== "#tout" || !$("#pn-cartes")) return;
    history.replaceState(history.state, "", location.pathname);
    const b = $("[data-pn-tout]");
    if (b) b.click(); else Encre.toast("Rien à installer pour l'instant.");
  }

  /* ------------------------------------------------------------ onglets de la fiche */
  function onglets() {
    const fiche = $(".pn-fiche");
    if (!fiche) return;
    const montrer = () => {
      const id = (location.hash || "#resume").slice(1);
      const existe = $(`.pn-panneau[data-panneau="${id}"]`, fiche) ? id : "resume";
      $$(".pn-panneau[data-panneau]", fiche).forEach((p) => { p.hidden = p.dataset.panneau !== existe; });
      if (existe === "parametres") parametresDuSite(fiche);
      $$("[data-pn-onglet]", fiche).forEach((a) => {
        const on = a.dataset.pnOnglet === existe;
        a.classList.toggle("on", on);
        if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
        if (on) a.scrollIntoView({ block: "nearest", inline: "nearest" });
      });
    };
    Hub.ecouter(window, "hashchange", montrer);
    montrer();
  }

  /* ------------------------------------------------------------ temps de réponse (fiche) */
  function reponse() {
    const el = $("[data-pn-reponse]");
    if (!el) return;
    el.innerHTML = `<div class="ligne mc-outils"><div class="seg" role="group" aria-label="Période"><button type="button" data-p="24h" class="on">24 heures</button><button type="button" data-p="30j">30 jours</button></div></div><div data-c></div>`;
    const charger = async (p) => {
      try {
        const d = await api("GET", `/api/panel/sites/${el.dataset.pnReponse}/reponse?p=${p}`);
        Hub.courbe($("[data-c]", el), { nom: "Temps de réponse", points: d.points, texte: (v) => `${Math.round(v)} ms`,
          repere: d.habituel ? { valeur: d.habituel, nom: "D'habitude" } : null });
      } catch (e) { $("[data-c]", el).innerHTML = `<p class="statut err">${Encre.esc(e.message)}</p>`; }
    };
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-p]");
      if (!b || b.classList.contains("on")) return;
      $$("[data-p]", el).forEach((x) => x.classList.toggle("on", x === b));
      charger(b.dataset.p);
    });
    charger("24h");
  }

  /* ------------------------------------------------------------ Paramètres du site (2.2) */
  /* Le même dessin que la page Paramètres du site (Commun, /commun/v1/rendu.js) : le hub lit et écrit
     les réglages dans le site, il n'en garde aucune copie. */
  let parametresCharges = false;
  function parametresDuSite(fiche) {
    const el = $("[data-pn-parametres]", fiche);
    if (!el || parametresCharges || !window.Commun) return;
    parametresCharges = true;
    Commun.parametres(el, Commun.sourceHub(fiche.dataset.site, el.dataset.lien || ""), { fiche: true });
  }

  /* ------------------------------------------------------------ clé de l'agent */
  function montrerCommande(commande, titre, genre) {
    const pc = genre === "logiciel";
    const f = Encre.feuille({ titre: Encre.esc(titre), large: true, html: pc ? `
      <div class="pn-commande">
        <p>À coller dans <b>PowerShell</b>, sur le PC. Montrée une seule fois. <button type="button" class="q" data-t="Coller la ligne" data-d="Ouvre PowerShell sur le PC (sans être administrateur), colle la ligne et appuie sur Entrée. L'agent est vérifié sur GitHub, se range à côté du logiciel, et le logiciel apparaît « Allumé » ici dès qu'il tourne." aria-label="Aide">?</button></p>
        <code data-cmd></code>
        <div class="bts"><button type="button" class="btn pri" data-copier>Copier</button></div>
      </div>` : `
      <div class="pn-commande">
        <p>À coller <b>en root dans le LXC du site</b>. Montrée une seule fois. <button type="button" class="q" data-t="Coller la commande" data-d="Dans Proxmox, ouvre le conteneur du site → Console, colle la commande et appuie sur Entrée. L'agent est vérifié sur GitHub, s'installe comme service, et apparaît « Connecté » ici en quelques secondes." aria-label="Aide">?</button></p>
        <code data-cmd></code>
        <div class="bts"><button type="button" class="btn pri" data-copier>Copier</button></div>
      </div>`, surFermer: () => Hub.recharger() });
    f.el.querySelector("[data-cmd]").textContent = commande;
    f.el.querySelector("[data-copier]").addEventListener("click", (e) => Encre.copier(commande, e.currentTarget));
  }

  /* ------------------------------------------------------------ branchements */
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pn-action]");
    if (b && !b.disabled) { ordonner(siteDe(b), b.dataset.pnAction, {}, b); return; }

    const mt = e.target.closest("[data-pn-maintenance]");
    if (mt) { maintenance(siteDe(mt), mt.dataset.pnMaintenance === "1", mt); return; }

    const s = e.target.closest("[data-pn-suivre]");
    if (s) { suivre(s.dataset.pnSuivre, "Avancement"); return; }

    const t = e.target.closest("[data-pn-tout]");
    if (t) {
      let n = -1;
      const contenu = await lireNotes(t, async () => {
        const l = (await api("GET", "/api/panel/tout")).sites;
        n = l.length;
        return l.map((x) => `<details class="cm-arrive"${l.length === 1 ? " open" : ""}><summary>${ic("sparkle", "s18")}<span>${Encre.esc(x.nom)}</span>${ic("chev", "s18")}</summary>${Commun.notes(x)}</details>`).join("");
      }, "Tout mettre à jour ?");
      if (contenu === null) return;
      if (n === 0) { Encre.toast("Rien à installer pour l'instant."); rafraichir(); return; }
      const ok = await Commun.lireAvant({ titre: "Tout mettre à jour ?", ok: "Tout mettre à jour", contenu,
        message: "Chaque site qui a du nouveau se met à jour. Ceux en maintenance sont sautés. Un site qui ne redémarre pas revient tout seul à sa version d'avant." });
      if (!ok) return;
      await Encre.occupe(t, async () => {
        try {
          const res = await api("POST", "/api/panel/tout", { action: t.dataset.pnTout });
          Encre.toast(res.message, { duree: 6000 });
          // Une pastille par site mis à jour (empilées en bas à gauche).
          if (window.Commun) (res.sites || []).forEach((x) => Commun.tache.suivre({ titre: `Mise à jour · ${x.nom}`,
            url: x.id === 0 ? "/api/maj" : `/api/panel/sites/${x.id}/maj`, petit: true }));
          rafraichir();
        } catch (err) { Encre.toastErr(err); }
      });
      return;
    }

    const m = e.target.closest("[data-pn-menu]");
    if (m) {
      const site = siteDe(m);
      const { site: id, agent, genre, maint, precedente, ajour } = site.dataset;
      const pas = site.querySelector("[data-pn-ordre]") || agent !== "connecte";
      const gere = agent === "connecte" || agent === "deconnecte";
      const el = [{ icone: "layers", texte: "Ouvrir la fiche", action: () => { Hub.aller(`/panel/sites/${id}`); } }];
      if (genre === "logiciel") {
        el.push({ icone: "sparkle", texte: "Quoi de neuf", action: () => { Hub.aller(`/panel/nouveautes?site=${id}`); } },
          { icone: "alert", texte: "Erreurs", action: () => { Hub.aller(`/panel/erreurs?site=${id}`); } });
      } else {
        el.push({ icone: "edit", texte: id === "0" ? "Changer le logo" : "Modifier, changer le logo", action: () => { Hub.aller(id === "0" ? "/parametres#logo" : `/admin/sites/${id}`); } });
        if (gere && id !== "0") el.push({ icone: "wrench", texte: maint === "1" ? "Terminer la maintenance" : "Mettre en maintenance…", action: () => maintenance(site, maint !== "1") });
        if (!pas) {
          el.push({ icone: "rotate", texte: "Redémarrer", action: () => ordonner(site, "redemarrer") });
          if (ajour === "1" && id !== "0") el.push({ icone: "download", texte: "Réinstaller cette version", action: () => ordonner(site, "mettre_a_jour") });
          if (precedente === "1") el.push({ icone: "undo", texte: "Revenir à la version précédente", action: () => ordonner(site, "revenir") });
        }
      }
      Encre.menu(m, el, { titre: site.dataset.nom });
      return;
    }

    const c = e.target.closest("[data-pn-cle]");
    if (c) {
      const site = siteDe(c);
      const revoquer = c.dataset.pnCle === "revoquer";
      const ok = await Encre.confirmer(revoquer
        ? "L'agent est refusé tout de suite, jusqu'à un nouveau branchement. Le site reste ouvert."
        : "L'ancien jeton est refusé tout de suite : il faudra recoller la nouvelle commande dans le LXC. Les personnes déjà connectées gardent l'accès.",
        { titre: revoquer ? `Révoquer l'agent de ${site.dataset.nom} ?` : "Régénérer la clé ?", ok: revoquer ? "Révoquer" : "Régénérer", danger: revoquer });
      if (!ok) return;
      await Encre.occupe(c, async () => {
        try {
          const res = await api("POST", `/api/panel/sites/${site.dataset.site}/agent/${c.dataset.pnCle}`);
          if (res.commande) montrerCommande(res.commande, res.genre === "logiciel" ? "Nouvelle ligne" : "Nouvelle commande", res.genre);
          else { Hub.apres(res.message); Hub.recharger(); }
        } catch (err) { Encre.toastErr(err); }
      });
    }
  });

  document.addEventListener("change", async (e) => {
    const option = e.target.closest("[data-pn-option]");
    if (option) {
      const voulu = option.checked;
      try { Encre.toast((await api("PUT", `/api/panel/sites/${siteDe(option).dataset.site}/${option.dataset.pnOption}`, { actif: voulu })).message); }
      catch (err) { option.checked = !voulu; Encre.toastErr(err); }
      return;
    }
  });

  document.addEventListener("submit", async (e) => {
    const f = e.target;
    if (f.id === "pn-brancher") {
      e.preventDefault();
      const site = siteDe(f);
      const err = f.querySelector(".hub-err");
      err.hidden = true;
      await Encre.occupe(e.submitter, async () => {
        try {
          const res = await api("POST", `/api/panel/sites/${site.dataset.site}/agent`,
            { dossier: f.dossier.value.trim(), branche: f.branche.value.trim(), instance: f.instance.value.trim() });
          montrerCommande(res.commande, `Brancher ${site.dataset.nom}`, res.genre);
        } catch (x) { err.textContent = x.message; err.hidden = false; }
      });
    } else if (f.id === "pn-reglages") {
      e.preventDefault();
      const err = f.querySelector(".hub-err");
      err.hidden = true;
      await Encre.occupe(e.submitter, async () => {
        try {
          const res = await api("PUT", "/api/panel/reglages", { branche: f.branche.value.trim() });
          Encre.toast(res.message);
        } catch (x) { err.textContent = x.message; err.hidden = false; }
      });
    }
  });

  Hub.pret(() => {
    parametresCharges = false;
    enCours = false;
    rates = 0;
    derniere = Date.now();
    onglets();
    reponse();
    Hub.ecouter(window, "hashchange", raccourciTout);
    setTimeout(raccourciTout);
    if ($("[data-pn-rafraichir]")) {
      Hub.chaque(5000, rafraichir);
      Hub.ecouter(document, "visibilitychange", () => { if (!document.hidden) rafraichir(); });
    }
  });
})();
