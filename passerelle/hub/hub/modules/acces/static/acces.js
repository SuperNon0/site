/* Page Accès (module acces) : qui ouvre chaque site, membres des groupes, nouveau groupe. */
Hub.pret(() => {
  if (document.body.dataset.page !== "acces") return;
  const { api, apres, $, $$ } = Hub;
  const groupesCoches = (carte) => $$("[data-ac-g].on", carte).map((x) => x.dataset.acG);
  const site = (carte, mode, groupes) => api("PUT", `/api/panel/acces/sites/${carte.dataset.acSite}`, { mode, groupes });
  const membre = (d, personne, dans) => api("POST", `/api/panel/acces/groupes/${d.dataset.acGroupe}/membres`, { personne, dans });

  document.addEventListener("click", async (e) => {
    const m = e.target.closest("[data-ac-mode]");
    const g = e.target.closest("[data-ac-g]");
    const neuf = e.target.closest("[data-ac-groupe-neuf]");
    const ret = e.target.closest("[data-ac-retirer]");
    const aj = e.target.closest("[data-ac-ajouter]");
    if (!(m || g || neuf || ret || aj)) return;
    try {
      let r = null;
      if (m) {
        if (m.classList.contains("on")) return;
        const carte = m.closest("[data-ac-site]");
        const mode = m.dataset.acMode;
        $$("[data-ac-mode]", carte).forEach((x) => x.classList.toggle("on", x === m));
        $(".ac-groupes", carte).hidden = mode !== "groupes";
        if (mode === "groupes" && !groupesCoches(carte).length) { Encre.toast("Coche les groupes qui peuvent l'ouvrir"); return; }
        r = await site(carte, mode, mode === "groupes" ? groupesCoches(carte) : []);
      } else if (g) {
        const carte = g.closest("[data-ac-site]");
        g.classList.toggle("on");
        if (!groupesCoches(carte).length) { Encre.toast("Coche au moins un groupe, ou choisis « Tout le monde »"); return; }
        r = await site(carte, "groupes", groupesCoches(carte));
      } else if (neuf) {
        const nom = await Encre.demander("Nouveau groupe", { label: "Nom du groupe", placeholder: "Ex. : famille", ok: "Créer" });
        if (!nom) return;
        r = await api("POST", "/api/panel/acces/groupes", { nom });
      } else if (ret) {
        const d = ret.closest("[data-ac-groupe]");
        if (!(await Encre.confirmer(`Retirer ${ret.dataset.qui} du groupe « ${d.dataset.nom} » ?`, { ok: "Retirer", danger: true }))) return;
        r = await membre(d, Number(ret.dataset.acRetirer), false);
      } else if (aj) {
        const d = aj.closest("[data-ac-groupe]");
        r = await membre(d, Number($("[data-ac-choix]", d).value), true);
      }
      if (r) { apres(r.message); location.reload(); }
    } catch (x) { Encre.toastErr(x); setTimeout(() => location.reload(), 1800); }
  });
});
