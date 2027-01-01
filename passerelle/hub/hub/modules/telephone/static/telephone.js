/* Appli « Mes sites » (/telephone/) : écran d'accueil façon iPhone.
   - Les sites s'ouvrent DANS l'appli (un cadre par site) : une seule connexion pour tous.
   - Un site ouvert reste chargé : y revenir est immédiat.
   - Tout s'affiche sans faire défiler : la taille des icônes s'adapte au nombre de sites.
   - Réglages à elle seule (fond, ordre, dock…), gardés sur le téléphone ET sur le compte. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const h = document.documentElement;
  const MAX_OUVERTS = 6;          // au-delà, le site le plus ancien est refermé (mémoire du téléphone)
  const CLE_SITES = "tel-sites", CLE_REG = "tel-reglages", CLE_PHOTO = "tel-photo-envoyee", CLE_SANS = "tel-sans-commun";

  const FONDS = [
    ["nuit", "Nuit"], ["aurore", "Aurore"], ["crepuscule", "Crépuscule"], ["ocean", "Océan"],
    ["encre", "Encre"], ["creme", "Crème"],
  ];
  const TAILLES = { petites: 54, moyennes: 64, grandes: 76 };
  const DEFAUT = { fond: "nuit", photo: "", voile: 0.25, ordre: [], dock: null, caches: [], noms: true,
                   taille: "moyennes", avecDock: true, bulle: { cote: "d", y: 0.62 }, t: 0 };

  const lire = (cle, def) => { try { return JSON.parse(localStorage.getItem(cle)) ?? def; } catch (e) { return def; } };
  let sites = lire(CLE_SITES, []);
  let reg = { ...DEFAUT, ...lire(CLE_REG, {}) };
  let edition = false;
  const ouverts = new Map();     // id -> {cadre, lancement, vu}
  let actif = null;              // id du site affiché, ou null (écran d'accueil)

  const ic = (n, c = "") => `<svg class="i${c ? " " + c : ""}" aria-hidden="true"><use href="#i-${String(n).replace(/[^\w-]/g, "")}"/></svg>`;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const parId = (id) => sites.find((s) => s.id === id);
  const E = () => window.Encre || {};

  /* ---------------------------------------------------------------- réglages */
  let minuteur = null, renvoye = false;
  function sauver({ serveur = true } = {}) {
    reg.t = Date.now();
    try { localStorage.setItem(CLE_REG, JSON.stringify(reg)); } catch (e) {
      E().toastErr?.("Photo trop lourde pour ce téléphone.");
    }
    if (!serveur) return;
    clearTimeout(minuteur);
    minuteur = setTimeout(envoyer, 700);
  }
  /* Vers le compte. Refusé ou pas de réseau : rien n'est perdu, le téléphone garde ses réglages et les renvoie à la
     prochaine ouverture (voir charger). */
  function envoyer(entiere = false) {
    // La photo (jusqu'à 3 Mo) ne repart que si elle a changé : sinon on envoie seulement son empreinte, et le compte
    // garde la sienne. S'il ne l'a pas (409), on renvoie tout.
    const photo = reg.photo ? empreinte(reg.photo) : "", seule = !entiere && photo && lire(CLE_PHOTO, "") === photo;
    const corps = seule ? { ...reg, photo: null, photo_pareille: photo } : { ...reg, photo_empreinte: photo };
    return fetch("/api/telephone/reglages", { method: "PUT", credentials: "include",
      headers: { "Content-Type": "application/json", "X-Hub": "1" }, body: JSON.stringify(corps) })
      .then((r) => {
        if (r.status === 409 && seule) return envoyer(true);
        if (r.status === 413) E().toastErr?.("Cette photo est trop lourde : elle reste sur ce téléphone seulement.");
        if (r.ok) try { localStorage.setItem(CLE_PHOTO, JSON.stringify(photo)); } catch (e) { /* plein : on renverra tout */ }
      })
      .catch(() => {});
  }
  /* Une empreinte courte d'un long texte : sa longueur et un calcul simple (FNV-1a). */
  function empreinte(t) {
    let h = 0x811c9dc5;
    for (let i = 0; i < t.length; i++) h = Math.imul(h ^ t.charCodeAt(i), 0x01000193) >>> 0;
    return `${t.length}-${h.toString(16)}`;
  }

  function rangement() {
    // L'ordre choisi, puis les nouveaux sites à la fin ; le dock à part.
    const ids = sites.map((s) => s.id);
    if (!Array.isArray(reg.dock) && ids.length) reg.dock = ids.slice(0, 4);
    const dock = reg.avecDock && Array.isArray(reg.dock) ? reg.dock.filter((id) => ids.includes(id) && !reg.caches.includes(id)) : [];
    const ordre = reg.ordre.filter((id) => ids.includes(id));
    ids.forEach((id) => { if (!ordre.includes(id)) ordre.push(id); });
    const grille = ordre.filter((id) => !dock.includes(id) && !reg.caches.includes(id));
    return { grille, dock };
  }

  /* ---------------------------------------------------------------- dessin */
  function pic(s, classe = "") {
    // Logo dessiné par le hub (même style pour tous les sites, fond de l'accent) : il remplace tout le reste.
    if (s.logo) return `<span class="t-pic t-logo${classe ? " " + classe : ""}">${s.logo}</span>`;
    const img = s.image ? `<img src="${esc(s.image)}" alt="" loading="eager" onerror="this.remove()">` : "";
    return `<span class="t-pic${classe ? " " + classe : ""}" data-t="${esc(s.teinte)}">${ic(s.icone)}${img}</span>`;
  }
  function app(s, i = 0) {
    return `<button type="button" class="t-app${ouverts.has(s.id) ? " ouvert" : ""}" role="listitem" data-id="${esc(s.id)}" aria-label="${esc(s.nom)}" style="--i:${i}">
      <span class="t-moins" data-masquer aria-label="Masquer">${ic("minus")}</span>
      ${pic(s)}${s.panne ? '<span class="t-panne" title="En panne">!</span>' : ""}
      <span class="t-nom">${esc(s.nom)}</span></button>`;
  }

  function fond() {
    h.dataset.fond = reg.photo && reg.fond === "photo" ? "photo" : (reg.fond === "photo" ? "nuit" : reg.fond);
    const f = $("#fond");
    f.style.backgroundImage = h.dataset.fond === "photo" ? `url("${reg.photo}")` : "";
    f.style.setProperty("--t-voile", String(reg.voile ?? 0.25));
    teinterRacine();
  }

  function dessiner() {
    fond();
    const { grille, dock } = rangement();
    $("#grille").innerHTML = grille.map((id, i) => app(parId(id), i)).join("");
    $("#dock").innerHTML = dock.map((id, i) => app(parId(id), grille.length + i)).join("");
    $("#dock").hidden = !reg.avecDock;
    document.body.classList.toggle("sans-noms", !reg.noms);
    ajuster();
  }

  /* Tout doit tenir sans défiler : on cherche le nombre de colonnes qui donne les plus grandes icônes. */
  function ajuster() {
    const g = $("#grille"), b = document.body;
    const n = g.children.length;
    const dispoL = g.clientWidth, dispoH = g.clientHeight - 28;
    const max = TAILLES[reg.taille] || 64;
    const nom = reg.noms ? 22 : 4;
    let mieux = { s: 0, cols: 4 };
    const min = dispoL >= 560 ? 6 : 4;
    for (let cols = min; cols <= min + 6; cols++) {
      const rangs = Math.max(1, Math.ceil(n / cols));
      const s = Math.min(max, (dispoL / cols) * 0.74, (dispoH - (rangs - 1) * 10) / rangs - nom);
      if (s > mieux.s + 0.5) mieux = { s, cols };
    }
    const s = Math.max(30, Math.floor(mieux.s));
    const rangs = Math.max(1, Math.ceil(n / mieux.cols));
    const reste = dispoH - rangs * (s + nom);
    b.style.setProperty("--t-s", s + "px");
    b.style.setProperty("--t-cols", mieux.cols);
    b.style.setProperty("--t-ecart-y", Math.max(8, Math.min(30, reste / Math.max(1, rangs - 1))) + "px");
  }

  function dater() {
    const d = new Date();
    $("#heure").textContent = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Paris" });
    const j = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: "Europe/Paris" });
    $("#date").textContent = j.charAt(0).toUpperCase() + j.slice(1);
  }

  /* ---------------------------------------------------------------- ouvrir un site */
  function ouvrir(id, depuis) {
    const s = parId(id);
    if (!s) return;
    if (!s.cadre) { window.open(s.url, "_blank", "noopener"); return; }
    let o = ouverts.get(id);
    if (!o) {
      const cadre = document.createElement("iframe");
      cadre.className = "t-cadre";
      cadre.title = s.nom;
      cadre.allow = "clipboard-read; clipboard-write; fullscreen; camera; microphone; geolocation; publickey-credentials-get *; publickey-credentials-create *; gyroscope *; accelerometer *";
      cadre.src = s.url;
      const lancement = document.createElement("div");
      lancement.className = "t-lancement";
      lancement.innerHTML = `<span class="t-halo"></span>${pic(s)}`;
      // Long à répondre : le logo du site se dessine sans fin au lieu de rester figé.
      if (s.logo && window.Anim) setTimeout(() => {
        const zone = lancement.querySelector(".t-pic");
        if (zone && !lancement.classList.contains("fini")) { zone.classList.add("t-trace"); Anim.logo(zone, s.logo); }
      }, 900);
      o = { id, cadre, lancement, vu: Date.now() };
      if (sansCommun(id)) cadre.classList.add("marge");
      cadre.addEventListener("load", () => {
        lancement.classList.add("fini");
        // Chaque page chargée : on dit au site qu'il est dans l'appli. S'il répond (interface commune), il met
        // « Mes sites » et les options dans SA barre ; sinon (page de connexion, site sans interface), bouton rond.
        // L'adresse du cadre peut avoir changé (un lien vers un autre site) : on prend la vraie si on peut la lire,
        // et le site se signale de toute façon lui-même (« affiche », « pret »), voir ecouterSites.
        o.pages = (o.pages || 0) + 1;
        let origine = new URL(s.url).origin;
        try { origine = cadre.contentWindow.location.origin; } catch (e) { /* autre site : on garde celle du site */ }
        annoncer(o, origine);
      });
      // Au plus 2,5 s : mieux vaut voir le site se dessiner qu'attendre la dernière image (« load »).
      setTimeout(() => lancement.classList.add("fini"), 2500);
      $("#ecrans").append(cadre, lancement);
      ouverts.set(id, o);
      refermerLesVieux();
    }
    o.vu = Date.now();
    ouverts.forEach((x, k) => {
      x.cadre.classList.toggle("vu", k === id);
      x.lancement.style.display = k === id ? "" : "none";
    });
    actif = id;
    const ecrans = $("#ecrans");
    ecrans.classList.remove("ferme");
    $("#accueil").classList.add("recule");
    $("#fond").classList.add("repos");     // le fond ne bouge plus derrière un site (batterie)
    majBulle();
    const z = depuis && voile(s, depuis, true);
    if (z) z.fini.then(() => {
      const fin = z.el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, delay: o.lancement.classList.contains("fini") ? 0 : 250 });
      fin.onfinish = () => z.el.remove();
    });
    marquerOuverts();
  }
  /* L'icône grandit et devient le site, ou le site redevient son icône : un voile à la couleur de la page, avec le logo
     qui grandit avec lui (le site, lui, ne bouge pas : Safari dessine mal un cadre qui change de taille). */
  let dernierVoile = null;
  function voile(s, icone, ouvre) {
    const cible = icone.querySelector(".t-pic") || icone;
    if (!document.body.animate || !cible.getClientRects().length || (window.Anim ? Anim.reduit() : h.dataset.mouvement === "reduit")) return null;
    if (dernierVoile) dernierVoile.remove();
    const r = cible.getBoundingClientRect(), W = innerWidth, H = innerHeight;
    const el = dernierVoile = document.createElement("div");
    el.className = "t-zoom";
    el.innerHTML = pic(s);
    document.body.append(el);
    const petit = { clipPath: `inset(${r.top}px ${W - r.right}px ${H - r.bottom}px ${r.left}px round ${r.width * .225}px)` };
    const grand = { clipPath: "inset(0px 0px 0px 0px round 0px)" };
    const l = el.firstElementChild, q = l.getBoundingClientRect();
    const la = { transform: `translate(${r.left + r.width / 2 - q.left - q.width / 2}px, ${r.top + r.height / 2 - q.top - q.height / 2}px) scale(${r.width / q.width})` }, ici = { transform: "none" };
    const o = { duration: ouvre ? 460 : 380, easing: "cubic-bezier(.32, .72, 0, 1)", fill: "both" };
    l.animate(ouvre ? [la, ici] : [ici, la], o);
    return { el, fini: el.animate(ouvre ? [petit, grand] : [grand, petit], o).finished.catch(() => {}) };
  }

  function accueil() {
    if (actif === null) return;
    const ecrans = $("#ecrans");
    const fin = () => { if (actif === null) ecrans.classList.add("ferme"); };
    const s = parId(actif), icone = s && document.querySelector(`.t-app[data-id="${CSS.escape(s.id)}"]`);
    actif = null;
    $("#accueil").classList.remove("recule");
    $("#fond").classList.remove("repos");
    $("#bulle").hidden = true;
    menuLanguette(false);
    fin();
    const z = icone && voile(s, icone, false);
    if (z) z.fini.then(() => z.el.remove());
    marquerOuverts();
  }

  function fermer(id) {
    const o = ouverts.get(id);
    if (!o) return;
    o.cadre.remove(); o.lancement.remove();
    ouverts.delete(id);
    if (actif === id) { actif = "x"; accueil(); }
    marquerOuverts();
  }
  function refermerLesVieux() {
    while (ouverts.size > MAX_OUVERTS) {
      const [vieux] = [...ouverts.entries()].filter(([k]) => k !== actif).sort((a, b) => a[1].vu - b[1].vu)[0] || [];
      if (!vieux) break;
      fermer(vieux);
    }
  }
  function recharger(id) {
    const o = ouverts.get(id);
    if (!o) return;
    o.lancement.classList.remove("fini");
    o.cadre.src = parId(id).url;
  }
  /* Page précédente DANS le site : on le lui demande ; l'interface commune du hub (rendu.js, servie à
     tous les sites) recule d'une page. */
  function precedente(id) {
    const o = ouverts.get(id);
    if (!o) return;
    // Même adresse que l'appli (le hub) : on recule directement.
    try { o.cadre.contentWindow.history.back(); return; } catch (e) { /* autre site */ }
    if (o.barre === true) { o.cadre.contentWindow.postMessage({ passerelle: "retour" }, o.origine || new URL(parId(id).url).origin); return; }
    // Site sans l'interface commune (celui qui a la languette) : on ne peut pas lui parler, mais l'historique de
    // l'appli contient les pages de ses cadres. Seulement s'il a déjà changé de page.
    if ((o.pages || 0) > 1) { o.pages -= 2; history.back(); }
  }
  function marquerOuverts() {
    document.querySelectorAll(".t-app").forEach((a) => a.classList.toggle("ouvert", ouverts.has(a.dataset.id)));
  }

  /* ---------------------------------------------------------------- le bouton rond */
  /* La place de la barre d'état (en haut) et du bas de l'écran, en pixels : le site en a besoin, car dans un cadre
     l'iPhone ne la lui donne pas toujours. */
  function marges() {
    const t = document.createElement("div");
    t.style.cssText = "position:fixed;visibility:hidden;padding:env(safe-area-inset-top,0px) 0 env(safe-area-inset-bottom,0px)";
    document.body.append(t);
    const c = getComputedStyle(t);
    const m = { haut: Math.round(parseFloat(c.paddingTop) || 0), bas: Math.round(parseFloat(c.paddingBottom) || 0) };
    t.remove();
    return m;
  }
  /* « Tu es dans l'appli » : le site ajoute alors « Mes sites » et les options à sa barre, et répond « telephone-ok ». */
  function annoncer(o, origine) {
    o.origine = origine;
    if (o.barre !== true) o.barre = undefined;      // en attente de la réponse
    try { o.cadre.contentWindow.postMessage({ passerelle: "telephone", v: 1, ...marges() }, origine); } catch (e) { /* rien */ }
    clearTimeout(o.attente);
    o.attente = setTimeout(() => {
      if (o.barre !== true) { o.barre = false; sansCommun(o.id, true); }
      majBulle();
    }, 1500);
  }
  /* Les sites sans l'interface commune (gardés sur l'appareil) : leur cadre laisse la place de la barre d'état dès
     l'ouverture suivante, sans attendre de savoir. */
  function sansCommun(id, oui) {
    let l = [];
    try { l = JSON.parse(localStorage.getItem(CLE_SANS) || "[]"); } catch (e) { /* rien */ }
    if (oui === undefined) return l.includes(id);
    l = l.filter((x) => x !== id);
    if (oui) l.push(id);
    try { localStorage.setItem(CLE_SANS, JSON.stringify(l)); } catch (e) { /* rien */ }
    const o = ouverts.get(id);
    if (o) o.cadre.classList.toggle("marge", oui);
  }
  /* Une adresse du domaine (le hub ou un de ses sites) : la seule à qui on répond. */
  const duDomaine = (origine) => {
    try {
      const u = new URL(origine), ici = location.hostname;
      return u.origin === location.origin || (u.protocol === "https:" && (u.hostname === ici || u.hostname.endsWith("." + ici)));
    } catch (e) { return false; }
  };
  /* Il ne sert plus que pour un site qui n'a pas pris l'appli dans sa barre (pas de « telephone-ok »). */
  function majBulle() {
    const o = actif !== null ? ouverts.get(actif) : null;
    $("#bulle").hidden = !o || o.barre !== false;   // pas de réponse du site : le bouton rond revient
    if (!$("#bulle").hidden) placerBulle();
  }
  /* Les messages des sites ouverts : on ne croit que nos propres cadres. */
  function ecouterSites() {
    addEventListener("message", (e) => {
      const m = e.data;
      if (!m || typeof m !== "object" || typeof m.passerelle !== "string") return;
      let id = null;
      ouverts.forEach((x, k) => { if (x.cadre.contentWindow === e.source) id = k; });
      if (id === null) return;
      const o = ouverts.get(id), s = parId(id);
      switch (m.passerelle) {
        case "affiche":
        case "pret":
          // Le site est affiché (bien avant « load », qui attend la moindre image) : l'écran de lancement s'en
          // va tout de suite, et on lui redit qu'il est dans l'appli (sinon « Mes sites » et la flèche retour
          // manquaient une fois sur deux : message parti trop tôt, ou vers l'adresse d'un autre site).
          o.lancement.classList.add("fini");
          if (duDomaine(e.origin)) annoncer(o, e.origin);
          break;
        case "telephone-ok": o.barre = true; clearTimeout(o.attente); if (sansCommun(id)) sansCommun(id, false); if (id === actif) majBulle(); break;
        case "accueil": if (id === actif) accueil(); break;
        case "recharger": recharger(id); break;
        case "navigateur": {
          let u = s.url;
          try {
            const x = new URL(String(m.adresse || ""));
            const ici = location.hostname;
            if (x.protocol === "https:" && (x.hostname === ici || x.hostname.endsWith("." + ici))) u = x.href;
          } catch (err) { /* l'adresse du site */ }
          window.open(u, "_blank", "noopener");
          break;
        }
        case "fermer": fermer(id); break;
        default: break;
      }
    });
  }
  /* La languette collée au bord (Noë, 19/12/2026) : on la glisse vers le haut, le bas, ou de l'autre côté ;
     un appui ouvre son petit menu (Page précédente, Mes sites, Plus). */
  function placerBulle() {
    const b = $("#bulle"), p = reg.bulle || DEFAUT.bulle;
    const H = innerHeight, h = $("#languette").offsetHeight || 76;
    const y = Math.max(50, Math.min(H - h - 40, p.y * H));
    b.classList.toggle("d", p.cote !== "g");
    const w = b.offsetWidth || 22;
    poser(p.cote === "g" ? 0 : innerWidth - w, y);
  }
  /* Position par « transform » (pas top/left) : l'iPhone ne laisse plus de traces derrière elle. */
  function poser(x, y) {
    const b = $("#bulle");
    b.style.setProperty("--bx", `${Math.round(x)}px`);
    b.style.setProperty("--by", `${Math.round(y)}px`);
  }
  function menuLanguette(ouvrir) {
    const m = $("#languette-menu"), l = $("#languette");
    m.hidden = !ouvrir;
    l.setAttribute("aria-expanded", ouvrir ? "true" : "false");
    placerBulle();      // la largeur a changé : à droite, le menu doit rester dans l'écran
  }
  function brancherBulle() {
    const l = $("#languette");
    let x0 = 0, y0 = 0, bouge = false;
    l.addEventListener("pointerdown", (e) => {
      l.setPointerCapture(e.pointerId);
      x0 = e.clientX; y0 = e.clientY; bouge = false;
    });
    l.addEventListener("pointermove", (e) => {
      if (!l.hasPointerCapture(e.pointerId)) return;
      if (!bouge && Math.hypot(e.clientX - x0, e.clientY - y0) < 8) return;
      if (!bouge) menuLanguette(false);
      bouge = true;
      $("#bulle").classList.add("glisse");
      $("#bulle").classList.toggle("d", e.clientX > innerWidth / 2);
      poser(Math.max(0, Math.min(innerWidth - 26, e.clientX - 13)), e.clientY - 38);
    });
    const lacher = (e) => {
      $("#bulle").classList.remove("glisse");
      if (!bouge) return;
      reg.bulle = { cote: e.clientX < innerWidth / 2 ? "g" : "d", y: (e.clientY - 38) / innerHeight };
      placerBulle(); sauver();
    };
    l.addEventListener("pointerup", lacher);
    l.addEventListener("pointercancel", () => { $("#bulle").classList.remove("glisse"); placerBulle(); });
    // Ouvrir ou fermer au « click » (pas au lâcher), comme les icônes.
    l.addEventListener("click", () => { if (!bouge) menuLanguette($("#languette-menu").hidden); });
    $("#languette-menu").addEventListener("click", (e) => {
      const b = e.target.closest("[data-lang]");
      if (!b || actif === null) return;
      const k = b.dataset.lang;
      if (k === "menu") { menuSite(b); return; }
      menuLanguette(false);
      if (k === "precedente") precedente(actif);
      else accueil();
    });
    // Toucher ailleurs referme le menu (le site est dans un cadre : on le sait quand l'appli perd la main).
    document.addEventListener("pointerdown", (e) => { if (!e.target.closest("#bulle")) menuLanguette(false); });
    addEventListener("blur", () => menuLanguette(false));
  }
  function menuSite(depuis) {
    const s = parId(actif);
    if (!s || !E().menu) return;
    E().menu(depuis || $("#languette"), [
      { icone: "refresh", texte: `Recharger ${s.nom}`, action: () => { menuLanguette(false); recharger(s.id); } },
      { icone: "external", texte: "Ouvrir dans le navigateur", action: () => { menuLanguette(false); window.open(s.url, "_blank", "noopener"); } },
      null,
      { icone: "x", texte: `Fermer ${s.nom}`, danger: true, action: () => { menuLanguette(false); fermer(s.id); } },
    ], { titre: s.nom });
  }

  /* ---------------------------------------------------------------- déplacer les icônes */
  function entrerEdition() {
    if (edition) return;
    edition = true;
    document.body.classList.add("edition");
    $("#barre-edition").hidden = false;
    $("#dock").hidden = !reg.avecDock;
    E().vibrer?.();
    ajuster();
  }
  function sortirEdition() {
    edition = false;
    document.body.classList.remove("edition");
    $("#barre-edition").hidden = true;
    lireOrdre();
    dessiner();
  }
  function lireOrdre() {
    const grille = [...$("#grille").children].map((a) => a.dataset.id);
    const dock = [...$("#dock").children].map((a) => a.dataset.id);
    reg.ordre = [...grille, ...dock];
    if (reg.avecDock) reg.dock = dock;
    sauver();
  }

  function brancherIcones() {
    const zone = $("#accueil");
    let appui = null, long = false, depart = null, porte = null, fantome = null, dx = 0, dy = 0, aBouge = false;

    zone.addEventListener("contextmenu", (e) => { if (e.target.closest(".t-app")) e.preventDefault(); });
    zone.addEventListener("pointerdown", (e) => {
      const a = e.target.closest(".t-app");
      if (!a) return;
      depart = { x: e.clientX, y: e.clientY, a, id: e.pointerId };
      aBouge = false; long = false;
      if (!edition) appui = setTimeout(() => { appui = null; long = true; entrerEdition(); commencer(e, a); }, 480);
      else if (!e.target.closest("[data-masquer]")) commencer(e, a);
    });
    function commencer(e, a) {
      if (poserTout) poserTout();
      porte = a;
      const r = a.getBoundingClientRect();
      dx = depart.x - r.left; dy = depart.y - r.top;
      fantome = a.cloneNode(true);
      fantome.classList.add("t-fantome");
      fantome.style.width = r.width + "px";
      fantome.style.left = "0px"; fantome.style.top = "0px";
      fantome.style.transform = `translate3d(${r.left}px, ${r.top}px, 0) scale(1.12)`;
      document.body.append(fantome);
      a.classList.add("porte");
      try { zone.setPointerCapture(depart.id); } catch (err) { /* déjà relâché */ }
    }
    zone.addEventListener("pointermove", (e) => {
      if (!depart) return;
      const loin = Math.hypot(e.clientX - depart.x, e.clientY - depart.y) > 8;
      if (appui && loin) { clearTimeout(appui); appui = null; }
      if (!porte) return;
      if (loin) aBouge = true;
      fantome.style.transform = `translate3d(${e.clientX - dx}px, ${e.clientY - dy}px, 0) scale(1.12)`;
      const sous = document.elementFromPoint(e.clientX, e.clientY);
      const dock = $("#dock");
      dock.classList.toggle("cible", !!(sous && dock.contains(sous)));
      const cible = sous && sous.closest(".t-app:not(.porte)");
      if (cible && cible.parentElement) {
        const r = cible.getBoundingClientRect();
        const apres = e.clientX > r.left + r.width / 2;
        cible.parentElement.insertBefore(porte, apres ? cible.nextSibling : cible);
      } else if (sous && dock.contains(sous) && porte.parentElement !== dock && dock.children.length < 5) {
        dock.append(porte);
      } else if (sous && (sous === $("#grille")) && porte.parentElement === dock) {
        $("#grille").append(porte);
      }
    });
    /* Lâchée, l'icône vole jusqu'à sa place. Reprise pendant le vol, elle est déjà posée. */
    let poserTout = null;
    function poser(a, f) {
      if (!f) { a.classList.remove("porte"); return; }
      const r = a.getBoundingClientRect(), calme = window.Anim && Anim.reduit();
      const vol = f.animate([{ transform: f.style.transform }, { transform: `translate3d(${r.left}px, ${r.top}px, 0) scale(1)` }],
        { duration: calme ? 1 : 260, easing: "cubic-bezier(.32, .72, 0, 1)", fill: "forwards" });
      const fini = () => { if (poserTout === fini) poserTout = null; vol.cancel(); f.remove(); a.classList.remove("porte"); };
      poserTout = fini;
      vol.finished.then(fini, () => {});
    }
    const lacher = (e) => {
      clearTimeout(appui);
      const etait = depart;
      depart = null;
      if (porte) {
        $("#dock").classList.remove("cible");
        if ($("#dock").children.length > 5) $("#grille").prepend(porte);
        lireOrdre();
        ajuster();
        poser(porte, fantome);
        porte = null; fantome = null;
        if (aBouge) return;
      }
      if (!etait || e.type === "pointercancel") return;
      if (edition) {
        if (e.target.closest("[data-masquer]")) masquer(etait.a.dataset.id);
        return;
      }
      // On n'ouvre PAS ici : au « click » (plus bas). Sur l'iPhone, le « click » arrive juste après le
      // lâcher ; si le site était déjà ouvert sous le doigt, ce click tombait dedans (ex. icône à gauche du dock
      // → onglet « Mes sites » du site, même endroit → l'appli se refermait tout de suite).
    };
    zone.addEventListener("pointerup", lacher);
    zone.addEventListener("pointercancel", lacher);
    zone.addEventListener("click", (e) => {
      // Toucher le fond en mode « déplacer » : on a fini.
      if (edition) { if (e.target === $("#grille") || e.target === zone) sortirEdition(); return; }
      const a = e.target.closest(".t-app");
      if (a && !long && !aBouge) ouvrir(a.dataset.id, a.querySelector(".t-pic"));
    });
  }

  function masquer(id) {
    if (!reg.caches.includes(id)) reg.caches.push(id);
    sauver();
    document.querySelector(`.t-app[data-id="${CSS.escape(id)}"]`)?.remove();
    ajuster();
    const s = parId(id);
    E().toast?.(`${s ? s.nom : "Site"} masqué`, { annuler: () => { reg.caches = reg.caches.filter((x) => x !== id); sauver(); dessiner(); } });
  }

  function feuilleMasques() {
    const f = E().feuille({ titre: "Sites masqués", html: '<div id="t-masques"></div>' });
    const remplir = () => {
      const liste = reg.caches.map(parId).filter(Boolean);
      f.corps.querySelector("#t-masques").innerHTML = liste.length ? liste.map((s) =>
        `<div class="t-l"><span class="t-masque">${pic(s, "t-mini")}<b>${esc(s.nom)}</b></span>
          <button type="button" class="btn sm" data-montrer="${esc(s.id)}">${ic("plus", "s16")}Remettre</button></div>`).join("")
        : '<div class="t-vide">Aucun site masqué.</div>';
    };
    remplir();
    f.el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-montrer]");
      if (!b) return;
      reg.caches = reg.caches.filter((x) => x !== b.dataset.montrer);
      sauver(); dessiner(); remplir();
    });
  }

  /* ---------------------------------------------------------------- réglages de l'appli */
  let invite = null;   // Android et ordinateur : la vraie invitation à installer
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); invite = e; montrerInstaller(); });
  const installee = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  function montrerInstaller() { $("#installer").hidden = installee(); }

  function aideInstaller() {
    try { return JSON.parse($("#aide-installer").textContent); } catch (e) { return { t: "", d: "" }; }
  }

  function reglages() {
    const a = aideInstaller();
    const q = (t, d) => `<button type="button" class="q" data-t="${esc(t)}" data-d="${esc(d)}" aria-label="Aide">?</button>`;
    const fonds = FONDS.map(([v, t]) => `<button type="button" data-fond="${v}" class="${reg.fond === v ? "on" : ""}"><i class="t-ap-${v}"></i>${t}</button>`).join("")
      + `<button type="button" data-fond="photo" class="${reg.fond === "photo" ? "on" : ""}"><i class="${reg.photo ? "" : "t-plus"}" ${reg.photo ? `style="background-image:url('${reg.photo}')"` : ""}>${reg.photo ? "" : ic("plus")}</i>Ta photo</button>`;
    const f = E().feuille({ titre: "Réglages de l'appli", html: `
      <div class="t-sec"><div class="lbl-mono">Fond d'écran ${q("Fond d'écran", "Le fond de cette appli seulement. « Ta photo » : choisis une image du téléphone ; elle est un peu assombrie pour que les noms restent lisibles.")}</div>
        <div class="t-fonds" id="t-fonds">${fonds}</div>
        <input type="file" accept="image/*" id="t-photo" hidden></div>
      <div class="t-sec"><div class="lbl-mono">Icônes ${q("Icônes", "Tous tes sites tiennent toujours sur un seul écran : plus il y en a, plus les icônes se font petites. La taille choisie est la plus grande permise.")}</div>
        <div class="seg" id="t-taille" role="group" aria-label="Taille des icônes">
          <button type="button" data-v="petites">Petites</button><button type="button" data-v="moyennes">Moyennes</button><button type="button" data-v="grandes">Grandes</button></div>
        <label class="t-l"><b>Noms sous les icônes</b><input type="checkbox" class="sw" id="t-noms" ${reg.noms ? "checked" : ""}></label>
        <label class="t-l"><b>Dock en bas ${q("Dock", "La rangée du bas, comme sur l'iPhone. En mode « Déplacer », glisse une icône dedans ou dehors (5 au plus).")}</b><input type="checkbox" class="sw" id="t-dock" ${reg.avecDock ? "checked" : ""}></label>
        <div class="t-l"><b>Ranger les icônes ${q("Déplacer les icônes", "Les icônes tremblent : glisse-les où tu veux. Le « – » masque un site (« Sites masqués » pour le remettre). Touche OK quand c'est fini. Tu peux aussi appuyer longtemps sur une icône.")}</b>
          <button type="button" class="btn sm" id="t-deplacer">${ic("grip", "s16")}Déplacer</button></div>
        <div class="t-l"><b>Sites masqués</b><button type="button" class="btn sm" id="t-masques-btn">${reg.caches.length || "Aucun"}</button></div></div>
      <div class="t-sec"><div class="lbl-mono">Installer ${q(a.t, a.d)}</div>
        <div class="t-l"><b>Ajouter à l'écran d'accueil</b>${installee() ? '<span class="t-vide">Déjà installée</span>'
          : `<button type="button" class="btn sm pri" id="t-installer2">${ic("download", "s16")}Installer</button>`}</div></div>
      <div class="t-sec"><div class="t-l"><b>Remettre comme au début ${q("Remettre comme au début", "Fond, ordre des icônes, dock et sites masqués reviennent comme à la première ouverture. Tes sites ne changent pas.")}</b>
        <button type="button" class="btn sm dn" id="t-remettre">Remettre</button></div></div>
      <div class="t-version">Mes sites · hub ${esc(h.dataset.hubVersion || "")}</div>` });
    const c = f.el;
    const tailles = () => c.querySelectorAll("#t-taille button").forEach((b) => b.classList.toggle("on", b.dataset.v === reg.taille));
    tailles();
    c.addEventListener("click", (e) => {
      const fb = e.target.closest(".t-fonds [data-fond]");
      if (fb) {
        if (fb.dataset.fond === "photo" && !reg.photo) { c.querySelector("#t-photo").click(); return; }
        if (fb.dataset.fond === "photo" && reg.fond === "photo") { c.querySelector("#t-photo").click(); return; }
        reg.fond = fb.dataset.fond; sauver(); fond();
        c.querySelectorAll(".t-fonds [data-fond]").forEach((b) => b.classList.toggle("on", b === fb));
        return;
      }
      const tb = e.target.closest("#t-taille button");
      if (tb) { reg.taille = tb.dataset.v; sauver(); tailles(); ajuster(); return; }
      if (e.target.closest("#t-deplacer")) { f.fermer().then(entrerEdition); return; }
      if (e.target.closest("#t-masques-btn")) { f.fermer().then(feuilleMasques); return; }
      if (e.target.closest("#t-installer2")) { installer(); return; }
      if (e.target.closest("#t-remettre")) {
        E().confirmer("Le fond, l'ordre des icônes, le dock et les sites masqués reviennent comme à la première ouverture.",
          { titre: "Remettre comme au début ?", ok: "Remettre", danger: true }).then((oui) => {
          if (!oui) return;
          reg = { ...DEFAUT }; sauver(); dessiner(); f.fermer();
        });
      }
    });
    c.querySelector("#t-noms").addEventListener("change", (e) => { reg.noms = e.target.checked; sauver(); dessiner(); });
    c.querySelector("#t-dock").addEventListener("change", (e) => { reg.avecDock = e.target.checked; sauver(); dessiner(); });
    c.querySelector("#t-photo").addEventListener("change", async (e) => {
      const fichier = e.target.files && e.target.files[0];
      if (!fichier) return;
      try {
        reg.photo = await reduire(fichier);
        reg.fond = "photo"; sauver(); fond();
        f.fermer().then(reglages);
      } catch (err) { E().toastErr?.("Cette image ne s'ouvre pas."); }
    });
  }

  /* La photo est réduite sur le téléphone (côté le plus long : 1600 px) avant d'être gardée. */
  function reduire(fichier) {
    return new Promise((ok, ko) => {
      const img = new Image();
      img.onload = () => {
        const k = Math.min(1, 1600 / Math.max(img.width, img.height));
        const cv = document.createElement("canvas");
        cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        URL.revokeObjectURL(img.src);
        ok(cv.toDataURL("image/jpeg", 0.8));
      };
      img.onerror = ko;
      img.src = URL.createObjectURL(fichier);
    });
  }

  function installer() {
    if (invite) { invite.prompt(); invite.userChoice.finally(() => { invite = null; montrerInstaller(); }); return; }
    const a = aideInstaller();
    E().ouvrirBulle ? E().feuille({ titre: esc(a.t), html: `<p>${esc(a.d)}</p>` }) : alert(a.d);
  }

  /* ---------------------------------------------------------------- données du serveur */
  async function charger() {
    try {
      const r = await fetch(`/api/telephone/etat?t=${reg.t || 0}`, { credentials: "include", cache: "no-store" });
      if (!r.ok || r.redirected) throw new Error(String(r.status));
      const d = await r.json();
      sites = d.sites || [];
      localStorage.setItem(CLE_SITES, JSON.stringify(sites));
      if (d.reglages && (d.reglages.t || 0) > (reg.t || 0)) {
        reg = { ...DEFAUT, ...d.reglages };
        sauver({ serveur: false });
      } else if (reg.t && (d.garde || 0) < reg.t && !renvoye) {
        renvoye = true;       // une fois par ouverture : ce que le compte n'a pas encore
        envoyer();
      }
      $("#reconnexion").hidden = true;
      if (!edition) dessiner();
    } catch (e) {
      // Plus de connexion Authentik (ou pas de réseau) : l'écran reste là, avec le bouton pour se reconnecter.
      if (navigator.onLine) $("#reconnexion").hidden = false;
      if (!sites.length) dessiner();
    }
  }

  /* La bande que l'iPhone laisse parfois en bas (le temps que l'appli grandisse) prend la couleur de <html> :
     on lui donne la couleur de base du fond choisi, pour qu'elle ne se voie pas. */
  function teinterRacine() {
    const f = $("#fond");
    if (f) document.documentElement.style.backgroundColor = getComputedStyle(f).backgroundColor;
  }

  function demarrer() {
    // Ouverte DANS l'appli (ex. Passerelle → menu → Appli téléphone) : pas d'appli dans l'appli, on revient à l'accueil.
    if (window.self !== window.top) {
      try { window.parent.postMessage({ passerelle: "accueil" }, location.origin); } catch (e) { /* rien */ }
      document.body.innerHTML = "";
      return;
    }
    addEventListener("message", (e) => {
      if (e.origin === location.origin && e.data && e.data.passerelle === "accueil") accueil();
    });
    teinterRacine();
    document.body.classList.add("entree");
    setTimeout(() => document.body.classList.remove("entree"), 1400);
    dater();
    setInterval(dater, 15000);
    dessiner();
    brancherIcones();
    brancherBulle();
    ecouterSites();
    montrerInstaller();
    $("#ouvrir-reglages").addEventListener("click", reglages);
    $("#installer").addEventListener("click", installer);
    $("#fin-edition").addEventListener("click", sortirEdition);
    $("#voir-masques").addEventListener("click", feuilleMasques);
    addEventListener("resize", () => { ajuster(); if (actif) majBulle(); });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { dater(); charger(); } });
    charger();
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/telephone/sw.js", { scope: "/telephone/" }).catch(() => {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
