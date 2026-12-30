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

  /* ------------------------------------------------------------ suivre un ordre en direct */
  function suivre(id, titre) {
    const f = Encre.feuille({ titre: Encre.esc(titre || "Avancement"), large: true,
      html: `<p class="statut" data-etat>En attente de l'agent…</p><pre class="maj-journal" data-journal></pre><div data-res></div>` });
    let fini = false;
    const tour = async () => {
      if (f.ferme || fini) return;
      try {
        const { ordre: o } = await api("GET", `/api/panel/ordres/${id}`);
        const j = f.el.querySelector("[data-journal]");
        const bas = j.scrollTop + j.clientHeight >= j.scrollHeight - 8;
        j.textContent = o.journal || "";
        if (bas) j.scrollTop = j.scrollHeight;
        const e = f.el.querySelector("[data-etat]");
        e.className = "statut" + (o.etat === "fini" ? " ok" : o.etat === "echec" ? " err" : "");
        e.textContent = { attente: "En attente de l'agent…", envoye: "Reçu par l'agent…", en_cours: "En cours…",
          fini: "Terminé.", echec: "Échec : " + (o.message || "voir le déroulé") }[o.etat] || o.etat;
        if (o.etat === "fini" || o.etat === "echec") {
          fini = true;
          if (o.action === "journal_service" && o.resultat && o.resultat.journal) j.textContent = o.resultat.journal;
          rafraichir();
          return;
        }
      } catch (err) { /* réseau : on réessaie */ }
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
      let contenu = "";
      await Encre.occupe(btn, async () => {
        try { const e = await api("GET", `/api/panel/sites/${site.dataset.site}/maj`); if (e.dispo && e.dispo.etat === "nouveau") contenu = Commun.notes(e.dispo); } catch (e) { /* la demande de confirmation suffit */ }
      });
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
  async function maintenance(site, case_) {
    const nom = site.dataset.nom;
    if (!case_.checked) {
      try {
        await api("PUT", `/api/panel/sites/${site.dataset.site}/maintenance`, { actif: false });
        Encre.toast(`${nom} : maintenance finie`);
      } catch (e) { case_.checked = true; Encre.toastErr(e); }
      rafraichir();
      return;
    }
    case_.checked = false;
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
  let enCours = false;
  async function rafraichir() {
    const zone = $("[data-pn-rafraichir]");
    if (!zone || enCours || document.hidden || Encre.Couches.ouvertes) return;
    enCours = true;
    try {
      const { html, pareil, vu } = await api("GET", `${zone.dataset.pnRafraichir}?vu=${zone.dataset.vu || ""}`);
      if (zone.isConnected && !pareil && !Encre.Couches.ouvertes) {
        Hub.morph(zone, html);      // seulement ce qui a changé : rien ne clignote (2e écran)
        zone.dataset.vu = vu;
      }
    } catch (e) { /* hors ligne un instant : on réessaie au tour suivant */ }
    enCours = false;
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
        a.setAttribute("aria-selected", on ? "true" : "false");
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

    const s = e.target.closest("[data-pn-suivre]");
    if (s) { suivre(s.dataset.pnSuivre, "Avancement"); return; }

    const t = e.target.closest("[data-pn-tout]");
    if (t) {
      let contenu = "";
      await Encre.occupe(t, async () => {
        try {
          const l = (await api("GET", "/api/panel/tout")).sites;
          contenu = l.map((x) => `<details class="cm-arrive"${l.length === 1 ? " open" : ""}><summary>${ic("sparkle", "s18")}<span>${Encre.esc(x.nom)}</span>${ic("chev", "s18")}</summary>${Commun.notes(x)}</details>`).join("");
        } catch (err) { /* la demande de confirmation suffit */ }
      });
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
      const pas = site.querySelector("[data-pn-ordre]") || site.dataset.agent !== "connecte";
      const el = [
        { icone: "layers", texte: "Ouvrir la fiche", action: () => { Hub.aller(`/panel/sites/${site.dataset.site}`); } },
        { icone: "palette", texte: "Changer le logo",
          action: () => { Hub.aller(site.dataset.site === "0" ? "/parametres#logo" : `/admin/sites/${site.dataset.site}`); } },
      ];
      if (!pas) {
        el.push({ icone: "rotate", texte: "Redémarrer", action: () => ordonner(site, "redemarrer") });
        if (site.dataset.precedente === "1") el.push({ icone: "undo", texte: "Revenir à la version précédente", action: () => ordonner(site, "revenir") });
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
    const mt = e.target.closest("[data-pn-maintenance]");
    if (mt) { maintenance(siteDe(mt), mt); return; }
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
    onglets();
    reponse();
    if ($("[data-pn-rafraichir]")) {
      Hub.chaque(5000, rafraichir);
      Hub.ecouter(document, "visibilitychange", () => { if (!document.hidden) rafraichir(); });
    }
  });
})();
