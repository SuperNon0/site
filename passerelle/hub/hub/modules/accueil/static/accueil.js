/* accueil.js : préférés et derniers ouverts. */
(() => {
  "use strict";
  const { api, $, $$ } = window.Hub;
  const ic = (n, c = "") => `<svg class="i ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const MAX = 12;

  /* La fenêtre de choix : toucher un site l'ajoute à la suite, le toucher encore l'enlève. Le numéro donne sa place. */
  function choisir() {
    const zone = $("#mes-sites");
    let ids = (zone.dataset.preferes || "").split(",").filter(Boolean).map(Number);
    const sites = $$("#liste-sites .hub-site").map((a) => ({ id: Number(a.dataset.ouvrir), nom: a.dataset.titre, logo: $(".li-ic", a).innerHTML }));
    const f = Encre.feuille({
      titre: `Mes préférés <button type="button" class="q" data-t="Mes préférés" data-d="Touche tes sites dans l'ordre où tu les veux : le numéro donne la place. Touche encore pour enlever." aria-label="Aide">?</button>`,
      html: `<div class="liste-r acc-choix">${sites.map((s) => `<button type="button" class="li" data-id="${s.id}"><span class="li-ic logo-ic">${s.logo}</span><span class="tx">${Encre.esc(s.nom)}</span><span class="acc-n"></span></button>`).join("")}</div>
        <div class="conf cm-lire-b"><div class="bts"><button type="button" class="btn" data-fermer>Annuler</button><button type="button" class="btn pri" data-ok>${ic("check", "s18")}Enregistrer</button></div></div>` });
    const peindre = () => $$("[data-id]", f.el).forEach((b) => {
      const n = ids.indexOf(Number(b.dataset.id));
      b.classList.toggle("on", n >= 0);
      b.setAttribute("aria-pressed", n >= 0 ? "true" : "false");
      $(".acc-n", b).textContent = n >= 0 ? n + 1 : "";
    });
    peindre();
    f.el.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-id]");
      if (b) {
        const id = Number(b.dataset.id);
        if (ids.includes(id)) ids = ids.filter((x) => x !== id);
        else if (ids.length < MAX) ids.push(id);
        else Encre.toast(`${MAX} préférés au plus.`);
        peindre();
        if (ids.includes(id) && window.Anim) Anim.gonfler($(".acc-n", b));
        return;
      }
      const ok = e.target.closest("[data-ok]");
      if (!ok) return;
      await Encre.occupe(ok, async () => {
        try { await api("PUT", "/api/accueil/preferes", { ids }); f.fermer(); Hub.recharger(); } catch (x) { Encre.toastErr(x); }
      });
    });
  }

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-acc-choisir]")) { choisir(); return; }
    const a = e.target.closest("[data-ouvrir]");
    if (!a) return;
    // keepalive : la demande part même si la page se ferme. Le lien n'attend jamais.
    fetch("/api/accueil/ouvert", { method: "POST", keepalive: true, credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Hub": "1" }, body: JSON.stringify({ id: Number(a.dataset.ouvrir) }) }).catch(() => {});
  }, true);

  // Pendant qu'on filtre, seule la liste complète compte.
  document.addEventListener("input", (e) => {
    if (e.target.id === "filtre-sites" && $("#mes-sites")) $("#mes-sites").hidden = !!e.target.value.trim();
  });
})();
