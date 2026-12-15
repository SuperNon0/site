/* Page Vérification (module verification) : « Vérifier » un site, « Tout vérifier ». */
Hub.pret(() => {
  // Aussi sur la fiche d'un site (onglet Vérification) : même bouton.
  if (!["verification", "panel"].includes(document.body.dataset.page)) return;
  document.addEventListener("click", async (e) => {
    const un = e.target.closest("[data-vf-verifier]");
    const tout = e.target.closest("[data-vf-tout]");
    const b = un || tout;
    if (!b) return;
    b.disabled = true;
    const avant = b.innerHTML;
    b.innerHTML = `<svg class="i s16 tourne" aria-hidden="true"><use href="#i-spin"/></svg>Vérification…`;
    try {
      const r = await Hub.api("POST", un ? `/api/panel/verification/${un.dataset.vfVerifier}` : "/api/panel/verification");
      Hub.apres(r.message);
      if (un && document.body.dataset.page === "panel") location.hash = "verification";
      location.reload();
    } catch (x) { b.disabled = false; b.innerHTML = avant; Encre.toastErr(x); }
  });
});
