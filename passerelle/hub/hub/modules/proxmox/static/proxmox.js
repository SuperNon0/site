/* proxmox.js : réglages Proxmox (Paramètres) et onglet Proxmox de la fiche d'un site. */
(() => {
  "use strict";
  const { api, $ } = window.Hub;

  async function charger(liste = false) {
    const zone = $("[data-px-charger]");
    if (!zone) return;
    try {
      const { html } = await api("GET", zone.dataset.pxCharger + (liste ? "?liste=1" : ""));
      zone.innerHTML = html;
      const c = $("[data-mc-fiche]", zone);
      if (c && Hub.courbesMachine) Hub.courbesMachine(c, c.dataset.mcFiche, "");
    } catch (e) { zone.innerHTML = ""; Encre.toastErr(e); }
  }

  document.addEventListener("click", async (e) => {
    const a = e.target.closest("[data-px-action]");
    if (a) {
      const site = a.closest("[data-site]");
      const reboot = a.dataset.pxAction === "reboot";
      if (reboot && !(await Encre.confirmer("Le conteneur entier redémarre : le site est coupé une minute environ.",
        { titre: `Redémarrer le conteneur de ${site.dataset.nom} ?`, ok: "Redémarrer", danger: true }))) return;
      await Encre.occupe(a, async () => {
        try {
          const r = await api("POST", `/api/proxmox/sites/${site.dataset.site}/${a.dataset.pxAction}`);
          Encre.toast(r.message);
          setTimeout(charger, 4000);
        } catch (err) { Encre.toastErr(err); }
      });
      return;
    }
    const c = e.target.closest("[data-px-choisir]");
    if (c) {
      const site = c.closest("[data-site]");
      try {
        await api("POST", `/api/proxmox/sites/${site.dataset.site}/choisir`,
          c.dataset.pxChoisir ? { vmid: Number(c.dataset.pxChoisir), noeud: c.dataset.noeud } : { noeud: "" });
        charger(!c.dataset.pxChoisir);
      } catch (err) { Encre.toastErr(err); }
      return;
    }
    const emp = e.target.closest("[data-px-empreinte]");
    if (emp) {
      const f = emp.closest("form");
      await Encre.occupe(emp, async () => {
        try {
          const r = await api("POST", "/api/proxmox/empreinte", { adresse: f.adresse.value.trim() });
          f.empreinte.value = r.empreinte;
          Encre.toast("Empreinte lue : compare-la avec celle de Proxmox avant d'enregistrer.", { duree: 6000 });
        } catch (err) { Encre.toastErr(err); }
      });
      return;
    }
    const t = e.target.closest("[data-px-tester]");
    if (t) {
      await Encre.occupe(t, async () => {
        try { Encre.toast((await api("POST", "/api/proxmox/tester")).message); } catch (err) { Encre.toastErr(err); }
      });
    }
  });

  document.addEventListener("submit", async (e) => {
    if (e.target.id !== "px-reglages") return;
    e.preventDefault();
    const f = e.target;
    const err = f.querySelector(".hub-err");
    err.hidden = true;
    await Encre.occupe(e.submitter, async () => {
      try {
        const r = await api("PUT", "/api/proxmox/reglages", { adresse: f.adresse.value.trim(), jeton_id: f.jeton_id.value.trim(),
          secret: f.secret.value.trim(), empreinte: f.empreinte.value.trim() });
        f.secret.value = "";
        Encre.toast(r.message);
      } catch (x) { err.textContent = x.message; err.hidden = false; }
    });
  });

  // L'onglet Proxmox de la fiche se charge quand on l'ouvre (Proxmox peut être lent).
  const voir = () => { if (location.hash === "#proxmox") charger(); };
  addEventListener("hashchange", voir);
  Hub.pret(voir);
})();
