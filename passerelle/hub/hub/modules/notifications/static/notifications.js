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
  // La connexion à BotPanel (adresse, clé, secret des boutons) : une fenêtre, depuis « Régler » ou le menu « ⋯ ».
  const regler = () => {
    const modele = Hub.$("[data-bp-form]");
    if (!modele) return;
    const f = Encre.feuille({ titre: "Connexion à BotPanel", html: modele.innerHTML });
    Hub.formReglages(f.el.querySelector("[data-form-reglages]"), () => { Hub.apres("BotPanel est réglé."); setTimeout(() => location.reload(), 300); });
  };
  const bouton = Hub.$("[data-bp-regler]");
  if (bouton) bouton.addEventListener("click", regler);
  // Essai d'une notification libre (son nom dans BotPanel), rangé dans le menu « ⋯ ».
  const menu = Hub.$("[data-notif-menu]");
  if (!menu) return;
  menu.addEventListener("click", () => Encre.menu(menu, [
    { texte: "Régler la connexion", icone: "key", action: regler },
    { texte: "Essayer une autre notification", icone: "bell", action: async () => {
      const slug = await Encre.demander("Essayer une notification", { label: "Son nom dans BotPanel", valeur: "essai", ok: "Envoyer" });
      if (!slug) return;
      try { Encre.toast((await Hub.api("POST", "/api/notifications/essai", { slug })).message); }
      catch (err) { Encre.toastErr(err); }
    } }], { titre: "Notifications" }));
});
