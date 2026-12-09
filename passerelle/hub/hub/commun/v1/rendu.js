/* =========================================================================
   Interface commune v1 — le dessin commun (window.Commun).

   Le MÊME code dessine la page Paramètres d'un site ET l'onglet Paramètres de
   sa fiche dans le hub (2.2) : les deux écrans ne peuvent pas être différents.
   Seule la « source » change (le site lui-même, ou le hub qui passe au site).

   Commun.parametres(el, source, { fiche })   page Paramètres depuis le contrat du site
   Commun.lanceur.ouvrir(source)              liste « Mes sites » (2.6)
   Commun.lanceur.brancher(source)            le logo ouvre la liste
   Commun.bandeau(id, { html, ton, action })  bandeau en haut de page (maintenance, nouvelle version)
   Commun.section(id, dessiner)               section dessinée par le site lui-même (1.3)

   Besoin d'Encre (encre.js) chargé avant. Aucune autre dépendance.
   ========================================================================= */
(() => {
  "use strict";
  const C = (window.Commun = window.Commun || {});
  const E = () => window.Encre;
  const esc = (s) => E().esc(s);
  const ic = (n, c) => E().ic(n, c);

  /* ------------------------------------------------------------ appels */
  /* Appel JSON sur le site (même origine). Les envois portent X-Site: 1 (règle des kits). */
  C.api = async function (methode, url, corps) {
    const o = { method: methode, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (methode !== "GET") { o.headers["X-Site"] = "1"; o.headers["X-Hub"] = "1"; }
    if (corps !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(corps); }
    let r;
    try { r = await fetch(url, o); } catch (e) { throw new Error("Pas de réseau : réessaie dans un instant."); }
    let d = null;
    try { d = await r.json(); } catch (e) { /* page de connexion, panne */ }
    if (!r.ok || !d || d.ok === false) throw new Error((d && (d.erreur || d.message)) || `Erreur ${r.status}`);
    return d;
  };

  /* Les sources : d'où viennent le contrat et où partent les réglages. */
  C.sourceSite = {
    contrat: () => C.api("GET", "/api/commun/contrat"),
    reglages: (valeurs) => C.api("PUT", "/api/commun/reglages", { valeurs }),
    lire: (quoi) => C.api("GET", `/api/commun/${quoi}`),
    exporter: "/api/commun/donnees/export",
    importer: (corps) => C.api("POST", "/api/commun/donnees/import", corps),
    mesSites: () => C.api("GET", "/api/commun/mes-sites"),
    agirBotpanel: (quoi, corps) => C.api("POST", `/api/commun/botpanel/${quoi}`, corps),
  };
  C.sourceHub = (siteId, lienSite) => ({
    contrat: () => C.api("GET", `/api/panel/sites/${siteId}/commun/contrat`),
    reglages: (valeurs) => C.api("PUT", `/api/panel/sites/${siteId}/commun/reglages`, { valeurs }),
    lire: (quoi) => C.api("GET", `/api/panel/sites/${siteId}/commun/${quoi}`),
    agirBotpanel: (quoi, corps) => C.api("POST", `/api/panel/sites/${siteId}/commun/botpanel/${quoi}`, corps),
    lienSite,
  });

  /* ------------------------------------------------------------ réglages déclarés (1.3) */
  /* Un réglage = { cle, type: texte|nombre|interrupteur|liste, defaut, phrase, aide, choix: [[v, libellé]] } */
  const aide = (r) => (r.aide ? ` <button type="button" class="q" data-t="${esc(r.phrase)}" data-d="${esc(r.aide)}" aria-label="Aide">?</button>` : "");
  const idChamp = (r) => `cm-r-${r.cle}`;

  function dessinerReglage(r, v) {
    const val = v === undefined || v === null ? r.defaut : v;
    if (r.type === "interrupteur") {
      return `<div class="reg-l"><span class="tx"><b>${esc(r.phrase)}${aide(r)}</b>${r.sous ? `<span>${esc(r.sous)}</span>` : ""}</span>`
        + `<input type="checkbox" class="sw" data-cle="${esc(r.cle)}" aria-label="${esc(r.phrase)}"${val ? " checked" : ""}></div>`;
    }
    if (r.type === "liste") {
      const choix = (r.choix || []).map((c) => (Array.isArray(c) ? c : [c, c]));
      if (choix.length <= 4 && choix.every((c) => String(c[1]).length <= 14)) {
        return `<div class="reg-sec cm-champ"><div class="lbl-mono">${esc(r.phrase)}${aide(r)}</div>`
          + `<div class="seg" role="group" aria-label="${esc(r.phrase)}" data-cle="${esc(r.cle)}">`
          + choix.map(([cv, cl]) => `<button type="button" data-v="${esc(cv)}" class="${String(cv) === String(val) ? "on" : ""}" aria-pressed="${String(cv) === String(val)}">${esc(cl)}</button>`).join("")
          + `</div></div>`;
      }
      return `<div class="reg-sec cm-champ"><label class="lbl" for="${idChamp(r)}">${esc(r.phrase)}${aide(r)}</label>`
        + `<select class="input" id="${idChamp(r)}" data-cle="${esc(r.cle)}">`
        + choix.map(([cv, cl]) => `<option value="${esc(cv)}"${String(cv) === String(val) ? " selected" : ""}>${esc(cl)}</option>`).join("")
        + `</select></div>`;
    }
    const nombre = r.type === "nombre";
    return `<div class="reg-sec cm-champ"><label class="lbl" for="${idChamp(r)}">${esc(r.phrase)}${aide(r)}</label>`
      + `<input class="input" id="${idChamp(r)}" data-cle="${esc(r.cle)}" type="${nombre ? "number" : "text"}"`
      + `${nombre && r.min !== undefined ? ` min="${esc(r.min)}"` : ""}${nombre && r.max !== undefined ? ` max="${esc(r.max)}"` : ""}`
      + ` value="${esc(val)}" autocomplete="off"${nombre ? ' inputmode="numeric"' : ""}></div>`;
  }

  /* Enregistre dès qu'un réglage change (comme Apparence) ; une erreur remet l'ancienne valeur. */
  function brancherReglages(racine, source, sections, valeurs) {
    const types = {};
    sections.forEach((s) => (s.reglages || []).forEach((r) => { types[r.cle] = r; }));
    const envoyer = async (cle, v, annuler) => {
      try {
        const d = await source.reglages({ [cle]: v });
        Object.assign(valeurs, (d && d.valeurs) || { [cle]: v });
        E().toast("Enregistré");
        racine.dispatchEvent(new CustomEvent("commun:reglage", { detail: { cle, valeur: v }, bubbles: true }));
      } catch (e) { annuler(); E().toastErr(e); }
    };
    racine.addEventListener("change", (e) => {
      const el = e.target.closest("[data-cle]");
      if (!el || !types[el.dataset.cle] || el.classList.contains("seg")) return;
      const r = types[el.dataset.cle], avant = valeurs[r.cle] ?? r.defaut;
      let v = el.type === "checkbox" ? el.checked : el.value;
      if (r.type === "nombre") {
        v = Number(v);
        if (!Number.isFinite(v)) { el.value = avant; return E().toastErr(new Error("Un nombre, s'il te plaît.")); }
      }
      envoyer(r.cle, v, () => { if (el.type === "checkbox") el.checked = !!avant; else el.value = avant; });
    });
    racine.addEventListener("click", (e) => {
      const b = e.target.closest(".seg[data-cle] [data-v]");
      if (!b) return;
      const seg = b.closest(".seg"), r = types[seg.dataset.cle];
      if (!r || b.classList.contains("on")) return;
      const allumer = (x) => E().$$("[data-v]", seg).forEach((y) => { y.classList.toggle("on", y === x); y.setAttribute("aria-pressed", y === x); });
      const avant = E().$$("[data-v]", seg).find((y) => y.classList.contains("on"));
      allumer(b);
      envoyer(r.cle, b.dataset.v, () => allumer(avant));
    });
  }

  /* ------------------------------------------------------------ sections dessinées par le site */
  const LIBRES = {};
  C.section = (id, dessiner) => { LIBRES[id] = dessiner; };

  /* ------------------------------------------------------------ sections communes */
  const actif = (k, m) => !!(k.modules && k.modules[m] && k.modules[m].actif);
  const option = (k, m, o, defaut) => {
    const x = k.modules && k.modules[m] && k.modules[m].options;
    return x && o in x ? x[o] : defaut;
  };

  const APPARENCE = `<p class="intro">Tout s'enregistre dès que tu changes un réglage, et s'applique à tous tes sites et à tous tes appareils.</p>
<div class="reg-sec"><div class="lbl-mono">Couleur d'accent</div>
  <div class="pastilles" data-encre-accent role="radiogroup" aria-label="Couleur d'accent">
    <button type="button" class="past" data-v="or" role="radio"><i></i>Or</button><button type="button" class="past" data-v="ambre" role="radio"><i></i>Ambre</button><button type="button" class="past" data-v="corail" role="radio"><i></i>Corail</button><button type="button" class="past" data-v="rose" role="radio"><i></i>Rose</button><button type="button" class="past" data-v="lavande" role="radio"><i></i>Lavande</button>
  </div></div>
<div class="reg-sec"><div class="lbl-mono">Thème</div>
  <div class="seg" data-encre-theme role="group" aria-label="Thème"><button type="button" data-v="auto">Automatique</button><button type="button" data-v="clair">Clair</button><button type="button" data-v="sombre">Sombre</button></div></div>
<div class="reg-sec"><div class="lbl-mono">Taille du texte</div>
  <div class="seg seg-tailles" data-encre-taille role="group" aria-label="Taille du texte"><button type="button" data-v="normale" aria-label="Normale"><span class="t-a t1">A</span></button><button type="button" data-v="grande" aria-label="Grande"><span class="t-a t2">A</span></button><button type="button" data-v="plus-grande" aria-label="Plus grande"><span class="t-a t3">A</span></button><button type="button" data-v="tres-grande" aria-label="Très grande"><span class="t-a t4">A</span></button></div></div>
<div class="reg-sec"><div class="lbl-mono">Confort</div>
  <label class="reg-l"><span class="tx"><b>Contraste renforcé</b><span>Textes et traits plus marqués.</span></span><input type="checkbox" class="sw" data-encre-interrupteur="contraste" data-oui="renforce" data-non="normal"></label>
  <label class="reg-l"><span class="tx"><b>Moins d'animations</b><span>Les pages et les fenêtres s'affichent sans mouvement.</span></span><input type="checkbox" class="sw" data-encre-interrupteur="mouvement" data-oui="reduit" data-non="normal"></label></div>`;

  function ecranAccueil(nom) {
    const n = esc(nom);
    return `<p class="intro">${n} s'installe comme une appli, sans store, avec sa propre icône : sur le téléphone, la tablette et l'ordinateur.</p>
<div class="pwa"><figure class="pwa-ic"><img src="/icone-192.png" width="64" height="64" alt=""><figcaption>${n}</figcaption></figure>
  <div class="pwa-tx"><p data-encre-installer-etat>Utilise l'icône d'installation dans la barre d'adresse, ou le menu du navigateur.</p>
  <button type="button" class="btn pri" data-encre-installer="${n}" hidden>${ic("download", "s18")}Installer</button></div></div>
<div class="faq">
  <details><summary>${ic("help")}Sur iPhone et iPad (Safari)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Ouvre ${n} dans Safari.<br>2. Touche le bouton Partager (le carré avec une flèche vers le haut).<br>3. Choisis « Sur l'écran d'accueil », puis « Ajouter ».</p></div></details>
  <details><summary>${ic("help")}Sur Android (Chrome)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Touche le bouton « Installer » ci-dessus s'il est affiché.<br>2. Sinon : le menu ⋮ en haut à droite, puis « Installer l'application » (ou « Ajouter à l'écran d'accueil »).</p></div></details>
  <details><summary>${ic("help")}Sur l'ordinateur (Chrome ou Edge)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Clique « Installer » ci-dessus, ou l'icône d'installation au bout de la barre d'adresse (un écran avec une flèche).<br>2. Sinon : menu ⋮ → « Caster, enregistrer et partager » → « Installer la page en tant qu'application » (Chrome), ou menu … → « Applications » → « Installer ce site en tant qu'application » (Edge).</p></div></details>
</div>`;
  }

  function monCompte(k) {
    const m = k.moi || {};
    return `<p class="intro">Ton compte est le même sur tous les sites : il se gère dans la Passerelle.</p>
<div class="liste-r"><div class="li"><span class="li-ic acc">${ic("user")}</span><span class="tx">${esc(m.nom || m.email || "")}<small>${esc(m.email || "")}</small></span>${m.admin ? '<span class="cm-ici">Admin</span>' : ""}</div></div>
<div class="cm-actions"><a class="btn sm" href="${esc((k.site && k.site.hub) || "")}/parametres#compte">${ic("external", "s16")}Gérer mon compte</a></div>`;
  }

  function donnees(k, source) {
    const imp = option(k, "donnees", "import", true);
    return `<p class="intro">Toutes les données de ${esc(k.site.nom)} dans un seul fichier, pour les garder ou les remettre.</p>
<div class="cm-actions">${source.exporter ? `<a class="btn sm" href="${esc(source.exporter)}" download>${ic("download", "s16")}Exporter</a>` : `<span class="statut">L'export se fait depuis le site.</span>`}
${imp && source.importer ? `<button type="button" class="btn sm gh" data-cm-importer>${ic("upload", "s16")}Importer…</button>` : ""}</div>
${imp ? "" : `<p class="statut">L'import est coupé pour ce site.</p>`}`;
  }

  /* Claude (MCP) : le lien du connecteur de ce site, comme la section Claude du hub. */
  function claude(k, source, fiche) {
    const base = fiche ? (source.lienSite || "") : location.origin;
    const lien = `${base}/api/mcp`, nom = esc((k.site && k.site.nom) || "ce site");
    return `<p class="intro">Branche Claude sur ${nom} : il peut lire l'état du site et utiliser ses outils, toujours après ton accord pour ce qui change quelque chose.</p>
<div class="reg-l"><div class="tx"><b>Lien à coller dans Claude</b><span class="mono">${esc(lien)}</span></div><button type="button" class="btn sm" data-cm-copier="${esc(lien)}">${ic("copy", "s16")}Copier</button></div>
<ol class="cm-etapes">
  <li>Dans Claude : Paramètres → Connecteurs → Ajouter un connecteur personnalisé.</li>
  <li>Colle le lien, puis « Se connecter ».</li>
  <li>${nom} demande « Autoriser Claude ? » : réponds Autoriser. C'est tout.</li>
</ol>
${fiche ? "" : `<div class="cm-actions"><button type="button" class="btn sm dn" data-cm-mcp-deconnecter>${ic("logout", "s16")}Déconnecter Claude</button></div>
<p class="statut">Déconnecter Claude coupe le connecteur de ce site ; il faudra refaire « Se connecter » dans Claude.</p>`}`;
  }

  /* ------------------------------------------------------------ BotPanel (module à la carte) */
  /* Paramètres → BotPanel : ce qu'il faut créer dans BotPanel pour chaque notification (slug, variables,
     message proposé, boutons) et chaque action (adresse du webhook, données). Le même dessin sert au hub
     pour ses propres notifications (modèle de référence). src = { lire(), agir(quoi, corps) }. */
  function texteFiche(n) {
    const l = [`Nom : ${n.titre}`, `Slug : ${n.slug}`, `Message :`, n.message, ""];
    if ((n.variables || []).length) l.push("Variables :", ...n.variables.map((v) => `  {var:${v.nom}} : ${v.texte}`), "");
    (n.boutons || []).forEach((b) => l.push(`Bouton « ${b.libelle} » : webhook ${b.url}`, `  Données JSON : ${JSON.stringify(b.donnees || {})}`));
    return l.join("\n").trim();
  }
  C.botpanel = async function (el, src) {
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    let d;
    try { d = await src.lire(); } catch (e) { el.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; return; }
    const existe = Array.isArray(d.existe) ? new Set(d.existe) : null;
    const notifs = d.notifications || [], actions = d.actions || [];
    const etat = (slug) => existe === null ? `<span class="statut">?</span>`
      : existe.has(slug) ? `<span class="statut ok">Dans BotPanel</span>` : `<span class="statut warn">À créer</span>`;
    let h = d.actif === false ? `<p class="statut warn">Le module BotPanel est coupé pour ce site : rien ne part. Il s'allume dans la fiche du site, onglet Modules.</p>` : "";
    if (d.botpanel) h += `<p class="statut warn">${esc(d.botpanel)}</p>`;
    h += notifs.map((n, i) => `<div class="cm-bp">
  <div class="reg-l"><div class="tx"><b>${esc(n.titre)}</b><span class="mono">${esc(n.slug)}</span></div>${etat(n.slug)}</div>
  ${n.sur ? `<p class="muted petit">Part toute seule à chaque « ${esc(n.sur)} ».</p>` : ""}
  ${(n.variables || []).length ? `<div class="cm-bp-vars">${n.variables.map((v) => `<div><code>{var:${esc(v.nom)}}</code><span>${esc(v.texte)}</span></div>`).join("")}</div>` : ""}
  <div class="lbl-mono">Message proposé</div><pre class="cm-bp-msg">${esc(n.message)}</pre>
  ${(n.boutons || []).map((b) => `<p class="cm-bp-b">Bouton <b>${esc(b.libelle)}</b> : webhook <span class="mono">${esc(b.url)}</span>, données <span class="mono">${esc(JSON.stringify(b.donnees || {}))}</span></p>`).join("")}
  <div class="cm-actions"><button type="button" class="btn sm" data-bp-copier="${i}">${ic("copy", "s16")}Copier la fiche</button>
  ${src.agir && !(existe && existe.has(n.slug)) ? `<button type="button" class="btn sm pri" data-bp-creer="${i}">${ic("plus", "s16")}Créer dans BotPanel</button>` : ""}
  ${src.agir ? `<button type="button" class="btn sm gh" data-bp-essai="${i}">${ic("bell", "s16")}Envoyer un essai</button>` : ""}</div>
</div>`).join("");
    if (actions.length) {
      h += `<div class="lbl-mono" style="margin-top: 18px">Actions : BotPanel agit sur le site</div>
<p class="muted petit">Pour un bouton « Webhook » ou une commande : colle l'adresse, et les données JSON. La Passerelle vérifie la signature de BotPanel puis passe l'action au site.</p>`;
      h += actions.map((a, i) => `<div class="cm-bp">
  <div class="reg-l"><div class="tx"><b>${esc(a.titre)}</b><span class="mono">${esc(a.nom)}</span></div></div>
  <div class="reg-l"><div class="tx"><b>Adresse du webhook</b><span class="mono">${esc(a.url)}</span></div><button type="button" class="btn sm" data-cm-copier="${esc(a.url)}">${ic("copy", "s16")}Copier</button></div>
  <div class="reg-l"><div class="tx"><b>Données JSON</b><span class="mono">${esc(JSON.stringify(a.modele || {}))}</span></div><button type="button" class="btn sm" data-cm-copier="${esc(JSON.stringify(a.modele || {}))}">${ic("copy", "s16")}Copier</button></div>
  ${(a.donnees || []).length ? `<div class="cm-bp-vars">${a.donnees.map((v) => `<div><code>${esc(v.nom)}</code><span>${esc(v.texte)}</span></div>`).join("")}</div>` : ""}
  ${src.agir ? `<form class="ligne cm-bp-essai" data-bp-action="${i}">${(a.donnees || []).map((v) => `<input class="input" name="${esc(v.nom)}" placeholder="${esc(v.nom)}" aria-label="${esc(v.texte)}" autocomplete="off">`).join("")}<button type="submit" class="btn sm gh">${ic("play", "s16")}Essayer</button></form>` : ""}
</div>`).join("");
    }
    if (!notifs.length && !actions.length) h += `<div class="vide">${ic("bell")}<b>Rien de déclaré</b><span>Le site déclare ses notifications avec kit.notification et ses actions avec kit.action.</span></div>`;
    el.innerHTML = h;
    const occupe = (b, f) => (E().occupe ? E().occupe(b, f) : f());
    E().$$("[data-bp-copier]", el).forEach((b) => b.addEventListener("click", () => E().copier(texteFiche(notifs[+b.dataset.bpCopier]), b)));
    E().$$("[data-cm-copier]", el).forEach((b) => b.addEventListener("click", () => E().copier(b.dataset.cmCopier, b)));
    E().$$("[data-bp-creer]", el).forEach((b) => b.addEventListener("click", () => occupe(b, async () => {
      try { E().toast((await src.agir("creer", { slug: notifs[+b.dataset.bpCreer].slug })).message); C.botpanel(el, src); }
      catch (e) { E().toastErr(e); }
    })));
    E().$$("[data-bp-essai]", el).forEach((b) => b.addEventListener("click", () => occupe(b, async () => {
      try { E().toast((await src.agir("essai", { slug: notifs[+b.dataset.bpEssai].slug })).message); } catch (e) { E().toastErr(e); }
    })));
    E().$$("[data-bp-action]", el).forEach((f) => f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const a = actions[+f.dataset.bpAction], donnees = {};
      (a.donnees || []).forEach((v) => { donnees[v.nom] = f.elements[v.nom].value; });
      occupe(f.querySelector("button"), async () => {
        try { const r = await src.agir("essai-action", { action: a.nom, donnees }); E().toast(r.message || "Fait."); }
        catch (e) { E().toastErr(e); }
      });
    }));
  };

  /* La liste des sections, rangées comme la page Paramètres du hub (groupes de la charte). */
  function sectionsDe(k, source, fiche) {
    const moi = k.moi || {}, admin = fiche || !!moi.admin, out = [];
    const nom = (k.site && k.site.nom) || "Ce site";
    if (!fiche) {
      out.push({ id: "apparence", titre: "Apparence", icone: "palette", groupe: "compte", sous: "Couleur, thème, texte, pour tous les sites", html: APPARENCE });
      if (k.identite && k.identite.mode === "plusieurs" && moi.email)
        out.push({ id: "compte", titre: "Mon compte", icone: "user", groupe: "compte", sous: moi.email, html: monCompte(k) });
      if (actif(k, "ecran_accueil"))
        out.push({ id: "ecran-accueil", titre: "Ajouter à l'écran d'accueil", icone: "download", groupe: "compte", sous: "Installer comme une appli", html: ecranAccueil(nom) });
    }
    (k.sections || []).forEach((s) => {
      if (s.admin && !admin) return;
      out.push({ ...s, groupe: s.groupe || "site", declaree: true });
    });
    if (admin) {
      if (actif(k, "donnees")) out.push({ id: "donnees", titre: "Mes données", icone: "layers", groupe: "administration", sous: "Exporter, importer", html: donnees(k, source) });
      if (actif(k, "mcp")) out.push({ id: "claude", titre: "Claude (MCP)", icone: "chat", groupe: "administration", sous: "Brancher Claude sur ce site", html: claude(k, source, fiche) });
      const bp = k.botpanel || {};
      if (actif(k, "botpanel") && (bp.notifications || bp.actions)) out.push({ id: "botpanel", titre: "BotPanel", icone: "bell", groupe: "administration",
        sous: [bp.notifications ? `${bp.notifications} notification${bp.notifications > 1 ? "s" : ""}` : "", bp.actions ? `${bp.actions} action${bp.actions > 1 ? "s" : ""}` : ""].filter(Boolean).join(", "), charger: "botpanel" });
      if (actif(k, "journal")) out.push({ id: "erreurs", titre: "Journal et erreurs", icone: "clock", groupe: "administration", sous: "Erreurs et ce qui s'est passé", charger: "erreurs" });
      if (actif(k, "maj")) out.push({ id: "maj", titre: "Mise à jour", icone: "download", groupe: "administration", sous: "Depuis le panel",
        html: `<p class="intro">Les mises à jour de ${esc(nom)} se font depuis le panel de la Passerelle : nouveautés, mise à jour, retour en arrière, sauvegardes.</p><div class="cm-actions"><a class="btn sm" href="${esc((k.site && k.site.hub) || "")}/panel">${ic("layers", "s16")}Ouvrir le panel</a></div>` });
      if (actif(k, "maintenance")) {
        const mt = k.maintenance || {};
        out.push({ id: "maintenance", titre: "Maintenance", icone: "wrench", groupe: "administration", sous: mt.actif ? "En cours" : "Le site est ouvert",
          html: `<p class="intro">${mt.actif ? `Maintenance en cours${mt.message ? ` : « ${esc(mt.message)} »` : ""}. Les admins voient le site, les autres une page d'attente.` : "Le site est ouvert à tous."} Elle se lance et s'arrête depuis le panel.</p>` });
      }
    }
    if (actif(k, "version")) out.push({ id: "version", titre: "Version et nouveautés", icone: "sparkle", groupe: "version", sous: `Version ${(k.site && k.site.version) || "?"}`, charger: "nouveautes" });
    if (actif(k, "aide") && !fiche) out.push({ id: "aide", titre: "Aide et à propos", icone: "help", groupe: "aide", sous: nom,
      html: `<p class="intro">${esc(nom)}, version ${esc((k.site && k.site.version) || "?")}. Il fait partie de tes sites de la Passerelle : touche le logo en haut pour passer à un autre site. Les « ? » à côté des réglages expliquent chacun d'eux.</p>` });
    return out;
  }

  const GROUPES = [["compte", "Mon compte"], ["site", "Ce site"], ["administration", "Administration"], ["version", ""], ["aide", ""]];

  async function chargerListe(el, source, quoi) {
    if (quoi === "botpanel") return C.botpanel(el, { lire: () => source.lire("botpanel"), agir: source.agirBotpanel });
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try {
      const d = await source.lire(quoi);
      if (quoi === "nouveautes") {
        const l = d.nouveautes || [];
        el.innerHTML = l.length ? `<div class="cm-nouv">${l.slice(0, 20).map((n) => `<div class="cm-n"><div class="lbl-mono">${esc(n.version || "")}${n.date ? ` · ${esc(n.date)}` : ""}</div><b>${esc(n.titre || "")}</b>${n.resume ? `<p class="muted">${esc(n.resume)}</p>` : ""}${[...(n.points || []), ...(n.ajouts || [])].length ? `<ul>${[...(n.points || []), ...(n.ajouts || [])].map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}${(n.corrections || []).length ? `<p class="muted petit">Corrigé : ${n.corrections.map(esc).join(" · ")}</p>` : ""}</div>`).join("")}</div>`
          : `<div class="vide">${ic("sparkle")}<b>Rien de noté pour l'instant</b></div>`;
      } else {
        const l = d.erreurs || [];
        el.innerHTML = (l.length ? `<div class="liste-r">${l.slice(0, 50).map((x) => `<div class="li"><span class="li-ic err">${ic("alert")}</span><span class="tx">${esc(x.message)}<small>${esc(x.quand || "")}${x.chemin ? ` · ${esc(x.chemin)}` : ""}</small></span></div>`).join("")}</div>`
          : `<div class="vide">${ic("check")}<b>Aucune erreur</b><span>Tout va bien.</span></div>`) + `<div data-cm-evts></div>`;
        // Ce qui s'est passé : les événements du site (modules qui se parlent). Un vieux kit n'en a pas : rien.
        source.lire("evenements").then((e) => {
          const ev = (e && e.evenements) || [], zone = el.querySelector("[data-cm-evts]");
          if (!ev.length || !zone) return;
          zone.innerHTML = `<div class="lbl-mono" style="margin-top: 18px">Ce qui s'est passé</div><div class="liste-r">${ev.slice(0, 30).map((x) => `<div class="li"><span class="li-ic">${ic("clock")}</span><span class="tx"><span class="mono">${esc(x.nom)}</span>${x.id !== undefined ? ` n° ${esc(x.id)}` : ""}${x.action ? ` · ${esc(x.action)}` : ""}<small>${esc(x.quand || "")} · ${esc(x.qui || "")}${x.via && x.via !== "site" ? ` · par ${esc(x.via)}` : ""}</small></span></div>`).join("")}</div>`;
        }).catch(() => {});
      }
    } catch (e) { el.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; }
  }

  /* Dessine la page Paramètres dans el. options.fiche : vue du hub (pas de section personnelle). */
  C.parametres = async function (el, source = C.sourceSite, options = {}) {
    const fiche = !!options.fiche;
    let k;
    el.innerHTML = `<p class="statut">Chargement des paramètres…</p>`;
    try { k = await source.contrat(); } catch (e) {
      el.innerHTML = `<div class="vide">${ic("alert")}<b>Paramètres indisponibles</b><span>${esc(e.message)}</span></div>`;
      return null;
    }
    const valeurs = { ...(k.valeurs || {}) };
    const secs = sectionsDe(k, source, fiche);
    const liste = GROUPES.map(([gid, gt]) => {
      const s = secs.filter((x) => x.groupe === gid);
      if (!s.length) return "";
      return `<div data-groupe-reg="${gid}">${gt ? `<div class="reg-g">${gt}</div>` : ""}<div class="liste-r">`
        + s.map((x, i) => `<a class="li" href="#${esc(x.id)}" data-reg="${esc(x.id)}"><span class="li-ic${i === 0 && (gid === "compte" || gid === "site") ? " acc" : ""}">${ic(x.icone || "gear")}</span><span class="tx">${esc(x.titre)}<small>${esc(x.sous || "")}</small></span>${ic("chev", "s18 muted")}</a>`).join("")
        + `</div></div>`;
    }).join("");
    const panneaux = secs.map((x) => {
      let corps = x.html || "";
      if (x.declaree) {
        corps = (x.intro ? `<p class="intro">${esc(x.intro)}</p>` : "")
          + (x.libre && !fiche ? `<div data-cm-libre="${esc(x.id)}"></div>` : "")
          + (x.libre && fiche ? `<p class="intro">Sur le site, cette section a sa propre présentation ; ici, ses réglages sous leur forme commune.${source.lienSite ? ` <a href="${esc(source.lienSite)}/parametres#${esc(x.id)}" target="_blank" rel="noopener">L'ouvrir sur le site</a>` : ""}</p>` : "")
          // Une section libre se dessine elle-même sur le site ; ses réglages déclarés sont montrés sous
          // la forme commune dans le hub (le hub ne lance jamais le code d'un site), ou si elle n'a pas de dessin.
          + (!x.libre || fiche || !LIBRES[x.id] ? (x.reglages || []).map((r) => dessinerReglage(r, valeurs[r.cle])).join("") : "");
      }
      if (x.charger) corps = `<div data-cm-charger="${x.charger}"></div>`;
      return `<section class="carte reg-panneau" data-panneau="${esc(x.id)}" hidden><h2>${ic(x.icone || "gear", "s22 acc")}${esc(x.titre)}</h2>${corps}</section>`;
    }).join("");
    const sortie = !fiche ? `<div><div class="liste-r"><a class="li dn" href="${esc((k.site && k.site.hub) || "")}/deconnexion"><span class="li-ic">${ic("logout")}</span><span class="tx">Se déconnecter<small>De tous les sites</small></span></a></div></div>` : "";
    el.innerHTML = `<div class="reglages" data-encre-parametres${fiche ? ' data-cm-fiche' : ""}>
  <div class="reg-liste"><label class="champ reg-cherche">${ic("search", "s18")}<input type="search" placeholder="Chercher un réglage…" aria-label="Chercher un réglage" data-encre-parametres-filtre></label>${liste}${sortie}</div>
  <div class="reg-det"><a class="btn sm gh reg-retour" href="#">${ic("chevl", "s18")}Paramètres</a>${panneaux}</div></div>`;
    const reg = el.firstElementChild;
    if (fiche) {
      // Dans la fiche, l'adresse garde #parametres (l'onglet) : le panneau se choisit sans toucher à l'adresse.
      reg.classList.add("cm-sans-hash");
      const montrer = (id) => {
        E().$$(".reg-panneau", reg).forEach((p) => { p.hidden = p.dataset.panneau !== id; });
        E().$$("[data-reg]", reg).forEach((a) => a.classList.toggle("on", a.dataset.reg === id));
        reg.classList.add("detail");
      };
      reg.addEventListener("click", (e) => {
        const a = e.target.closest("[data-reg]");
        if (a) { e.preventDefault(); montrer(a.dataset.reg); }
        if (e.target.closest(".reg-retour")) { e.preventDefault(); reg.classList.remove("detail"); }
      });
      if (secs[0]) { montrer(secs[0].id); reg.classList.remove("detail"); }
      const champ = reg.querySelector("[data-encre-parametres-filtre]");
      champ.addEventListener("input", () => {
        const q = E().recherche && champ.value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
        E().$$(".reg-liste .li", reg).forEach((li) => { li.hidden = !!q && !li.textContent.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().includes(q); });
      });
    } else {
      E().parametres.brancher(reg);
      if (E().apparence && E().apparence.marquer) E().apparence.marquer(reg);
    }
    brancherReglages(reg, source, k.sections || [], valeurs);
    E().$$("[data-cm-charger]", reg).forEach((x) => chargerListe(x, source, x.dataset.cmCharger));
    E().$$("[data-cm-libre]", reg).forEach((x) => {
      const f = LIBRES[x.dataset.cmLibre];
      if (!f) return;
      try {
        f(x, { valeurs, contrat: k, enregistrer: async (v) => { const d = await source.reglages(v); Object.assign(valeurs, (d && d.valeurs) || v); return d; } });
      } catch (e) { x.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; }
    });
    const imp = reg.querySelector("[data-cm-importer]");
    if (imp) imp.addEventListener("click", () => importer(source));
    E().$$("[data-cm-copier]", reg).forEach((b) => b.addEventListener("click", () => E().copier(b.dataset.cmCopier, b)));
    const deco = reg.querySelector("[data-cm-mcp-deconnecter]");
    if (deco) deco.addEventListener("click", async () => {
      const ok = await E().confirmer("Déconnecter Claude de ce site ?", { titre: "Claude (MCP)", ok: "Déconnecter", danger: true });
      if (!ok) return;
      try { await C.api("POST", "/api/mcp/oauth/deconnecter", {}); E().toast("Claude est déconnecté."); } catch (e) { E().toastErr(e); }
    });
    C.contrat = C.contrat || k;
    return k;
  };

  /* Import commun : choisir le fichier, voir l'aperçu, confirmer (format <site>-export/1). */
  function importer(source) {
    const entree = document.createElement("input");
    entree.type = "file";
    entree.accept = "application/json,.json";
    entree.addEventListener("change", async () => {
      const f = entree.files && entree.files[0];
      if (!f) return;
      let donnees;
      try { donnees = JSON.parse(await f.text()); } catch (e) { return E().toastErr(new Error("Ce fichier n'est pas un export lisible.")); }
      try {
        const a = await source.importer({ donnees, confirmer: false });
        const ok = await E().confirmer(a.apercu || "Remplacer les données par celles du fichier ?",
          { titre: "Importer", ok: "Importer", danger: true, detail: "Une sauvegarde de l'état actuel est faite d'abord." });
        if (!ok) return;
        const r = await source.importer({ donnees, confirmer: true });
        E().toast(r.message || "Import fait.");
      } catch (e) { E().toastErr(e); }
    });
    entree.click();
  }

  /* ------------------------------------------------------------ lanceur (2.6) */
  /* Appui long sur un lien (téléphone) : ouvre à part. Encre.appuiLong ignore les liens, d'où celui-ci. */
  function appuiLongLien(racine, surAppui) {
    let t = null, x0 = 0, y0 = 0, fait = false;
    const stop = () => { clearTimeout(t); t = null; };
    racine.addEventListener("pointerdown", (e) => {
      const a = e.target.closest("a.li");
      if (!a || e.pointerType === "mouse") return;
      x0 = e.clientX; y0 = e.clientY; fait = false; stop();
      t = setTimeout(() => { t = null; fait = true; E().vibrer(12); surAppui(a); }, 480);
    });
    racine.addEventListener("pointermove", (e) => { if (t && (Math.abs(e.clientX - x0) > 9 || Math.abs(e.clientY - y0) > 9)) stop(); }, { passive: true });
    ["pointerup", "pointercancel"].forEach((n) => racine.addEventListener(n, stop));
    racine.addEventListener("click", (e) => { if (fait) { e.preventDefault(); e.stopPropagation(); fait = false; } }, true);
    racine.addEventListener("contextmenu", (e) => { if (e.target.closest("a.li")) e.preventDefault(); });
  }

  const CACHE_SITES = "commun-mes-sites";
  C.lanceur = {
    _source: null,
    async liste(source) {
      try {
        const d = await source.mesSites();
        try { localStorage.setItem(CACHE_SITES, JSON.stringify(d.sites || [])); } catch (e) { /* plein */ }
        return { sites: d.sites || [], horsLigne: false };
      } catch (e) {
        let l = [];
        try { l = JSON.parse(localStorage.getItem(CACHE_SITES) || "[]") || []; } catch (x) { /* rien */ }
        return { sites: l, horsLigne: true };
      }
    },
    async ouvrir(source = this._source || C.sourceSite) {
      const f = E().feuille({ titre: "Mes sites", html: `<p class="statut">Chargement…</p>`, classe: "cm-lanceur" });
      const { sites, horsLigne } = await this.liste(source);
      const html = (sites.length ? `<div class="liste-r cm-sites">${sites.map((s) => {
        const ici = s.actuel || (s.lien && new URL(s.lien, location.href).host === location.host);
        return `<a class="li${ici ? " on" : ""}" href="${esc(s.lien)}"${ici ? ' aria-current="page"' : ""}><span class="li-ic${ici ? " acc" : ""}">${ic(s.icone || "compass")}</span><span class="tx">${esc(s.nom)}<small>${esc(s.description || new URL(s.lien, location.href).host)}</small></span>${ici ? '<span class="cm-ici">Ici</span>' : ic("chev", "s18 muted")}</a>`;
      }).join("")}</div>` : `<div class="vide">${ic("compass")}<b>Liste indisponible</b><span>La Passerelle ne répond pas pour l'instant.</span></div>`)
        + (horsLigne && sites.length ? `<p class="statut">Liste gardée sur cet appareil (la Passerelle ne répond pas).</p>` : "")
        + `<p class="statut cm-astuce">Appui long ou Ctrl+clic : ouvrir à part.</p>`;
      f.corps.innerHTML = html;
      appuiLongLien(f.corps, (a) => window.open(a.href, "_blank", "noopener"));
      return f;
    },
    /* Le logo (ou tout [data-commun-lanceur]) ouvre la liste. Ctrl+clic garde le lien normal. */
    brancher(source) {
      this._source = source;
      document.addEventListener("click", (e) => {
        const a = e.target.closest("[data-commun-lanceur], [data-commun-marque], .top .brand, .side .brand");
        if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        this.ouvrir(source);
      });
      E().$$("[data-commun-lanceur], [data-commun-marque], .top .brand, .side .brand").forEach((a) => {
        a.setAttribute("aria-haspopup", "dialog");
        a.setAttribute("title", "Mes sites");
      });
    },
  };

  /* ------------------------------------------------------------ bandeaux */
  C.bandeau = function (id, { html = "", ton = "info", action = null } = {}) {
    let b = document.getElementById(`cm-b-${id}`);
    if (!html) { if (b) b.remove(); return null; }
    if (!b) {
      b = document.createElement("div");
      b.id = `cm-b-${id}`;
      const zone = document.querySelector("[data-commun-bandeaux]") || document.querySelector(".pages .page.on") || document.querySelector("main") || document.body;
      zone.prepend(b);
    }
    b.className = `bandeau-c cm-bandeau cm-${ton}`;
    b.setAttribute("role", ton === "alerte" ? "alert" : "status");
    b.innerHTML = `${ic(ton === "alerte" ? "alert" : ton === "maintenance" ? "wrench" : "sparkle", "s18")}<span>${html}</span>`
      + (action ? `<button type="button" class="btn sm pri">${esc(action.texte)}</button>` : "");
    if (action) b.querySelector("button").addEventListener("click", action.fn);
    return b;
  };
})();
