/* consoles.js : la commande d'installation du service des consoles. */
(() => {
  "use strict";
  const { api } = window.Hub;
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-consoles-preparer]");
    if (!b) return;
    Encre.occupe(b, async () => {
      try {
        const { commande } = await api("POST", "/api/consoles/preparer", {});
        const f = Encre.feuille({ titre: "À coller dans Proxmox", large: true,
          html: `<div class="bulle-f"><pre></pre></div><button type="button" class="btn pri w" style="margin-top: 12px">${Encre.ic("copy", "s18")}Copier</button>` });
        f.el.querySelector("pre").textContent = commande;
        f.el.querySelector(".btn.pri").addEventListener("click", () => Encre.copier(commande));
      } catch (x) { Encre.toastErr(x); }
    });
  });
})();
