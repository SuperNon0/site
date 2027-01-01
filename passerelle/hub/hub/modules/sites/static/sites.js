/* Module Sites (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre, sansAccents } = Hub;

  /* ------------------------------------------------------------ formulaire d'un site */
  function formulaireSite() {
    const form = $("#form-site");
    if (!form) return;
    const id = form.dataset.siteId;
    const type = form.elements.type;
    if (Encre.saisie) Encre.saisie.suivre(form);              // quitter sans enregistrer : on demande d'abord
    const change = () => form.dispatchEvent(new Event("change"));

    const majType = () => {
      $$(".hub-type [data-type]", form).forEach((b) => {
        const on = b.dataset.type === type.value;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", String(on));
      });
      $$("[data-pour]", form).forEach((el) => { el.hidden = !el.dataset.pour.split(" ").includes(type.value); });
    };
    $$(".hub-type [data-type]", form).forEach((b) => b.addEventListener("click", () => { type.value = b.dataset.type; majType(); change(); }));
    const seul = $("#f-seulement_proteges", form), blocProt = $("#bloc-proteges", form);
    seul?.addEventListener("change", () => { blocProt.hidden = !seul.checked; if (seul.checked) $("#f-chemins_proteges", form).focus(); });
    const demande = new URLSearchParams(location.search).get("type");
    if (!id && ["lien", "seul"].includes(demande)) type.value = demande;
    majType();

    // À la création : les personnes à qui partager le site (comptes Authentik, sans les admins qui entrent partout),
    // lues seulement si on choisit « Moi et ces personnes ».
    const zonePersonnes = $(".ac-personnes", form);
    let personnesLues = false;
    // Boutons à choix (seg) → champ caché du même nom (langage, code, qui).
    $$("[data-choix]", form).forEach((seg) => {
      const champ = form.elements[seg.dataset.choix];
      $$("[data-v]", seg).forEach((b) => b.addEventListener("click", () => {
        $$("[data-v]", seg).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", String(x === b)); });
        champ.value = b.dataset.v;
        change();
        if (seg.dataset.choix === "qui") {
          $("[data-si-qui]", form).hidden = b.dataset.v !== "personnes";
          if (b.dataset.v === "personnes" && !personnesLues) { personnesLues = true; Hub.personnes(zonePersonnes); }
        }
      }));
    });


    // Proposer un sous-domaine à partir du nom (tant qu'on ne l'a pas touché) ; dossier, service et utilisateur
    // (bloc « Le code ») suivent le sous-domaine tant qu'on n'y touche pas.
    const sd = form.elements.sous_domaine;
    let sdTouche = !!sd.value;
    const touche = new Set();
    ["dossier", "service", "utilisateur"].forEach((n) => form.elements[n]?.addEventListener("input", () => touche.add(n)));
    const suivre = () => {
      const v = sd.value.trim(), f = form.elements;
      if (f.dossier && !touche.has("dossier")) f.dossier.value = v ? `/opt/${v}` : "";
      if (f.service && !touche.has("service")) f.service.value = v;
      if (f.utilisateur && !touche.has("utilisateur")) f.utilisateur.value = v.replace(/[^a-z0-9_-]/g, "");
    };
    sd.addEventListener("input", () => { sdTouche = true; suivre(); });
    form.elements.nom.addEventListener("input", () => {
      if (sdTouche || id) return;
      sd.value = sansAccents(form.elements.nom.value).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
      suivre();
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

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const bouton = $("button[type=submit]", form);
      const f = form.elements;
      const corps = {
        type: f.type.value, nom: f.nom.value, description: f.description.value,
        sous_domaine: f.sous_domaine.value, cible: f.cible.value, lien: f.lien.value,
        icone: f.icone.value, logo: JSON.parse(f.logo.value || "{}"), categorie: f.categorie.value, ordre: f.ordre.value,
        acces: f.acces.value, groupes: f.groupes.value, chemins_publics: f.chemins_publics.value,
        seulement_proteges: f.seulement_proteges.checked, chemins_proteges: f.chemins_proteges.value,
      };
      const personnes = f.qui && f.qui.value === "personnes"
        ? Hub.cochees($(".ac-personnes", form)) : [];
      // Nouveau site avec agent : l'assistant du panel crée le site, branche l'agent et rend prompt + commande.
      const avecAgent = !id && f.type.value === "protege" && f.langage;
      if (avecAgent) {
        ["langage", "code", "depot", "dossier", "service", "utilisateur", "branche", "instance"].forEach((n) => { corps[n] = f[n].value; });
        corps.personnes = personnes;
      }
      Encre.occupe(bouton, async () => {
        try {
          if (avecAgent) {
            const r = await api("POST", "/api/panel/nouveau", corps);
            Hub.erreurs(form);
            Hub.resultat(form, r);
            return;
          }
          if (!id && personnes.length) corps.personnes = personnes;
          const r = await api(id ? "PUT" : "POST", id ? `/api/sites/${id}` : "/api/sites", corps);
          if (Encre.saisie) Encre.saisie.propre(form);
          apres(r.message);
          Hub.aller("/admin/sites");
        } catch (err) {
          Hub.erreurs(form, err.data?.erreurs);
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
    if (Encre.saisie) Encre.saisie.forms.clear();
    try {
      const r = await api("DELETE", `/api/sites/${id}`);
      if (versListe) { apres(r.message); Hub.aller("/admin/sites"); return; }
      apres(r.message);
      Hub.recharger();
    } catch (err) { Encre.toastErr(err); }
  }

  /* ------------------------------------------------------------ liste des sites */
  function listeSites() {
    $$("[data-menu-site]").forEach((b) => b.addEventListener("click", () => {
      const li = b.closest("[data-site]");
      const id = li.dataset.site, nom = li.dataset.nom;
      const lien = $(".hub-li-lien", li)?.getAttribute("href");
      Encre.menu(b, [
        { icone: "edit", texte: "Modifier", action: () => { Hub.aller(lien); } },
        { icone: "refresh", texte: "Remettre dans Authentik", action: () => reparer(id) },
        null,
        { icone: "trash", texte: "Supprimer", danger: true, action: () => supprimerSite(id, nom, false) },
      ], { titre: nom });
    }));
    $$("[data-reparer]").forEach((b) => b.addEventListener("click", () => reparer(b.dataset.reparer, b)));
    // En place dans Authentik, ou à réparer : demandé après l'affichage, la page n'attend pas Authentik.
    const bandeau = $("#sites-ak");
    if (!bandeau || !$("[data-actif]")) return;
    api("GET", "/api/sites/etat").then(({ actifs }) => {
      $$("[data-actif]").forEach((x) => { x.hidden = !actifs.includes(Number(x.dataset.actif)); });
      $$("[data-reparer]").forEach((x) => { x.hidden = actifs.includes(Number(x.dataset.reparer)); });
    }).catch((x) => { bandeau.hidden = false; $("span", bandeau).textContent = x.message; });
  }

  async function reparer(id, bouton) {
    const faire = async () => {
      try { const r = await api("POST", `/api/sites/${id}/reparer`); apres(r.message); Hub.recharger(); }
      catch (err) { Encre.toastErr(err); }
    };
    if (bouton) Encre.occupe(bouton, faire); else await faire();
  }

  /* « Ajouter » : une seule entrée pour toutes les façons d'ajouter un site (plus de doublons dans le menu). */
  function ajouter() {
    const b = $("[data-sites-ajouter]");
    if (!b) return;
    b.addEventListener("click", () => Encre.menu(b, [
      { texte: "Nouveau site, géré par le panel", icone: "layers", action: () => { Hub.aller("/panel/nouveau"); } },
      { texte: "Site protégé, sans le panel", icone: "shield", action: () => { Hub.aller("/panel/nouveau?type=seul"); } },
      { texte: "Simple lien sur l'accueil", icone: "external", action: () => { Hub.aller("/panel/nouveau?type=lien"); } },
    ], { titre: "Ajouter" }));
  }

  Hub.pret(() => { formulaireSite(); listeSites(); ajouter(); });
})();
