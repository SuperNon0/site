/* panel.js : tableau de bord et fiche d'un site (module panel). Se sert de Hub (hub.js) et d'Encre. */
(() => {
  "use strict";
  const { api, $, $$ } = window.Hub;
  const LOURDES = {
    mettre_a_jour: { t: "Mettre à jour", d: "Sauvegarde d'abord, puis le nouveau code de GitHub. Si le site ne redémarre pas en 2 minutes, il revient tout seul à la version d'avant, avec ses données." },
    revenir: { t: "Revenir à la version précédente", d: "Remet le code d'avant la dernière mise à jour (une sauvegarde est faite d'abord)." },
    redemarrer: { t: "Redémarrer", d: "Le site est coupé quelques secondes." },
    sauvegarder: null,
    chercher_maj: null,
    journal_service: null,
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
    if (info && !(await Encre.confirmer(info.d, { titre: `${info.t} : ${nom}`, ok: info.t }))) return;
    await Encre.occupe(btn, async () => {
      try {
        const r = await api("POST", `/api/panel/sites/${site.dataset.site}/ordres`, { action, params });
        if ((action === "mettre_a_jour" || action === "revenir") && window.Commun) {
          // La même fenêtre que sur le site lui-même : réductible en pastille, page rechargée à la fin.
          Commun.tache.suivre({ titre: `${action === "revenir" ? "Retour" : "Mise à jour"} · ${nom}`, url: `/api/panel/sites/${site.dataset.site}/maj` });
          rafraichir();
          return;
        }
        const titres = { sauvegarder: "Sauvegarde", chercher_maj: "Recherche sur GitHub", journal_service: "Journal du service",
          restaurer: "Restauration" };
        suivre(r.ordre, `${(info && info.t) || titres[action] || action} · ${nom}`);
        rafraichir();
      } catch (e) { Encre.toastErr(e); }
    });
  }

  /* Supprimer une sauvegarde : rapide, pas de fenêtre de suivi ; la ligne disparaît quand l'agent a fini. */
  async function supprimerSauvegarde(site, btn) {
    const retirer = () => { const li = btn.closest(".li"); if (li) li.remove(); };
    await Encre.occupe(btn, async () => {
      try {
        const r = await api("POST", `/api/panel/sites/${site.dataset.site}/ordres`,
          { action: "supprimer_sauvegarde", params: { id: btn.dataset.pnSupprimer } });
        for (let i = 0; i < 40; i++) {
          await new Promise((ok) => setTimeout(ok, 1500));
          const { ordre: o } = await api("GET", `/api/panel/ordres/${r.ordre}`);
          if (o.etat === "fini") { Encre.toast("Sauvegarde supprimée."); retirer(); break; }
          if (o.etat === "echec") {
            if (/introuvable/.test(o.message || "")) { Encre.toast("Cette sauvegarde n'existait déjà plus."); retirer(); }
            else Encre.toastErr(o.message || "La suppression n'a pas marché.");
            break;
          }
        }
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
        <label class="lbl" for="pn-m-msg">Message affiché sur le site</label>
        <input class="input" id="pn-m-msg" maxlength="200" placeholder="Le site est en maintenance : il revient très vite.">
        <span class="lbl">Fin automatique</span>
        <div class="seg" role="group" aria-label="Durée">
          <button type="button" data-min="30">30 min</button><button type="button" data-min="60" class="on">1 h</button>
          <button type="button" data-min="240">4 h</button><button type="button" data-min="0">Jamais</button></div>
        <p class="muted petit">Pendant la maintenance : bandeau sur le site, aucune alerte de panne, et « Tout mettre à jour » le saute.</p>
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
  // Chaque zone [data-pn-rafraichir] (résumé, liste des sauvegardes, cartes) est redessinée par le hub.
  async function rafraichir() {
    const zones = $$("[data-pn-rafraichir]");
    if (!zones.length || enCours || document.hidden || Encre.Couches.ouvertes) return;
    enCours = true;
    await Promise.all(zones.map(async (zone) => {
      try {
        const { html } = await api("GET", zone.dataset.pnRafraichir);
        if (html !== zone.dataset.dernier && !Encre.Couches.ouvertes) {
          zone.innerHTML = html;
          zone.dataset.dernier = html;
        }
      } catch (e) { /* hors ligne un instant : on réessaie au tour suivant */ }
    }));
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
    addEventListener("hashchange", montrer);
    montrer();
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
        <p>Sur le PC, ouvre <b>PowerShell</b> (sans être administrateur), colle cette ligne et appuie sur Entrée. Elle n'est montrée qu'une fois.</p>
        <code data-cmd></code>
        <div class="bts"><button type="button" class="btn pri" data-copier>Copier</button></div>
        <p class="muted petit">L'agent est vérifié sur GitHub, se range à côté du logiciel et le logiciel apparaît « Allumé » ici dès qu'il tourne.</p>
      </div>` : `
      <div class="pn-commande">
        <p>Colle cette commande <b>en root dans le LXC du site</b> (Proxmox → le conteneur → Console). Elle n'est montrée qu'une fois.</p>
        <code data-cmd></code>
        <div class="bts"><button type="button" class="btn pri" data-copier>Copier</button></div>
        <p class="muted petit">L'agent vérifie le programme sur GitHub, s'installe comme service et apparaît « Connecté » ici en quelques secondes.</p>
      </div>`, surFermer: () => location.reload() });
    f.el.querySelector("[data-cmd]").textContent = commande;
    f.el.querySelector("[data-copier]").addEventListener("click", (e) => Encre.copier(commande, e.currentTarget));
  }

  /* ------------------------------------------------------------ branchements */
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pn-action]");
    if (b && !b.disabled) { ordonner(siteDe(b), b.dataset.pnAction, {}, b); return; }

    const s = e.target.closest("[data-pn-suivre]");
    if (s) { suivre(s.dataset.pnSuivre, "Avancement"); return; }

    const r = e.target.closest("[data-pn-restaurer]");
    if (r && !r.disabled) {
      const site = siteDe(r);
      const ok = await Encre.confirmer(`Les données de ${site.dataset.nom} reviennent à celles du ${r.dataset.quand}. L'état actuel est sauvegardé d'abord ; si le site ne repart pas, il est remis tel quel.`,
        { titre: "Restaurer cette sauvegarde ?", ok: "Restaurer", danger: true });
      if (ok) ordonner(site, "restaurer", { id: r.dataset.pnRestaurer }, r);
      return;
    }

    const sup = e.target.closest("[data-pn-supprimer]");
    if (sup && !sup.disabled) {
      const site = siteDe(sup);
      const ok = await Encre.confirmer(`La sauvegarde du ${sup.dataset.quand} de ${site.dataset.nom} est effacée pour de bon : elle ne pourra plus être restaurée.`,
        { titre: "Supprimer cette sauvegarde ?", ok: "Supprimer", danger: true });
      if (ok) supprimerSauvegarde(site, sup);
      return;
    }

    const t = e.target.closest("[data-pn-tout]");
    if (t) {
      const maj = t.dataset.pnTout === "mettre_a_jour";
      const ok = await Encre.confirmer(maj
        ? "Chaque site connecté se met à jour, l'un après l'autre côté agent. Ceux en maintenance sont sautés. Un site qui ne redémarre pas revient tout seul à sa version d'avant."
        : "Chaque site connecté fait une sauvegarde maintenant.",
        { titre: maj ? "Tout mettre à jour ?" : "Tout sauvegarder ?", ok: maj ? "Tout mettre à jour" : "Tout sauvegarder" });
      if (!ok) return;
      await Encre.occupe(t, async () => {
        try {
          const res = await api("POST", "/api/panel/tout", { action: t.dataset.pnTout });
          Encre.toast(res.message, { duree: 6000 });
          // Une pastille par site mis à jour (empilées en bas à gauche).
          if (maj && window.Commun) (res.sites || []).forEach((x) => Commun.tache.suivre({ titre: `Mise à jour · ${x.nom}`,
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
        { icone: "layers", texte: "Ouvrir la fiche", action: () => { location.href = `/panel/sites/${site.dataset.site}`; } },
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
        ? "L'agent est refusé tout de suite et le site refuse toute connexion jusqu'à un nouveau branchement."
        : "L'ancien jeton est refusé tout de suite : il faudra recoller la nouvelle commande dans le LXC. Les personnes déjà connectées gardent l'accès.",
        { titre: revoquer ? `Révoquer l'agent de ${site.dataset.nom} ?` : "Régénérer la clé ?", ok: revoquer ? "Révoquer" : "Régénérer", danger: revoquer });
      if (!ok) return;
      await Encre.occupe(c, async () => {
        try {
          const res = await api("POST", `/api/panel/sites/${site.dataset.site}/agent/${c.dataset.pnCle}`);
          if (res.commande) montrerCommande(res.commande, res.genre === "logiciel" ? "Nouvelle ligne" : "Nouvelle commande", res.genre);
          else { Hub.apres(res.message); location.reload(); }
        } catch (err) { Encre.toastErr(err); }
      });
    }
  });

  /* Après un changement de module : l'onglet Paramètres se redessine (le site a reçu son site.json). */
  function recharger(site) {
    if (!parametresCharges) return;
    parametresCharges = false;
    setTimeout(() => { if (location.hash === "#parametres") parametresDuSite(site); }, 6000);
  }

  // « Qui utilise ce site » (module Identité, 1.3 bis).
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pn-identite] [data-v]");
    if (!b || b.classList.contains("on")) return;
    const seg = b.closest("[data-pn-identite]"), site = siteDe(seg);
    const avant = $(".on", seg);
    $$("[data-v]", seg).forEach((x) => x.classList.toggle("on", x === b));
    try {
      await api("PUT", `/api/panel/sites/${site.dataset.site}/modules/identite`, { actif: true, options: { mode: b.dataset.v } });
      Encre.toast(b.dataset.v === "seul" ? "Moi seul : le site ne lit plus qui est connecté" : "Plusieurs personnes : chacun a ses données");
      recharger(site);
    } catch (err) {
      $$("[data-v]", seg).forEach((x) => x.classList.toggle("on", x === avant));
      Encre.toastErr(err);
    }
  });

  document.addEventListener("change", async (e) => {
    const mt = e.target.closest("[data-pn-maintenance]");
    if (mt) { maintenance(siteDe(mt), mt); return; }
    const mo = e.target.closest("[data-pn-module]");
    if (mo) {
      const site = siteDe(mo);
      try {
        await api("PUT", `/api/panel/sites/${site.dataset.site}/modules/${mo.dataset.pnModule}`, { actif: mo.checked });
        Encre.toast(mo.checked ? "Module allumé" : "Module coupé");
        recharger(site);
      } catch (err) { mo.checked = !mo.checked; Encre.toastErr(err); }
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
          const res = await api("PUT", "/api/panel/reglages", { branche: f.branche.value.trim(), garder: Number(f.garder.value) });
          Encre.toast(res.message);
        } catch (x) { err.textContent = x.message; err.hidden = false; }
      });
    }
  });

  Hub.pret(() => {
    onglets();
    if ($("[data-pn-rafraichir]")) {
      setInterval(rafraichir, 5000);
      document.addEventListener("visibilitychange", () => { if (!document.hidden) rafraichir(); });
    }
  });
})();
