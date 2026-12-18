/* Vérification (module verification) : le hub vérifie chaque site seul, une fois par jour. Sur la fiche d'un site,
   « Vérifier à nouveau » relance la vérification tout de suite (après une correction). */
Hub.pret(() => {
  if (document.body.dataset.page !== "panel") return;
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-vf-verifier]");
    if (!b) return;
    b.disabled = true;
    const avant = b.innerHTML;
    b.innerHTML = `<svg class="i s16 tourne" aria-hidden="true"><use href="#i-spin"/></svg>Vérification…`;
    try {
      const r = await Hub.api("POST", `/api/panel/verification/${b.dataset.vfVerifier}`);
      Hub.apres(r.message);
      location.reload();
    } catch (x) { b.disabled = false; b.innerHTML = avant; Encre.toastErr(x); }
  });
});
