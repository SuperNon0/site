/* Module Membres (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre } = Hub;

  /* ------------------------------------------------------------ membres */
  function membres() {
    filtre($("#filtre-membres"), $$(".hub-membre"), "cherche");
    $$("[data-menu-membre]").forEach((b) => b.addEventListener("click", () => {
      const li = b.closest(".hub-membre");
      const actif = b.dataset.actif === "oui";
      const nom = li.dataset.nom;
      const changer = async (valeur) => {
        if (!valeur && !(await Encre.confirmer(`${nom} ne pourra plus entrer sur aucun site, tout de suite. Tu pourras le débloquer plus tard.`,
          { ok: "Bloquer", danger: true, titre: "Bloquer ce membre ?" }))) return;
        try { const r = await api("POST", `/api/membres/${li.dataset.pk}/actif`, { actif: valeur }); apres(r.message); location.reload(); }
        catch (err) { Encre.toastErr(err); }
      };
      Encre.menu(b, [actif
        ? { icone: "lock", texte: "Bloquer", danger: true, action: () => changer(false) }
        : { icone: "check", texte: "Débloquer", action: () => changer(true) }], { titre: nom });
    }));
  }

  Hub.pret(() => { membres(); });
})();
