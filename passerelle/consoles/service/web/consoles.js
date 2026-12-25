/* consoles.js : la liste des machines, la clé d'accès, la console (xterm.js) et les Paramètres. */
(() => {
  "use strict";
  const { $, ic, esc } = Encre;
  let etat = { cles: [], secours: 0, hub: "/" };
  let machines = [];

  /* ------------------------------------------------------------ appels */
  async function api(chemin, corps) {
    let r;
    try {
      r = await fetch(chemin, {
        method: corps ? "POST" : "GET", credentials: "same-origin", redirect: "manual",
        headers: corps ? { "Content-Type": "application/json", "X-Site": "1" } : {},
        body: corps ? JSON.stringify(corps) : undefined,
      });
    } catch (e) { throw new Error("Pas de connexion au service des consoles."); }
    if (r.type === "opaqueredirect" || r.status === 401) throw new Error("Ta connexion a expiré : recharge la page.");
    const d = await r.json().catch(() => ({}));
    if (!r.ok || !d.ok) throw new Error(d.message || `Le service a répondu ${r.status}.`);
    return d;
  }

  /* ------------------------------------------------------------ clé d'accès (WebAuthn) */
  const octets = (t) => Uint8Array.from(atob(t.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const texte = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const cles = (l) => (l || []).map((c) => ({ ...c, id: octets(c.id) }));

  function erreurCle(e) {
    if (e.name === "NotAllowedError") return new Error("Clé d'accès annulée, ou introuvable sur cet appareil.");
    if (e.name === "InvalidStateError") return new Error("Cet appareil a déjà une clé d'accès ici.");
    return e.name === "Error" ? e : new Error("Cet appareil n'accepte pas les clés d'accès ici.");
  }

  async function avecCle(pour) {
    const { defi, options } = await api("/api/defi", pour);
    let c;
    try {
      c = await navigator.credentials.get({ publicKey: { ...options, challenge: octets(options.challenge), allowCredentials: cles(options.allowCredentials) } });
    } catch (e) { throw erreurCle(e); }
    const r = c.response;
    return (await api("/api/verifier", { defi, reponse: {
      id: c.id, rawId: texte(c.rawId), type: c.type, clientExtensionResults: {},
      response: { authenticatorData: texte(r.authenticatorData), clientDataJSON: texte(r.clientDataJSON),
        signature: texte(r.signature), userHandle: r.userHandle ? texte(r.userHandle) : null },
    } })).ticket;
  }

  async function inscrire(ticket, nom) {
    const { defi, options } = await api("/api/cles/options", { ticket });
    let c;
    try {
      c = await navigator.credentials.create({ publicKey: { ...options, challenge: octets(options.challenge),
        user: { ...options.user, id: octets(options.user.id) }, excludeCredentials: cles(options.excludeCredentials) } });
    } catch (e) { throw erreurCle(e); }
    return (await api("/api/cles", { defi, nom, reponse: {
      id: c.id, rawId: texte(c.rawId), type: c.type, clientExtensionResults: {},
      response: { attestationObject: texte(c.response.attestationObject), clientDataJSON: texte(c.response.clientDataJSON) },
    } })).secours;
  }

  /* Clé d'accès, ou un code si elle manque. Rend le ticket (une fois, 60 s), ou null si on ferme. */
  function autoriser(pour, titre, ok) {
    return new Promise((resolve) => {
      let ticket = null;
      const f = Encre.feuille({
        titre: esc(titre), surFermer: () => resolve(ticket),
        html: `<div class="cs-suite">
          ${etat.cles.length ? `<button type="button" class="btn pri w" data-cle>${ic("key", "s18")}${esc(ok)}</button>
          <button type="button" class="btn gh w" data-voir-code>Utiliser un code de secours</button>` : ""}
          <form class="form"${etat.cles.length ? " hidden" : ""}><label class="lbl" for="cs-code">${etat.cles.length ? "Code de secours" : "Code donné par l'installation"}</label>
            <input class="input" id="cs-code" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="ABCD-EFGH-JKMN-PQRS">
            <button type="submit" class="btn pri w" style="margin-top: 10px">Continuer</button></form></div>`,
      });
      const essayer = (bouton, fonction) => Encre.occupe(bouton, async () => {
        try { ticket = await fonction(); await f.fermer(); } catch (e) { Encre.toastErr(e); }
      });
      f.el.addEventListener("click", (e) => {
        const c = e.target.closest("[data-cle]");
        if (c) essayer(c, () => avecCle(pour));
        if (e.target.closest("[data-voir-code]")) { $("form", f.el).hidden = false; $("#cs-code", f.el).focus(); }
      });
      $("form", f.el).addEventListener("submit", (e) => {
        e.preventDefault();
        essayer(e.submitter || $("form button", f.el), async () => (await api("/api/code", { ...pour, code: $("#cs-code", f.el).value })).ticket);
      });
    });
  }

  /* ------------------------------------------------------------ la liste */
  async function charger() {
    const zone = $("#machines");
    try {
      etat = await api("/api/etat");
      $("#hub").href = etat.hub;
      if (!etat.cles.length) {
        zone.innerHTML = `<div class="carte"><div class="vide">${ic("key")}<b>Ajoute ta première clé d'accès</b>
          <span>Il te faut le code affiché à la fin de l'installation.</span>
          <button type="button" class="btn pri" data-ajouter>${ic("plus", "s18")}Ajouter une clé d'accès</button></div></div>`;
        return;
      }
      machines = (await api("/api/machines")).machines;
      zone.innerHTML = machines.length ? `<div class="cs-grille">${machines.map((m) => `
        <button type="button" class="cs-machine" data-vmid="${m.vmid}"${m.allumee ? "" : " disabled"}><span class="li-ic acc">${ic("hash")}</span>
        <span class="tx">${esc(m.nom)}<small>${m.vmid} · ${m.ouverte ? "ouverte, à reprendre" : m.allumee ? "allumée" : "éteinte"}</small></span>${ic("chev", "s18 muted")}</button>`).join("")}</div>`
        : `<div class="carte"><div class="vide">${ic("cloud")}<b>Aucune machine</b><span>Proxmox n'a donné aucun conteneur.</span></div></div>`;
    } catch (e) {
      zone.innerHTML = `<div class="carte"><div class="vide">${ic("alert")}<b>${esc(e.message)}</b><button type="button" class="btn" data-recharger>${ic("refresh", "s18")}Réessayer</button></div></div>`;
    }
  }

  /* ------------------------------------------------------------ la console */
  let ouverte = null;

  function couleurs() {
    const v = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const clair = document.documentElement.dataset.theme === "light";
    // Le « vert » d'un terminal devient bleu ciel : aucun vert nulle part (règle de Noë).
    return { background: v("--bg"), foreground: v("--text"), cursor: v("--accent"), cursorAccent: v("--bg"),
      selectionBackground: clair ? "#c9c1f5" : "#433a78",
      black: clair ? "#2b2f3a" : "#3a4152", red: clair ? "#b3261e" : "#ff7a70", green: clair ? "#1f6fa8" : "#7cc4f0",
      yellow: clair ? "#8a5a00" : "#f0c04a", blue: clair ? "#3b4cc0" : "#8fa2ff", magenta: clair ? "#8b3fa0" : "#d79bf0",
      cyan: clair ? "#0f6a86" : "#8fd3ee", white: clair ? "#5a6070" : "#e4e7ee",
      brightBlack: clair ? "#6b7180" : "#7b8397", brightRed: clair ? "#c9362d" : "#ff9a92", brightGreen: clair ? "#2a80bd" : "#a3d8f7",
      brightYellow: clair ? "#9c6a0c" : "#f7d47d", brightBlue: clair ? "#5263d6" : "#b0beff", brightMagenta: clair ? "#a052b6" : "#e6b9f7",
      brightCyan: clair ? "#1b7e9d" : "#b0e3f6", brightWhite: clair ? "#1b1e27" : "#ffffff" };
  }

  /* Un appui sur une machine : la clé d'accès tout de suite, puis on est dedans. La feuille (avec le code de secours)
     ne vient que si la clé n'a pas marché, ou sans appui (lien depuis le hub : le navigateur exige un geste). */
  let enCours = false;
  async function ouvrir(m, appui) {
    if (ouverte || enCours) return;
    enCours = true;
    let ticket = null;
    try {
      if (appui) { try { ticket = await avecCle({ vmid: m.vmid }); } catch (e) { Encre.toastErr(e); } }
      if (!ticket) ticket = await autoriser({ vmid: m.vmid }, m.nom, "Entrer dans la machine");
    } finally { enCours = false; }
    if (!ticket) return;

    $("#liste").hidden = true;
    $("#console").hidden = false;
    $("#nom").textContent = m.nom;
    const term = new Terminal({ fontFamily: '"DM Mono", ui-monospace, Menlo, Consolas, monospace', theme: couleurs(),
      fontSize: matchMedia("(pointer: coarse)").matches ? 13 : 15, cursorBlink: true, scrollback: 5000 });
    const ajuste = new FitAddon.FitAddon();
    term.loadAddon(ajuste);
    term.open($("#ecran"));

    // Sur téléphone, la console s'arrête au-dessus du clavier.
    const vue = window.visualViewport;
    const placer = () => {
      if (vue) $("#console").style.setProperty("--cs-h", `${Math.round(vue.height)}px`);
      ajuste.fit();
    };
    placer();

    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/console`);
    ws.binaryType = "arraybuffer";
    const encodeur = new TextEncoder();
    const c = ouverte = { term, ws, ctrl: false, message: "", muet: false };
    const taille = () => ({ colonnes: term.cols, lignes: term.rows });
    c.envoyer = (t) => {
      if (ws.readyState !== 1) return;
      if (c.ctrl && t.length === 1) { t = String.fromCharCode(t.toUpperCase().charCodeAt(0) & 31); basculerCtrl(false); }
      const o = encodeur.encode(t);
      for (let i = 0; i < o.length; i += 4096) ws.send(o.slice(i, i + 4096));     // un long collage, en morceaux
    };
    ws.onopen = () => ws.send(JSON.stringify({ ticket, ...taille() }));
    ws.onmessage = (e) => {
      if (typeof e.data !== "string") { term.write(new Uint8Array(e.data), () => { c.muet = false; }); return; }
      const d = JSON.parse(e.data);
      // À la reprise, l'ancien écran est réaffiché : xterm ne doit pas répondre une 2e fois aux questions qu'il contient.
      if (d.reprise) c.muet = true;
      if (d.fin) c.message = d.message;
    };
    ws.onclose = () => terminer(c, c.message || "Connexion coupée. Touche la machine pour reprendre où tu en étais.");
    term.onData((t) => { if (!c.muet) c.envoyer(t); });
    term.onResize(() => { if (ws.readyState === 1) ws.send(JSON.stringify(taille())); });
    addEventListener("resize", placer);
    if (vue) vue.addEventListener("resize", placer);
    c.ranger = () => { removeEventListener("resize", placer); if (vue) vue.removeEventListener("resize", placer); };
    term.focus();
  }

  function terminer(c, message) {
    if (ouverte !== c) return;
    ouverte = null;
    c.ranger();
    c.ws.close();
    c.term.dispose();
    basculerCtrl(false);
    $("#console").hidden = true;
    $("#liste").hidden = false;
    if (message) Encre.toast(message);
    charger();
  }

  function basculerCtrl(actif) {
    if (ouverte) ouverte.ctrl = actif;
    $('[data-touche="ctrl"]').setAttribute("aria-pressed", String(actif));
  }

  const TOUCHES = { esc: "\x1b", tab: "\t", haut: "A", bas: "B", droite: "C", gauche: "D" };
  // Garder le clavier du téléphone ouvert quand on touche une touche spéciale.
  $("#touches").addEventListener("pointerdown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  $("#touches").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-touche]");
    if (!b || !ouverte) return;
    const t = b.dataset.touche, c = ouverte;
    if (t === "ctrl") basculerCtrl(!c.ctrl);
    else if (t === "coller") {
      let texteColle;
      try { texteColle = await navigator.clipboard.readText(); } catch (x) { collerAMain(c); return; }
      if (texteColle) c.term.paste(texteColle);
    } else c.envoyer(t === "esc" || t === "tab" ? TOUCHES[t] : (c.term.modes.applicationCursorKeysMode ? "\x1bO" : "\x1b[") + TOUCHES[t]);
    c.term.focus();
  });
  /* Le navigateur refuse de lire le presse-papiers (iPhone, appli « Mes sites »…) : un champ où coller marche toujours. */
  function collerAMain(c) {
    const f = Encre.feuille({ titre: "Coller", surFermer: () => { if (ouverte === c) c.term.focus(); },
      html: `<form class="form"><label class="lbl" for="cs-colle">Appuie longuement ici, puis « Coller »</label>
        <textarea class="input cs-colle" id="cs-colle" rows="4" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false"></textarea>
        <button type="submit" class="btn pri w" style="margin-top: 10px">Mettre dans la console</button></form>` });
    $("form", f.el).addEventListener("submit", async (e) => {
      e.preventDefault();
      const t = $("#cs-colle", f.el).value;
      await f.fermer();
      if (t && ouverte === c) c.term.paste(t);
    });
    $("#cs-colle", f.el).focus();
  }

  $("#fermer").addEventListener("click", () => {
    if (!ouverte) return;
    if (ouverte.ws.readyState === 1) ouverte.ws.send(JSON.stringify({ fermer: true }));     // déconnecte vraiment la machine
    terminer(ouverte, "");
  });
  $("#copier").addEventListener("click", () => {
    if (!ouverte) return;
    const t = ouverte.term;
    // Rien de sélectionné (téléphone) : ce qui est à l'écran.
    let choix = t.getSelection();
    if (!choix) {
      const b = t.buffer.active, l = [];
      for (let i = 0; i < t.rows; i++) l.push(b.getLine(b.viewportY + i)?.translateToString(true) || "");
      choix = l.join("\n").trimEnd();
    }
    Encre.copier(choix);
  });

  /* ------------------------------------------------------------ Paramètres */
  const quand = (s) => (s ? new Date(s * 1000).toLocaleDateString("fr-FR", { day: "numeric", month: "long", timeZone: "Europe/Paris" }) : "");
  const appareil = () => (/iPhone/.test(navigator.userAgent) ? "iPhone" : /iPad/.test(navigator.userAgent) ? "iPad"
    : /Android/.test(navigator.userAgent) ? "Téléphone Android" : /Windows/.test(navigator.userAgent) ? "PC Windows" : /Mac/.test(navigator.userAgent) ? "Mac" : "Appareil");

  function montrerCodes(codes) {
    const f = Encre.feuille({ titre: "Tes codes de secours",
      html: `<div class="bandeau-c">${ic("alert", "s18")}<span>Note-les hors de Vaultwarden : ils ne seront plus affichés.</span></div>
        <div class="cs-codes">${codes.map((c) => `<span>${esc(c)}</span>`).join("")}</div>
        <button type="button" class="btn pri w" data-copie>${ic("copy", "s18")}Copier les codes</button>` });
    $("[data-copie]", f.el).addEventListener("click", () => Encre.copier(codes.join("\n")));
  }

  async function ajouter() {
    const ticket = await autoriser({ pour: "cles" }, "Ajouter une clé d'accès", "Continuer avec une clé déjà ajoutée");
    if (!ticket) return;
    const f = Encre.feuille({ titre: "Ajouter une clé d'accès",
      html: `<form class="form"><label class="lbl" for="cs-nom">Nom de cette clé</label><input class="input" id="cs-nom" maxlength="40" value="${esc(appareil())}">
        <button type="submit" class="btn pri w" style="margin-top: 10px">${ic("key", "s18")}Créer la clé</button></form>` });
    $("form", f.el).addEventListener("submit", (e) => {
      e.preventDefault();
      Encre.occupe($("form button", f.el), async () => {
        let codes;
        try { codes = await inscrire(ticket, $("#cs-nom", f.el).value); } catch (x) { Encre.toastErr(x); await f.fermer(); return; }
        await f.fermer();
        Encre.toast("Clé d'accès ajoutée.");
        await charger();
        if (codes.length) montrerCodes(codes);
      });
    });
  }

  async function reglages() {
    try { etat = await api("/api/etat"); } catch (e) { Encre.toastErr(e); return; }
    const f = Encre.feuille({ titre: "Paramètres", large: true, html: `<div class="cs-suite">
      <div class="sec-h"><span class="sec-t">Clés d'accès <button type="button" class="q" data-t="Clés d'accès" data-d="Ajoute une clé sur chaque appareil : Face ID sur le téléphone, Windows Hello sur le PC. Chacune ouvre les consoles à elle seule." aria-label="Aide">?</button></span>
        <button type="button" class="btn sm" data-ajouter>${ic("plus", "s16")}Ajouter</button></div>
      <div class="liste-r">${etat.cles.map((c) => `<div class="li"><span class="li-ic">${ic("key")}</span><span class="tx">${esc(c.nom)}<small>${c.derniere ? "utilisée le " + quand(c.derniere) : "ajoutée le " + quand(c.cree)}</small></span>
        <button type="button" class="btn sm dn" data-retirer="${esc(c.id)}">Retirer</button></div>`).join("") || '<div class="li"><span class="tx">Aucune clé</span></div>'}</div>
      ${etat.cles.length ? `<div class="liste-r"><div class="li"><span class="li-ic">${ic("shield")}</span><span class="tx">Codes de secours<small>${etat.secours} restant${etat.secours > 1 ? "s" : ""}</small></span>
        <button type="button" class="q" data-t="Codes de secours" data-d="Chaque code ouvre une machine une seule fois, si ta clé d'accès ne marche pas (Vaultwarden en panne, téléphone perdu). En créer de nouveaux annule les anciens." aria-label="Aide">?</button>
        <button type="button" class="btn sm" data-codes>Nouveaux codes</button></div></div>` : ""}
      <div class="sec-h"><span class="sec-t">Ajouter à l'écran d'accueil</span><button type="button" class="btn sm" data-installer hidden>${ic("download", "s16")}Installer</button></div>
      <div class="liste-r">
        <div class="li"><span class="tx">iPhone et iPad <button type="button" class="q" data-t="iPhone et iPad" data-d="1. Ouvre cette page dans Safari. 2. Touche Partager. 3. Touche « Sur l'écran d'accueil », puis Ajouter." aria-label="Comment faire">?</button></span></div>
        <div class="li"><span class="tx">Android <button type="button" class="q" data-t="Android" data-d="1. Ouvre cette page dans Chrome. 2. Touche le menu ⋮. 3. Touche « Installer l'application »." aria-label="Comment faire">?</button></span></div>
        <div class="li"><span class="tx">Ordinateur <button type="button" class="q" data-t="Ordinateur" data-d="Dans Chrome ou Edge, clique sur l'icône d'installation à droite de la barre d'adresse, puis Installer." aria-label="Comment faire">?</button></span></div>
      </div><p class="muted petit">Consoles ${esc(etat.version)}</p></div>` });
    const inst = $("[data-installer]", f.el);
    inst.hidden = !invite;
    inst.addEventListener("click", () => { if (invite) { invite.prompt(); invite = null; inst.hidden = true; } });
    f.el.addEventListener("click", async (e) => {
      if (e.target.closest("[data-ajouter]")) { e.stopPropagation(); await f.fermer(); ajouter(); return; }
      const r = e.target.closest("[data-retirer]");
      const codes = e.target.closest("[data-codes]");
      if (!r && !codes) return;
      await f.fermer();
      const ticket = await autoriser({ pour: "cles" }, r ? "Retirer cette clé d'accès" : "Créer de nouveaux codes", "Continuer");
      if (!ticket) return;
      try {
        if (r) { await api("/api/cles/retirer", { ticket, id: r.dataset.retirer }); Encre.toast("Clé d'accès retirée."); charger(); }
        else montrerCodes((await api("/api/secours", { ticket })).secours);
      } catch (x) { Encre.toastErr(x); }
    });
  }

  /* ------------------------------------------------------------ branchements */
  let invite = null;
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); invite = e; });
  $("#reglages").addEventListener("click", reglages);
  $("#machines").addEventListener("click", (e) => {
    const b = e.target.closest("[data-vmid]");
    if (b) ouvrir(machines.find((m) => m.vmid === Number(b.dataset.vmid)), true);
    else if (e.target.closest("[data-ajouter]")) ajouter();
    else if (e.target.closest("[data-recharger]")) charger();
  });
  addEventListener("beforeunload", (e) => { if (ouverte) e.preventDefault(); });
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

  // Depuis la fiche d'un site (…/#115) : la machine est déjà choisie, il reste à toucher « Entrer ».
  charger().then(() => {
    const m = machines.find((x) => `#${x.vmid}` === location.hash && x.allumee);
    if (location.hash) history.replaceState(null, "", location.pathname);
    if (m) ouvrir(m);
  });
})();
