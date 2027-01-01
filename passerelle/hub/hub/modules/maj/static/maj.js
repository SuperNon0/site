/* Module Mise à jour du hub : la section Paramètres → Mise à jour de la Passerelle est dessinée par la
   section commune (Commun.maj), la même que sur chaque site et dans le panel ; la fenêtre d'avancement
   (Commun.tache) se réduit en pastille en bas à gauche et recharge la page à la fin. */
(() => {
  "use strict";
  const { $, api } = Hub;
  Hub.pret(() => {
    const zone = $("[data-cm-maj]");
    if (!zone || !window.Commun) return;
    Commun.maj(zone, {
      lire: "/api/maj",
      nom: "Passerelle",
      chercher: true,
      agir: (action) => api("POST", { revenir: "/api/maj/revenir", chercher_maj: "/api/maj/verifier" }[action] || "/api/maj/lancer"),
    });
  });
})();
