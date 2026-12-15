/* Hôte d'essai : joue « l'hôte » du contrat v1 (comme le logiciel MultiOutils), dans une page du hub.
   Le site s'ouvre dans un cadre avec ?passerelle_integre=essai ; il cache sa barre et envoie ses menus, dessinés
   ici. Tous les messages, dans les deux sens, sont listés à droite. Contrat : modules/commun/LISEZMOI.md. */
(() => {
  "use strict";
  const E = window.Encre;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => E.esc(s);
  const choix = $("#hote-choix");
  const cadre = $("#hote-cadre"), vue = $(".hote-vue"), lignes = $("#hote-lignes");
  const sites = JSON.parse($("#hote-sites").textContent || "[]");
  let origine = "", nomSite = "", menus = [], actif = "", parametres = "/parametres", n = 0;

  /* ---- le journal des messages */
  function noter(sens, m) {
    n += 1;
    $("#hote-n").textContent = String(n);
    const li = document.createElement("li");
    if (sens === "→") li.className = "sort";
    const { passerelle: type, ...reste } = m || {};
    const heure = new Date().toLocaleTimeString("fr-FR", { timeZone: "Europe/Paris" });
    li.innerHTML = `<time>${esc(heure)}</time><span class="sens">${sens === "→" ? "→ site" : "← site"}</span> <b>${esc(type || "?")}</b><br>${esc(JSON.stringify(reste))}`;
    lignes.prepend(li);
  }
  $("#hote-vider").addEventListener("click", () => { lignes.innerHTML = ""; n = 0; $("#hote-n").textContent = "0"; });
  $("#hote-journal-bt").addEventListener("click", (e) => { e.preventDefault(); const j = $("#hote-journal"); j.hidden = !j.hidden; });

  /* ---- vers le site */
  function envoyer(m) {
    if (!origine || !cadre.contentWindow) return;
    cadre.contentWindow.postMessage(m, origine);
    noter("→", m);
  }

  /* ---- ouvrir un site */
  function ouvrir(url) {
    let u;
    try { u = new URL(url, location.href); } catch (e) { E.toastErr(new Error("Adresse invalide.")); return; }
    if (!/^https?:$/.test(u.protocol)) return;
    u.searchParams.set("passerelle_integre", "essai");
    origine = u.origin;
    const s = sites.find((x) => new URL(x.url).origin === u.origin);
    nomSite = s ? s.nom : u.hostname;
    if (s) choix.value = s.url;
    menus = []; actif = "";
    dessiner();
    $("#hote-site").textContent = nomSite;
    $("#hote-titre").textContent = "Chargement…";
    vue.classList.add("ouvert");
    cadre.src = u.href;
    try { localStorage.setItem("hote-essai", url); } catch (e) { /* rien */ }
  }
  choix.addEventListener("change", async () => {
    if (choix.value) { ouvrir(choix.value); return; }
    const a = await E.demander("Ouvrir une adresse", { label: "Adresse du site", placeholder: "https://essai.exemple.fr/", ok: "Ouvrir" });
    if (a) ouvrir(a.trim());
  });

  /* ---- la barre : les menus du site */
  function dessiner() {
    const nav = $("#hote-menus");
    let html = "", groupe = "";
    for (const m of menus) {
      if ((m.groupe || "") !== groupe) { groupe = m.groupe || ""; if (groupe) html += `<div class="side-lbl">${esc(groupe)}</div>`; }
      const on = m.adresse === actif;
      html += `<a class="side-it${on ? " on" : ""}" href="#" data-adresse="${esc(m.adresse)}"${on ? ' aria-current="page"' : ""}>${E.ic(m.icone || "dot")}<span class="nom">${esc(m.nom)}</span></a>`;
    }
    nav.innerHTML = html;
    // La recherche de l'hôte : les menus du site, les autres sites, et « Chercher dans le site ».
    E.recherche.raccourcis = [
      ...menus.map((m) => ({ titre: m.nom, sous: nomSite, icone: m.icone || "arrow", mots: m.groupe || "", action: () => aller(m.adresse) })),
      ...sites.map((s) => ({ titre: s.nom, sous: "Ouvrir ce site", icone: s.icone || "compass", action: () => { choix.value = s.url; ouvrir(s.url); } })),
    ];
    E.recherche.chercher = async (texte) => (texte.trim().length < 2 ? [] : [{ groupe: `Dans ${nomSite}`, titre: `Chercher « ${texte.trim()} »`,
      icone: "search", action: () => envoyer({ passerelle: "chercher", texte: texte.trim() }) }]);
  }
  const aller = (adresse) => envoyer({ passerelle: "aller", adresse });
  $("#hote-menus").addEventListener("click", (e) => {
    const a = e.target.closest("[data-adresse]");
    if (!a) return;
    e.preventDefault();
    aller(a.dataset.adresse);
  });
  $("#hote-parametres").addEventListener("click", (e) => { e.preventDefault(); aller(parametres); });
  $("#hote-retour").addEventListener("click", (e) => { e.preventDefault(); envoyer({ passerelle: "retour" }); });
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === ",") { e.preventDefault(); aller(parametres); }
  });

  /* ---- depuis le site : seulement du cadre, et de l'origine du site ouvert */
  addEventListener("message", (e) => {
    if (e.source !== cadre.contentWindow || e.origin !== origine) return;
    const m = e.data;
    if (!m || typeof m !== "object" || typeof m.passerelle !== "string") return;
    noter("←", m);
    switch (m.passerelle) {
      case "pret":
        if (m.site && m.site.nom) { nomSite = m.site.nom; $("#hote-site").textContent = `${m.site.nom}${m.site.version ? ` · ${m.site.version}` : ""}`; }
        envoyer({ passerelle: "integre", hote: "essai" });
        break;
      case "menus":
        menus = Array.isArray(m.menus) ? m.menus.slice(0, 60) : [];
        actif = typeof m.actif === "string" ? m.actif : "";
        if (typeof m.parametres === "string" && m.parametres.startsWith("/")) parametres = m.parametres;
        dessiner();
        break;
      case "titre": $("#hote-titre").textContent = String(m.titre || ""); break;
      case "touche":
        if (m.touche === "ctrl+k") E.recherche.ouvrir();
        else if (m.touche === "ctrl+,") aller(parametres);
        break;
      default: break;
    }
  });

  let premier = "";
  try { premier = localStorage.getItem("hote-essai") || ""; } catch (e) { /* rien */ }
  const depart = new URLSearchParams(location.search).get("site") || premier || (sites[1] || sites[0] || {}).url;
  if (depart) {
    if ([...choix.options].some((o) => o.value === depart)) choix.value = depart;
    ouvrir(depart);
  }
})();
