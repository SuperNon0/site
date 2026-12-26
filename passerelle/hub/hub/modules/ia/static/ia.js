/* ia.js : Paramètres → Intelligence artificielle (la clé, le plafond, un essai). */
(() => {
  "use strict";
  const { api, $, $$ } = window.Hub;

  const regler = () => {
    const f = Encre.feuille({ titre: "Clé Anthropic", html: $("[data-ia-form]").innerHTML });
    Hub.formReglages(f.el.querySelector("[data-form-reglages]"),
      () => { Hub.apres("La clé est enregistrée."); setTimeout(() => Hub.recharger(), 300); });
  };
  const essayer = async () => {
    Encre.toast("Claude répond…");
    try { Encre.toast((await api("POST", "/api/ia/essai", {})).message); } catch (err) { Encre.toastErr(err); }
  };

  document.addEventListener("click", async (e) => {
    if (e.target.closest("[data-ia-regler]")) { regler(); return; }
    const menu = e.target.closest("[data-ia-menu]");
    if (menu) {
      Encre.menu(menu, [{ texte: "Essayer", icone: "sparkle", action: essayer },
        { texte: "Changer la clé", icone: "key", action: regler }], { titre: "Intelligence artificielle" });
      return;
    }
    const b = e.target.closest("[data-ia-plafond] button[data-v]");
    if (!b || b.classList.contains("on")) return;
    const boutons = $$("button[data-v]", b.parentElement), avant = boutons.find((x) => x.classList.contains("on"));
    const peindre = (choisi) => boutons.forEach((x) => {
      x.classList.toggle("on", x === choisi);
      x.setAttribute("aria-pressed", x === choisi ? "true" : "false");
    });
    peindre(b);
    try { await api("PUT", "/api/ia/plafond", { plafond: b.dataset.v }); Hub.recharger(); }
    catch (err) { peindre(avant); Encre.toastErr(err); }
  });
})();
