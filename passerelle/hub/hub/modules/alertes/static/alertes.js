/* alertes.js : Paramètres → Mes alertes. Chaque choix s'enregistre tout de suite. */
(() => {
  "use strict";
  const { api, $$ } = window.Hub;
  const garder = (d) => api("PUT", "/api/alertes/seuils", d);
  const peindre = (seg, v) => $$("button[data-v]", seg).forEach((b) => {
    b.classList.toggle("on", b.dataset.v === v);
    b.setAttribute("aria-pressed", b.dataset.v === v ? "true" : "false");
  });

  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-al] button[data-v]");
    if (!b || b.classList.contains("on")) return;
    const seg = b.closest("[data-al]"), avant = (seg.querySelector(".on") || {}).dataset?.v;
    peindre(seg, b.dataset.v);
    try { await garder({ [seg.dataset.al]: b.dataset.v }); } catch (err) { peindre(seg, avant); Encre.toastErr(err); }
  });

  document.addEventListener("change", async (e) => {
    const nuit = e.target.closest("[data-al-nuit]");
    if (nuit) {
      const heures = nuit.closest(".reg-sec").querySelector("[data-al-heures]");
      heures.hidden = !nuit.checked;
      try { await garder({ nuit: nuit.checked ? "oui" : "non" }); }
      catch (err) { nuit.checked = !nuit.checked; heures.hidden = !nuit.checked; Encre.toastErr(err); }
      return;
    }
    const h = e.target.closest("[data-al-heure]");
    if (h) {
      try { await garder({ [h.dataset.alHeure]: h.value }); h.dataset.avant = h.value; }
      catch (err) { h.value = h.dataset.avant || [...h.options].find((o) => o.defaultSelected)?.value || h.value; Encre.toastErr(err); }
    }
  });
})();
