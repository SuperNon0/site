/* Module Connexions (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre } = Hub;

  /* ------------------------------------------------------------ réglages : connexions */
  /* Tout formulaire [data-form-reglages] (Connexions, et BotPanel dans Notifications) envoie ses champs
     à /api/reglages. Hub.formReglages(form, apres) le branche (aussi dans une fenêtre ouverte plus tard). */
  function brancher(form, apres) {
    if (!form || form.dataset.branche) return;
    form.dataset.branche = "1";
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const bouton = form.querySelector('button[type="submit"]');
      const corps = {};
      $$("input", form).forEach((i) => { corps[i.name] = i.value; });
      $$(".hub-err", form).forEach((p) => { p.hidden = true; p.textContent = ""; });
      bouton.disabled = true;
      try {
        const r = await api("POST", "/api/reglages", corps);
        $$('input[type="password"]', form).forEach((i) => {
          if (i.value) { i.placeholder = i.value === "-" ? "pas encore rempli" : "déjà rempli : laisse vide pour garder"; }
          i.value = "";
        });
        Encre.toast(r.message);
        if (apres) apres(r);
      } catch (err) {
        const erreurs = (err.data && err.data.erreurs) || {};
        Object.entries(erreurs).forEach(([cle, texte]) => {
          const p = $('[data-champ="' + cle + '"] .hub-err', form);
          if (p) { p.textContent = texte; p.hidden = false; }
        });
        Encre.toastErr(err);
      } finally { bouton.disabled = false; }
    });
  }
  Hub.formReglages = brancher;
  function formulaireReglages() { $$("[data-form-reglages]").forEach((f) => brancher(f)); }

  Hub.pret(() => { formulaireReglages(); });
})();

/* Paramètres → Avancé : « Réappliquer » toute la configuration d'Authentik (sans mise à jour). */
Hub.pret(() => {
  const b = Hub.$("[data-ak-reappliquer]");
  if (!b) return;
  b.addEventListener("click", () => Encre.occupe(b, async () => {
    try { Encre.toast((await Hub.api("POST", "/api/reglages/authentik")).message); } catch (e) { Encre.toastErr(e); }
  }));
});
