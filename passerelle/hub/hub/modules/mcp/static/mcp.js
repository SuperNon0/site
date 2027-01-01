/* Paramètres → Claude (MCP) du hub : le même écran que les sites (Commun.claude, module commun). */
Hub.pret(() => {
  const zone = Hub.$("[data-claude]");
  if (!zone || !window.Commun || !Commun.claude) return;
  Commun.claude(zone, {
    lien: zone.dataset.lien,
    etat: JSON.parse(zone.dataset.etat || "null"),
    capacites: JSON.parse(zone.dataset.capacites || "[]"),
    deconnecter: async () => (await Hub.api("POST", "/api/panel/mcp/deconnecter")).message,
  });
});
