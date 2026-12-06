/* site.js : les comportements propres à CE site, au-dessus d'encre.js (Encre) et commun.js (Site.api).
   Jamais d'alert(), confirm() ni prompt() : Encre.toast, Encre.confirmer, Encre.demander. */
(() => {
  "use strict";
  document.addEventListener("DOMContentLoaded", () => {
    if (!window.Encre) return;
    // Recherche rapide (Ctrl K) : ajoute ici les pages et actions du site.
    Encre.recherche.raccourcis = [
      { titre: "Accueil", icone: "home", href: "/" },
      { titre: "Paramètres", sous: "Tous les réglages", icone: "gear", href: "/parametres" },
      { titre: "Apparence", sous: "Couleur, thème", icone: "palette", mots: "couleur theme sombre clair", href: "/parametres#apparence" },
      { titre: "Ajouter à l'écran d'accueil", icone: "download", mots: "installer appli pwa", href: "/parametres#installer" },
    ];
    Encre.$$(".anim").forEach((el) => Encre.animerEntree(el));
  });
})();
