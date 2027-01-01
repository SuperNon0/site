/* Module Demandes (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre } = Hub;

  /* ------------------------------------------------------------ demandes */
  function demandes() {
    const liste = $("#liste-demandes");
    if (!liste) return;
    const vide = $("#demandes-vide");
    const puces = $$("[data-filtre]");
    let courant = "en_attente";
    const appliquer = () => {
      let n = 0;
      $$(".hub-demande", liste).forEach((li) => { const ok = li.dataset.statut === courant; li.hidden = !ok; if (ok) n++; });
      liste.hidden = n === 0;
      vide.hidden = n > 0;
      puces.forEach((p) => p.classList.toggle("on", p.dataset.filtre === courant));
    };
    puces.forEach((p) => p.addEventListener("click", () => { courant = p.dataset.filtre; appliquer(); }));
    appliquer();

    /* Les sites à partager : rien n'est coché d'avance (un site est à Noë seul tant qu'il ne le partage pas). */
    let sites = [];
    try { sites = JSON.parse($("#demandes-sites")?.textContent || "[]"); } catch (e) { /* rien */ }
    const choisirSites = (li, { titre, ok, envoyer }) => {
      const deja = new Set(JSON.parse(li.dataset.sites || "[]"));
      const f = Encre.feuille({ titre: Encre.esc(titre), html: `
        <p class="lbl">Sites à partager</p>
        <div>${sites.map((s) => `<label class="reg-l"><span class="tx"><b>${Encre.esc(s.nom)}</b></span>
          <input type="checkbox" class="sw" value="${s.id}"${deja.has(s.id) ? " checked" : ""}></label>`).join("") || "<p class='muted'>Aucun site à partager.</p>"}</div>
        <div class="conf"><div class="bts"><button type="button" class="btn" data-fermer>Annuler</button>
        <button type="button" class="btn pri" data-ok>${Encre.esc(ok)}</button></div></div>` });
      f.el.querySelector("[data-ok]").addEventListener("click", (ev) => Encre.occupe(ev.currentTarget, () => envoyer(Hub.cochees(f.el))));
    };
    const sitesSeuls = (li) => choisirSites(li, { titre: `Sites de ${li.dataset.nom}`, ok: "Enregistrer", envoyer: async (ids) => {
      try { apres((await api("PUT", `/api/demandes/${li.dataset.id}/sites`, { sites: ids })).message); Hub.recharger(); }
      catch (err) { Encre.toastErr(err); }
    } });
    $$("[data-choisir-sites]").forEach((b) => b.addEventListener("click", () =>
      sitesSeuls($(`.hub-demande[data-id="${b.dataset.choisirSites}"]`, liste))));

    const agir = async (li, action, bouton, corps) => {
      const id = li.dataset.id, nom = li.dataset.nom;
      if (action === "accepter" && !corps) {
        choisirSites(li, { titre: `Accepter ${nom}`, ok: "Accepter", envoyer: (ids) => agir(li, action, null, { sites: ids }) });
        return;
      }
      if (action === "refuser" && !(await Encre.confirmer(`${nom} verra « Accès refusé » et ne pourra pas redemander.`,
        { ok: "Refuser", danger: true, titre: "Refuser la demande ?" }))) return;
      if (action === "oublier" && !(await Encre.confirmer(`La demande de ${nom} est effacée : la personne pourra en refaire une.`,
        { ok: "Effacer", danger: true, titre: "Effacer la demande ?" }))) return;
      const faire = async () => {
        try {
          const r = await api("POST", `/api/demandes/${id}/${action}`, corps);
          if (r.lien && /pas parti/.test(r.message)) {
            await Encre.Couches.fermerTout();
            const f = Encre.feuille({ titre: "Invitation à envoyer toi-même", html:
              `<p class="access-text"></p><p class="petit" style="margin:10px 0">Envoie-lui ce lien (valable une fois) :</p>
               <div class="copie"><code></code><button type="button" class="btn sm" data-c>${Encre.ic("copy", "s16")}Copier</button></div>`,
              surFermer: () => Hub.recharger() });
            f.corps.querySelector(".access-text").textContent = r.message.split(" Envoie-lui")[0];
            f.corps.querySelector(".copie code").textContent = r.lien;
            f.corps.querySelector("[data-c]").addEventListener("click", (ev) => Encre.copier(r.lien, ev.currentTarget));
            return;
          }
          apres(r.message);
          Hub.recharger();
        } catch (err) { Encre.toastErr(err); }
      };
      if (bouton) Encre.occupe(bouton, faire); else await faire();
    };

    $$("[data-action]", liste).forEach((b) => b.addEventListener("click", () => agir(b.closest(".hub-demande"), b.dataset.action, b)));
    $$("[data-menu-demande]", liste).forEach((b) => b.addEventListener("click", () => {
      const li = b.closest(".hub-demande");
      const st = li.dataset.statut;
      const items = [];
      // Avant son compte : gardés avec la demande. Ensuite, ses sites se changent dans Personnes.
      if (st === "acceptee" || (st === "inscrite" && !li.dataset.sites)) items.push({ icone: "layers", texte: "Choisir ses sites", action: () => sitesSeuls(li) });
      else if (st === "inscrite") items.push({ icone: "layers", texte: "Ses sites, dans Personnes", action: () => Hub.aller("/panel/acces") });
      if (st === "acceptee") items.push({ icone: "mail", texte: "Renvoyer l'invitation", action: () => agir(li, "renvoyer") });
      if (st === "acceptee") items.push({ icone: "x", texte: "Annuler et refuser", danger: true, action: () => agir(li, "refuser") });
      if (st === "refusee") items.push({ icone: "check", texte: "Accepter quand même", action: () => agir(li, "accepter") });
      if (items.length) items.push(null);
      items.push({ icone: "trash", texte: "Effacer la demande", danger: true, action: () => agir(li, "oublier") });
      Encre.menu(b, items, { titre: li.dataset.nom });
    }));
  }

  Hub.pret(() => { demandes(); });
})();
