/* Page Erreurs (module erreurs) : marquer comme vu, relever tout de suite. */
Hub.pret(() => {
  if (document.body.dataset.page !== "erreurs") return;
  document.addEventListener("click", async (e) => {
    const vu = e.target.closest("[data-err-vu]");
    const tout = e.target.closest("[data-err-tout]");
    const rel = e.target.closest("[data-err-relever]");
    try {
      if (vu) {
        await Hub.api("POST", "/api/panel/erreurs/vu", { id: Number(vu.dataset.errVu) });
        const d = vu.closest("details");
        d.classList.add("err-vue"); d.querySelector(".li-ic").classList.remove("err"); vu.remove();
        Encre.toast("Marquée comme vue");
      } else if (tout) {
        await Hub.api("POST", "/api/panel/erreurs/vu", { tout: true, ...(tout.dataset.site ? { site: Number(tout.dataset.site) } : {}) });
        Hub.apres("Tout est marqué comme vu"); location.reload();
      } else if (rel) {
        await Hub.api("POST", "/api/panel/erreurs/relever");
        location.reload();
      }
    } catch (x) { Encre.toastErr(x); }
  });
});
