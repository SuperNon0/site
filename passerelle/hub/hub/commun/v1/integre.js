/* =========================================================================
   Interface commune v1 — mode intégré, lu dans l'en-tête avant l'affichage (après tete.js dans commun.js ;
   le hub le charge seul : /commun/v1/integre.js). Le reste du contrat « hôte » est dans rendu.js.
   ========================================================================= */
(function () {
  "use strict";
  // Mode intégré (contrat « hôte » v1, rendu.js) : le site est affiché DANS une appli (le logiciel MultiOutils,
  // l'appli « Mes sites »). On le sait ici, avant l'affichage, pour que la barre du site n'apparaisse pas puis
  // disparaisse : html.integre la cache (rendu.css).
  //  - logiciel : window.passerelleHote est posé par le preload avant que la page démarre ;
  //  - cadre : l'appli ouvre le site avec ?passerelle_integre=telephone ; gardé dans sessionStorage pour les
  //    pages suivantes, et retiré de l'adresse.
  try {
    var h = document.documentElement, hote = "", ph = window.passerelleHote;
    if (ph && typeof ph.envoyer === "function") hote = /^[a-z]{2,20}$/.test(ph.nom || "") ? ph.nom : "multioutils";
    else if (window.parent !== window) {
      var q = /[?&]passerelle_integre=([a-z]{2,20})(?:&|$)/.exec(location.search);
      if (q) {
        hote = q[1];
        sessionStorage.setItem("passerelle-integre", hote);
        var u = new URL(location.href);
        u.searchParams.delete("passerelle_integre");
        history.replaceState(history.state, "", u.pathname + u.search + u.hash);
      } else hote = sessionStorage.getItem("passerelle-integre") || "";
    }
    if (hote) { h.classList.add("integre"); h.dataset.hote = hote; }
    // Le logiciel cache la page pendant qu'elle change et montre sa photo : l'effet de page du navigateur attendrait une
    // image d'une page cachée (de 1 à 2 s de blocage, mesuré le 27/12/2026). On le coupe là-bas.
    if (ph && window.CSSStyleSheet && "adoptedStyleSheets" in document) {
      var f = new CSSStyleSheet();
      f.replaceSync("@view-transition { navigation: none; }");
      document.adoptedStyleSheets = document.adoptedStyleSheets.concat([f]);
    }
  } catch (e) { /* sans stockage : le site s'affiche normalement, l'hôte peut encore envoyer « integre » */ }
})();
