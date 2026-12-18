/* Assistant « Nouveau site » (module nouveau, panel 2.1). */
Hub.pret(() => {
  if (document.body.dataset.page !== "nouveau") return;
  const { api, $, $$ } = Hub;
  const form = $("#form-nouveau");
  if (!form) return;
  const f = form.elements;
  // Site web ou logiciel PC : on ne montre que les champs utiles.
  const montrerGenre = (g) => $$("[data-si-genre]").forEach((x) => { x.hidden = x.dataset.siGenre !== g; });
  montrerGenre(f.genre.value);   // « Nouveau site » : un site web ; « Connecter Multi-outils » : le logiciel
  // Les personnes à qui partager le site (comptes Authentik, sans les admins qui entrent partout).
  const zonePersonnes = $(".ac-personnes", form);
  if (zonePersonnes && f.genre.value === "site") {
    api("GET", "/api/panel/acces").then((d) => {
      const gens = (d.personnes || []).filter((p) => !p.admin && p.actif);
      zonePersonnes.innerHTML = gens.length ? gens.map((p) => `<label class="reg-l"><span class="hub-av" aria-hidden="true">${Encre.esc(p.nom.slice(0, 1).toUpperCase())}</span>
        <span class="tx"><b>${Encre.esc(p.nom)}</b><span>${Encre.esc(p.email)}</span></span><input type="checkbox" class="sw" value="${p.pk}"></label>`).join("")
        : `<p class="muted petit">Personne d'autre n'a encore de compte.</p>`;
    }).catch((x) => { zonePersonnes.innerHTML = `<p class="muted petit">${Encre.esc(x.message)}</p>`; });
  }
  const sansAccents = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  // Boutons à choix (seg) → champ caché du même nom.
  $$("[data-choix]", form).forEach((seg) => {
    const champ = f[seg.dataset.choix];
    $$("[data-v]", seg).forEach((b) => b.addEventListener("click", () => {
      $$("[data-v]", seg).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", String(x === b)); });
      champ.value = b.dataset.v;
      if (seg.dataset.choix === "acces") $("[data-si-acces]", form).hidden = b.dataset.v !== "personnes";
      if (seg.dataset.choix === "genre") montrerGenre(b.dataset.v);
    }));
  });

  $$(".hub-icone", form).forEach((b) => b.addEventListener("click", () => {
    $$(".hub-icone", form).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", String(x === b)); });
    f.icone.value = b.dataset.icone;
  }));

  // Le sous-domaine suit le nom ; dossier, service et utilisateur suivent le sous-domaine (tant qu'on n'y touche pas).
  const touche = new Set();
  ["sous_domaine", "dossier", "service", "utilisateur"].forEach((n) => f[n].addEventListener("input", () => touche.add(n)));
  const suivre = () => {
    const sd = f.sous_domaine.value.trim();
    if (!touche.has("dossier")) f.dossier.value = sd ? `/opt/${sd}` : "";
    if (!touche.has("service")) f.service.value = sd;
    if (!touche.has("utilisateur")) f.utilisateur.value = sd.replace(/[^a-z0-9_-]/g, "");
  };
  f.nom.addEventListener("input", () => {
    if (touche.has("sous_domaine")) return;
    f.sous_domaine.value = sansAccents(f.nom.value).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
    suivre();
  });
  f.sous_domaine.addEventListener("input", suivre);

  const statut = $("#statut-cible");
  $("#tester-cible").addEventListener("click", (e) => Encre.occupe(e.currentTarget, async () => {
    statut.hidden = false;
    statut.className = "statut";
    statut.textContent = "Je teste…";
    try {
      statut.textContent = (await api("POST", "/api/sites/tester", { cible: f.cible.value })).message;
      statut.className = "statut ok";
    } catch (err) {
      statut.className = "statut err";
      statut.textContent = err.message;
    }
  }));

  const montrerErreurs = (erreurs = {}) => {
    $$(".hub-champ[data-champ]", form).forEach((c) => {
      const m = erreurs[c.dataset.champ];
      c.classList.toggle("erreur", !!m);
      const p = $(".hub-err", c);
      if (p) { p.hidden = !m; p.textContent = m || ""; }
    });
    const premier = Object.keys(erreurs)[0];
    const dedans = premier && $(`[data-champ="${premier}"]`, form);
    if (dedans && dedans.closest(".ns-plus")) dedans.closest(".ns-plus").open = true;
    if (premier) (f[premier]?.focus ? f[premier] : $(`[data-champ="${premier}"]`, form))?.focus?.();
  };

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const corps = {};
    if (f.genre.value === "logiciel") {
      ["genre", "nom", "icone", "dossier_pc", "nouveautes"].forEach((n) => { corps[n] = f[n].value; });
      corps.depot = f.depot_pc.value;
    } else {
      ["nom", "description", "sous_domaine", "cible", "icone", "langage", "code", "depot",
        "dossier", "service", "utilisateur", "branche", "instance"].forEach((n) => { corps[n] = f[n].value; });
      corps.personnes = f.acces.value === "personnes"
        ? $$(".ac-personnes input[type=checkbox]", form).filter((x) => x.checked).map((x) => Number(x.value)) : [];
    }
    Encre.occupe($("button[type=submit]", form), async () => {
      try {
        const r = await api("POST", "/api/panel/nouveau", corps);
        montrerErreurs({});
        const res = $("#ns-resultat");
        ["message", "prompt", "commande", "passerelle_json"].forEach((k) => { $(`[data-ns="${k}"]`, res).textContent = r[k]; });
        $("[data-ns=fiche]", res).href = `/panel/sites/${r.id}`;
        $$("[data-ns-copier]", res).forEach((b) => { b.onclick = () => Encre.copier(r[b.dataset.nsCopier], b); });
        form.hidden = true;
        res.hidden = false;
        Encre.toast(r.message);
        window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (err) {
        montrerErreurs(err.data?.erreurs);
        Encre.toastErr(err);
      }
    });
  });
});
