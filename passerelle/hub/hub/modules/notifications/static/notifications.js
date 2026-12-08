/* Module Notifications : bouton « Envoyer un essai ». */
Hub.pret(() => {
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
