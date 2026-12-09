/* Module Notifications : les fiches des notifications du hub (même dessin que Paramètres → BotPanel des
   sites : Commun.botpanel), et l'essai d'une notification libre (menu « ⋯ »). */
Hub.pret(() => {
  const zone = Hub.$("[data-notif-fiches]");
  if (zone && window.Commun && Commun.botpanel) {
    Commun.botpanel(zone, {
      lire: () => Hub.api("GET", "/api/notifications/fiches"),
      agir: (quoi, corps) => Hub.api("POST", `/api/notifications/${quoi}`, corps),
    });
  }
  // Essai d'une notification libre (son nom dans BotPanel), rangé dans le menu « ⋯ ».
  const menu = Hub.$("[data-notif-menu]");
  if (!menu) return;
  menu.addEventListener("click", () => Encre.menu(menu, [{ texte: "Essayer une autre notification", icone: "bell", action: async () => {
    const slug = await Encre.demander("Essayer une notification", { label: "Son nom dans BotPanel", valeur: "essai", ok: "Envoyer" });
    if (!slug) return;
    try { Encre.toast((await Hub.api("POST", "/api/notifications/essai", { slug })).message); }
    catch (err) { Encre.toastErr(err); }
  } }], { titre: "Notifications" }));
});
