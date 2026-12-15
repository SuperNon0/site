/* Le site d'essai : la note, le bouton d'erreur, et sa section dessinée à la main (1.3). */
(() => {
  "use strict";
  const E = window.Encre, C = window.Commun;

  // Section libre : le site la dessine lui-même ; elle enregistre par le même chemin que les autres.
  C.section("dessin", (el, api) => {
    const tailles = [["petite", "Petite", 26], ["moyenne", "Moyenne", 42], ["grande", "Grande", 64]];
    const dessiner = () => {
      const v = api.valeurs.essai_taille || "moyenne";
      el.innerHTML = `<div class="lbl-mono">Taille de la carte</div><div class="essai-tailles" role="radiogroup" aria-label="Taille de la carte">`
        + tailles.map(([cle, nom, h]) => `<button type="button" role="radio" aria-checked="${cle === v}" data-taille="${cle}" class="${cle === v ? "on" : ""}"><i style="height:${h}px"></i>${nom}</button>`).join("")
        + `</div>`;
    };
    el.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-taille]");
      if (!b || b.classList.contains("on")) return;
      try { await api.enregistrer({ essai_taille: b.dataset.taille }); E.toast("Enregistré"); dessiner(); }
      catch (x) { E.toastErr(x); }
    });
    dessiner();
  });

  document.addEventListener("DOMContentLoaded", () => {
    const garder = document.getElementById("essai-garder");
    if (garder) garder.addEventListener("click", async () => {
      try {
        await C.api("PUT", "/api/essai/note", { note: document.getElementById("essai-note").value });
        E.toast("Note gardée");
      } catch (e) { E.toastErr(e); }
    });
    const erreur = document.getElementById("essai-erreur");
    if (erreur) erreur.addEventListener("click", async () => {
      try { await C.api("POST", "/api/essai/erreur", {}); } catch (e) { E.toastErr(e); }
    });
  });
})();
