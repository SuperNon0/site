/* « Connecter Multi-outils » (Paramètres → Multi-outils) : le logiciel du PC rejoint le panel. La création d'un site,
   elle, est dans modules/sites/static/sites.js (même page que « Modifier »). */
Hub.pret(() => {
  const form = Hub.$("#form-logiciel");
  if (!form) return;
  if (Encre.saisie) Encre.saisie.suivre(form);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const corps = { genre: "logiciel" };
    ["nom", "icone", "dossier_pc", "nouveautes", "depot"].forEach((n) => { corps[n] = form.elements[n].value; });
    corps.logo = JSON.parse(form.elements.logo.value || "{}");
    Encre.occupe(Hub.$("button[type=submit]", form), async () => {
      try {
        const r = await Hub.api("POST", "/api/panel/nouveau", corps);
        Hub.erreurs(form);
        Hub.resultat(form, r);
      } catch (err) {
        Hub.erreurs(form, err.data?.erreurs);
        Encre.toastErr(err);
      }
    });
  });
});
