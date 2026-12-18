/* Personnes (module acces) : cocher les sites qu'une personne peut ouvrir, bloquer ou débloquer.
   Même chose depuis la fiche d'un site (onglet Accès) : « Moi seul » ou « Moi et ces personnes ». */
Hub.pret(() => {
  const { api, apres, $, $$ } = Hub;
  const esc = (t) => Encre.esc(String(t));

  /* ---------------------------------------------------------------- page Personnes */
  if (document.body.dataset.page === "acces") {
    let d = { sites: [], noms: [], toutLeMonde: [] };
    try { d = JSON.parse($("#ac-donnees")?.textContent || "{}"); } catch (e) { /* rien */ }
    document.addEventListener("click", async (e) => {
      const carte = e.target.closest(".ac-p");
      if (!carte) return;
      if (e.target.closest("[data-ac-sites]")) {
        const a = new Set(JSON.parse(carte.dataset.sites || "[]"));
        const lignes = d.sites.map((id, i) => `<label class="reg-l"><span class="tx"><b>${esc(d.noms[i])}</b></span>
          <input type="checkbox" class="sw" value="${id}"${a.has(id) ? " checked" : ""}></label>`).join("");
        const f = Encre.feuille({ titre: `Sites de ${esc(carte.dataset.nom)}`, html: `
          <div class="ac-feuille">${lignes || "<p class='muted'>Aucun site protégé.</p>"}</div>
          <div class="conf"><div class="bts"><button type="button" class="btn" data-fermer>Annuler</button>
          <button type="button" class="btn pri" data-ok>Enregistrer</button></div></div>` });
        f.el.querySelector("[data-ok]").addEventListener("click", (ev) => Encre.occupe(ev.currentTarget, async () => {
          const sites = $$("input[type=checkbox]", f.el).filter((x) => x.checked).map((x) => Number(x.value));
          try {
            const r = await api("PUT", `/api/panel/acces/personnes/${carte.dataset.pk}`, { sites });
            apres(r.message); location.reload();
          } catch (x) { Encre.toastErr(x); }
        }));
        return;
      }
      const b = e.target.closest("[data-ac-bloquer]");
      if (b) {
        const bloquer = b.dataset.acBloquer === "non";
        if (bloquer && !(await Encre.confirmer(`${carte.dataset.nom} ne pourra plus entrer nulle part, tout de suite.`,
          { titre: "Bloquer ?", ok: "Bloquer", danger: true }))) return;
        try {
          const r = await api("POST", `/api/membres/${carte.dataset.pk}/actif`, { actif: !bloquer });
          apres(r.message || (bloquer ? "Bloqué." : "Débloqué.")); location.reload();
        } catch (x) { Encre.toastErr(x); }
      }
    });
  }

  /* ---------------------------------------------------------------- fiche d'un site, onglet Accès */
  const zone = $("[data-ac-site]");
  if (zone) {
    const liste = $(".ac-personnes", zone);
    const montrer = () => { liste.hidden = !$("[data-ac-mode=personnes]", zone).classList.contains("on"); };
    const enregistrer = async () => {
      const personnes = $("[data-ac-mode=personnes]", zone).classList.contains("on")
        ? $$("input[type=checkbox]", liste).filter((x) => x.checked).map((x) => Number(x.value)) : [];
      try { Encre.toast((await api("PUT", `/api/panel/acces/sites/${zone.dataset.acSite}`, { personnes })).message); }
      catch (x) { Encre.toastErr(x); }
    };
    zone.addEventListener("click", (e) => {
      const m = e.target.closest("[data-ac-mode]");
      if (!m || m.classList.contains("on")) return;
      $$("[data-ac-mode]", zone).forEach((x) => x.classList.toggle("on", x === m));
      montrer();
      if (m.dataset.acMode === "seul" || $$("input:checked", liste).length) enregistrer();
      else Encre.toast("Coche les personnes qui peuvent l'ouvrir");
    });
    liste.addEventListener("change", enregistrer);
    montrer();
    // Les personnes viennent d'Authentik : chargées à part, pour que la fiche s'ouvre tout de suite.
    api("GET", "/api/panel/acces").then((d) => {
      const site = (d.sites || []).find((x) => String(x.id) === zone.dataset.acSite) || { invites: [] };
      const coches = new Set(site.invites);
      const gens = (d.personnes || []).filter((p) => !p.admin && p.actif);
      liste.innerHTML = gens.length ? gens.map((p) => `<label class="reg-l"><span class="hub-av" aria-hidden="true">${esc(p.nom.slice(0, 1).toUpperCase())}</span>
        <span class="tx"><b>${esc(p.nom)}</b><span>${esc(p.email)}</span></span><input type="checkbox" class="sw" value="${p.pk}"${coches.has(p.pk) ? " checked" : ""}></label>`).join("")
        : `<p class="muted petit">Personne d'autre n'a encore de compte. Une personne qui s'inscrit (page Demandes) apparaît ici.</p>`;
    }).catch((x) => { liste.innerHTML = `<p class="muted petit">${esc(x.message)}</p>`; });
  }
});
