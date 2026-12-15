/* Module Sites (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre } = Hub;

  /* ------------------------------------------------------------ formulaire d'un site */
  function formulaireSite() {
    const form = $("#form-site");
    if (!form) return;
    const id = form.dataset.siteId;
    const type = form.elements.type;

    const majType = () => {
      $$(".hub-type [data-type]", form).forEach((b) => {
        const on = b.dataset.type === type.value;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", String(on));
      });
      $$("[data-pour]", form).forEach((el) => { el.hidden = el.dataset.pour !== type.value; });
    };
    $$(".hub-type [data-type]", form).forEach((b) => b.addEventListener("click", () => { type.value = b.dataset.type; majType(); }));
    const seul = $("#f-seulement_proteges", form), blocProt = $("#bloc-proteges", form);
    seul?.addEventListener("change", () => { blocProt.hidden = !seul.checked; if (seul.checked) $("#f-chemins_proteges", form).focus(); });
    if (!id && new URLSearchParams(location.search).get("type") === "lien") type.value = "lien";
    majType();

    $$(".hub-icone", form).forEach((b) => b.addEventListener("click", () => {
      $$(".hub-icone", form).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", String(x === b)); });
      form.elements.icone.value = b.dataset.icone;
    }));

    // Proposer un sous-domaine à partir du nom (tant qu'on ne l'a pas touché).
    const sd = form.elements.sous_domaine;
    let sdTouche = !!sd.value;
    sd.addEventListener("input", () => { sdTouche = true; });
    form.elements.nom.addEventListener("input", () => {
      if (sdTouche || id) return;
      sd.value = sansAccents(form.elements.nom.value).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
    });

    const statut = $("#statut-cible");
    $("#tester-cible")?.addEventListener("click", (e) => {
      Encre.occupe(e.currentTarget, async () => {
        statut.hidden = false;
        statut.className = "statut";
        statut.textContent = "Je teste…";
        try {
          const r = await api("POST", "/api/sites/tester", { cible: form.elements.cible.value });
          statut.className = "statut ok";
          statut.textContent = r.message;
        } catch (err) {
          statut.className = "statut err";
          statut.textContent = err.message;
        }
      });
    });

    const montrerErreurs = (erreurs = {}) => {
      $$(".hub-champ[data-champ]", form).forEach((c) => {
        const m = erreurs[c.dataset.champ];
        c.classList.toggle("erreur", !!m);
        const p = $(".hub-err", c);
        if (p) { p.hidden = !m; p.textContent = m || ""; }
      });
      const premier = Object.keys(erreurs)[0];
      if (premier) form.elements[premier]?.focus();
    };

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const bouton = $("button[type=submit]", form);
      const f = form.elements;
      const corps = {
        type: f.type.value, nom: f.nom.value, description: f.description.value,
        sous_domaine: f.sous_domaine.value, cible: f.cible.value, lien: f.lien.value,
        icone: f.icone.value, categorie: f.categorie.value, ordre: f.ordre.value,
        acces: f.acces_admins.checked ? "admins" : "membres", groupes: f.groupes.value, chemins_publics: f.chemins_publics.value,
        seulement_proteges: f.seulement_proteges.checked, chemins_proteges: f.chemins_proteges.value,
      };
      Encre.occupe(bouton, async () => {
        try {
          const r = await api(id ? "PUT" : "POST", id ? `/api/sites/${id}` : "/api/sites", corps);
          apres(r.message);
          location.href = "/admin/sites";
        } catch (err) {
          montrerErreurs(err.data?.erreurs);
          Encre.toastErr(err);
        }
      });
    });

    $("#supprimer-site")?.addEventListener("click", (e) => supprimerSite(id, e.currentTarget.dataset.nom, true));
  }

  async function supprimerSite(id, nom, versListe) {
    const ok = await Encre.confirmer(`« ${nom} » disparaît de la page d'accueil et d'Authentik. Le site lui-même (son LXC) n'est pas touché.`,
      { ok: "Supprimer", danger: true, titre: "Supprimer ce site ?" });
    if (!ok) return;
    try {
      const r = await api("DELETE", `/api/sites/${id}`);
      if (versListe) { apres(r.message); location.href = "/admin/sites"; return; }
      apres(r.message);
      location.reload();
    } catch (err) { Encre.toastErr(err); }
  }

  /* ------------------------------------------------------------ liste des sites */
  function listeSites() {
    $$("[data-menu-site]").forEach((b) => b.addEventListener("click", () => {
      const li = b.closest("[data-site]");
      const id = li.dataset.site, nom = li.dataset.nom;
      const lien = $(".hub-li-lien", li)?.getAttribute("href");
      Encre.menu(b, [
        { icone: "edit", texte: "Modifier", action: () => { location.href = lien; } },
        { icone: "refresh", texte: "Remettre dans Authentik", action: () => reparer(id) },
        null,
        { icone: "trash", texte: "Supprimer", danger: true, action: () => supprimerSite(id, nom, false) },
      ], { titre: nom });
    }));
    $$("[data-reparer]").forEach((b) => b.addEventListener("click", () => reparer(b.dataset.reparer, b)));
  }

  async function reparer(id, bouton) {
    const faire = async () => {
      try { const r = await api("POST", `/api/sites/${id}/reparer`); apres(r.message); location.reload(); }
      catch (err) { Encre.toastErr(err); }
    };
    if (bouton) Encre.occupe(bouton, faire); else await faire();
  }

  /* « Ajouter » : une seule entrée pour toutes les façons d'ajouter un site (plus de doublons dans le menu). */
  function ajouter() {
    const b = $("[data-sites-ajouter]");
    if (!b) return;
    b.addEventListener("click", () => Encre.menu(b, [
      { texte: "Nouveau site, géré par le panel", icone: "layers", action: () => { location.href = "/panel/nouveau"; } },
      { texte: "Site protégé, sans le panel", icone: "shield", action: () => { location.href = "/admin/sites/nouveau"; } },
      { texte: "Simple lien sur l'accueil", icone: "external", action: () => { location.href = "/admin/sites/nouveau?type=lien"; } },
      { texte: "Brancher un ancien projet (clé commune)", icone: "plug", action: () => { location.href = "/admin/brancher"; } },
    ], { titre: "Ajouter" }));
  }

  Hub.pret(() => { formulaireSite(); listeSites(); ajouter(); });
})();
