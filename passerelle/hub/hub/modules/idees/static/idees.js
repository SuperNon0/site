/* Bouton « Relever » de la page Idées : demande le fichier à chaque site tout de suite, puis recharge. */
Hub.pret(() => {
  if (document.body.dataset.page !== "idees") return;
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-relever]");
    if (!b) return;
    b.disabled = true;
    try {
      const d = await Hub.api("POST", b.dataset.relever);
      if (d && d.message) Hub.apres(d.message);
      setTimeout(() => location.reload(), d && d.demandes ? 4000 : 0);
    } catch (x) { b.disabled = false; Encre.toastErr(x); }
  });
});
