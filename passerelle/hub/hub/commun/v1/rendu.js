/* =========================================================================
   Interface commune v1 — le dessin commun (window.Commun).

   Le MÊME code dessine la page Paramètres d'un site ET l'onglet Paramètres de
   sa fiche dans le hub (2.2) : les deux écrans ne peuvent pas être différents.
   Seule la « source » change (le site lui-même, ou le hub qui passe au site).

   Commun.parametres(el, source, { fiche })   page Paramètres depuis le contrat du site
   Commun.lanceur.ouvrir(source)              liste « Mes sites » (2.6)
   Commun.lanceur.brancher(source)            le logo ouvre la liste
   Commun.bandeau(id, { html, ton, action })  bandeau en haut de page (maintenance, nouvelle version)
   Commun.connexion.verifier()                dit si la connexion a expiré (et montre le bandeau commun)
   Commun.section(id, dessiner)               section dessinée par le site lui-même (1.3)

   Besoin d'Encre (encre.js) chargé avant. Aucune autre dépendance.
   ========================================================================= */
(() => {
  "use strict";
  const C = (window.Commun = window.Commun || {});
  const E = () => window.Encre;
  const An = () => window.Anim;             // les animations communes (anim.js) ; la page marche aussi sans
  const esc = (s) => E().esc(s);
  const ic = (n, c) => E().ic(n, c);

  /* ------------------------------------------------------------ appels */
  /* Appel JSON sur le site (même origine). Les envois portent X-Site: 1 (règle des kits). */
  C.api = async function (methode, url, corps) {
    const o = { method: methode, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (methode !== "GET") { o.headers["X-Site"] = "1"; o.headers["X-Hub"] = "1"; }
    if (corps !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(corps); }
    let r;
    // Connexion expirée : la redirection vers la page de connexion fait échouer l'appel comme une panne de réseau.
    const expiree = async () => { if ((await C.connexion.verifier()).expiree) throw new Error("Ta connexion a expiré : reconnecte-toi."); };
    try { r = await fetch(url, o); } catch (e) { await expiree(); throw new Error("Pas de réseau : réessaie dans un instant."); }
    let d = null;
    try { d = await r.json(); } catch (e) { /* page de connexion, panne */ }
    if (r.status === 401 || (r.redirected && !d)) await expiree();
    if (!r.ok || !d || d.ok === false) throw new Error((d && (d.erreur || d.message)) || `Erreur ${r.status}`);
    return d;
  };

  /* ------------------------------------------------------------ connexion expirée (24/12/2026) */
  /* Un seul message, le même partout : « Ta connexion a expiré », avec « Se reconnecter ». La veille regarde chaque minute et
     au retour sur la page ; C.api regarde quand un appel échoue ; un site peut appeler Commun.connexion.verifier() quand un
     de SES appels échoue. Un site qui montre déjà son propre message l'annonce : preventDefault() sur l'événement
     « commun:connexion-expiree » du document, et le bandeau commun ne s'affiche pas. */
  C.connexion = {
    adresse: "/api/commun/version",        // une adresse fermée du site ; le hub met la sienne
    vue: false, expiree: false,
    /* Rend { expiree, d } : d = la réponse (JSON) si tout va bien, null hors ligne ou en panne. */
    async verifier() {
      let r, d = null;
      try {
        r = await fetch(this.adresse, { cache: "no-store", credentials: "same-origin", redirect: "manual", headers: { Accept: "application/json" } });
        if (r.ok) d = await r.json();
      } catch (e) { return { expiree: this.expiree, d: null }; }
      if (d) { this.vue = true; this.montrer(false); }
      // « vue » : quelqu'un qui n'a jamais été connecté (page ouverte à tous) n'a pas de connexion à perdre.
      else if (this.vue && (r.type === "opaqueredirect" || r.status === 401)) this.montrer(true);
      return { expiree: this.expiree, d };
    },
    montrer(oui) {
      const avant = this.expiree;
      this.expiree = oui;
      if (!oui) { if (avant) C.bandeau("connexion"); return; }
      if (document.getElementById("cm-b-connexion")) return;
      if (!document.dispatchEvent(new CustomEvent("commun:connexion-expiree", { cancelable: true }))) return;
      C.bandeau("connexion", { ton: "alerte", html: "<b>Ta connexion a expiré.</b>", action: { texte: "Se reconnecter", fn: () => this.reconnecter() } });
    },
    async reconnecter() {
      // Dans l'appli « Mes sites », la page de connexion ne s'ouvre pas dans un cadre : c'est l'appli qui se reconnecte.
      if (window.top !== window) {
        try {
          const m = await (await fetch("/commun/v1/marque.json", { credentials: "same-origin" })).json();
          if (/^https:/.test(m.hub || "")) { window.top.location.href = `${m.hub}/telephone/?connexion=1`; return; }
        } catch (e) { /* rechargement simple */ }
      }
      location.reload();
    },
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
    maj: { lire: "/api/commun/maj", agir: (action) => C.api("POST", `/api/commun/maj/${action}`, {}) },
  };
  C.sourceHub = (siteId, lienSite) => ({
    contrat: () => C.api("GET", `/api/panel/sites/${siteId}/commun/contrat`),
    reglages: (valeurs) => C.api("PUT", `/api/panel/sites/${siteId}/commun/reglages`, { valeurs }),
    lire: (quoi) => C.api("GET", `/api/panel/sites/${siteId}/commun/${quoi}`),
    agirBotpanel: (quoi, corps) => C.api("POST", `/api/panel/sites/${siteId}/commun/botpanel/${quoi}`, corps),
    maj: { lire: `/api/panel/sites/${siteId}/maj`, chercher: true, agir: (action) => C.api("POST", `/api/panel/sites/${siteId}/ordres`, { action }) },
    lienSite,
  });

  /* ------------------------------------------------------------ réglages déclarés (1.3) */
  /* Un réglage = { cle, type: texte|nombre|interrupteur|liste, defaut, phrase, aide, choix: [[v, libellé]] } */
  const aide = (r) => (r.aide ? ` <button type="button" class="q" data-t="${esc(r.phrase)}" data-d="${esc(r.aide)}" aria-label="Aide">?</button>` : "");
  const idChamp = (r) => `cm-r-${esc(r.cle)}`;

  const DEFINI = "•••••••• (enregistré, écris pour changer)";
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
    if (r.type === "secret") {
      // Une clé ou un mot de passe : la valeur ne vient jamais du site, on sait seulement s'il y en a une.
      return `<div class="reg-sec cm-champ"><label class="lbl" for="${idChamp(r)}">${esc(r.phrase)}${aide(r)}</label>`
        + `<input class="input" id="${idChamp(r)}" data-cle="${esc(r.cle)}" type="password" value="" autocomplete="new-password" spellcheck="false"`
        + ` placeholder="${r.defini ? DEFINI : "Pas encore donné"}"></div>`;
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
      if (r.type === "secret") {
        if (!v.trim()) return;                   // vide : on garde celui d'avant
        el.value = "";
        return envoyer(r.cle, v, () => { el.value = v; }).then(() => { if (!el.value) el.placeholder = DEFINI; });
      }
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

  const AIDE_APPARENCE = "Tout s'enregistre dès que tu changes un réglage, et s'applique à tous tes sites et à tous tes appareils.";
  const APPARENCE = `<div class="reg-sec"><div class="lbl-mono">Couleur d'accent</div>
  <div class="pastilles" data-encre-accent role="radiogroup" aria-label="Couleur d'accent">
    <button type="button" class="past" data-v="or" role="radio"><i></i>Or</button><button type="button" class="past" data-v="ambre" role="radio"><i></i>Ambre</button><button type="button" class="past" data-v="corail" role="radio"><i></i>Corail</button><button type="button" class="past" data-v="rose" role="radio"><i></i>Rose</button><button type="button" class="past" data-v="lavande" role="radio"><i></i>Lavande</button>
  </div></div>
<div class="reg-sec"><div class="lbl-mono an-th">Thème<label class="an-sw nuit" title="Clair ou sombre"><input type="checkbox" data-an-nuit aria-label="Thème sombre"><span class="fond"><i></i><i></i><i></i></span><span class="rond-sw"></span></label></div>
  <div class="seg" data-encre-theme role="group" aria-label="Thème"><button type="button" data-v="auto">Automatique</button><button type="button" data-v="clair">Clair</button><button type="button" data-v="sombre">Sombre</button></div></div>
<div class="reg-sec"><div class="lbl-mono">Taille du texte</div>
  <div class="seg seg-tailles" data-encre-taille role="group" aria-label="Taille du texte"><button type="button" data-v="normale" aria-label="Normale"><span class="t-a t1">A</span></button><button type="button" data-v="grande" aria-label="Grande"><span class="t-a t2">A</span></button><button type="button" data-v="plus-grande" aria-label="Plus grande"><span class="t-a t3">A</span></button><button type="button" data-v="tres-grande" aria-label="Très grande"><span class="t-a t4">A</span></button></div></div>
<div class="reg-sec"><div class="lbl-mono">Confort</div>
  <div class="reg-l"><span class="tx"><b><label for="reg-contraste">Contraste renforcé</label> <button type="button" class="q" data-t="Contraste renforcé" data-d="Textes et traits plus marqués." aria-label="Aide">?</button></b></span><input type="checkbox" class="sw" id="reg-contraste" data-encre-interrupteur="contraste" data-oui="renforce" data-non="normal"></div>
  <div class="reg-l"><span class="tx"><b><label for="reg-mouvement">Moins d'animations</label> <button type="button" class="q" data-t="Moins d'animations" data-d="Les pages et les fenêtres s'affichent sans mouvement." aria-label="Aide">?</button></b></span><input type="checkbox" class="sw" id="reg-mouvement" data-encre-interrupteur="mouvement" data-oui="reduit" data-non="normal"></div>
  <div class="reg-l"><span class="tx"><b><label for="reg-ombres">Ombres qui bougent</label> <button type="button" class="q" data-t="Ombres qui bougent" data-d="Les ombres des cartes suivent le téléphone quand tu le penches, ou la souris sur ordinateur. L'iPhone demande la permission. Réglage de cet appareil seulement." aria-label="Aide">?</button></b></span><input type="checkbox" class="sw" id="reg-ombres" data-an-ombres></div></div>`;

  function ecranAccueil(nom) {
    const n = esc(nom);
    return `<div class="pwa"><figure class="pwa-ic"><img src="/icone-192.png" width="64" height="64" alt=""><figcaption>${n}</figcaption></figure>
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
    return `<div class="liste-r"><div class="li"><span class="li-ic acc">${ic("user")}</span><span class="tx">${esc(m.nom || m.email || "")}<small>${esc(m.email || "")}</small></span>${m.admin ? '<span class="cm-ici">Admin</span>' : ""}</div></div>
<div class="cm-actions"><a class="btn sm" href="${esc((k.site && k.site.hub) || "")}/parametres#compte">${ic("external", "s16")}Gérer mon compte</a></div>`;
  }

  function donnees(k, source) {
    const imp = option(k, "donnees", "import", true);
    return `<div class="cm-actions">${source.exporter ? `<a class="btn sm" href="${esc(source.exporter)}" download>${ic("download", "s16")}Exporter</a>` : `<span class="statut">L'export se fait depuis le site.</span>`}
${imp && source.importer ? `<button type="button" class="btn sm gh" data-cm-importer>${ic("upload", "s16")}Importer…</button>` : ""}</div>
`;
  }

  /* ------------------------------------------------------------ Claude (MCP) (module à la carte) */
  /* Paramètres → Claude (MCP) : le même écran pour le hub et pour chaque site.
     - un bouton coloré « Se connecter à Claude » (copie le lien et ouvre les connecteurs de Claude), le lien
       à côté, le pas à pas dans le « ? » ;
     - ce que Claude peut faire, rangé Lire / Modifier / Supprimer (capacites = [{titre, genre}], donné par
       le kit : kit.capacites_mcp() / capacitesMcp(), ou par le hub pour son outil « sites ») ;
     - « Déconnecter Claude » en rouge, si o.deconnecter est donné (pas dans la fiche d'un site vue du hub).
     o = { lien, capacites, deconnecter: async () => message } */
  let bpNumero = 0;
  const CONNECTEURS_CLAUDE = "https://claude.ai/customize/connectors";
  const GENRES_CLAUDE = [
    ["lire", "Lire", "eye", "Ce que Claude peut regarder, sans rien changer."],
    ["modifier", "Modifier", "edit", "Ce que Claude peut changer. Pour ce qui compte, il demande d'abord ton accord dans la conversation."],
    ["supprimer", "Supprimer", "trash", "Ce que Claude peut effacer, toujours après ton accord."],
  ];
  C.claude = function (el, o) {
    const B = E().bulles, id = `cl${++bpNumero}`, lien = o.lien || "";
    B[`${id}-tuto`] = { t: "Brancher Claude", d: "Une seule fois, sur claude.ai : ensuite Claude retrouve ce site dans toutes tes conversations.",
      k: "Pas à pas", pre: "1. Touche « Se connecter à Claude » : le lien est copié et Claude s'ouvre sur ses connecteurs.\n"
        + "2. Choisis « Ajouter un connecteur personnalisé ».\n3. Colle le lien, puis « Ajouter ».\n"
        + "4. Touche « Se connecter » à côté du nouveau connecteur.\n5. La page « Autoriser Claude ? » s'ouvre : réponds Autoriser." };
    const caps = o.capacites || [];
    // o.etat (le hub) : { connecte: true, false ou null (pas encore vu), vu: "1 janv. à 14 h 02" }. Sans lui (un site) : on ne sait pas.
    const et = o.etat || null, branche = !!(et && et.connecte);
    let h = "";
    if (et) h += `<div class="reg-l cm-cl-etat"><span class="li-ic${branche ? " acc" : ""}">${ic(branche ? "check" : "plug")}</span><div class="tx"><b>${branche ? "Claude est connecté" : et.connecte === false ? "Claude n'est pas connecté" : "Claude pas encore vu"}</b>${et.vu ? `<span>Dernière visite : ${esc(et.vu)}</span>` : ""}</div></div>`;
    h += `<div class="cm-cl-co">
  <a class="btn pri" ${branche ? "hidden " : ""}href="${CONNECTEURS_CLAUDE}" target="_blank" rel="noopener" data-cl-co>${ic("plug", "s18")}Se connecter à Claude</a>
  <span class="cm-cl-lien"><span class="mono">${esc(lien)}</span><button type="button" class="ib" data-cl-copier aria-label="Copier le lien">${ic("copy", "s16")}</button></span>
  <button type="button" class="q" data-q="${id}-tuto" aria-label="Comment faire">?</button></div>`;
    for (const [g, titre, icone, aide] of GENRES_CLAUDE) {
      const l = caps.filter((c) => (c.genre || "modifier") === g);
      if (!l.length) continue;
      B[`${id}-${g}`] = { t: titre, d: aide };
      h += `<div class="reg-g cm-bp-g">${titre} <button type="button" class="q" data-q="${id}-${g}" aria-label="Aide">?</button></div>
<div class="liste-r">${l.map((c) => `<div class="li"><span class="li-ic${g === "supprimer" ? " err" : " acc"}">${ic(icone)}</span><span class="tx">${esc(c.titre)}</span></div>`).join("")}</div>`;
    }
    if (o.deconnecter && !(et && et.connecte === false)) h += `<div class="cm-actions cm-cl-deco"><button type="button" class="btn dn" data-cl-deco>${ic("logout", "s18")}Déconnecter Claude</button></div>`;
    el.innerHTML = h;
    const copier = async () => {
      try { await navigator.clipboard.writeText(lien); return true; } catch (e) { return false; }
    };
    el.querySelector("[data-cl-co]").addEventListener("click", () => {
      // Le lien s'ouvre tout de suite (pas de blocage de fenêtre) ; la copie suit.
      copier().then((ok) => E().toast(ok ? "Lien copié : dans Claude, « Ajouter un connecteur personnalisé » puis colle-le."
        : "Copie impossible ici : utilise le bouton à côté du lien."));
    });
    el.querySelector("[data-cl-copier]").addEventListener("click", (e) => E().copier(lien, e.currentTarget));
    const deco = el.querySelector("[data-cl-deco]");
    if (deco) deco.addEventListener("click", async () => {
      const ok = await E().confirmer("Déconnecter Claude ?", { titre: "Claude (MCP)", ok: "Déconnecter", danger: true,
        detail: "Il faudra refaire « Se connecter » dans Claude." });
      if (!ok) return;
      try {
        E().toast((await o.deconnecter()) || "Claude est déconnecté.");
        if (et) C.claude(el, { ...o, etat: { connecte: false, vu: et.vu } });
      } catch (x) { E().toastErr(x); }
    });
  };

  /* ------------------------------------------------------------ BotPanel (module à la carte) */
  /* Paramètres → BotPanel : une ligne par message (titre, prêt ou à créer, « ? », « ⋯ »). Tout le détail
     (quand il part, nom, message, variables, adresses) est dans la bulle « ? » : règle de Noë, rien d'écrit
     sous les lignes. Le même dessin sert au hub pour ses propres notifications (modèle de référence).
     src = { lire(), agir(quoi, corps) }. */
  const STYLES_BOUTON = { primary: "Principal (bleu)", secondary: "Secondaire (gris)", danger: "Danger (rouge)" };
  const typeBouton = (b) => (b.type === "lien" ? "Lien" : "Webhook");
  /* « Copier pour BotPanel » : la notification entière au format botpanel-notification/1, à coller dans BotPanel →
     Notifications → « Coller une config » (docs/CONFIG-NOTIFICATION.md de BotPanel, 2.2.0). Un site ne dit pas dans
     quel salon : Noë le choisit dans BotPanel. Le hub, lui, connaît ses forums (salon_id, post). */
  function configBotpanel(n) {
    const c = { format: "botpanel-notification/1", slug: n.slug, title: n.titre, message: n.message, color: n.couleur || "#63b3ed" };
    if (n.salon_id) Object.assign(c, { channel_id: n.salon_id, destination: "forum", thread_name: n.post || n.titre });
    Object.assign(c, { footer: n.pied || "Passerelle", show_timestamp: true, list_group: n.groupe || n.pied || "Passerelle" });
    if ((n.champs || []).length) c.fields = n.champs.map((x) => ({ name: x.nom, value: x.valeur, inline: x.en_ligne !== false }));
    if ((n.boutons || []).length) c.buttons = n.boutons.map((b) => (typeBouton(b) === "Lien" ? { label: b.libelle, action: "link", url: b.url }
      : { label: b.libelle, action: "webhook", style: b.style || "primary", url: b.url, ha_data: b.donnees || {} }));
    return JSON.stringify(c, null, 2);
  }
  /* « Exemple » : une fenêtre avec la notification comme dans Discord, puis chaque champ avec son bouton Copier. Le hub ne crée jamais la notification (Noë la crée). */
  const EXEMPLES = { site: "Ciné", nom_complet: "Léa Martin", email: "lea@exemple.fr", message: "Le site ne répond plus.",
    probleme: "Le site est injoignable (éteint, ou pare-feu).", depuis: "aujourd'hui à 15 h 41", duree: "24 min",
    site_id: "3", fiche: "https://super-nono.cc/panel/sites/3", adresse: "http://192.168.0.42:8080",
    version: "1.2.0", nombre: "12", id: "42", qui: "Noë", lien: "https://super-nono.cc/demandes", titre: "Acheter du pain" };
  const valeurExemple = (v) => (v.exemple ?? EXEMPLES[v.nom] ?? v.texte ?? v.nom);
  function exempleBotpanel(n) {
    const vars = n.variables || [], boutons = n.boutons || [];
    const avecVars = (t) => esc(t).replace(/\{var:([a-z0-9_]+)\}/gi, (m, k) => {
      const v = vars.find((x) => x.nom === k);
      return `<span class="cm-dc-var">${esc(v ? valeurExemple(v) : k)}</span>`;
    }).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");
    const fields = n.champs || [];
    // Des blocs séparés (Noë se perdait dans une longue liste) : la notification, chaque champ, chaque bouton,
    // les variables. Chaque ligne garde son bouton Copier.
    const groupes = [["Notification", "bell", [["Nom (slug)", n.slug], ["Titre", n.titre], ["Message", n.message],
      ["Pied de page", n.pied || "Passerelle"], ["Afficher l'heure", "Oui"]]]];
    fields.forEach((c, i) => groupes.push([`Champ ${i + 1} : ${c.nom}`, "rows",
      [["Nom", c.nom], ["Valeur", c.valeur], ["En ligne", c.en_ligne === false ? "Non (pleine largeur)" : "Oui"]]]));
    boutons.forEach((b, i) => {
      const l = [["Libellé", b.libelle], ["Style", STYLES_BOUTON[b.style || "primary"] || b.style], ["Action", typeBouton(b)],
        ["Adresse", b.url]];
      if (typeBouton(b) === "Webhook") l.push(["Données JSON", JSON.stringify(b.donnees || {})]);
      groupes.push([`Bouton ${i + 1} : ${b.libelle}`, typeBouton(b) === "Lien" ? "external" : "play", l]);
    });
    if (vars.length) groupes.push(["Variables", "hash", vars.map((v) => [v.texte || v.nom, `{var:${v.nom}}`])]);
    const champs = groupes.flatMap((g) => g[2]);
    let k = 0;
    const ligne = ([cle, v]) => `<div class="cm-ex-c"><div class="cm-ex-k">${esc(cle)}</div>
      <pre class="cm-ex-v">${esc(v)}</pre><button type="button" class="btn sm" data-ex="${k++}">${ic("copy", "s16")}Copier</button></div>`;
    const blocs = groupes.map(([titre, icone, l]) => `<section class="cm-ex-bloc">
  <div class="cm-ex-t"><span class="li-ic acc">${ic(icone, "s16")}</span>${esc(titre)}</div>
  <div class="cm-ex">${l.map(ligne).join("")}</div></section>`).join("");
    const html = `<div class="cm-dc" aria-label="Aperçu Discord">
  <div class="cm-dc-av">${ic("bell")}</div>
  <div class="cm-dc-corps"><div class="cm-dc-nom">BotPanel <span>APP</span><small>aujourd'hui à 16:05</small></div>
    <div class="cm-dc-embed"><div class="cm-dc-titre">${esc(n.titre)}</div><div class="cm-dc-texte">${avecVars(n.message)}</div>
      ${fields.length ? `<div class="cm-dc-champs">${fields.map((c) => `<div class="cm-dc-champ${c.en_ligne === false ? " plein" : ""}">
        <div class="cm-dc-cn">${avecVars(c.nom)}</div><div class="cm-dc-cv">${avecVars(c.valeur)}</div></div>`).join("")}</div>` : ""}
      <div class="cm-dc-pied">${esc(n.pied || "Passerelle")} · 10 décembre 2026 à 16:05</div></div>
    ${boutons.length ? `<div class="cm-dc-boutons">${boutons.map((b) => `<span class="${typeBouton(b) === "Lien" ? "secondary" : esc(b.style || "primary")}">${esc(b.libelle)}${typeBouton(b) === "Lien" ? ic("external", "s16") : ""}</span>`).join("")}</div>` : ""}
  </div></div>
${blocs}
<div class="cm-actions"><button type="button" class="btn" data-ex-tout>${ic("copy", "s16")}Copier pour BotPanel</button></div>`;
    const f = E().feuille({ titre: esc(n.titre), html, large: true, classe: "cm-exemple" });
    E().$$("[data-ex]", f.el).forEach((b) => b.addEventListener("click", () => E().copier(champs[+b.dataset.ex][1], b)));
    f.el.querySelector("[data-ex-tout]").addEventListener("click", (e) => E().copier(configBotpanel(n), e.currentTarget));
  }
  C.botpanel = async function (el, src) {
    el.innerHTML = `<div class="liste-r"><div class="li"><span class="sk cm-sk"></span></div></div>`;
    let d;
    try { d = await src.lire(); } catch (e) { el.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; return; }
    const existe = Array.isArray(d.existe) ? new Set(d.existe) : null;
    const notifs = d.notifications || [], actions = d.actions || [];
    const B = E().bulles, id = `bp${++bpNumero}`;
    notifs.forEach((n, i) => {
      const vars = (n.variables || []).map((v) => `{var:${v.nom}}  ${v.texte}`).join("\n");
      const boutons = (n.boutons || []).map((b) => `« ${b.libelle} »`).join(", ");
      B[`${id}-n${i}`] = { t: n.titre, d: n.quand || "", k: "À mettre dans BotPanel",
        pre: `Nom : ${n.slug}\n\nMessage :\n${n.message}${vars ? `\n\nVariables :\n${vars}` : ""}${boutons ? `\n\nBoutons : ${boutons}` : ""}` };
    });
    actions.forEach((a, i) => {
      B[`${id}-a${i}`] = { t: a.titre, d: "Un bouton ou une commande BotPanel lance cette action sur le site. La Passerelle vérifie d'abord que l'appel vient bien de BotPanel.",
        k: "Webhook à mettre dans BotPanel", pre: `Adresse :\n${a.url}\n\nDonnées JSON :\n${JSON.stringify(a.modele || {})}` };
    });
    B[`${id}-aide`] = { t: "Messages envoyés", d: "Les messages que ce site t'envoie sur Discord, par BotPanel. « Prête » : elle existe déjà dans BotPanel. « À créer » : touche ⋯ → « Copier pour BotPanel », puis dans BotPanel : Notifications → « Coller une config », et Enregistrer. « Exemple » montre à quoi elle ressemble." };
    B[`${id}-actions`] = { t: "Ce que Discord peut faire ici", d: "Les boutons et commandes de BotPanel qui agissent sur ce site. Touche ⋯ pour copier l'adresse à mettre dans BotPanel, ou pour essayer." };
    const etat = (slug) => existe === null ? "" : existe.has(slug) ? "Prête dans BotPanel" : "À créer dans BotPanel";
    const ligne = (icone, titre, sous, q, cle, attention) => `<div class="li"><span class="li-ic acc">${ic(icone)}</span>
  <span class="tx">${esc(titre)}${sous ? `<small${attention ? ' class="cm-bp-attention"' : ""}>${esc(sous)}</small>` : ""}</span>
  <button type="button" class="q" data-q="${q}" aria-label="Détails">?</button>
  ${src.agir ? `<button type="button" class="ib" data-bp-menu="${cle}" aria-label="Actions">${ic("dots")}</button>` : ""}</div>`;
    let h = "";
    if (d.actif === false) h += `<p class="statut warn">BotPanel est coupé pour ce site : rien ne part.</p>`;
    if (d.botpanel) h += `<p class="statut warn">${esc(d.botpanel)}</p>`;
    if (notifs.length) h += `<div class="reg-g cm-bp-g">Messages envoyés <button type="button" class="q" data-q="${id}-aide" aria-label="Aide">?</button></div>
<div class="liste-r">${notifs.map((n, i) => ligne("bell", n.titre, etat(n.slug), `${id}-n${i}`, `n${i}`, existe !== null && !existe.has(n.slug))).join("")}</div>`;
    if (actions.length) h += `<div class="reg-g cm-bp-g">Ce que Discord peut faire ici <button type="button" class="q" data-q="${id}-actions" aria-label="Aide">?</button></div>
<div class="liste-r">${actions.map((a, i) => ligne("play", a.titre, "", `${id}-a${i}`, `a${i}`, false)).join("")}</div>`;
    if (!notifs.length && !actions.length) h += `<div class="vide">${ic("bell")}<b>Rien pour l'instant</b><span>Ce site n'envoie aucun message sur Discord.</span></div>`;
    el.innerHTML = h;
    const agir = async (quoi, corps, recharger) => {
      try { E().toast((await src.agir(quoi, corps)).message || "Fait."); if (recharger) C.botpanel(el, src); }
      catch (e) { E().toastErr(e); }
    };
    E().$$("[data-bp-menu]", el).forEach((b) => b.addEventListener("click", () => {
      const type = b.dataset.bpMenu[0], i = +b.dataset.bpMenu.slice(1);
      if (type === "n") {
        const n = notifs[i];
        E().menu(b, [
          { texte: "Copier pour BotPanel", icone: "copy", action: () => E().copier(configBotpanel(n), b) },
          { texte: "Exemple", icone: "eye", action: () => exempleBotpanel(n) },
          { texte: "Envoyer un essai", icone: "bell", action: () => agir("essai", { slug: n.slug }) },
        ].filter(Boolean), { titre: n.titre });
      } else {
        const a = actions[i];
        E().menu(b, [
          { texte: "Essayer", icone: "play", action: async () => {
            const donnees = {};
            for (const v of a.donnees || []) {
              const r = await E().demander(a.titre, { label: v.texte, ok: "Continuer" });
              if (r === null || r === undefined) return;
              donnees[v.nom] = r;
            }
            agir("essai-action", { action: a.nom, donnees });
          } },
          { texte: "Copier l'adresse", icone: "copy", action: () => E().copier(a.url, b) },
          { texte: "Copier les données", icone: "copy", action: () => E().copier(JSON.stringify(a.modele || {}), b) },
        ], { titre: a.titre });
      }
    }));
  };

  /* La liste des sections, rangées comme la page Paramètres du hub (groupes de la charte). */
  function sectionsDe(k, source, fiche) {
    const moi = k.moi || {}, admin = fiche || !!moi.admin, out = [];
    const nom = (k.site && k.site.nom) || "Ce site";
    if (!fiche) {
      out.push({ id: "apparence", titre: "Apparence", icone: "palette", groupe: "compte", sous: "Couleur, thème, texte, pour tous les sites", html: APPARENCE, aide: AIDE_APPARENCE });
      if (choisissables(k.menus).length > C.CASES_BARRE && (k.menus || []).length)
        out.push({ id: "barre", titre: "Ma barre du bas", icone: "rows", groupe: "compte", sous: "Les 4 pages du téléphone", html: "<div data-cm-barre></div>",
          aide: `Touche les pages de ${nom} dans l'ordre où tu les veux dans la barre du téléphone. Le reste va dans « Plus ».` });
      if (k.identite && k.identite.mode === "plusieurs" && moi.email)
        out.push({ id: "compte", titre: "Mon compte", icone: "user", groupe: "compte", sous: moi.email, html: monCompte(k), aide: "Ton compte est le même sur tous les sites : il se gère dans la Passerelle." });
      if (actif(k, "ecran_accueil"))
        out.push({ id: "ecran-accueil", titre: "Ajouter à l'écran d'accueil", icone: "download", groupe: "compte", sous: "Installer comme une appli", html: ecranAccueil(nom), aide: `${nom} s'installe comme une appli, sans store, avec sa propre icône : sur le téléphone, la tablette et l'ordinateur.` });
    }
    (k.sections || []).forEach((s) => {
      if (s.admin && !admin) return;
      // « html » et « charger » sont réservés aux sections communes : un site ne peut pas les remplir.
        out.push({ ...s, html: "", charger: "", groupe: s.groupe || "site", declaree: true });
    });
    if (admin) {
      if (actif(k, "donnees")) out.push({ id: "donnees", titre: "Mes données", icone: "layers", groupe: "administration", sous: "Exporter, importer", html: donnees(k, source),
        aide: `Toutes les données de ${nom} dans un seul fichier, pour les garder ou les remettre.${option(k, "donnees", "import", true) ? "" : " L'import est coupé pour ce site."}` });
      if (actif(k, "mcp")) out.push({ id: "claude", titre: "Claude (MCP)", icone: "chat", groupe: "administration", sous: "Brancher Claude sur ce site", html: `<div data-cm-claude></div>`,
        aide: `Branche Claude sur ${nom} : il lit l'état du site et utilise ses outils, toujours après ton accord pour ce qui change quelque chose.`,
 });
      const bp = k.botpanel || {};
      if (actif(k, "botpanel") && (bp.notifications || bp.actions)) out.push({ id: "botpanel", titre: "BotPanel", icone: "bell", groupe: "administration",
        sous: [bp.notifications ? `${bp.notifications} notification${bp.notifications > 1 ? "s" : ""}` : "", bp.actions ? `${bp.actions} action${bp.actions > 1 ? "s" : ""}` : ""].filter(Boolean).join(", "), charger: "botpanel" });
      if (actif(k, "journal")) out.push({ id: "erreurs", titre: "Journal et erreurs", icone: "clock", groupe: "administration", sous: "Erreurs et ce qui s'est passé", charger: "erreurs" });
      if (actif(k, "maj")) out.push({ id: "maj", titre: "Mise à jour", icone: "download", groupe: "administration", sous: "Nouveautés, mise à jour",
        aide: `${nom} se met à jour ici ou depuis le panel de la Passerelle : même chose, même fenêtre. Une sauvegarde est faite d'abord ; si le site ne redémarre pas, il revient tout seul à la version d'avant.`,
        charger: "maj" });
      if (actif(k, "maintenance")) {
        const mt = k.maintenance || {};
        out.push({ id: "maintenance", titre: "Maintenance", icone: "wrench", groupe: "administration", sous: mt.actif ? "En cours" : "Le site est ouvert",
          aide: "Pendant une maintenance, les admins voient le site, les autres une page d'attente. Elle se lance et s'arrête depuis le panel.",
          html: `<p class="statut${mt.actif ? " warn" : " ok"}">${mt.actif ? `Maintenance en cours${mt.message ? ` : « ${esc(mt.message)} »` : ""}` : "Le site est ouvert à tous."}</p>` });
      }
    }
    if (actif(k, "version")) out.push({ id: "version", titre: "Version et nouveautés", icone: "sparkle", groupe: "version", sous: `Version ${(k.site && k.site.version) || "?"}`, charger: "nouveautes" });
    if (actif(k, "aide") && !fiche) out.push({ id: "aide", titre: "Aide et à propos", icone: "help", groupe: "aide", sous: nom,
      aide: "Ce site fait partie de tes sites de la Passerelle : touche le logo en haut pour passer à un autre site. Les « ? » expliquent chaque réglage.",
      html: `<p class="statut">${esc(nom)}, version ${esc((k.site && k.site.version) || "?")}</p>` });
    return out;
  }

  const GROUPES = [["compte", "Mon compte"], ["site", "Ce site"], ["administration", "Administration"], ["version", ""], ["aide", ""]];

  async function chargerListe(el, source, quoi, k) {
    if (quoi === "maj") return C.maj(el, { ...(source.maj || C.sourceSite.maj), nom: (k && k.site && k.site.nom) || "",
      panel: source === C.sourceSite && k && k.site && k.site.hub ? `${k.site.hub}/panel` : "" });
    if (quoi === "botpanel") return C.botpanel(el, { lire: () => source.lire("botpanel"), agir: source.agirBotpanel });
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try {
      const d = await source.lire(quoi);
      if (quoi === "nouveautes") {
        const l = d.nouveautes || [];
        const une = (n) => `<div class="cm-n"><div class="lbl-mono">${esc(n.version || "")}${n.date ? ` · ${esc(n.date)}` : ""}</div><b>${esc(n.titre || "")}</b>${n.resume ? `<p class="muted">${esc(n.resume)}</p>` : ""}${[...(n.points || []), ...(n.ajouts || [])].length ? `<ul>${[...(n.points || []), ...(n.ajouts || [])].map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}${(n.corrections || []).length ? `<p class="muted petit">Corrigé : ${n.corrections.map(esc).join(" · ")}</p>` : ""}</div>`;
        el.innerHTML = l.length ? `<div class="cm-nouv">${l.slice(0, 5).map(une).join("")}${l.length > 5 ? `<details class="nouv-avant"><summary class="btn">${ic("clock", "s18")}Voir les plus anciennes</summary>${l.slice(5, 30).map(une).join("")}</details>` : ""}</div>`
          : `<div class="vide">${ic("sparkle")}<b>Rien de noté pour l'instant</b></div>`;
      } else {
        const l = d.erreurs || [];
        el.innerHTML = (l.length ? `<div class="liste-r">${l.slice(0, 50).map((x) => `<div class="li"><span class="li-ic err">${ic("alert")}</span><span class="tx">${esc(x.message)}<small>${esc(x.quand || "")}${x.chemin ? ` · ${esc(x.chemin)}` : ""}</small></span></div>`).join("")}</div>`
          : `<div class="vide">${ic("check")}<b>Aucune erreur</b><span>Tout va bien.</span></div>`) + `<div data-cm-evts></div>`;
        // Ce qui s'est passé : les événements du site (modules qui se parlent). Un vieux kit n'en a pas : rien.
        source.lire("evenements").then((e) => {
          const ev = (e && e.evenements) || [], zone = el.querySelector("[data-cm-evts]");
          if (!ev.length || !zone) return;
          zone.innerHTML = `<div class="lbl-mono cm-haut-l">Ce qui s'est passé</div><div class="liste-r">${ev.slice(0, 30).map((x) => `<div class="li"><span class="li-ic">${ic("clock")}</span><span class="tx"><span class="mono">${esc(x.nom)}</span>${x.id !== undefined ? ` n° ${esc(x.id)}` : ""}${x.action ? ` · ${esc(x.action)}` : ""}<small>${esc(x.quand || "")} · ${esc(x.qui || "")}${x.via && x.via !== "site" ? ` · par ${esc(x.via)}` : ""}</small></span></div>`).join("")}</div>`;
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
      // Les réglages propres au site : une section à son nom, toujours au 2e rang (charte 3 et 23).
      const titreG = gid === "site" ? esc((k.site && k.site.nom) || gt) : gt;
      return `<div data-groupe-reg="${gid}">${titreG ? `<div class="reg-g">${titreG}</div>` : ""}<div class="liste-r">`
        + s.map((x, i) => `<a class="li" href="#${esc(x.id)}" data-reg="${esc(x.id)}"><span class="li-ic${i === 0 && (gid === "compte" || gid === "site") ? " acc" : ""}">${ic(x.icone || "gear")}</span><span class="tx">${esc(x.titre)}<small>${esc(x.sous || "")}</small></span>${ic("chev", "s18 muted")}</a>`).join("")
        + `</div></div>`;
    }).join("");
    const panneaux = secs.map((x) => {
      let corps = x.html || "", aideSec = x.aide || "";
      if (x.declaree) {
        aideSec = [x.aide || x.intro || "", x.libre && fiche ? "Sur le site, cette section a sa propre présentation ; ici, ses réglages sous leur forme commune." : ""].filter(Boolean).join(" ");
        corps = (x.libre && !fiche ? `<div data-cm-libre="${esc(x.id)}"></div>` : "")
          + (x.libre && fiche && source.lienSite ? `<div class="cm-actions"><a class="btn sm gh" href="${esc(source.lienSite)}/parametres#${esc(x.id)}" target="_blank" rel="noopener">${ic("external", "s16")}L'ouvrir sur le site</a></div>` : "")
          // Une section libre se dessine elle-même sur le site ; ses réglages déclarés sont montrés sous
          // la forme commune dans le hub (le hub ne lance jamais le code d'un site), ou si elle n'a pas de dessin.
          + (!x.libre || fiche || !LIBRES[x.id] ? (x.reglages || []).map((r) => dessinerReglage(r, valeurs[r.cle])).join("") : "");
      }
      if (x.charger) corps = `<div data-cm-charger="${esc(x.charger)}"></div>`;
      let q = "";
      if (aideSec || x.pre) {
        E().bulles[`cm-sec-${x.id}`] = { t: x.titre, d: aideSec, pre: x.pre || "", k: x.k || "" };
        q = ` <button type="button" class="q" data-q="cm-sec-${esc(x.id)}" aria-label="Aide">?</button>`;
      }
      return `<section class="carte reg-panneau" data-panneau="${esc(x.id)}" hidden><h2>${ic(x.icone || "gear", "s22 acc")}${esc(x.titre)}${q}</h2>${corps}</section>`;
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
        E().parametres.filtrer(reg, champ.value);
      });
    } else {
      E().parametres.brancher(reg);
      if (E().apparence && E().apparence.marquer) E().apparence.marquer(reg);
    }
    brancherReglages(reg, source, k.sections || [], valeurs);
    // Un panneau fermé ne demande rien au site : sa liste se charge la première fois qu'on l'ouvre.
    E().$$("[data-cm-charger]", reg).forEach((x) => {
      const p = x.closest("[data-panneau]"), aller = () => chargerListe(x, source, x.dataset.cmCharger, k);
      if (!p || !p.hidden) return aller();
      const guet = new MutationObserver(() => { if (!p.hidden) { guet.disconnect(); aller(); } });
      guet.observe(p, { attributes: true, attributeFilter: ["hidden"] });
    });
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
    const zoneBarre = reg.querySelector("[data-cm-barre]");
    if (zoneBarre) C.monChoix.section(zoneBarre, k);
    const zoneClaude = reg.querySelector("[data-cm-claude]");
    if (zoneClaude) C.claude(zoneClaude, { lien: `${fiche ? (source.lienSite || "") : location.origin}/api/mcp`,
      capacites: (k.mcp && k.mcp.capacites) || [],
      deconnecter: fiche ? null : async () => { await C.api("POST", "/api/mcp/oauth/deconnecter", {}); return "Claude est déconnecté de ce site."; } });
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
      const f = E().feuille({ titre: `Mes sites <button type="button" class="q" data-t="Mes sites" data-d="Touche un site pour y aller. Appui long, ou Ctrl+clic : l'ouvrir à part." aria-label="Aide">?</button>`, html: `<p class="statut">Chargement…</p>`, classe: "cm-lanceur" });
      const { sites, horsLigne } = await this.liste(source);
      const html = (sites.length ? `<div class="liste-r cm-sites">${sites.map((s) => {
        const ici = s.actuel || (s.lien && new URL(s.lien, location.href).host === location.host);
        return `<a class="li${ici ? " on" : ""}" href="${esc(s.lien)}"${ici ? ' aria-current="page"' : ""}><span class="li-ic${ici ? " acc" : ""}">${ic(s.icone || "compass")}</span><span class="tx">${esc(s.nom)}<small>${esc(s.description || new URL(s.lien, location.href).host)}</small></span>${ici ? '<span class="cm-ici">Ici</span>' : ic("chev", "s18 muted")}</a>`;
      }).join("")}</div>` : `<div class="vide">${ic("compass")}<b>Liste indisponible</b><span>La Passerelle ne répond pas pour l'instant.</span></div>`)
        + (horsLigne && sites.length ? `<p class="statut">Liste gardée sur cet appareil (la Passerelle ne répond pas).</p>` : "");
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

  /* ------------------------------------------------------------ fenêtre d'avancement (mise à jour) */
  /* Commun.tache.suivre({ titre, url, petit }) : suit une mise à jour. Une fenêtre avec les étapes, qu'on
     réduit en pastille en bas à gauche (barre de progression ; un clic la rouvre). Plusieurs mises à jour
     en même temps : les pastilles s'empilent (trois visibles, puis « +N »). url rend l'état commun de mise
     à jour (le même partout : /api/maj du hub, /api/panel/sites/<id>/maj, /api/commun/maj d'un site).
     Les suivis sont gardés sur l'appareil (localStorage, 30 min au plus) : les pastilles reviennent après un
     changement de page, un rechargement, ou l'appli fermée puis relancée (iPhone : sessionStorage est vidé quand
     on ferme l'appli ; Noë, 19/12/2026) (Commun.tache.reprendre()). Quand tout est fini sans erreur, la page se recharge. */
  C.tache = (() => {
    const CLE = "cm-taches", FIN = "cm-tache-fin", PETIT = "cm-tache-petit", VISIBLES = 3;
    const ETAPES_MAJ = ["Sauvegarde des données", "Préparation", "Téléchargement du nouveau code", "Installation et redémarrage", "Terminé"];
    const ETAPES_RETOUR = ["Préparation", "Retour à la version d'avant", "Redémarrage", "Terminé"];
    const PCT_MAJ = { 1: 20, 2: 35, 3: 50, 4: 75, 5: 85 };
    let taches = [];          // { id, titre, url, depuis, vu, pct, vue, journal, minuterie }
    let ouverte = null;       // { t, f } : la fenêtre ouverte
    let pile = null;

    const garder = () => {
      try { localStorage.setItem(CLE, JSON.stringify(taches.map((t) => ({ titre: t.titre, url: t.url, depuis: t.depuis, vu: t.vu, vue: t.vue && t.vue.fini ? t.vue : null })))); } catch (e) {}
    };
    const petitVoulu = () => { try { return localStorage.getItem(PETIT) === "1"; } catch (e) { return false; } };
    const retenirPetit = (v) => { try { localStorage.setItem(PETIT, v ? "1" : "0"); } catch (e) {} };
    const enCours = (t) => !(t.vue && t.vue.fini);

    /* L'état commun → { pct, texte, ton, fini, etape, etapes, erreurEtape }. */
    function lire(t, e) {
      const m = e.maj || {}, j = e.journal || "", age = Date.now() - t.depuis;
      let etat = m.etat || "";
      // Juste après le lancement, le dernier résultat peut être l'ancien : on attend d'avoir vu la nouvelle.
      if ((etat === "fini" || etat === "echec" || !etat) && !t.vu && age < 25000) etat = "en_attente";
      if (etat === "en_attente" || etat === "en_cours") t.vu = true;
      const retour = m.action === "revenir";
      const etapes = retour ? ETAPES_RETOUR : ETAPES_MAJ;
      if (etat === "fini") return { pct: 100, texte: "Terminé", ton: "ok", fini: true, etapes, etape: etapes.length };
      if (etat === "echec") {
        return { pct: t.pct || 0, texte: m.message || "La mise à jour n'a pas marché.", ton: "err", fini: true, etapes,
          etape: t.vue ? t.vue.etape : 0, erreur: true };
      }
      if (etat === "en_attente") return { pct: 5, texte: e.service === false ? "En attente de l'agent…" : "Démarrage…", ton: "", etapes, etape: 0 };
      if (retour) return { pct: Math.max(t.pct || 0, 50), texte: "Retour à la version d'avant…", ton: "", etapes, etape: 1 };
      const n = [...j.matchAll(/^(\d)\. /gm)].map((x) => +x[1]).pop();
      if (n === 5) return { pct: Math.max(t.pct || 0, PCT_MAJ[5]), texte: "Ça n'a pas démarré : retour à la version d'avant…", ton: "warn", etapes, etape: 3, secours: true };
      if (PCT_MAJ[n]) return { pct: Math.max(t.pct || 0, PCT_MAJ[n]), texte: `${etapes[n - 1]}…`, ton: "", etapes, etape: n - 1 };
      return { pct: Math.max(t.pct || 0, Math.min(90, 10 + Math.round(age / 3000))), texte: "En cours…", ton: "", etapes, etape: 0 };
    }

    const icone = (v) => (v.ton === "err" ? ic("alert", "s18") : v.ton === "ok" ? ic("check", "s18") : ic("spin", "s18 tourne"));
    const classeBarre = (v) => (v.ton === "err" ? "cm-t-err" : v.ton === "ok" ? "ok" : "acc");

    /* La fenêtre : les étapes, une barre, le déroulé replié. */
    function dessinerFenetre() {
      if (!ouverte || ouverte.f.ferme) return;
      const { t, f } = ouverte, v = t.vue || { pct: 5, texte: "Démarrage…", ton: "", etapes: ETAPES_MAJ, etape: 0 };
      const c = f.el;
      c.querySelector("[data-t-ic]").innerHTML = icone(v);
      c.querySelector("[data-t-ic]").className = `cm-t-ic ${v.ton}`;
      c.querySelector("[data-t-texte]").textContent = v.ton === "err" ? "Échec" : v.ton === "ok" ? "Terminé" : v.texte.replace(/…$/, "");
      const pct = c.querySelector("[data-t-pct]");
      if (pct.dataset.pct !== String(v.pct)) { pct.dataset.pct = v.pct; if (An()) An().rouler(pct, `${v.pct} %`); else pct.textContent = `${v.pct} %`; }
      const pg = c.querySelector(".pg");
      pg.className = `pg epais ${classeBarre(v)}`;
      pg.firstElementChild.style.width = `${v.pct}%`;
      const etapes = v.etapes || ETAPES_MAJ;
      // Redessinées seulement quand elles changent (la roue ne repart pas de zéro) ; la coche d'une étape finie se dessine.
      const zone = c.querySelector("[data-t-etapes]"), faites = zone.querySelectorAll("li.fait").length;
      const html = etapes.map((nom, i) => {
        let etat = i < v.etape ? "fait" : i === v.etape ? "actuelle" : "";
        if (v.ton === "ok") etat = "fait";
        if (v.erreur && i === v.etape) etat = "rate";
        if (v.secours && i === v.etape) etat = "rate";
        const signe = etat === "fait" ? ic("check", "s16") : etat === "rate" ? ic("x", "s16") : etat === "actuelle" ? ic("spin", "s16 tourne") : `<span>${i + 1}</span>`;
        return `<li class="${etat}"><span class="cm-t-pt">${signe}</span><span>${esc(nom)}</span></li>`;
      }).join("") + (v.secours ? `<li class="actuelle"><span class="cm-t-pt">${ic("undo", "s16")}</span><span>Retour à la version d'avant</span></li>` : "");
      if (zone._html !== html) {
        const deja = !!zone._html;
        zone.innerHTML = html;
        zone._html = html;
        if (deja && An()) [...zone.querySelectorAll("li.fait")].slice(faites).forEach((li) => {
          An().outils.joue(li.firstElementChild, [{ transform: "scale(.6)" }, { transform: "none" }], 600, { courbe: An().outils.VIF });
          An().outils.joue(li.querySelector("svg"), [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }], 350, { delai: 80 });
        });
      }
      const msg = c.querySelector("[data-t-msg]");
      msg.hidden = v.ton !== "err";
      msg.textContent = v.ton === "err" ? v.texte : "";
      const pre = c.querySelector("[data-t-journal]");
      if (t.journal && pre.textContent !== t.journal) {
        const bas = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 8;
        pre.textContent = t.journal;
        if (bas) pre.scrollTop = pre.scrollHeight;
      }
      c.querySelector("[data-t-det]").hidden = !t.journal;
      c.querySelector("[data-t-reduire]").hidden = !enCours(t);
      c.querySelector("[data-t-fermer]").hidden = enCours(t);
    }

    /* Les pastilles, empilées en bas à gauche : les plus récentes en bas, trois visibles. */
    function dessinerPile() {
      const montrees = taches.filter((t) => t.petit && !(ouverte && ouverte.t === t && !ouverte.f.ferme));
      if (!montrees.length) { if (pile) { pile.remove(); pile = null; } return; }
      if (!pile) {
        pile = document.createElement("div");
        pile.className = "cm-t-pile";
        pile.setAttribute("aria-live", "polite");
        pile.addEventListener("click", (e) => {
          const b = e.target.closest("[data-t-id]");
          if (b) ouvrir(taches.find((t) => t.id === b.dataset.tId));
        });
        document.body.append(pile);
      }
      const vues = montrees.slice(-VISIBLES), cachees = montrees.length - vues.length;
      // Mise à jour sur place (pas de innerHTML de toute la pile) : une pastille déjà là ne rejoue pas son entrée.
      let plus = pile.querySelector(".cm-t-plus");
      if (cachees) {
        if (!plus) { plus = document.createElement("div"); plus.className = "cm-t-plus"; pile.prepend(plus); }
        plus.textContent = `+${cachees} autre${cachees > 1 ? "s" : ""}`;
      } else if (plus) plus.remove();
      const ids = vues.map((t) => t.id);
      E().$$(".cm-t-pastille", pile).forEach((b) => { if (!ids.includes(b.dataset.tId)) b.remove(); });
      vues.forEach((t) => {
        const v = t.vue || { pct: 5, texte: "Démarrage…", ton: "" };
        let b = pile.querySelector(`[data-t-id="${t.id}"]`);
        if (!b) {
          b = document.createElement("button"); b.type = "button"; b.dataset.tId = t.id;
          b.innerHTML = `<span class="cm-t-ic"></span><span class="tx"></span><span class="pg"><i></i></span>`;
          pile.append(b);
          // La fenêtre se réduit en capsule : elle s'étire hors du coin.
          if (An()) An().outils.joue(b, [{ transform: "translateY(16px) scale(.3, .5)", opacity: 0 }, { transform: "none", opacity: 1 }], 600, { courbe: An().outils.DOUX });
        }
        b.className = `cm-t-pastille ${v.ton || ""}`;
        b.setAttribute("aria-label", `${t.titre} : ${v.texte} Touche pour voir.`);
        // Morceau par morceau : la barre reste la même et avance en glissant, le rond ne repart pas de zéro.
        const [rond, tx, pg] = b.children;
        if (b.dataset.ton !== (v.ton || "-")) { rond.innerHTML = icone(v); b.dataset.ton = v.ton || "-"; }
        const html = `<b>${esc(t.titre)}</b><small>${v.ton === "err" ? "Échec" : v.ton === "ok" ? "Terminé" : `${v.pct} % · ${esc(v.texte.replace(/…$/, ""))}`}</small>`;
        if (b.dataset.html !== html) { tx.innerHTML = html; b.dataset.html = html; }
        pg.className = `pg ${classeBarre(v)}`;
        // Jamais style="…" dans du HTML : un site à la sécurité stricte (CSP) l'ignore, la barre restait pleine.
        pg.firstElementChild.style.width = `${v.pct}%`;
      });
    }

    function dessiner() { dessinerFenetre(); dessinerPile(); }

    function ouvrir(t) {
      if (!t) return;
      if (ouverte && !ouverte.f.ferme) ouverte.f.fermer();
      t.petit = false; retenirPetit(false);
      const f = E().feuille({ titre: esc(t.titre), classe: "cm-t-f", html: `<div class="cm-t-ligne"><span class="cm-t-ic" data-t-ic></span><b data-t-texte></b><span class="cm-t-pct mono" data-t-pct></span></div>
<div class="pg epais acc"><i></i></div>
<ol class="cm-t-etapes" data-t-etapes></ol>
<p class="statut err" data-t-msg hidden></p>
<details class="cm-t-det" data-t-det hidden><summary>Voir le déroulé</summary><pre class="maj-journal" data-t-journal></pre></details>
<div class="cm-actions"><button type="button" class="btn pri" data-t-reduire>${ic("minus", "s18")}Réduire</button><button type="button" class="btn" data-t-fermer hidden>Fermer</button></div>`,
        surFermer: () => {
          // La croix pendant la mise à jour : elle continue, en petit dans le coin. Finie : elle s'en va.
          if (enCours(t)) { t.petit = true; retenirPetit(true); } else retirer(t);
          dessiner();
        } });
      ouverte = { t, f };
      f.el.querySelector("[data-t-reduire]").addEventListener("click", () => f.fermer());
      f.el.querySelector("[data-t-fermer]").addEventListener("click", () => f.fermer());
      dessiner();
    }

    function retirer(t) {
      clearTimeout(t.minuterie);
      taches = taches.filter((x) => x !== t);
      garder();
    }

    function finir() {
      // Tout est fini : sans erreur, la page se recharge (nouvelle version) ; avec une erreur, on la laisse lire.
      if (taches.some(enCours)) return;
      const ok = taches.filter((t) => t.vue && t.vue.ton === "ok");
      if (!ok.length || taches.some((t) => t.vue && t.vue.ton === "err")) return;
      try {
        sessionStorage.setItem(FIN, ok.length > 1 ? `${ok.length} mises à jour terminées.` : `${ok[0].titre} : terminé.`);
        localStorage.removeItem(CLE);
      } catch (e) {}
      setTimeout(() => location.reload(), 1500);
    }

    async function tour(t) {
      if (!taches.includes(t)) return;
      try {
        const e = await C.api("GET", t.url);
        if (!taches.includes(t)) return;
        t.journal = e.journal || t.journal;
        t.vue = lire(t, e);
        t.pct = t.vue.pct;
        t.injoignable = 0;
      } catch (err) {
        if (!taches.includes(t)) return;
        // Pendant le redémarrage, le site (ou le hub) ne répond plus un moment : on attend.
        t.injoignable = (t.injoignable || 0) + 1;
        const perdu = t.injoignable > 150;
        t.vue = { ...(t.vue || {}), pct: Math.max(t.pct || 0, 80), texte: perdu ? `Plus de nouvelles : ${err.message}` : "Redémarrage…",
          ton: perdu ? "err" : "", fini: perdu, etapes: (t.vue && t.vue.etapes) || ETAPES_MAJ, etape: Math.max((t.vue && t.vue.etape) || 0, 3) };
      }
      garder();
      dessiner();
      if (t.vue.fini) { finir(); return; }
      t.minuterie = setTimeout(() => tour(t), 2000);
    }

    function ajouter({ titre, url, depuis = Date.now(), vu = false, petit = false, vue = null }) {
      const deja = taches.find((t) => t.url === url);
      if (deja) retirer(deja);
      const t = { id: Math.random().toString(36).slice(2, 9), titre, url, depuis, vu, pct: vue ? vue.pct : 0, vue, petit };
      taches.push(t);
      return t;
    }

    return {
      /* Suit une mise à jour. url : l'adresse de l'état commun. petit : directement en pastille. */
      suivre({ titre = "Mise à jour", url, depuis = Date.now(), vu = false, petit = false } = {}) {
        const deja = taches.find((x) => x.url === url && enCours(x));
        if (deja && vu) { if (!petit) ouvrir(deja); return; }     // déjà suivie : on la montre
        const t = ajouter({ titre, url, depuis, vu, petit: petit || petitVoulu() });
        garder();
        if (t.petit) dessiner(); else ouvrir(t);
        tour(t);
      },
      reprendre() {
        try {
          const fin = sessionStorage.getItem(FIN);
          if (fin) { sessionStorage.removeItem(FIN); E().toast(fin); if (An()) An().confettis(innerWidth / 2, innerHeight * .75); }
          // Ancienne place (avant 1.25.2) : reprise une fois, puis tout est dans localStorage.
          const ancien = sessionStorage.getItem(CLE);
          if (ancien && !localStorage.getItem(CLE)) localStorage.setItem(CLE, ancien);
          sessionStorage.removeItem(CLE);
          const liste = JSON.parse(localStorage.getItem(CLE) || "[]");
          (Array.isArray(liste) ? liste : []).forEach((d) => {
            if (!d || !d.url || Date.now() - (d.depuis || 0) > 30 * 60000) return;
            const t = ajouter({ ...d, petit: true });
            if (!(t.vue && t.vue.fini)) tour(t);
          });
          garder();
          dessiner();
        } catch (e) { try { localStorage.removeItem(CLE); } catch (x) {} }
      },
      get active() { return taches.some(enCours); },
      suit(url) { return taches.some((t) => t.url === url && enCours(t)); },
    };
  })();

  /* ------------------------------------------------------------ section « Mise à jour » (la même partout) */
  /* src : { lire: url de l'état commun, agir(action) → promesse, nom, panel: lien du panel (sites) }. */
  /* Le « Quoi de neuf » d'une ou plusieurs versions. Sans notes (vieil agent, site sans nouveautes.json) : les titres
     des changements. */
  C.notes = function (d) {
    const jour = (t) => { const x = new Date(`${t}T12:00`); return isNaN(x) ? t : x.toLocaleDateString("fr-FR", { day: "numeric", month: "short" }); };
    const l = (d && d.notes) || [];
    if (l.length) return `<div class="cm-nouv">${l.map((n) => {
      const points = [...(n.points || []), ...(n.ajouts || [])];
      return `<div class="cm-n"><div class="lbl-mono">${esc(n.version || "")}${n.date ? ` · ${esc(jour(n.date))}` : ""}</div><b>${esc(n.titre || "")}</b>${n.resume ? `<p class="muted">${esc(n.resume)}</p>` : ""}${points.length ? `<ul>${points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}${(n.corrections || []).length ? `<p class="cm-n-c">Corrigé</p><ul>${n.corrections.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}</div>`;
    }).join("")}</div>`;
    const t = (d && d.nouveautes) || [];
    return t.length ? `<ul class="cm-titres">${t.map((n) => `<li>${esc(n.titre)}</li>`).join("")}</ul>` : "";
  };

  /* « Mettre à jour » : lire d'abord ce qui arrive, puis dire oui. contenu = du HTML déjà échappé (C.notes).
     Rend une promesse vraie si la personne confirme. */
  C.lireAvant = function ({ titre, contenu = "", message, ok = "Mettre à jour" }) {
    if (!contenu) return E().confirmer(message, { titre, ok });
    return new Promise((resolve) => {
      let rep = false;
      E().bulles["cm-lire-avant"] = { t: ok, d: message };
      const f = E().feuille({ titre: `${esc(titre)} <button type="button" class="q" data-q="cm-lire-avant" aria-label="Aide">?</button>`,
        html: `<div class="cm-lire">${contenu}</div><div class="conf cm-lire-b"><div class="bts"><button type="button" class="btn" data-non>Annuler</button><button type="button" class="btn pri" data-oui>${ic("download", "s18")}${esc(ok)}</button></div></div>`,
        surFermer: () => resolve(rep) });
      f.el.addEventListener("click", (e) => {
        if (e.target.closest("[data-oui]")) { rep = true; f.fermer(); } else if (e.target.closest("[data-non]")) f.fermer();
      });
    });
  };

  C.maj = async function (el, src) {
    const dateFr = (iso) => {
      if (!iso) return "";
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    };
    const titre = `Mise à jour · ${src.nom || "ce site"}`;
    let e;
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try { e = await C.api("GET", src.lire); } catch (err) {
      el.innerHTML = `<p class="statut err">${esc(err.message)}</p>`
        + (src.panel ? `<div class="cm-actions"><a class="btn sm" href="${esc(src.panel)}">${ic("layers", "s16")}Ouvrir le panel</a></div>` : "");
      return;
    }
    const v = e.version || {}, d = e.dispo || {}, m = e.maj || {};
    const enCours = m.etat === "en_attente" || m.etat === "en_cours";
    let etat = "", ton = "";
    if (e.service === false) { etat = e.mode === "agent" ? "L'agent ne répond pas" : "Service pas installé"; ton = "err"; }
    else if (enCours) { etat = "Mise à jour en cours"; ton = "warn"; }
    else if (m.etat === "echec") { etat = "La dernière a échoué"; ton = "err"; }
    else if (d.etat === "nouveau") { etat = `${d.nombre} nouveauté${d.nombre > 1 ? "s" : ""}`; ton = "ok"; }
    else if (d.etat === "a_jour") etat = "À jour";
    else if (e.verification_demandee) etat = "Recherche en cours";
    else if (d.etat === "erreur") { etat = "Recherche impossible"; ton = "err"; }
    else etat = "Première vérification bientôt";
    const B = E().bulles;
    const id = `cm-maj-${String(src.lire).replace(/[^a-z0-9]/gi, "")}`;
    B[`${id}-v`] = { t: "Version en place", d: [v.id ? `Version ${v.id}` : "", v.date ? `du ${dateFr(v.date)}` : "", v.titre ? `(${v.titre})` : ""].filter(Boolean).join(" ") || "Inconnue" };
    const attend = d.etat === "nouveau" ? C.notes(d) : "";
    const rien = !enCours && m.etat !== "echec" && d.etat !== "nouveau";       // rien à installer : « Vérifier », et « Mettre à jour » dans « ⋯ »
    B[`${id}-e`] = { t: etat, d: [d.etat === "erreur" ? `${d.message || ""} (${dateFr(d.verifie_le)}).` : d.verifie_le ? `Vérifié le ${dateFr(d.verifie_le)}. La recherche se fait toute seule toutes les 5 minutes.` : "La recherche se fait toute seule toutes les 5 minutes.",
      m.etat === "echec" && m.message ? `Dernier échec : ${m.message}` : "",
      e.service === false && e.mode !== "agent" ? "Lance une fois ./mettre-a-jour.sh dans le conteneur : ensuite tout se fait d'ici." : ""].filter(Boolean).join(" "),
      pre: "", k: "" };
    el.innerHTML = `<div class="reg-l"><div class="tx"><b>Version</b><span>${esc(v.id || "inconnue")}</span></div><button type="button" class="q" data-q="${id}-v" aria-label="Aide">?</button></div>
<div class="reg-l"><div class="tx"><b>État</b><span>${esc(etat)}</span></div>${ton ? `<span class="statut ${ton}">${ton === "ok" ? "Nouveau" : ton === "err" ? "!" : "…"}</span>` : ""}<button type="button" class="q" data-q="${id}-e" aria-label="Aide">?</button></div>
${attend && !enCours ? `<details class="cm-arrive"><summary>${ic("sparkle", "s18")}<span>Ce qui arrive</span>${ic("chev", "s18")}</summary>${attend}</details>` : ""}
<div class="cm-actions">${rien ? (src.chercher ? `<button type="button" class="btn" data-maj-cherche ${e.service === false ? "disabled" : ""}>${ic("refresh", "s18")}Vérifier</button>` : "")
  : `<button type="button" class="btn pri" data-maj-go ${e.service === false ? "disabled" : ""}>${ic(enCours ? "eye" : "download", "s18")}${enCours ? "Voir l'avancement" : "Mettre à jour"}</button>`}<button type="button" class="ib" data-maj-plus aria-label="Plus">${ic("dots")}</button></div>`;
    const suivre = () => C.tache.suivre({ titre, url: src.lire, vu: enCours });
    const installer = async (bouton) => {
      if (!(await C.lireAvant({ titre: `Mettre à jour ${src.nom || "ce site"} ?`, contenu: attend,
        message: "Une sauvegarde est faite d'abord. Si le site ne redémarre pas, il revient tout seul à la version d'avant." }))) return;
      await E().occupe(bouton, async () => {
        try { await src.agir("mettre_a_jour"); C.tache.suivre({ titre, url: src.lire }); }
        catch (err) { E().toastErr(err); }
      });
    };
    const go = el.querySelector("[data-maj-go]"), cherche = el.querySelector("[data-maj-cherche]");
    if (go) go.addEventListener("click", () => (enCours ? suivre() : installer(go)));
    // Vérifier : l'agent cherche sur GitHub en quelques secondes ; la section se redessine avec sa réponse.
    if (cherche) cherche.addEventListener("click", () => E().occupe(cherche, async () => {
      try {
        await src.agir("chercher_maj");
        for (let i = 0; i < 15 && el.isConnected; i += 1) {
          await new Promise((r) => { setTimeout(r, 1500); });
          const n = await C.api("GET", src.lire), nd = n.dispo || {};
          if (n.verification_demandee || (nd.verifie_le || "") === (d.verifie_le || "")) continue;
          E().toast(nd.etat === "nouveau" ? "Il y a du nouveau." : nd.etat === "erreur" ? "La recherche n'a pas marché." : "Tout est à jour.");
          await C.maj(el, src);
          return;
        }
        if (el.isConnected) E().toast("La recherche prend du temps : regarde dans une minute.");
      } catch (err) { E().toastErr(err); }
    }));
    el.querySelector("[data-maj-plus]").addEventListener("click", (ev) => {
      const items = [];
      if (enCours) items.push({ texte: "Voir l'avancement", icone: "eye", action: suivre });
      const plus = ev.currentTarget;
      if (rien && e.service !== false) items.push({ texte: "Mettre à jour quand même", icone: "download", action: () => installer(plus) });
      items.push({ texte: "Revenir à la version d'avant", icone: "undo", action: async () => {
        if (!e.precedente) return E().toastErr(new Error("Aucune version d'avant gardée pour l'instant."));
        if (!(await E().confirmer("Le site redémarre pendant une minute.", { titre: "Revenir à la version d'avant ?", ok: "Revenir" }))) return;
        try { await src.agir("revenir"); C.tache.suivre({ titre: `Retour · ${src.nom || "ce site"}`, url: src.lire }); }
        catch (err) { E().toastErr(err); }
      } });
      if (src.panel) items.push({ texte: "Ouvrir le panel", icone: "layers", action: () => { location.href = src.panel; } });
      E().menu(ev.currentTarget, items, { titre: "Mise à jour" });
    });
    // Un retour sur la page pendant une mise à jour : la pastille reprend toute seule.
    if (enCours && !C.tache.suit(src.lire)) C.tache.suivre({ titre, url: src.lire, vu: true, petit: true });
  };

  /* ------------------------------------------------------------ bandeaux */
  C.bandeau = function (id, { html = "", ton = "info", action = null } = {}) {
    let b = document.getElementById(`cm-b-${id}`);
    const neuf = !b;
    if (!html) { if (b) b.remove(); return null; }
    if (!b) {
      b = document.createElement("div");
      b.id = `cm-b-${id}`;
      C.bandeau.zone().prepend(b);
    }
    b.className = `bandeau-c cm-bandeau cm-${ton}`;
    b.setAttribute("role", ton === "alerte" ? "alert" : "status");
    b.innerHTML = `${ic(ton === "alerte" ? "alert" : ton === "maintenance" ? "wrench" : "sparkle", "s18")}<span>${html}</span>`
      + (action ? `<button type="button" class="btn sm pri">${esc(action.texte)}</button>` : "");
    if (action) b.querySelector("button").addEventListener("click", action.fn);
    // Quelque chose à faire (nouvelle version prête…) : une lumière fait le tour du bandeau, une fois.
    if (action && neuf && An()) An().reflet(b);
    return b;
  };

  C.bandeau.zone = () => document.querySelector("[data-commun-bandeaux]") || document.querySelector(".pages .page.on") || document.querySelector("main") || document.body;

  /* L'attente (chargement long) : le logo du site se dessine sans fin ; sans logo connu, le logo général dont les
     boutons glissent. Commun.attente(el) rend stop(). */
  C.attente = function (el) {
    let logo = "";
    try { logo = localStorage.getItem("cm-logo-site") || ""; } catch (e) { /* privé */ }
    if (!An()) { el.innerHTML = ic("spin", "s24 tourne"); return () => { el.innerHTML = ""; }; }
    let stop = null, fini = false;
    if (/^<svg class="logo"[^]*<\/svg>$/.test(logo)) stop = An().logo(el, logo);
    else fetch("/commun/v1/marque.json", { credentials: "same-origin" }).then((r) => r.json())
      .then((m) => { if (!fini && m.logo) stop = (m.logo.match(/<circle/g) || []).length === 6 ? An().reglages(el, m.logo) : An().logo(el, m.logo); }).catch(() => {});
    return () => { fini = true; if (stop) stop(); el.innerHTML = ""; };
  };

  /* ------------------------------------------------------------ mode intégré (contrat « hôte » v1) */
  /* Le site est affiché DANS une appli, « l'hôte » : le logiciel MultiOutils (vue Electron) ou l'appli « Mes sites »
     du téléphone (cadre). Le site cache alors sa barre (html.integre, posé par tete.js avant l'affichage) et donne
     ses menus à l'hôte, qui les dessine dans SA barre : une seule barre. Sans hôte, rien ne change.
     Messages : objets { passerelle: "<type>", ... } (contrat complet : modules/commun/LISEZMOI.md).
       hôte → site : integre, aller, retour, chercher
       site → hôte : affiche, pret, menus, titre, touche   (chacun porte v: 1)
     Transport : logiciel = window.passerelleHote.envoyer(message) / MessageEvent sur window ;
                 cadre = parent.postMessage(message, origine de l'hôte), accepté seulement du domaine.
     Les menus sont LUS dans la barre que le site dessine déjà (.side, .tabbar, feuille « Plus ») : aucun site
     n'a rien à déclarer. */
  C.hote = (() => {
    const VERSION = 1;
    const h = document.documentElement;
    const logiciel = () => { const p = window.passerelleHote; return p && typeof p.envoyer === "function" ? p : null; };
    const enCadre = window.parent !== window;
    const integre = () => h.classList.contains("integre");

    /* Un message du cadre parent n'est accepté que s'il vient du domaine : le même nom, ou un domaine parent de ce
       site (super-nono.cc pour cine.super-nono.cc). */
    const duDomaine = (origine) => {
      let hote = "";
      try { hote = new URL(origine).hostname; } catch (err) { return false; }
      const ici = location.hostname;
      return !!hote && (hote === ici || ici.endsWith("." + hote));
    };
    /* L'origine de l'hôte (cadre) : celle du parent si le navigateur la donne, sinon celle d'un message déjà reçu,
       sinon le domaine partagé. On n'envoie jamais à « * ». */
    const ORIGINE = "passerelle-hote-origine";
    let origine = "";
    try {
      const anc = location.ancestorOrigins && location.ancestorOrigins[0];
      origine = (anc && duDomaine(anc) && anc) || sessionStorage.getItem(ORIGINE) || "";
      if (!origine && document.referrer) {
        const r = new URL(document.referrer).origin;
        if (r !== location.origin && duDomaine(r)) origine = r;
      }
    } catch (err) { /* stockage coupé */ }
    if (!origine && h.dataset.encrePartage) origine = `https://${h.dataset.encrePartage}`;
    const retenir = (o) => { origine = o; try { sessionStorage.setItem(ORIGINE, o); } catch (err) { /* rien */ } };

    const envoyer = (message) => {
      const m = { ...message, v: VERSION };
      const p = logiciel();
      try {
        if (p) p.envoyer(m);
        else if (enCadre && origine) window.parent.postMessage(m, origine);
      } catch (err) { /* hôte parti : le site continue */ }
    };

    /* ---- les menus, lus dans la barre du site */
    const PARAMETRES = /^\/(parametres|reglages)\/?$/;
    const icone = (a) => {
      const u = a.querySelector("use");
      const ref = (u && (u.getAttribute("href") || u.getAttribute("xlink:href"))) || "";
      return (/#i-([a-z0-9-]+)$/.exec(ref) || [])[1] || "";
    };
    const nomDe = (a) => {
      const n = a.querySelector(".nom");
      let t = n ? n.textContent : [...a.childNodes].filter((x) => x.nodeType === 3).map((x) => x.textContent).join(" ");
      t = (t || "").replace(/\s+/g, " ").trim();
      return t || (a.getAttribute("aria-label") || a.textContent || "").replace(/\s+/g, " ").trim();
    };
    const adresseDe = (a) => {
      const brut = a.getAttribute("href");
      if (!brut || brut === "#" || a.hasAttribute("download")) return "";
      let u;
      try { u = new URL(brut, location.href); } catch (err) { return ""; }
      if (u.origin !== location.origin || /^\/(deconnexion|logout)\b|outpost\.goauthentik/.test(u.pathname)) return "";
      return u.pathname + u.search + u.hash;
    };
    function lireMenus() {
      const menus = [], vus = new Set();
      let parametres = "", actif = "";
      const prendre = (a, groupe) => {
        const adresse = adresseDe(a);
        if (!adresse) return;
        const nom = nomDe(a);
        const p = adresse.split("#")[0];
        if (PARAMETRES.test(p) || /^(Paramètres|Réglages)$/i.test(nom)) {
          // Paramètres : à part (l'hôte a son bouton Paramètres en bas de sa barre), pas dans les menus.
          if (!parametres && !adresse.includes("#")) parametres = adresse;
          return;
        }
        if (a.classList.contains("on") || a.getAttribute("aria-current") === "page") actif = actif || adresse;
        if (vus.has(adresse) || !nom) return;
        vus.add(adresse);
        const m = { nom, icone: icone(a), adresse };
        if (groupe) m.groupe = groupe;
        menus.push(m);
      };
      // Menu de gauche, dans l'ordre ; un titre .side-lbl ouvre un groupe.
      let groupe = "";
      document.querySelectorAll(".side .side-it, .side .side-lbl").forEach((el) => {
        if (el.classList.contains("side-lbl")) {
          groupe = [...el.childNodes].filter((x) => x.nodeType === 3).map((x) => x.textContent).join(" ").trim() || el.textContent.trim();
        } else prendre(el, groupe);
      });
      // Barre du bas, puis la feuille « Plus » (ce qui n'était pas déjà dans le menu).
      document.querySelectorAll(".tabbar a.tab").forEach((a) => prendre(a, ""));
      document.querySelectorAll("template").forEach((t) => {
        if (!t.id || !document.querySelector(`[data-encre-plus="${CSS.escape(t.id)}"]`)) return;
        t.content.querySelectorAll("a.qt, a.li").forEach((a) => prendre(a, "Plus"));
      });
      // Page actuelle : le lien allumé par Encre, sinon l'adresse la plus longue qui commence l'adresse de la page.
      if (!actif) {
        const ici = location.pathname + location.hash;
        let mieux = "";
        for (const m of menus) {
          const p = m.adresse;
          if ((ici === p || (p !== "/" && ici.startsWith(p)) || (p === "/" && location.pathname === "/")) && p.length > mieux.length) mieux = p;
        }
        actif = mieux;
      }
      return { menus, actif, parametres: parametres || "/parametres" };
    }
    const titre = () => {
      const t = document.querySelector(".page.on .page-t") || document.querySelector(".page-t");
      const brut = t ? [...t.childNodes].filter((x) => x.nodeType === 3 || x.nodeName === "SPAN").map((x) => x.textContent).join(" ") : "";
      return (brut.replace(/\s+/g, " ").trim() || document.title || "").slice(0, 120);
    };

    let dernier = "", minuteur = null;
    const signaler = (force) => {
      if (!integre()) return;
      clearTimeout(minuteur);
      minuteur = setTimeout(() => {
        const m = lireMenus(), t = titre();
        const cle = JSON.stringify([m, t]);
        if (!force && cle === dernier) return;
        dernier = cle;
        envoyer({ passerelle: "menus", ...m });
        envoyer({ passerelle: "titre", titre: t });
      }, force ? 0 : 60);
    };

    function passerIntegre(qui) {
      const nom = /^[a-z]{2,20}$/.test(qui || "") ? qui : (h.dataset.hote || "telephone");
      h.classList.add("integre");
      h.dataset.hote = nom;
      if (!logiciel()) { try { sessionStorage.setItem("passerelle-integre", nom); } catch (err) { /* rien */ } }
      signaler();
    }

    /* ---- hôte → site */
    const CHEMIN = /^\/(?![/\\])[^\s\\<>"`]*$/;
    function aller(adresse) {
      if (typeof adresse !== "string" || adresse.length > 2000 || !CHEMIN.test(adresse)) return;
      let u;
      try { u = new URL(adresse, location.origin); } catch (err) { return; }
      if (u.origin !== location.origin) return;
      const fermer = E() && E().Couches ? E().Couches.fermerTout() : Promise.resolve();
      fermer.then(() => {
        if (u.pathname === location.pathname && u.search === location.search && u.hash) location.hash = u.hash.slice(1);
        else if (E() && E().naviguer) E().naviguer(u.pathname + u.search + u.hash);
        else location.assign(u.pathname + u.search + u.hash);
      });
    }
    function chercher(texte) {
      const t = String(texte == null ? "" : texte).replace(/[\u0000-\u001f]/g, " ").slice(0, 200);
      const R = E() && E().recherche;
      if (!R || !R.active) return;
      const o = R.ouverte || R.ouvrir(t);
      if (o && o.champ && o.champ.value !== t) { o.champ.value = t; o.champ.dispatchEvent(new Event("input", { bubbles: true })); }
    }
    addEventListener("message", (e) => {
      const m = e.data;
      if (!m || typeof m !== "object" || typeof m.passerelle !== "string") return;
      if (logiciel()) {
        // Le logiciel envoie par un MessageEvent sur window (sans source) ; un cadre DANS le site n'est pas l'hôte.
        if (e.source && e.source !== window) return;
      } else {
        if (!enCadre || e.source !== window.parent || !duDomaine(e.origin)) return;
        if (e.origin !== origine) retenir(e.origin);
      }
      switch (m.passerelle) {
        case "integre": passerIntegre(m.hote); break;
        case "aller": aller(m.adresse); break;
        case "retour": history.back(); break;
        case "chercher": chercher(m.texte); break;
        case "telephone": C.telephone.allumer(m); break;
        default: break;   // type inconnu (contrat plus récent) : ignoré
      }
    });

    /* ---- raccourcis : en mode intégré, Ctrl K et Ctrl , vont à l'hôte (une seule recherche, un seul Paramètres) */
    addEventListener("keydown", (e) => {
      if (!integre() || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
      const k = (e.key || "").toLowerCase();
      const touche = k === "k" ? "ctrl+k" : k === "," ? "ctrl+," : "";
      if (!touche) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      envoyer({ passerelle: "touche", touche });
    }, true);

    /* ---- au chargement : « pret », puis les menus ; ensuite à chaque changement de page */
    function demarrer() {
      if (!logiciel() && !enCadre) return;
      // Tout de suite (sans attendre le contrat ni « load ») : l'appli « Mes sites » retire son écran de lancement
      // et redit au site qu'il est dans l'appli (« telephone »). Un hôte qui ne le connaît pas l'ignore.
      if (!logiciel()) envoyer({ passerelle: "affiche" });
      let fait = null;
      const CLE_SITE = "cm-site-pret";
      const pret = (k, sur = true) => {
        const cle = JSON.stringify(((k && k.site) || {}).version || "");
        if (fait !== null && (fait === cle || !k)) return;      // déjà dit, et la version n'a pas changé
        fait = cle;
        if (sur && k && k.site) {
          try { localStorage.setItem(CLE_SITE, JSON.stringify({ nom: k.site.nom || "", hub: k.site.hub || "", version: k.site.version || "" })); } catch (err) { /* rien */ }
        }
        const meta = document.querySelector('meta[name="apple-mobile-web-app-title"]');
        const site = (k && k.site) || {};
        if (site.hub && !logiciel()) {
          try { const o = new URL(site.hub).origin; if (!origine && duDomaine(o)) retenir(o); } catch (err) { /* rien */ }
        }
        envoyer({ passerelle: "pret", site: {
          nom: site.nom || (meta && meta.content) || document.title || "",
          version: site.version || h.dataset.hubNumero || "" } });
        signaler(true);
      };
      // Le hub a son nom et sa version dans la page. Un site les lit dans son contrat : l'hôte montre l'ancienne page en
      // attendant « pret », alors on le dit tout de suite avec ce qu'on savait la dernière fois (Noë, 27/12/2026 :
      // latence dans Multi-outils), et on le redit seulement si la version a changé.
      if (h.dataset.hubVersion || C.contrat) pret(C.contrat);
      else {
        let connu = null;
        try { connu = JSON.parse(localStorage.getItem(CLE_SITE) || "null"); } catch (err) { /* rien */ }
        if (connu && typeof connu === "object") pret({ site: connu }, false);
        document.addEventListener("commun:pret", (e) => pret(e.detail), { once: true });
        setTimeout(() => pret(C.contrat), 2000);
      }
      addEventListener("hashchange", () => signaler());
      addEventListener("popstate", () => signaler());
      const obs = new MutationObserver(() => signaler());
      document.querySelectorAll(".side, .tabbar, title, .pages").forEach((el) =>
        obs.observe(el, { subtree: true, attributes: true, attributeFilter: ["class", "aria-current"], childList: el.tagName === "TITLE" }));
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
    else demarrer();

    return { envoyer, integre, lireMenus, VERSION };
  })();

  /* ------------------------------------------------------------ appli « Mes sites » du téléphone */
  /* Un site (ou le hub) ouvert dans l'appli « Mes sites » (/telephone/) garde SA barre du bas, et l'appli n'a plus
     de bouton rond par-dessus (Noë, 16/12/2026) : l'appli envoie { passerelle: "telephone" } ; on ajoute alors à la
     barre un onglet « Accueil » (retour à l'écran des sites) et, dans « Plus », Page précédente, Recharger, Ouvrir
     dans le navigateur et Fermer ce site. On répond { passerelle: "telephone-ok" } : sans cette réponse (site sans
     l'interface commune), l'appli remet son bouton rond.
     site → appli : accueil, recharger, navigateur, fermer. Gardé pour la session : les pages suivantes du site
     posent l'onglet tout de suite. */
  C.telephone = (() => {
    const CLE = "passerelle-telephone";
    let allume = false;
    try { allume = window.parent !== window && sessionStorage.getItem(CLE) === "1"; } catch (err) { /* rien */ }
    const ACTIONS = [
      ["precedente", "chevl", "Page précédente", ""],
      ["recharger", "refresh", "Recharger", ""],
      ["navigateur", "external", "Ouvrir dans le navigateur", ""],
      ["fermer", "x", "Fermer ce site", " dn"],
    ];
    function poser() {
      if (!allume) return;
      document.querySelectorAll(".tabbar").forEach((t) => {
        if (t.querySelector("[data-commun-tel]")) return;
        const a = document.createElement("button");
        a.type = "button";
        a.className = "tab";
        a.dataset.communTel = "accueil";
        a.innerHTML = `<span class="ti">${ic("grid", "s22")}</span>Mes sites`;
        t.prepend(a);
        // Toujours 5 cases au plus (Noë) : Mes sites + 3 pages + Plus. La 4e page passe dans « Plus ».
        const pages = [...t.querySelectorAll("a.tab")].filter((x) => !x.hidden);
        const plus = t.querySelector("[data-encre-plus]");
        const tpl = plus && document.getElementById(plus.dataset.encrePlus);
        pages.slice(3).forEach((x) => {
          x.hidden = true;
          x.dataset.communTelCache = "";
          const tuiles = tpl && tpl.content.querySelector(".q-tuiles");
          if (!tuiles) return;
          const q = document.createElement("a");
          q.className = "qt";
          q.href = x.getAttribute("href") || "/";
          const u = x.querySelector("use");
          q.innerHTML = `${ic(((/#i-([a-z0-9-]+)$/.exec((u && u.getAttribute("href")) || "") || [])[1]) || "dot", "s22")}`;
          q.append(document.createTextNode([...x.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" ").trim()));
          tuiles.prepend(q);
        });
      });
      document.querySelectorAll("[data-encre-plus]").forEach((b) => {
        const tpl = document.getElementById(b.dataset.encrePlus);
        if (!tpl || tpl.content.querySelector("[data-commun-tel]")) return;
        const liste = tpl.content.querySelector(".liste-r") || tpl.content;
        const html = ACTIONS.map(([k, icone, texte, cl]) =>
          `<button type="button" class="li${cl}" data-commun-tel="${k}"><span class="li-ic">${ic(icone)}</span><span class="tx">${texte}</span></button>`).join("");
        const t = document.createElement("template");
        t.innerHTML = html;
        liste.prepend(t.content);
      });
    }
    /* Le site prend tout l'écran de l'appli : il laisse lui-même la place de la barre d'état et du bas (hauteurs
       données par l'appli ; rendu.css, html.dans-telephone, prend la plus grande des deux valeurs). */
    const MARGES = "passerelle-telephone-marges";
    function marges(m) {
      const borne = (v) => Math.max(0, Math.min(80, Math.round(+v || 0)));
      if (m && typeof m === "object") {
        try { sessionStorage.setItem(MARGES, JSON.stringify({ haut: borne(m.haut), bas: borne(m.bas) })); } catch (err) { /* rien */ }
      } else {
        try { m = JSON.parse(sessionStorage.getItem(MARGES) || "{}") || {}; } catch (err) { m = {}; }
      }
      const h = document.documentElement;
      h.classList.add("dans-telephone");
      h.style.setProperty("--cm-tel-haut", borne(m.haut) + "px");
      h.style.setProperty("--cm-tel-bas", borne(m.bas) + "px");
    }
    function allumer(m) {
      allume = true;
      try { sessionStorage.setItem(CLE, "1"); } catch (err) { /* rien */ }
      marges(m);
      poser();
      C.hote.envoyer({ passerelle: "telephone-ok" });
    }
    document.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest("[data-commun-tel]");
      if (!b || !allume) return;
      e.preventDefault();
      const k = b.dataset.communTel;
      const fermer = E() && E().Couches ? E().Couches.fermerTout() : Promise.resolve();
      fermer.then(() => {
        if (k === "precedente") history.back();
        else C.hote.envoyer({ passerelle: k, adresse: location.href });
      });
    });
    if (allume) {
      marges(null);
      if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", poser);
      else poser();
    }
    return { allumer, poser, actif: () => allume };
  })();

  /* ------------------------------------------------------------ « Ma barre du bas » (la même partout, 24/12/2026) */
  /* Commun.choixBarre(el, { pages: [{ id, nom, icone }], choisies: [id], origine: [id], garder(ids) → promesse }).
     Toucher une page l'ajoute à la suite, la toucher encore l'enlève. garder([]) remet la barre d'origine. */
  C.CASES_BARRE = 4;
  C.choixBarre = function (el, { pages, choisies, origine, garder }) {
    const par = new Map(pages.map((p) => [p.id, p]));
    let ids = choisies.filter((i) => par.has(i)), gardes = ids.slice();
    const pareil = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
    function peindre() {
      const cases = Array.from({ length: C.CASES_BARRE }, (_, i) => par.get(ids[i]));
      el.innerHTML = `<div class="cm-ap" aria-hidden="true">${cases.map((p) => `<span class="cm-ap-c${p ? "" : " libre"}">${p ? ic(p.icone || "dot", "s22") : ic("plus", "s22")}<small>${p ? esc(p.nom) : "Vide"}</small></span>`).join("")}<span class="cm-ap-c fixe">${ic("dots", "s22")}<small>Plus</small></span></div>
<div class="liste-r cm-ap-l">${pages.map((p) => { const n = ids.indexOf(p.id); return `<button type="button" class="li${n >= 0 ? " on" : ""}" data-p="${esc(p.id)}" aria-pressed="${n >= 0}"><span class="li-ic${n >= 0 ? " acc" : ""}">${ic(p.icone || "dot")}</span><span class="tx">${esc(p.nom)}</span><span class="cm-ap-n">${n >= 0 ? n + 1 : ""}</span></button>`; }).join("")}</div>
${pareil(ids, origine) ? "" : `<div class="cm-actions"><button type="button" class="btn sm" data-origine>${ic("undo", "s16")}Remettre la barre d'origine</button></div>`}`;
    }
    async function changer(neufs, envoi = neufs) {
      ids = neufs;
      peindre();
      if (!ids.length) return;          // tout enlevé : on attend la première page choisie
      try { await garder(envoi); gardes = ids.slice(); } catch (e) { ids = gardes.slice(); peindre(); E().toastErr(e); }
    }
    el.onclick = (e) => {
      if (e.target.closest("[data-origine]")) { changer(origine.slice(), []); return; }
      const b = e.target.closest("[data-p]");
      if (!b) return;
      const p = b.dataset.p;
      if (ids.includes(p)) changer(ids.filter((x) => x !== p));
      else if (ids.length >= C.CASES_BARRE) E().toast(`${C.CASES_BARRE} pages au plus : enlèves-en une d'abord.`);
      else changer([...ids, p]);
      const meme = el.querySelector(`[data-p="${CSS.escape(p)}"]`);
      if (meme) meme.focus({ preventScroll: true });
    };
    peindre();
  };

  /* Sur un site : les pages déclarées (kit.menu), et le choix gardé sur l'appareil puis sur le compte (demarrage.js). */
  const CLE_CHOIX = "cm-barre-choix";
  const idMenu = (m) => m.page || m.adresse;
  const PARAMETRES = { nom: "Paramètres", adresse: "/parametres", icone: "gear", page: "parametres" };
  const choisissables = (menus) => {
    const l = (menus || []).filter((m) => m && m.nom && m.adresse && m.page !== "aide" && !/^https:/.test(m.adresse));
    return l.some((m) => m.page === "parametres" || m.adresse === "/parametres") ? l : [...l, PARAMETRES];
  };
  function ongletsOrigine(menus) {
    const principal = (menus || []).filter((m) => m && m.nom && m.adresse && m.page !== "aide" && !m.groupe);
    const l = principal.filter((m) => m.onglet).slice(0, C.CASES_BARRE);     // 4 pages, puis « Plus » (Noë, 16/12/2026)
    return l.length ? l : principal.slice(0, C.CASES_BARRE);
  }
  C.monChoix = {
    lire() { try { const c = JSON.parse(localStorage.getItem(CLE_CHOIX) || "null"); return c && Array.isArray(c.pages) ? c : null; } catch (e) { return null; } },
    poser(c) {
      try { localStorage.setItem(CLE_CHOIX, JSON.stringify({ pages: c.pages, t: c.t })); } catch (e) { /* stockage coupé */ }
      if (C.contrat && C.barre(C.contrat)) C.pied(C.contrat);
    },
    onglets(menus) {
      const c = this.lire(), par = new Map(choisissables(menus).map((m) => [idMenu(m), m]));
      const l = ((c && c.pages) || []).map((i) => par.get(i)).filter(Boolean).slice(0, C.CASES_BARRE);
      return l.length ? l : ongletsOrigine(menus);
    },
    /* La section des Paramètres du site. */
    section(el, k) {
      const donnee = (m) => ({ id: idMenu(m), nom: m.nom, icone: m.icone });
      C.choixBarre(el, { pages: choisissables(k.menus).map(donnee), choisies: this.onglets(k.menus).map(idMenu),
        origine: ongletsOrigine(k.menus).map(idMenu), garder: async (pages) => {
          const c = { pages, t: Date.now() };
          this.poser(c);
          try { await C.api("PUT", "/api/commun/apparence", { barre: c }); } catch (e) { /* Passerelle injoignable : l'appareil garde le choix, envoyé la prochaine fois */ }
        } });
    },
  };

  /* ------------------------------------------------------------ tirer vers le bas pour actualiser (24/12/2026) */
  /* Dans une appli installée sur l'iPhone, il n'y a pas de bouton recharger, et le geste n'existe pas. Ailleurs
     (Safari, Android), le téléphone a déjà le sien : on ne met pas le nôtre par-dessus. actualiser() fait le travail. */
  C.tirer = function (actualiser) {
    const h = document.documentElement;
    const dansAppli = () => navigator.standalone === true || h.classList.contains("dans-telephone");
    const SEUIL = 74, MAX = 110;
    let y0 = 0, x0 = 0, actif = false, tire = 0, rond = null, occupe = false;
    const bouge = () => {
      if (!rond) {
        rond = document.createElement("div");
        rond.className = "cm-tirer";
        rond.setAttribute("aria-hidden", "true");
        rond.innerHTML = ic("refresh", "s22");
        document.body.append(rond);
      }
      const p = Math.min(1, tire / SEUIL);
      rond.classList.toggle("pret", p >= 1);
      rond.style.setProperty("--p", p.toFixed(3));
    };
    const ranger = () => { if (rond) { const r = rond; rond = null; r.classList.add("part"); setTimeout(() => r.remove(), 220); } };
    /* Le doigt part d'une zone qui défile elle-même (liste, tableau) et pas encore tout en haut : ce n'est pas pour nous. */
    const dansUneZone = (el) => {
      for (let e = el; e && e !== document.body && e.nodeType === 1; e = e.parentElement) {
        if (e.scrollTop > 0) return true;
        if (e.matches("input[type=range], canvas, [contenteditable=true], .crb-z, [data-sans-tirer]")) return true;
      }
      return false;
    };
    document.addEventListener("touchstart", (e) => {
      actif = false;
      if (occupe || e.touches.length !== 1 || !dansAppli() || scrollY > 0 || E().Couches.ouvertes || dansUneZone(e.target)) return;
      if (E().saisie && E().saisie.modifiee && E().saisie.modifiee()) return;       // une saisie en cours ne se perd pas
      actif = true; tire = 0;
      y0 = e.touches[0].clientY; x0 = e.touches[0].clientX;
    }, { passive: true });
    document.addEventListener("touchmove", (e) => {
      if (!actif) return;
      const dy = e.touches[0].clientY - y0, dx = Math.abs(e.touches[0].clientX - x0);
      if (e.touches.length !== 1 || scrollY > 0 || (tire < 8 && dx > Math.abs(dy))) { actif = false; ranger(); return; }
      const avant = tire;
      tire = Math.min(MAX, Math.max(0, dy * 0.55));
      if (tire < 8 && !rond) return;
      if (avant < SEUIL && tire >= SEUIL) E().vibrer(10);
      bouge();
    }, { passive: true });
    const fin = async (e) => {
      if (!actif) return;
      actif = false;
      if (e.type === "touchcancel" || tire < SEUIL) { ranger(); return; }
      occupe = true;
      if (rond) rond.classList.add("tourne");
      try { await actualiser(); } catch (x) { /* la page garde ce qu'elle a */ }
      occupe = false;
      ranger();
    };
    document.addEventListener("touchend", fin, { passive: true });
    document.addEventListener("touchcancel", fin, { passive: true });
  };

  /* ------------------------------------------------------------ barre commune (charte 24) */
  /* TOUTE la barre est posée par le HUB (règle de Noë, 16/12/2026) : menu de gauche (ordinateur), barre du
     haut et onglets flottants (téléphone), feuille « Plus », bas de barre. Le site ne la dessine plus : il
     déclare seulement ses pages (kit.menu(...)), qui arrivent dans le contrat (« menus »). Le dessin est le
     MÊME que celui du hub (templates/_base.html) : changer l'un, c'est changer l'autre.
     Rien n'attend le réseau : la dernière barre est gardée sur l'appareil (localStorage) et redessinée tout
     de suite au chargement suivant ; le contrat la met à jour s'il a changé. Un site qui n'a déclaré aucun
     menu garde sa barre à lui (ancienne façon) : seul le bas de barre est remplacé (C.pied). */
  const CLE_BARRE = "cm-barre";
  const lienBarre = (m, classe, interieur) => {
    const ext = /^https:\/\//.test(m.adresse);
    return `<a class="${classe}" href="${esc(m.adresse)}"${m.page ? ` data-page="${esc(m.page)}"` : ""}${ext ? ' target="_blank" rel="noopener"' : ""}>${interieur}</a>`;
  };
  const pastille = (m, tab) => {
    const cle = m.page || m.adresse;
    const n = +((cle in C.barre._pastilles ? C.barre._pastilles[cle] : m.pastille) || 0);
    if (!n) return "";
    return tab ? `<i class="hub-pastille" aria-label="${n} en attente">${n}</i>` : `<span class="n hub-n">${n}</span>`;
  };
  const pageActive = (menus) => {
    // Pas de data-page sur <body> : l'adresse la plus longue qui commence l'adresse de la page.
    let mieux = null;
    for (const m of menus) {
      const p = m.adresse.split(/[?#]/)[0];
      if (!m.page || /^https:/.test(m.adresse)) continue;
      const ok = p === "/" ? location.pathname === "/" : (location.pathname === p || location.pathname.startsWith(p.replace(/\/$/, "") + "/"));
      if (ok && (!mieux || p.length > mieux.adresse.length)) mieux = m;
    }
    return mieux ? mieux.page : "";
  };
  C.barre = function (k) {
    const menus = ((k && k.menus) || []).filter((m) => m && m.nom && m.adresse);
    if (!menus.length) return false;
    const app = document.querySelector(".app");
    if (!app) return false;
    const nomSite = (k.site && k.site.nom) || "";
    const signature = JSON.stringify([menus, nomSite, (k.moi || {}).email || "", C.barre._pastilles, C.barre._groupes, (C.monChoix.lire() || {}).pages || []]);
    if (app.dataset.communBarre === signature) return true;   // déjà dessinée, rien n'a changé
    app.dataset.communBarre = signature;

    // La page d'aide du site (s'il en a une) : ouverte par le bouton Aide du bas, pas dans la liste.
    const aide = menus.find((m) => m.page === "aide" && !/^https:/.test(m.adresse));   // « /aide » ou « /#aide »
    const liste = menus.filter((m) => m !== aide);
    const principal = liste.filter((m) => !m.groupe);
    const groupes = [];
    liste.filter((m) => m.groupe).forEach((m) => {
      let g = groupes.find((x) => x.nom === m.groupe);
      if (!g) groupes.push(g = { nom: m.groupe, menus: [] });
      g.menus.push(m);
    });
    // Groupes donnés par la page elle-même (Commun.groupe), ex. « Mes listes » de Ciné, après les autres.
    Object.entries(C.barre._groupes).forEach(([nom, g]) => {
      if (!groupes.some((x) => x.nom === nom)) groupes.push({ nom, menus: g.menus, bouton: g.bouton, vide: g.vide });
    });
    const onglets = C.monChoix.onglets(menus);      // le choix de la personne (Paramètres → Ma barre du bas), sinon la barre d'origine
    const enBas = (m) => onglets.some((o) => o.adresse === m.adresse);
    const chercher = E().recherche && E().recherche.active;
    // En haut : le logo et le nom DU SITE (Noë, 22/12/2026), posés par marque() (demarrage.js) ; le clic ouvre « Mes sites ».
    const marque = `<a class="brand" href="/" data-commun-marque${nomSite ? ` data-nom-site="${esc(nomSite)}"` : ""}></a>`;
    const nom = "";

    // Menu de gauche (ordinateur).
    const side = document.createElement("aside");
    side.className = "side";
    side.setAttribute("aria-label", "Menu principal");
    side.innerHTML = `<div class="ligne">${marque}</div>${nom}
      ${chercher ? `<button class="side-search" type="button" data-encre-recherche>${ic("search", "s18")}Rechercher…<span class="kbd">Ctrl K</span></button>` : ""}
      <nav aria-label="Pages">${principal.map((m) => lienBarre(m, "side-it", `${ic(m.icone || "dot")}<span class="nom">${esc(m.nom)}</span>${pastille(m)}${/^https:/.test(m.adresse) ? ic("external", "s16 muted") : ""}`)).join("")}</nav>
      ${groupes.map((g) => `<div class="side-lbl">${esc(g.nom)}${g.bouton ? `<button type="button" ${g.bouton.attribut} title="${esc(g.bouton.titre)}" aria-label="${esc(g.bouton.titre)}">${ic(g.bouton.icone || "plus", "s16")}</button>` : ""}</div><div class="side-listes">${!g.menus.length && g.vide ? `<div class="vide-l">${esc(g.vide)}</div>` : ""}${g.menus.map((m) => lienBarre(m, "side-it", `${ic(m.icone || "dot")}<span class="nom">${esc(m.nom)}</span>${pastille(m)}${/^https:/.test(m.adresse) ? ic("external", "s16 muted") : ""}`)).join("")}</div>`).join("")}
      ${aide ? `<a class="side-it" href="${esc(aide.adresse)}" data-page="aide" hidden>${ic("help")}<span class="nom">Aide</span></a>` : ""}
      <div class="side-foot" data-commun-pied></div>`;

    // Barre du haut (téléphone).
    const top = document.createElement("header");
    top.className = "top";
    top.innerHTML = `${marque}${nom}<span class="esp"></span>${chercher ? `<button class="ib" type="button" data-encre-recherche aria-label="Rechercher">${ic("search")}</button>` : ""}`;

    // Onglets flottants + « Plus » (téléphone).
    const tabbar = document.createElement("nav");
    tabbar.className = "tabbar";
    tabbar.setAttribute("aria-label", "Navigation");
    tabbar.innerHTML = onglets.map((m) => lienBarre(m, "tab", `<span class="ti">${ic(m.icone || "dot", "s22")}${pastille(m, true)}</span>${esc(m.nom)}`)).join("")
      + `<button class="tab" type="button" data-encre-plus="commun-plus" aria-haspopup="dialog"><span class="ti">${ic("dots", "s22")}</span>Plus</button>`;
    const hub = (k.site && k.site.hub) || "";
    const sortie = hub ? esc(hub) + "/deconnexion" : "/outpost.goauthentik.io/sign_out";
    const plus = document.createElement("template");
    plus.id = "commun-plus";
    plus.innerHTML = `<div class="q-tuiles plus-t">
        ${principal.filter((m) => !enBas(m) && m.adresse !== "/parametres").map((m) => `<a class="qt" href="${esc(m.adresse)}">${ic(m.icone || "dot", "s22")}${esc(m.nom)}</a>`).join("")}
        ${enBas({ adresse: "/parametres" }) ? "" : `<a class="qt" href="/parametres" data-encre-parametres-lien>${ic("gear", "s22")}Paramètres</a>`}
        <a class="qt" href="/parametres#apparence">${ic("palette", "s22")}Apparence</a>
      </div>
      <div class="liste-r cm-haut">
        ${groupes.map((g) => g.menus.filter((m) => !enBas(m)).map((m) => `<a class="li" href="${esc(m.adresse)}"${/^https:/.test(m.adresse) ? ' target="_blank" rel="noopener"' : ""}><span class="li-ic">${ic(m.icone || "dot")}</span><span class="tx">${esc(m.nom)}<small>${esc(g.nom)}</small></span>${ic(/^https:/.test(m.adresse) ? "external" : "chev", "s18 muted")}</a>`).join("")).join("")}
        ${aide ? `<a class="li" href="${esc(aide.adresse)}"><span class="li-ic">${ic("help")}</span><span class="tx">Aide</span>${ic("chev", "s18 muted")}</a>`
          : `<button type="button" class="li" data-commun-aide><span class="li-ic">${ic("help")}</span><span class="tx">Aide</span>${ic("chev", "s18 muted")}</button>`}
        <a class="li dn" href="${sortie}"><span class="li-ic">${ic("logout")}</span><span class="tx">Se déconnecter</span></a>
      </div>`;

    // On remplace l'ancienne barre du site (s'il en a laissé une) : jamais deux barres.
    document.querySelectorAll(".side, .top, .tabbar, template#commun-plus").forEach((x) => x.remove());
    app.prepend(side);
    const main = app.querySelector(".main") || app;
    main.prepend(top);
    app.after(tabbar);
    tabbar.after(plus);
    if (C.telephone) C.telephone.poser();
    if (C.marque) C.marque();       // le logo et le nom : la nouvelle barre arrive vide (pastille, groupe, « Ma barre du bas »)
    C.barre._menus = menus;
    C.barre.marquer();
    return true;
  };
  C.barre._menus = [];
  /* Allume le menu de la page ouverte. Pas de data-page sur <body> ni d'ancre : celui dont l'adresse ressemble le plus. */
  C.barre.marquer = () => {
    if (!E().nav) return;
    const p = !document.body.dataset.page && !location.hash ? pageActive(C.barre._menus) : "";
    if (p) E().nav.marquer(p); else E().nav.marquer();
  };
  C.barre._pastilles = {};
  C.barre._groupes = {};
  /* Un groupe que la page remplit elle-même (des menus qui changent, ex. « Mes listes » de Ciné) :
       Commun.groupe("Mes listes", [{ nom: "À voir", adresse: "/#liste/3", icone: "list" }],
                     { bouton: { attribut: "data-nouvelle-liste", titre: "Nouvelle liste" }, vide: "Aucune liste" });
     bouton.attribut (un data-… sans valeur) est posé sur le petit bouton du titre : la page garde son propre clic.
     Une liste vide sans « vide » enlève le groupe. */
  C.groupe = function (nom, menus, options = {}) {
    nom = String(nom || "").trim();
    if (!nom) return;
    const propres = (menus || []).filter((m) => m && m.nom && typeof m.adresse === "string"
      && (/^\/(?!\/)/.test(m.adresse) || /^#/.test(m.adresse) || /^https:\/\//.test(m.adresse)))
      .map((m) => ({ nom: String(m.nom), adresse: m.adresse, icone: m.icone || "dot", page: m.page || "", pastille: +m.pastille || 0 }));
    const b = options.bouton;
    const bouton = b && /^data-[a-z0-9-]+$/.test(b.attribut || "") ? { attribut: b.attribut, titre: String(b.titre || ""), icone: b.icone || "plus" } : null;
    if (!propres.length && !options.vide) delete C.barre._groupes[nom];
    else C.barre._groupes[nom] = { menus: propres, bouton, vide: options.vide ? String(options.vide) : "" };
    if (C.contrat) C.barre(C.contrat);
    if (C.contrat) C.pied(C.contrat);
  };
  /* Un nombre sur un menu (ex. 3 messages en attente) : Commun.pastille("messages", 3) ; 0 l'enlève. */
  C.pastille = function (page, n) {
    const avant = C.barre._pastilles[page] || 0;
    C.barre._pastilles[page] = +n || 0;
    if (C.contrat) { C.barre(C.contrat); C.pied(C.contrat); }
    // Le nombre monte : la cloche balance et le nombre en sort.
    if (+n > avant && An() && An().nouveau) document.querySelectorAll(".tab[data-page], .side-it[data-page]").forEach((a) => { if (a.dataset.page === String(page)) An().nouveau(a); });
  };
  /* La dernière barre, gardée sur l'appareil : dessinée tout de suite au chargement suivant. */
  C.barre.lire = () => { try { return JSON.parse(localStorage.getItem(CLE_BARRE) || "null"); } catch (e) { return null; } };
  C.barre.garder = (k) => {
    try {
      if (k && k.menus && k.menus.length) {
        localStorage.setItem(CLE_BARRE, JSON.stringify({ menus: k.menus, site: { nom: (k.site || {}).nom || "", hub: (k.site || {}).hub || "" },
          moi: k.moi ? { nom: k.moi.nom || "", email: k.moi.email || "" } : null }));
      } else localStorage.removeItem(CLE_BARRE);
    } catch (e) { /* stockage plein ou interdit : la barre attend le contrat */ }
  };

  /* ------------------------------------------------------------ bas de barre commun (charte 23, H8) */
  /* Le bas du menu de gauche, le même partout : la personne, Paramètres, Aide, Se déconnecter, dans cet ordre.
     Posé par le HUB sur chaque site, sans rien changer dans le site (règle de Noë : une chose commune se règle
     dans le hub et arrive seule partout) : un ancien pied (.side-foot) est remplacé, sinon un pied est ajouté.
     Les liens Paramètres et Aide de la liste des pages passent en bas (cachés en haut, jamais en double).
     Le hub écrit déjà le sien côté serveur (même dessin) : un pied [data-commun-pied] rempli n'est pas redessiné. */
  C.PIED = [["parametres", "gear", "Paramètres"], ["aide", "help", "Aide"], ["sortie", "logout", "Se déconnecter"]];
  const lienDe = (side, re) => [...side.querySelectorAll("a.side-it")].find((a) => {
    try { const u = new URL(a.href, location.href); return u.origin === location.origin && re.test(u.pathname); } catch (e) { return false; }
  });
  C.pied = function (k) {
    const moi = (k && k.moi) || {};
    const hub = (k && k.site && k.site.hub) || "";
    document.querySelectorAll(".side").forEach((side) => {
      let el = side.querySelector("[data-commun-pied]");
      if (el && el.childElementCount) return;               // déjà dessiné (le hub, ou un passage précédent)
      if (!el) el = side.querySelector(".side-foot");       // ancien pied du site : remplacé
      if (!el) { el = document.createElement("div"); side.append(el); }
      el.className = "side-foot";
      el.setAttribute("data-commun-pied", "");
      el.hidden = false;
      [...el.attributes].forEach((x) => { if (x.name.startsWith("data-") && x.name !== "data-commun-pied") el.removeAttribute(x.name); });
      // Paramètres et Aide de la liste des pages : ils vivent en bas maintenant.
      const param = lienDe(side, /^\/(parametres|reglages)\/?$/);
      const aide = side.querySelector('a.side-it[data-page="aide"]:not([data-commun-pied] a)') || lienDe(side, /^\/aide\/?$/);
      [param, aide].forEach((a) => { if (a && !el.contains(a)) a.hidden = true; });
      const nom = moi.nom || moi.email || "";
      const lignes = nom ? [`<div class="side-compte"><span class="av" aria-hidden="true">${esc(nom.trim().charAt(0).toUpperCase())}</span><span title="${esc(moi.email || nom)}">${esc(nom)}</span></div>`] : [];
      for (const [id, icone, titre] of C.PIED) {
        if (id === "aide" && !aide) lignes.push(`<button type="button" class="side-it" data-commun-aide>${ic(icone)}<span class="nom">${titre}</span></button>`);
        else {
          const href = id === "sortie" ? (hub ? esc(hub) + "/deconnexion" : "/outpost.goauthentik.io/sign_out")
            : id === "aide" ? esc(aide.getAttribute("href")) : esc((param && param.getAttribute("href")) || "/parametres");
          lignes.push(`<a class="side-it" href="${href}"${id !== "sortie" ? ` data-page="${id}"` : ""}>${ic(icone)}<span class="nom">${titre}</span></a>`);
        }
      }
      el.innerHTML = lignes.join("");
      if (E().nav) E().nav.marquer();
    });
  };

  /* Aide : les touches communes et le « ? ». Les mêmes mots partout (charte 22 et 23). */
  C.aide = function () {
    const t = (k, d) => `<div class="li"><span class="tx">${d}</span><span class="kbd">${k}</span></div>`;
    E().feuille({ titre: "Aide", html: `<div class="liste-r">
      ${E().recherche && E().recherche.active ? t("Ctrl K", "Chercher une page") : ""}${t("Ctrl ,", "Ouvrir les Paramètres")}
      ${t("Ctrl S", "Enregistrer")}${t("Échap", "Fermer la bulle ou le menu ouvert")}</div>
      <p class="muted petit cm-haut">Touche un ${'<span class="q" aria-hidden="true">?</span>'} pour savoir à quoi sert une chose.</p>` });
  };
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-commun-aide]")) { e.preventDefault(); C.aide(); }
  });
})();
