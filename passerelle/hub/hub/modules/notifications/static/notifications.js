/* Module Notifications : les fiches des notifications du hub (même dessin que Paramètres → BotPanel des
   sites : Commun.botpanel), et l'essai d'une notification libre. */
Hub.pret(() => {
  const zone = Hub.$("[data-notif-fiches]");
  if (zone && window.Commun && Commun.botpanel) {
    Commun.botpanel(zone, {
      lire: () => Hub.api("GET", "/api/notifications/fiches"),
      agir: (quoi, corps) => Hub.api("POST", `/api/notifications/${quoi}`, corps),
    });
  }
  const form = Hub.$("#form-notif");
  if (!form) return;
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    Encre.occupe(form.querySelector("button[type=submit]"), async () => {
      try { Encre.toast((await Hub.api("POST", "/api/notifications/essai", { slug: form.elements.slug.value })).message); }
      catch (err) { Encre.toastErr(err); }
    });
  });
});
