/* Paramètres → Claude (MCP) du hub : « Déconnecter Claude ». */
Hub.pret(() => {
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-mcp-deconnecter]");
    if (!b) return;
    if (!(await Encre.confirmer("Déconnecter Claude du hub ?", { ok: "Déconnecter", danger: true,
      detail: "Il faudra refaire « Se connecter » dans Claude." }))) return;
    try { const r = await Hub.api("POST", "/api/panel/mcp/deconnecter"); Encre.toast(r.message); }
    catch (x) { Encre.toastErr(x); }
  });
});
