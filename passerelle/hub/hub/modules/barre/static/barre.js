/* barre.js : Paramètres → Ma barre du bas (hub). Le dessin est commun à tous les sites (Commun.choixBarre). */
(() => {
  "use strict";
  const { api, $ } = window.Hub;

  /* La barre et « Plus » viennent du serveur : on les reprend dans la page redemandée, sans tout recharger. */
  async function redessiner() {
    const r = await fetch(location.pathname, { credentials: "same-origin", cache: "no-store", redirect: "manual" });
    if (r.status !== 200) return;
    const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    [".tabbar", "#encre-plus"].forEach((s) => {
      const ici = $(s), neuf = $(s, doc);
      if (ici && neuf) ici.replaceWith(document.importNode(neuf, true));
    });
    if (window.Commun && Commun.telephone) Commun.telephone.poser();
    if (Encre.nav) Encre.nav.marquer();
  }

  Hub.pret(() => {
    const el = $("[data-barre-choix]"), brut = $("#barre-donnees");
    if (!el || !brut || !window.Commun) return;
    const d = JSON.parse(brut.textContent);
    Commun.choixBarre(el, { ...d, garder: async (pages) => { await api("PUT", "/api/barre", { pages, t: Date.now() }); await redessiner(); } });
  });
})();
