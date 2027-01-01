/* =========================================================================
   encre.js — les comportements du design « encre » (sans dépendance).

   Reprise de cinéthèque (v29), rendue indépendante du site :
   - Apparence : couleur d'accent + thème auto / clair / sombre, enregistrés
     sur l'appareil (et sur le compte si le site fournit Encre.apparence.sauver).
   - Confort (1.5) : taille du texte (4 crans), contraste renforcé, moins
     d'animations, partagés de la même façon que la couleur.
   - Navigation : onglet actif de la barre flottante et du menu de gauche,
     feuille « Plus », ombre de la barre du haut quand on défile.
   - Couches : le bouton retour du téléphone referme d'abord la feuille,
     le menu ou la fenêtre ouverte, au lieu de quitter le site.
   - Feuilles du bas (téléphone) / fenêtres centrées (ordinateur), menus,
     confirmations et questions intégrées : jamais d'alert(), confirm(),
     prompt() du navigateur.
   - Recherche rapide (Ctrl K, ⌘ K ou « / ») sur les raccourcis du site ; Ctrl , ouvre les Paramètres.
   - Messages avec « Annuler » pendant 5 s, bouton « occupé » (pas de
     double envoi), bulles « ? », copier, apparition en cascade, appui long.

   Tout passe par l'objet global Encre ; rien d'autre n'est ajouté à window.
   À charger avec <script defer src="encre.js"></script>. Mode d'emploi :
   LISEZMOI.md, section « Le comportement ».
   ========================================================================= */
(() => {
  "use strict";

  const Encre = (window.Encre = window.Encre || {});
  const h = document.documentElement;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const ecranOrdi = () => matchMedia("(min-width: 1000px)").matches;
  const ecranLarge = () => matchMedia("(min-width: 760px)").matches;
  const pointeurFin = () => matchMedia("(hover: hover) and (pointer: fine)").matches;
  const appareilClair = () => matchMedia("(prefers-color-scheme: light)").matches;

  /* Icône du jeu dessiné (icones.svg). Encre.sprite = "" si le fichier est
     collé dans la page, ou son adresse (data-encre-sprite sur <html>). */
  /* Le nom peut venir d'un site (contrat, menus) : lettres, chiffres et tirets seulement, jamais de code. */
  const ic = (nom, cls = "") =>
    `<svg class="i${cls ? " " + cls : ""}" aria-hidden="true"><use href="${Encre.sprite || ""}#i-${String(nom).replace(/[^\w-]/g, "")}"/></svg>`;

  const esc = (str) => String(str ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  function vibrer(ms = 8) {
    try { if (navigator.vibrate) navigator.vibrate(ms); } catch (_) { /* refusé */ }
  }

  /* ================================================================ apparence */
  const ACCENTS = ["or", "ambre", "corail", "rose", "lavande"];
  /* 1.4 : la menthe (un vert) est devenue le rose. Un ancien choix est converti. */
  const ANCIENS = { menthe: "rose" };
  const accentValide = (a) => (ACCENTS.includes(ANCIENS[a] || a) ? ANCIENS[a] || a : null);
  const THEMES = ["auto", "clair", "sombre"];
  const STYLES = ["encre"];   // le style « Verre » a été retiré en 1.2 : il n'en reste qu'un
  /* Confort (1.5) : taille du texte (4 crans), contraste, animations. Mêmes valeurs
     côté hub (modules/apparence). La première valeur de chaque liste est le défaut. */
  const CONFORT = {
    taille: ["normale", "grande", "plus-grande", "tres-grande"],
    contraste: ["normal", "renforce"],
    mouvement: ["normal", "reduit"],
  };
  const CHOIX = { accent: ACCENTS, theme: THEMES, ...CONFORT };
  const confortValide = (cle, v) => (CONFORT[cle].includes(v) ? v : null);
  const CLE = "encre-apparence";
  /* = --bg de chaque thème, pour la barre du téléphone (meta theme-color). */
  const FONDS = {
    encre: { sombre: "#0b0f17", clair: "#f5f3ee" },
  };

  /* Apparence partagée entre tous les sites d'un même domaine (1.4).
     data-encre-partage="super-nono.cc" sur <html> : le choix est aussi écrit
     dans un cookie posé sur tout le domaine, que chaque sous-domaine relit.
     Changer la couleur sur un site la change donc sur tous les autres. */
  function domainePartage() {
    const d = (h.dataset.encrePartage || "").trim().replace(/^\./, "").toLowerCase();
    const ici = location.hostname.toLowerCase();
    return d && (ici === d || ici.endsWith("." + d)) ? d : "";
  }
  function lireCookie() {
    const m = document.cookie.match(/(?:^|;\s*)encre-apparence=([^;]*)/);
    if (!m) return null;
    try { return JSON.parse(decodeURIComponent(m[1])) || null; } catch (_) { return null; }
  }
  function ecrireCookie(p) {
    const d = domainePartage();
    if (!d) return;
    const v = encodeURIComponent(JSON.stringify({ accent: p.accent, theme: p.theme, taille: p.taille,
      contraste: p.contraste, mouvement: p.mouvement, t: p.t || 0 }));
    document.cookie = `${CLE}=${v}; Domain=${d}; Path=/; Max-Age=63072000; SameSite=Lax`
      + (location.protocol === "https:" ? "; Secure" : "");
  }
  /* Le choix le plus récent entre cet appareil (localStorage) et le domaine (cookie). */
  function lireLocal() {
    let p = {};
    try { p = JSON.parse(localStorage.getItem(CLE) || "{}") || {}; } catch (_) { p = {}; }
    if (domainePartage()) {
      const c = lireCookie();
      if (c && (c.t || 0) >= (p.t || 0)) p = { ...p, ...c };
    }
    if (p.accent) p.accent = accentValide(p.accent) || undefined;
    return p;
  }
  function ecrireLocal(p) {
    try { localStorage.setItem(CLE, JSON.stringify(p)); } catch (_) { /* privé, quota */ }
    ecrireCookie(p);
  }

  const Apparence = {
    ACCENTS, THEMES, STYLES, CONFORT, CHOIX,
    /* Accent par défaut du site : data-accent-defaut sur <html> (lavande sinon). */
    defaut: { accent: ACCENTS.includes(h.dataset.accentDefaut) ? h.dataset.accentDefaut : "lavande", theme: "auto",
      style: STYLES.includes(h.dataset.styleDefaut) ? h.dataset.styleDefaut : "encre",
      taille: "normale", contraste: "normal", mouvement: "normal" },
    prefs: null,
    /* Optionnel : async (prefs, changement) => { … } pour enregistrer sur le
       compte (côté serveur). Une erreur annule le changement et l'affiche. */
    sauver: null,

    /* Ce que la page a posé sur <html> (le serveur, ou le petit script de
       <head> qui relit l'appareil), sinon ce que l'appareil a gardé. */
    lire() {
      const local = lireLocal();
      const serveur = "encrePrefs" in h.dataset;   // data-encre-prefs : le serveur décide
      const accent = accentValide(h.dataset.accent)
        || (!serveur && accentValide(local.accent)) || this.defaut.accent;
      let theme = "encreAuto" in h.dataset ? "auto"
        : h.dataset.theme === "dark" ? "sombre" : h.dataset.theme === "light" ? "clair" : null;
      if (!theme) theme = !serveur && THEMES.includes(local.theme) ? local.theme : this.defaut.theme;
      const style = STYLES.includes(h.dataset.style) ? h.dataset.style
        : (!serveur && STYLES.includes(local.style) ? local.style : this.defaut.style);
      const confort = {};
      Object.keys(CONFORT).forEach((cle) => {
        confort[cle] = confortValide(cle, h.dataset[cle])
          || (!serveur && confortValide(cle, local[cle])) || this.defaut[cle];
      });
      return { accent, theme, style, ...confort, t: serveur ? 0 : local.t || 0 };
    },

    appliquer(p = this.prefs) {
      h.dataset.accent = p.accent;
      // Confort : aucun attribut sur <html> pour la valeur par défaut.
      Object.keys(CONFORT).forEach((cle) => {
        if (p[cle] && p[cle] !== CONFORT[cle][0]) h.dataset[cle] = p[cle];
        else h.removeAttribute("data-" + cle);
      });
      /* Un seul style depuis la 1.2 : on efface un ancien « verre » gardé sur l'appareil. */
      p.style = "encre";
      h.removeAttribute("data-style");
      /* Automatique : data-theme suit quand même l'appareil (avec data-encre-auto),
         pour que des jetons sans requête média (tokens.css compilé) suivent aussi. */
      if (p.theme === "auto") {
        h.dataset.theme = appareilClair() ? "light" : "dark";
        h.dataset.encreAuto = "";
      } else {
        h.dataset.theme = p.theme === "clair" ? "light" : "dark";
        delete h.dataset.encreAuto;
      }
      // Couleur de la barre du téléphone : le fond du thème affiché.
      $$('meta[name="theme-color"]').forEach((m) => m.remove());
      const meta = (content, media) => {
        const m = document.createElement("meta");
        m.name = "theme-color";
        m.content = content;
        if (media) m.media = media;
        document.head.append(m);
      };
      const FOND = FONDS[p.style] || FONDS.encre;
      if (p.theme === "auto") {
        meta(FOND.sombre, "(prefers-color-scheme: dark)");
        meta(FOND.clair, "(prefers-color-scheme: light)");
      } else meta(FOND[p.theme]);
      this.marquer();
    },

    /* Change l'accent et/ou le thème :
       Encre.apparence.choisir({ accent: "or" }), choisir({ theme: "sombre" }). */
    async choisir(changement, { message = "Enregistré" } = {}) {
      const avant = { ...this.prefs };
      this.prefs = { ...this.prefs, ...changement, t: Date.now() };
      this.appliquer();
      ecrireLocal(this.prefs);
      try {
        if (typeof this.sauver === "function") await this.sauver({ ...this.prefs }, changement);
        if (message) toast(message);
        document.dispatchEvent(new CustomEvent("encre:apparence", { detail: { ...this.prefs } }));
      } catch (e) {
        this.prefs = avant;
        this.appliquer();
        ecrireLocal(avant);
        toastErr(e);
      }
    },

    /* Applique un choix venu d'ailleurs (compte gardé par le hub, autre site)
       sans le renvoyer : p = { accent, theme, t }. */
    recevoir(p) {
      if (!p) return false;
      const accent = accentValide(p.accent) || this.prefs.accent;
      const theme = THEMES.includes(p.theme) ? p.theme : this.prefs.theme;
      const confort = {};
      Object.keys(CONFORT).forEach((cle) => { confort[cle] = confortValide(cle, p[cle]) || this.prefs[cle]; });
      if (accent === this.prefs.accent && theme === this.prefs.theme
        && Object.keys(CONFORT).every((cle) => confort[cle] === this.prefs[cle])) {
        this.prefs.t = Math.max(this.prefs.t || 0, p.t || 0);
        ecrireLocal(this.prefs);
        return false;
      }
      this.prefs = { ...this.prefs, accent, theme, ...confort, t: p.t || Date.now() };
      this.appliquer();
      ecrireLocal(this.prefs);
      document.dispatchEvent(new CustomEvent("encre:apparence", { detail: { ...this.prefs } }));
      return true;
    },

    /* Allume la bonne pastille ([data-encre-accent]), le bon segment
       ([data-encre-theme]) et la bonne carte de style ([data-encre-style]). */
    marquer(racine = document) {
      if (!this.prefs) return;
      $$("[data-encre-accent] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.accent;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", on ? "true" : "false");
        b.tabIndex = on ? 0 : -1;
      });
      $$("[data-encre-theme] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.theme;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      $$("[data-encre-style] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.style;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", on ? "true" : "false");
      });
      $$("[data-encre-taille] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.taille;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      // Interrupteurs : <input type="checkbox" data-encre-interrupteur="contraste" data-oui="renforce">
      $$("[data-encre-interrupteur]", racine).forEach((c) => {
        c.checked = this.prefs[c.dataset.encreInterrupteur] === c.dataset.oui;
      });
    },

    brancher() {
      // Apparence partagée : en revenant sur l'onglet, reprendre un choix fait
      // entre-temps sur un autre site du domaine.
      const reprendre = () => {
        if (document.visibilityState !== "visible" || !domainePartage() || "encrePrefs" in h.dataset) return;
        const c = lireCookie();
        if (c && (c.t || 0) > (this.prefs.t || 0)) this.recevoir(c);
      };
      document.addEventListener("visibilitychange", reprendre);
      window.addEventListener("pageshow", reprendre);
      // Automatique : suit l'appareil s'il change pendant la visite (le soir…).
      try {
        matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
          if (this.prefs && this.prefs.theme === "auto") this.appliquer();
        });
      } catch (_) { /* très vieux navigateur : au prochain chargement */ }
      document.addEventListener("click", (e) => {
        const b = e.target.closest("[data-encre-accent] [data-v], [data-encre-theme] [data-v], [data-encre-style] [data-v], [data-encre-taille] [data-v]");
        if (!b) return;
        const cle = b.closest("[data-encre-accent]") ? "accent" : b.closest("[data-encre-style]") ? "style"
          : b.closest("[data-encre-taille]") ? "taille" : "theme";
        if (b.dataset.v !== this.prefs[cle]) this.choisir({ [cle]: b.dataset.v });
      });
      document.addEventListener("change", (e) => {
        const c = e.target.closest && e.target.closest("[data-encre-interrupteur]");
        if (!c || !CONFORT[c.dataset.encreInterrupteur]) return;
        const cle = c.dataset.encreInterrupteur;
        this.choisir({ [cle]: c.checked ? c.dataset.oui : (c.dataset.non || CONFORT[cle][0]) });
      });
      // Flèches du clavier dans les pastilles d'accent (groupe radio).
      document.addEventListener("keydown", (e) => {
        const groupe = e.target.closest && e.target.closest("[data-encre-accent]");
        if (!groupe || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
        e.preventDefault();
        const bts = $$("[data-v]", groupe);
        const i = bts.findIndex((b) => b.dataset.v === this.prefs.accent);
        const j = (i + (e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1) + bts.length) % bts.length;
        bts[j].focus();
        bts[j].click();
      });
    },
  };

  /* ==================================== couches et bouton retour du téléphone */
  /* Chaque feuille, menu ou fenêtre ouverte ajoute une entrée à l'historique :
     le bouton retour du téléphone la referme au lieu de quitter le site.
     Fermer depuis l'écran (croix, voile, Échap) recule d'autant.
     data-encre-sans-retour sur <html> : pas d'historique (site qui a déjà
     son propre routeur, Next.js par exemple) ; les couches se ferment sur place. */
  const Couches = {
    pile: [],
    actif: false,
    compte: 0,              // combien ont été ouvertes depuis le début
    _attente: [],
    _differes: [],
    apresPop: null,

    init() {
      if (this.actif || "encreSansRetour" in h.dataset) return;
      this.actif = true;
      const st = history.state && typeof history.state === "object" ? history.state : {};
      history.replaceState({ ...st, n: 0 }, "", location.href);
      addEventListener("popstate", (e) => this._pop(e));
    },
    get ouvertes() { return this.pile.length; },
    _niveau() { return (history.state && history.state.n) || 0; },

    /* vue : sous-page qui ne bloque pas le défilement et ne cache pas la barre. */
    /* croixSeule : fenêtre qui ne se ferme que par sa croix, ses boutons ou le
       bouton retour du téléphone, jamais par Échap ni un clic à côté (règle de Noë). */
    ouvrir(fermer, { url = null, el = null, vue = false, croixSeule = false } = {}) {
      const c = { n: null, fermer, url, el, vue, croixSeule, annule: false };
      this.pile.push(c);
      this.compte += 1;
      if (!vue) $$("#toasts .toast:not(.err)").forEach((t) => {      // un « Annulé » encore là ne couvre pas la question
        if (t.querySelector("button")) return;
        t.classList.add("sort");
        setTimeout(() => t.remove(), 220);
      });
      if (this.actif) {
        const pousser = () => {
          if (c.annule) return;
          c.n = this._niveau() + 1;
          history.pushState({ n: c.n }, "", c.url || location.href);
        };
        if (this._attente.length) this._differes.push(pousser); else pousser();
      }
      this._maj();
      return c;
    },

    /* Ferme une couche (et celles au-dessus) ; se résout une fois fermée. */
    fermer(c = this.pile[this.pile.length - 1]) {
      if (!c || !this.pile.includes(c)) return Promise.resolve();
      if (this._attente.length) {
        return new Promise((res) => this._differes.push(() => this.fermer(c).then(res)));
      }
      if (c.n === null) {
        c.annule = true;
        this._retirer(this.pile.indexOf(c));
        return Promise.resolve();
      }
      const pas = this._niveau() - c.n + 1;
      if (pas <= 0) {
        this._retirer(this.pile.indexOf(c));
        return Promise.resolve();
      }
      return new Promise((res) => { this._attente.push(res); history.go(-pas); });
    },
    fermerTout() { return this.pile.length ? this.fermer(this.pile[0]) : Promise.resolve(); },

    _retirer(i) {
      const parties = this.pile.splice(i);
      for (let k = parties.length - 1; k >= 0; k--) parties[k].fermer();
      this._maj();
    },
    _pop(e) {
      const n = (e.state && e.state.n) || 0;
      for (let i = this.pile.length - 1; i >= 0; i--) {
        const c = this.pile[i];
        if (c.n !== null && c.n > n) { this.pile.splice(i, 1); c.fermer(); }
      }
      this._maj();
      this._attente.splice(0).forEach((r) => r());
      this._differes.splice(0).forEach((f) => f());
      if (this.apresPop) this.apresPop(e);
    },
    _maj() {
      const ouvert = this.pile.some((c) => !c.vue);
      document.body.classList.toggle("overlay-ouvert", ouvert);
      document.body.classList.toggle("verrou", ouvert);
    },
  };

  /* ========================================== feuilles du bas, fenêtres */
  /* Sur téléphone, une feuille qui monte du bas ; à partir de 760 px, une
     fenêtre centrée. titre est du HTML : échappe-le (Encre.esc) s'il vient
     d'une saisie. Renvoie {el, corps, fermer()}.
     Règle de Noë (charte A7) : elle ne se ferme que par sa croix, ses boutons,
     en la tirant vers le bas par sa poignée, ou par le bouton retour du
     téléphone ; jamais par un clic à côté ni par Échap. */
  function feuille({ titre = "", html = "", large = false, classe = "", surFermer = null } = {}) {
    const voile = document.createElement("div");
    voile.className = "voile";
    const el = document.createElement("div");
    el.className = "feuille" + (large ? " large" : "") + (classe ? " " + classe : "");
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.tabIndex = -1;
    el.innerHTML = `<div class="grab" aria-hidden="true"></div><div class="feuille-t"><span class="tt">${titre}</span><span class="esp"></span>
        <button type="button" class="ib" data-fermer aria-label="Fermer">${ic("x")}</button></div>
      <div class="feuille-c">${html}</div>`;
    if (titre) el.setAttribute("aria-label", el.querySelector(".tt").textContent);
    const avant = document.activeElement;
    document.body.append(voile, el);
    let ferme = false;
    const retirer = () => {
      if (ferme) return;
      ferme = true;
      const partie = el.classList.contains("partie");           // déjà sortie de l'écran avec le doigt
      if (partie) { voile.remove(); el.remove(); }
      voile.style.cssText = el.style.transition = el.style.transform = "";
      voile.classList.add("sort");
      el.style.animation = "";
      el.classList.add("sort");
      setTimeout(() => { voile.remove(); el.remove(); }, 230);
      if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
      if (surFermer) surFermer();
    };
    const couche = Couches.ouvrir(retirer, { el, croixSeule: true });
    const f = {
      el, corps: el.querySelector(".feuille-c"),
      fermer: () => (ferme ? Promise.resolve() : Couches.fermer(couche)),
      get ferme() { return ferme; },
    };
    el.addEventListener("click", (e) => { if (e.target.closest("[data-fermer]")) f.fermer(); });
    glisserPourFermer(el, voile, () => f.fermer());
    garderLeFocus(el);
    setTimeout(() => {
      const cible = el.querySelector("[autofocus]") || (ecranLarge() ? el.querySelector("input:not([type=checkbox]), textarea") : null);
      (cible || el).focus({ preventScroll: true });
    }, 60);
    return f;
  }

  /* Au clavier, Tab tourne dans la fenêtre ouverte : on ne se retrouve plus sur la page cachée derrière. */
  function garderLeFocus(el) {
    el.addEventListener("keydown", (e) => {
      if (e.key !== "Tab" || e.ctrlKey || e.altKey || e.metaKey) return;
      const l = $$('a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"])', el)
        .filter((x) => !x.disabled && x.tabIndex >= 0 && x.getClientRects().length);
      if (!l.length) { e.preventDefault(); return; }
      const a = document.activeElement, premier = l[0], dernier = l[l.length - 1];
      if (e.shiftKey && (a === premier || a === el)) { e.preventDefault(); dernier.focus(); }
      else if (!e.shiftKey && a === dernier) { e.preventDefault(); premier.focus(); }
    });
  }

  /* Tirer la feuille vers le bas la referme : par sa poignée, son titre, ou son contenu quand il est tout en haut.
     Elle suit le doigt, résiste vers le haut, revient comme un ressort. Lâchée assez bas, ou lancée vers le bas, elle
     part à la vitesse du doigt ; relancée vers le haut, elle reste. On peut la rattraper pendant qu'elle part (1.8). */
  const RESISTE = "input, textarea, select, [contenteditable], [data-sans-glisse]";     // ces éléments gardent le doigt
  function glisserPourFermer(el, voile, fermer) {
    let g = null, depart = 0;
    const ouEst = () => { const m = new DOMMatrixReadOnly(getComputedStyle(el).transform); return m.m42 || 0; };
    const poser = (y) => {
      el.style.transform = `translateY(${y}px)`;
      voile.style.opacity = String(Math.max(0, Math.min(1, 1 - y / el.offsetHeight)));
    };
    const prendre = (y, t) => {
      const la = ouEst();                          // là où elle est vraiment à l'écran, même en plein mouvement
      clearTimeout(depart);
      depart = 0;
      for (const x of [el, voile]) { x.style.animation = "none"; x.style.transition = "none"; }
      g = { base: y - la, dy: la, y, t, v: 0 };
      poser(la);
    };
    const suivre = (y, t) => {
      const d = y - g.base;
      if (y !== g.y) { g.v = (y - g.y) / Math.max(t - g.t, 8); g.y = y; g.t = t; }
      g.dy = d > 0 ? d : -Math.sqrt(-d) * 2;
      poser(g.dy);
    };
    const lacher = (t, annule) => {
      const { dy } = g, h = el.offsetHeight, v = annule || t - g.t > 50 ? 0 : g.v;      // le doigt s'est arrêté : pas de vitesse
      g = null;
      if (!annule && v > -0.2 && dy > 0 && (dy > Math.min(h * 0.4, 220) || v > 0.5)) {
        const ms = Math.round(Math.max(140, Math.min(360, (2.25 * (h - dy)) / Math.max(v, 0.1))));
        el.style.transition = `transform ${ms}ms cubic-bezier(.32, .72, 0, 1)`;
        voile.style.transition = `opacity ${ms}ms linear`;
        el.style.transform = `translateY(${h + 20}px)`;
        voile.style.opacity = "0";
        depart = setTimeout(() => { el.classList.add("partie"); fermer(); }, ms);
        return;
      }
      el.style.transition = "transform .5s var(--an-ressort, var(--ease))";
      voile.style.transition = "opacity .25s";
      el.style.transform = "";
      voile.style.opacity = "";
    };
    const poignee = (e) => e.target.closest(".grab, .feuille-t") && !e.target.closest("button");

    // Souris, stylet : par la poignée ou le titre.
    el.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "touch" || e.button || ecranLarge() || !poignee(e)) return;
      el.setPointerCapture(e.pointerId);
      prendre(e.clientY, e.timeStamp);
    });
    el.addEventListener("pointermove", (e) => { if (g && e.pointerType !== "touch") suivre(e.clientY, e.timeStamp); });
    for (const n of ["pointerup", "pointercancel"]) {
      el.addEventListener(n, (e) => { if (g && e.pointerType !== "touch") lacher(e.timeStamp, n === "pointercancel"); });
    }

    // Doigt : de partout. Le premier mouvement décide entre tirer la feuille et faire défiler son contenu.
    let doigt = null;
    const enHaut = (x) => { for (; x && x !== el.parentElement; x = x.parentElement) if (x.scrollTop > 0) return false; return true; };
    el.addEventListener("touchstart", (e) => {
      if (e.touches.length > 1) { if (g) lacher(e.timeStamp, true); doigt = null; return; }
      const p = e.touches[0];
      doigt = null;
      if (ecranLarge()) return;
      if (poignee(e) || depart) { prendre(p.clientY, e.timeStamp); doigt = { pris: true }; return; }
      if (e.target.closest(RESISTE) || !enHaut(e.target)) return;
      doigt = { x: p.clientX, y: p.clientY };
    }, { passive: true });
    el.addEventListener("touchmove", (e) => {
      if (!doigt) return;
      const p = e.touches[0];
      if (!doigt.pris) {
        const dx = p.clientX - doigt.x, dy = p.clientY - doigt.y;
        if (Math.abs(dx) < 4 && Math.abs(dy) < 4) return;
        if (dy <= Math.abs(dx) || !e.cancelable) { doigt = null; return; }       // il fait défiler, ou va de côté
        doigt.pris = true;
        prendre(p.clientY, e.timeStamp);
      }
      if (e.cancelable) e.preventDefault();
      suivre(p.clientY, e.timeStamp);
    }, { passive: false });
    for (const n of ["touchend", "touchcancel"]) {
      el.addEventListener(n, (e) => {
        if (doigt && doigt.pris && g) { if (n === "touchend" && g.dy > 4 && e.cancelable) e.preventDefault(); lacher(e.timeStamp, n === "touchcancel"); }
        doigt = null;
      });
    }
  }

  /* L'interrupteur se glisse du doigt (1.8) : le bouton suit, et au lâcher il va du côté le plus proche, ou de celui où
     on le lance. Un simple toucher le change comme avant. */
  function glisserInterrupteurs() {
    let g = null, avale = null;
    const COURSE = 12;                              // tenu, le bouton fait 32 de large : de 3 à 15 px
    const place = (x) => Math.max(0, Math.min(COURSE, x));
    const finir = (annule, t) => {
      const { el, x, v } = g, vite = t - g.t > 50 ? 0 : v, tire = g.tire;
      g = null;
      if (!tire) return;
      el.classList.remove("tire", "tire-on");
      el.style.removeProperty("--sw-x");
      if (annule) return;
      avale = el;                                   // le « clic » qui suit le lâcher ne le rebascule pas
      setTimeout(() => { if (avale === el) avale = null; }, 350);
      const on = Math.abs(vite) > 0.3 ? vite > 0 : x > COURSE / 2;
      if (on === el.checked) return;
      el.checked = on;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    };
    document.addEventListener("pointerdown", (e) => {
      avale = null;
      const el = e.target.closest && e.target.closest("input.sw");
      if (!el || el.disabled || e.button) return;
      g = { el, id: e.pointerId, x0: e.clientX, base: el.checked ? COURSE : 0, x: el.checked ? COURSE : 0, v: 0, t: e.timeStamp, cx: e.clientX, tire: false };
    });
    document.addEventListener("pointermove", (e) => {
      if (!g || e.pointerId !== g.id) return;
      if (!g.tire) {
        if (Math.abs(e.clientX - g.x0) < 4) return;
        g.tire = true;
        g.x0 = e.clientX;
        g.el.classList.add("tire");
        try { g.el.setPointerCapture(g.id); } catch (x) { /* déjà lâché */ }
      }
      if (e.clientX !== g.cx) { g.v = (e.clientX - g.cx) / Math.max(e.timeStamp - g.t, 8); g.cx = e.clientX; g.t = e.timeStamp; }
      g.x = place(g.base + e.clientX - g.x0);
      g.el.style.setProperty("--sw-x", `${3 + g.x}px`);
      g.el.classList.toggle("tire-on", g.x > COURSE / 2);
    });
    document.addEventListener("pointerup", (e) => { if (g && e.pointerId === g.id) finir(false, e.timeStamp); });
    document.addEventListener("pointercancel", (e) => { if (g && e.pointerId === g.id) finir(true, e.timeStamp); });
    document.addEventListener("click", (e) => {
      if (!avale || !(e.target === avale || e.target.contains(avale))) return;
      avale = null;
      e.preventDefault();
      e.stopPropagation();
    }, true);
  }

  /* Confirmation intégrée : jamais de confirm() du navigateur (il grise
     l'écran des apps installées sur iPhone). Se résout à true / false. */
  function confirmer(message, { ok = "Confirmer", danger = false, titre = "", detail = "" } = {}) {
    return new Promise((resolve) => {
      let rep = false;
      const f = feuille({
        titre: titre ? esc(titre) : "",
        html: `<div class="conf"><p class="msg"></p>${detail ? `<p class="muted petit det"></p>` : ""}
          <div class="bts"><button type="button" class="btn" data-non>Annuler</button>
          <button type="button" class="btn ${danger ? "dn plein" : "pri"}" data-oui></button></div></div>`,
        surFermer: () => resolve(rep),
      });
      f.el.querySelector(".msg").textContent = message;
      if (detail) f.el.querySelector(".det").textContent = detail;
      f.el.querySelector("[data-oui]").textContent = ok;
      f.el.addEventListener("click", (e) => {
        if (e.target.closest("[data-oui]")) { rep = true; f.fermer(); }
        else if (e.target.closest("[data-non]")) f.fermer();
      });
    });
  }

  /* Remplace prompt() : un champ dans une feuille. Se résout au texte, ou null. */
  function demander(titre, { label = "", valeur = "", placeholder = "", ok = "Valider" } = {}) {
    return new Promise((resolve) => {
      let rep = null;
      const f = feuille({
        titre: esc(titre),
        html: `<form class="form"><label class="lbl" for="encre-champ"></label>
          <input class="input" id="encre-champ" autocomplete="off" autofocus>
          <div class="conf"><div class="bts"><button type="button" class="btn" data-non>Annuler</button>
          <button type="submit" class="btn pri" data-oui></button></div></div></form>`,
        surFermer: () => resolve(rep),
      });
      const champ = f.el.querySelector("#encre-champ");
      f.el.querySelector(".lbl").textContent = label;
      if (!label) f.el.querySelector(".lbl").remove();
      champ.value = valeur;
      champ.placeholder = placeholder;
      f.el.querySelector("[data-oui]").textContent = ok;
      f.el.querySelector("form").addEventListener("submit", (e) => {
        e.preventDefault();
        const v = champ.value.trim();
        if (!v) { champ.focus(); return; }
        rep = v;
        f.fermer();
      });
      f.el.querySelector("[data-non]").addEventListener("click", () => f.fermer());
    });
  }

  /* Menu d'actions : menu flottant à côté du bouton sur ordinateur (souris),
     feuille du bas sur téléphone. elements = [{icone, texte, touche, danger,
     action}] ; null = séparateur. */
  let popOuverte = null;
  function menu(ancre, elements, { titre = "" } = {}) {
    if (popOuverte) popOuverte.fermer();
    const items = elements.filter(Boolean);
    const lancer = async (i, fermer) => {
      await fermer();
      const it = items[i];
      if (it && typeof it.action === "function") it.action();
    };
    if (!(ecranLarge() && pointeurFin())) {
      const f = feuille({
        titre: titre ? esc(titre) : "",
        html: elements.map((it) => it === null ? "" : `<button type="button" class="q-ext${it.danger ? " dn" : ""}" data-i="${items.indexOf(it)}">${ic(it.icone || "dot")}<span>${esc(it.texte)}</span></button>`).join(""),
      });
      f.el.addEventListener("click", (e) => {
        const b = e.target.closest("[data-i]");
        if (b) lancer(Number(b.dataset.i), f.fermer);
      });
      return f;
    }
    const el = document.createElement("div");
    el.className = "pop";
    el.setAttribute("role", "menu");
    if (titre) el.setAttribute("aria-label", titre);
    el.innerHTML = (titre ? `<div class="pop-t">${esc(titre)}</div>` : "") + elements.map((it) => it === null ? '<div class="msep"></div>'
      : `<button type="button" class="mi${it.danger ? " dn" : ""}" role="menuitem" data-i="${items.indexOf(it)}">${ic(it.icone || "dot")}<span>${esc(it.texte)}</span>${it.touche ? `<span class="k">${esc(it.touche)}</span>` : ""}</button>`).join("");
    document.body.append(el);
    const r = ancre.getBoundingClientRect();
    const x = r.right - el.offsetWidth, y = r.bottom + 6;
    el.style.left = `${Math.max(8, Math.min(x, innerWidth - el.offsetWidth - 8))}px`;
    el.style.top = `${Math.max(8, y + el.offsetHeight > innerHeight - 8 ? r.top - el.offsetHeight - 6 : y)}px`;
    const avant = document.activeElement;
    let ferme = false;
    const dehors = (e) => { if (!el.contains(e.target)) p.fermer(); };
    const retirer = () => {
      if (ferme) return;
      ferme = true;
      el.remove();
      document.removeEventListener("pointerdown", dehors, true);
      if (popOuverte === p) popOuverte = null;
      if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
    };
    const couche = Couches.ouvrir(retirer, { el });
    const p = { el, fermer: () => (ferme ? Promise.resolve() : Couches.fermer(couche)) };
    popOuverte = p;
    setTimeout(() => document.addEventListener("pointerdown", dehors, true), 0);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-i]");
      if (b) lancer(Number(b.dataset.i), p.fermer);
    });
    el.addEventListener("keydown", (e) => {
      const bas = e.key === "ArrowDown" || (e.key === "Tab" && !e.shiftKey);
      if (!bas && e.key !== "ArrowUp" && e.key !== "Tab") return;
      e.preventDefault();
      const bts = $$(".mi", el);
      const i = bts.indexOf(document.activeElement);
      bts[(i + (bas ? 1 : -1) + bts.length) % bts.length].focus();
    });
    setTimeout(() => { const b = el.querySelector(".mi"); if (b) b.focus({ preventScroll: true }); }, 0);
    return p;
  }

  /* ========================================= messages avec « Annuler » */
  /* toast(texte, {annuler: async () => {…}, apres, erreur, duree}) :
     « Annuler » reste 5 s avec une petite barre qui se vide ; il appelle
     annuler(), puis apres() pour remettre l'écran à jour. */
  function zoneToasts() {
    let z = $("#toasts");
    if (!z) {
      z = document.createElement("div");
      z.className = "toasts";
      z.id = "toasts";
      z.setAttribute("aria-live", "polite");
      document.body.append(z);
    }
    return z;
  }
  /* action = { texte: "Recharger", faire: () => … } : un bouton d'action (1.4) ;
     duree = Infinity le garde jusqu'au clic. */
  function toast(message, { annuler = null, erreur = false, apres = null, duree = 0, action = null } = {}) {
    if (erreur) nbErreurs += 1;
    const zone = zoneToasts();
    const el = document.createElement("div");
    el.className = "toast" + (erreur ? " err" : "");
    el.setAttribute("role", erreur ? "alert" : "status");
    el.innerHTML = `${ic(erreur ? "alert" : "check")}<span class="tx"></span>`;
    el.querySelector(".tx").textContent = message;
    let fini = false;
    const fermer = () => {
      if (fini) return;
      fini = true;
      el.classList.add("sort");
      setTimeout(() => el.remove(), 220);
    };
    if (typeof annuler === "function") {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "a";
      b.textContent = "Annuler";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          await annuler();
          fermer();
          toast("Annulé");
          if (apres) apres();
        } catch (e) { fermer(); toastErr(e); }
      });
      el.append(b);
      el.insertAdjacentHTML("beforeend", `<span class="tm"><i></i></span>`);
    }
    if (action && typeof action.faire === "function") {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "a";
      b.textContent = action.texte || "OK";
      b.addEventListener("click", () => { fermer(); action.faire(); });
      el.append(b);
    }
    while (zone.children.length >= 3) zone.firstElementChild.remove();
    zone.append(el);
    if (duree !== Infinity) setTimeout(fermer, duree || (annuler ? 5000 : erreur ? 4500 : 2600));
    return { fermer };
  }
  const toastErr = (e) => toast(e && e.message ? e.message : String(e), { erreur: true });

  /* Un bouton à la fois ; un double appui ne renvoie pas la requête. occupe(bouton, async () => …).
     Il se resserre en rond et tourne jusqu'à la réponse, puis dessine sa coche et se rouvre (1.7). Pas de coche si une
     erreur s'est affichée ou si une fenêtre s'est ouverte pendant ce temps : on ne dit « réussi » que si ça l'est. */
  let nbErreurs = 0;
  async function occupe(btn, fn) {
    if (btn && btn.dataset.occupe) return undefined;
    if (!btn) return fn();
    btn.dataset.occupe = "1";
    btn.classList.add("occupe");
    btn.setAttribute("aria-busy", "true");
    const bouge = window.Anim && Anim.resserrer ? Anim.resserrer(btn) : null, erreurs = nbErreurs, couches = Couches.compte;
    let bon = false;
    try { const r = await fn(); bon = erreurs === nbErreurs && couches === Couches.compte && r !== false; return r; }
    finally {
      delete btn.dataset.occupe;
      btn.classList.remove("occupe");
      btn.removeAttribute("aria-busy");
      if (bouge) bouge.fini(bon, erreurs !== nbErreurs);
    }
  }

  /* ========================================================= bulles « ? » */
  /* <button type="button" class="q" data-t="Titre" data-d="Explication">?</button>
     ou data-q="cle" avec Encre.bulles.cle = {t, d, pre, k, ex} (data-pre et data-k marchent aussi en attributs).
     Charte A6 : sur ordinateur, une bulle sous le « ? » qui suit la page quand
     elle défile ; sur téléphone, une feuille qui monte du bas. Elle ne se ferme
     que par sa croix ou en retouchant le « ? » (ouvrir un autre « ? » la ferme),
     ou quand le « ? » n'est plus là (fiche refermée, onglet changé, liste redessinée). */
  const BULLES = {};
  let bulleOuverte = null;
  // Prévenu quand le « ? » est retiré de la page ou caché : sa taille devient nulle, même sans défilement.
  const suiviBulle = typeof ResizeObserver === "function" ? new ResizeObserver(() => placerBulle()) : null;
  function fermerBulle() {
    if (!bulleOuverte) return;
    const b = bulleOuverte;
    bulleOuverte = null;
    b.q.setAttribute("aria-expanded", "false");
    if (suiviBulle) suiviBulle.disconnect();
    if (b.feuille) b.feuille.fermer(); else b.el.remove();
  }
  function contenuBulle(info) {
    return (info.d ? `<div>${esc(info.d)}</div>` : "")
      + (info.pre ? `<div class="k">${esc(info.k || "Le calcul")}</div><pre>${esc(info.pre)}</pre>` : "")
      + (info.ex ? `<div class="k">Exemple</div><div>${esc(info.ex)}</div>` : "");
  }
  function placerBulle() {
    if (!bulleOuverte || bulleOuverte.feuille) return;
    const { el, q } = bulleOuverte;
    if (!q.getClientRects().length) { fermerBulle(); return; }      // plus dans la page, ou caché
    const r = q.getBoundingClientRect();
    const w = el.offsetWidth, ht = el.offsetHeight;
    const x = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), innerWidth - w - 12);
    let y = r.bottom + 8;
    if (y + ht > innerHeight - 12) y = Math.max(12, r.top - ht - 8);
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
  }
  function ouvrirBulle(q) {
    const deja = bulleOuverte && bulleOuverte.q === q;
    fermerBulle();
    if (deja) return;
    const info = BULLES[q.dataset.q] || { t: q.dataset.t || "", d: q.dataset.d || "", ex: q.dataset.ex || "",
      pre: q.dataset.pre || "", k: q.dataset.k || "" };
    q.setAttribute("aria-expanded", "true");
    if (!ecranLarge()) {
      const b = { q, feuille: null };
      bulleOuverte = b;
      b.feuille = feuille({ titre: esc(info.t || "Aide"), html: `<div class="bulle-f">${contenuBulle(info)}</div>`,
        surFermer: () => { if (bulleOuverte === b) { bulleOuverte = null; q.setAttribute("aria-expanded", "false"); } } });
      return;
    }
    const el = document.createElement("div");
    el.className = "bulle";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", info.t || "Aide");
    el.innerHTML = `<button type="button" class="ib bulle-x" aria-label="Fermer">${ic("x", "s16")}</button>`
      + (info.t ? `<b>${esc(info.t)}</b>` : "") + contenuBulle(info);
    el.querySelector(".bulle-x").addEventListener("click", fermerBulle);
    document.body.append(el);
    bulleOuverte = { el, q };
    placerBulle();
    if (suiviBulle) suiviBulle.observe(q);
  }

  /* ========================================= saisie pas enregistrée (A11) */
  /* Encre.saisie.suivre(form, { enregistrer }) sur toute page qui modifie quelque chose :
     - dès qu'un champ change, la barre .barre-enreg (Annuler / Enregistrer) apparaît ;
     - Ctrl+S (⌘ S) enregistre ;
     - quitter la page avec des changements demande confirmation au navigateur ;
     - la page n'est jamais rechargée toute seule tant que c'est pas enregistré.
     enregistrer : async () => { … } ; après succès, la saisie redevient « propre ».
     Encre.saisie.propre(form) après un enregistrement fait autrement. */
  const Saisie = {
    forms: new Map(),
    suivre(form, { enregistrer = null, barre = null } = {}) {
      if (!form || this.forms.has(form)) return;
      const etat = { sale: false, enregistrer, barre: barre || form.querySelector(".barre-enreg") };
      this.forms.set(form, etat);
      const marquer = () => { etat.sale = true; this._maj(form); };
      form.addEventListener("input", marquer);
      form.addEventListener("change", marquer);
      if (enregistrer) form.addEventListener("submit", (e) => { e.preventDefault(); this.enregistrer(form); });
      form.addEventListener("reset", () => setTimeout(() => this.propre(form), 0));
      this._maj(form);
    },
    async enregistrer(form) {
      const etat = this.forms.get(form);
      if (!etat || !etat.enregistrer) return;
      const bouton = etat.barre && etat.barre.querySelector("[data-enregistrer], [type=submit]");
      const faire = async () => { await etat.enregistrer(); this.propre(form); };
      try { if (bouton) await occupe(bouton, faire); else await faire(); }
      catch (err) { toastErr(err); }
    },
    propre(form) { const etat = this.forms.get(form); if (etat) { etat.sale = false; this._maj(form); } },
    modifiee() { for (const e of this.forms.values()) if (e.sale) return true; return false; },
    _maj(form) {
      const etat = this.forms.get(form);
      if (etat.barre) etat.barre.hidden = !etat.sale;
      document.body.classList.toggle("saisie-en-cours", this.modifiee());
    },
  };
  addEventListener("beforeunload", (e) => { if (Saisie.modifiee()) { e.preventDefault(); e.returnValue = ""; } });
  addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "s") return;
    const form = [...Saisie.forms.keys()].find((f) => Saisie.forms.get(f).sale && document.contains(f));
    if (!form) return;
    e.preventDefault();
    Saisie.enregistrer(form);
  });

  /* ================================================================ divers */
  async function copier(texte, btn) {
    try {
      await navigator.clipboard.writeText(texte);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = texte;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;opacity:0;top:0;left:0";
      document.body.append(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (__) { /* rien de plus à faire */ }
      ta.remove();
    }
    if (btn) {
      const avant = btn.innerHTML;
      btn.innerHTML = `${ic("check", "s16")}Copié`;
      setTimeout(() => { btn.innerHTML = avant; }, 1800);
    }
  }

  /* Rejoue l'apparition en cascade des enfants d'un conteneur. */
  function animerEntree(el) {
    if (!el) return;
    if (window.Anim && Anim.cascade) { Anim.cascade(el); return; }
    el.classList.remove("anim-in");
    void el.offsetWidth;
    el.classList.add("anim-in");
  }

  /* Appui long (doigt ou stylet) : surAppui(el) après ~0,5 s sans bouger ;
     le clic qui suit est avalé. À la souris : clic droit ou bouton « ⋯ ». */
  let dernierPointeur = "mouse";
  addEventListener("pointerdown", (e) => { dernierPointeur = e.pointerType || "mouse"; }, true);
  function appuiLong(racine, selecteur, surAppui, { delai = 480 } = {}) {
    let t = null, x0 = 0, y0 = 0, declenche = false;
    const annuler = () => { clearTimeout(t); t = null; };
    racine.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.pointerType === "mouse") return;
      const el = e.target.closest(selecteur);
      if (!el || !racine.contains(el) || e.target.closest("button, a, input, .ck")) return;
      x0 = e.clientX; y0 = e.clientY; declenche = false;
      annuler();
      t = setTimeout(() => { t = null; declenche = true; vibrer(12); surAppui(el, e); }, delai);
    });
    racine.addEventListener("pointermove", (e) => {
      if (t && (Math.abs(e.clientX - x0) > 9 || Math.abs(e.clientY - y0) > 9)) annuler();
    }, { passive: true });
    racine.addEventListener("pointerup", annuler);
    racine.addEventListener("pointercancel", annuler);
    racine.addEventListener("scroll", annuler, { passive: true, capture: true });
    racine.addEventListener("click", (e) => {
      if (declenche) { e.preventDefault(); e.stopPropagation(); declenche = false; }
    }, true);
    racine.addEventListener("contextmenu", (e) => {
      if (dernierPointeur === "touch" && e.target.closest(selecteur)) e.preventDefault();
    });
  }

  /* ================================================ recherche rapide (Ctrl K) */
  /* Ctrl K (⌘ K), « / » ou un bouton [data-encre-recherche] l'ouvrent.
     Encre.recherche.raccourcis = [{ titre, sous, icone, mots, href | action }] :
       pages et actions du site, filtrées pendant la frappe.
     Encre.recherche.chercher = async (texte, { signal }) =>
       [{ groupe, titre, sous, icone, href | action }] : résultats du site (facultatif). */
  const sansAccents = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const enSaisie = (el) => !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));

  const Recherche = {
    raccourcis: [],
    chercher: null,
    placeholder: "Une page, un réglage…",
    ouverte: null,
    get active() { return this.raccourcis.length > 0 || typeof this.chercher === "function"; },

    ouvrir(texte = "") {
      if (this.ouverte) { this.ouverte.champ.focus(); return this.ouverte; }
      const voile = document.createElement("div");
      voile.className = "voile flou";
      const el = document.createElement("div");
      el.className = "palette";
      el.setAttribute("role", "dialog");
      el.setAttribute("aria-modal", "true");
      el.setAttribute("aria-label", "Rechercher");
      el.innerHTML = `<label class="champ">${ic("search", "s18")}
          <input type="search" autocomplete="off" enterkeyhint="search" aria-label="Rechercher"
            aria-controls="encre-res" aria-autocomplete="list">
          <button type="button" class="kbd" data-fermer>${pointeurFin() ? "Échap" : "Annuler"}</button></label>
        <div class="res-p" id="encre-res" role="listbox"></div>
        <div class="pal-pied"><span><span class="kbd">↑</span> <span class="kbd">↓</span> choisir</span>
          <span><span class="kbd">Entrée</span> ouvrir</span><span><span class="kbd">Échap</span> fermer</span></div>`;
      document.body.append(voile, el);
      const champ = el.querySelector("input");
      const res = el.querySelector(".res-p");
      champ.placeholder = this.placeholder;
      const avant = document.activeElement;
      let items = [], sel = 0, seq = 0, ctrl = null, minuteur = null, ferme = false;
      const retirer = () => {
        if (ferme) return;
        ferme = true;
        if (ctrl) ctrl.abort();
        clearTimeout(minuteur);
        voile.remove();
        el.remove();
        this.ouverte = null;
        if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
      };
      const couche = Couches.ouvrir(retirer, { el });
      const fermer = () => (ferme ? Promise.resolve() : Couches.fermer(couche));
      voile.addEventListener("click", fermer);
      el.querySelector("[data-fermer]").addEventListener("click", fermer);

      const rendre = (groupes) => {
        items = [];
        let html = "";
        for (const g of groupes) {
          if (!g.items.length) continue;
          html += `<div class="pal-g">${ic(g.icone || "dot", "s16")}${esc(g.titre)}</div>`;
          for (const it of g.items) {
            const i = items.push(it) - 1;
            html += `<button type="button" class="pal-it${i === sel ? " on" : ""}" role="option" data-i="${i}">
              <span class="ico">${ic(it.icone || "arrow", "s18")}</span>
              <span class="tx"><b>${esc(it.titre)}</b>${it.sous ? `<span>${esc(it.sous)}</span>` : ""}</span></button>`;
          }
        }
        if (sel >= items.length) sel = 0;
        const q = champ.value.trim();
        res.innerHTML = html || (q ? `<p class="muted petit pal-vide">Rien trouvé pour « ${esc(q)} ».</p>` : "");
      };
      const majSel = () => {
        $$(".pal-it", res).forEach((b) => b.classList.toggle("on", Number(b.dataset.i) === sel));
        const b = res.querySelector(`.pal-it[data-i="${sel}"]`);
        if (b) b.scrollIntoView({ block: "nearest" });
      };
      const chercher = async () => {
        const q = champ.value.trim();
        const nq = sansAccents(q);
        const mien = ++seq;
        if (ctrl) ctrl.abort();
        const rac = this.raccourcis.filter((r) => !nq || sansAccents(`${r.titre} ${r.sous || ""} ${r.mots || ""}`).includes(nq))
          .slice(0, nq ? 6 : 8);
        const groupes = [{ titre: "Raccourcis", icone: "zap", items: rac }];
        sel = 0;
        rendre(groupes);
        if (!q || typeof this.chercher !== "function") return;
        ctrl = new AbortController();
        try {
          const trouves = (await this.chercher(q, { signal: ctrl.signal })) || [];
          if (mien !== seq || ferme) return;
          const parGroupe = new Map();
          for (const t of trouves) {
            const nom = t.groupe || "Résultats";
            if (!parGroupe.has(nom)) parGroupe.set(nom, { titre: nom, icone: t.iconeGroupe || "search", items: [] });
            parGroupe.get(nom).items.push(t);
          }
          rendre([...parGroupe.values(), ...groupes]);
        } catch (e) {
          if (e.name !== "AbortError" && mien === seq) toastErr(e);
        }
      };
      const lancer = async (i) => {
        const it = items[i];
        if (!it) return;
        await fermer();
        if (typeof it.action === "function") it.action();
        else if (it.href && it.href.startsWith("#")) Nav.aller(it.href);
        else if (it.href) Encre.naviguer(it.href);
      };
      res.addEventListener("click", (e) => {
        const b = e.target.closest(".pal-it");
        if (b) lancer(Number(b.dataset.i));
      });
      res.addEventListener("pointermove", (e) => {
        const b = e.target.closest(".pal-it");
        if (b && Number(b.dataset.i) !== sel) { sel = Number(b.dataset.i); majSel(); }
      });
      champ.addEventListener("input", () => { clearTimeout(minuteur); minuteur = setTimeout(chercher, 180); });
      champ.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (!items.length) return;
          sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
          majSel();
        } else if (e.key === "Enter") {
          e.preventDefault();
          lancer(sel);
        }
      });
      champ.value = texte;
      chercher();
      setTimeout(() => champ.focus(), 30);
      this.ouverte = { el, champ, fermer };
      return this.ouverte;
    },
  };

  /* ============================================================ navigation */
  /* Le texte après # ; une adresse abîmée (#%E0%A4%A) compte comme vide au lieu d'arrêter tout le script. */
  const ancre = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch (_) { return ""; } };
  const Nav = {
    /* Page courante : data-page sur <body> (site à plusieurs pages), sinon
       le début de l'adresse après # (#reglages/compte → « reglages »). */
    page() {
      return document.body.dataset.page || ancre().split("/")[0];
    },
    /* Allume l'onglet et l'entrée du menu de gauche de la page courante.
       « Plus » s'allume pour une page qui n'a pas d'onglet à elle. */
    marquer(page = this.page()) {
      $$(".tab[data-page], .side-it[data-page]").forEach((a) => {
        const on = a.dataset.page === page;
        a.classList.toggle("on", on);
        if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
      });
      const plus = $(".tab[data-encre-plus]");
      if (plus) plus.classList.toggle("on", !!page && !$$(".tab[data-page]").some((a) => a.dataset.page === page));
      document.dispatchEvent(new CustomEvent("encre:onglet"));      // la bulle glisse (gestes.js)
    },
    /* Va vers #cible après avoir refermé feuilles et menus ouverts. */
    aller(cible) {
      return Couches.fermerTout().then(() => { location.hash = String(cible).replace(/^#/, ""); });
    },
    /* Feuille « Plus » : contenu du <template> nommé par data-encre-plus. */
    plus(btn) {
      const tpl = document.getElementById(btn.dataset.encrePlus || "encre-plus");
      if (!tpl) return null;
      return feuille({ titre: esc(btn.dataset.titre || "Plus"), html: tpl.innerHTML });
    },
  };

  /* ============================================================ démarrage */
  /* ======================================== page Paramètres commune (1.4) */
  /* <div class="reglages" data-encre-parametres> : la liste des sections à
     gauche (liens #section), les panneaux .reg-panneau[data-panneau] à droite.
     Sur téléphone, la liste puis le panneau ouvert en plein écran. L'adresse
     #section ouvre directement un panneau. Un bouton [data-encre-installer]
     installe le site comme appli quand le navigateur le propose, et
     [data-encre-installer-etat] dit où on en est. */
  const Parametres = {
    brancher(reg = $("[data-encre-parametres]")) {
      if (!reg || reg._encre) return;
      reg._encre = true;
      const panneaux = $$(".reg-panneau", reg).map((s) => s.dataset.panneau);
      const montrer = () => {
        const sous = ancre();
        const choisi = panneaux.includes(sous) ? sous : null;
        reg.classList.toggle("detail", !!choisi);
        const montre = choisi || panneaux[0];
        $$(".reg-panneau", reg).forEach((s) => { s.hidden = s.dataset.panneau !== montre; });
        $$("[data-reg]", reg).forEach((a) => a.classList.toggle("on", a.dataset.reg === montre));
        if (choisi) scrollTo({ top: 0 });
      };
      const suivre = () => { if (reg.isConnected) montrer(); else removeEventListener("hashchange", suivre); };
      addEventListener("hashchange", suivre);
      montrer();
      const retour = $(".reg-retour", reg);
      if (retour) retour.addEventListener("click", (e) => {
        e.preventDefault();
        history.replaceState(history.state, "", location.pathname + location.search);
        montrer();
      });
      // Recherche dans les paramètres : filtre les lignes de la liste.
      const champ = $("[data-encre-parametres-filtre]", reg);
      if (champ) champ.addEventListener("input", () => {
        this.filtrer(reg, champ.value);
      });
      this.installation(reg);
    },

    /* La recherche des paramètres : le nom de chaque rubrique, mais aussi ce qu'il y a dedans (réglages, bulles « ? »).
       Hors recherche : [data-sans-recherche] et les listes qui parlent de tout (nouveautés). */
    filtrer(reg, texte) {
      const mots = sansAccents(texte).split(/\s+/).filter(Boolean), liste = $(".reg-liste", reg);
      const dedans = (id) => {
        const p = $$(".reg-panneau", reg).find((x) => x.dataset.panneau === id);
        if (!p) return "";
        const c = p.cloneNode(true);
        $$("[data-sans-recherche], .cm-nouv, script, svg", c).forEach((x) => x.remove());
        const bulles = $$(".q", c).map((b) => { const q = BULLES[b.dataset.q] || {}; return `${b.dataset.t || q.t || ""} ${b.dataset.d || q.d || ""}`; });
        return `${c.textContent} ${bulles.join(" ")}`;
      };
      const lignes = $$(".li", liste);
      let n = 0;
      lignes.forEach((li) => {
        const t = mots.length ? sansAccents(`${li.textContent} ${li.dataset.reg ? dedans(li.dataset.reg) : ""}`) : "";
        li.hidden = !mots.every((m) => t.includes(m));
        if (!li.hidden) n += 1;
      });
      [...liste.children].forEach((g) => { const l = $$(".li", g); if (l.length) g.hidden = l.every((li) => li.hidden); });
      let vide = $("[data-reg-vide]", liste);
      if (!vide) {
        vide = document.createElement("div");
        vide.className = "vide";
        vide.dataset.regVide = "";
        vide.setAttribute("role", "status");
        vide.innerHTML = `${ic("search")}<b>Aucun réglage trouvé</b><span>Essaie un autre mot.</span>`;
        liste.append(vide);
      }
      vide.hidden = n > 0;
    },

    installation(racine = document) {
      const bouton = $("[data-encre-installer]", racine);
      const etat = $("[data-encre-installer-etat]", racine);
      const nom = (bouton && bouton.dataset.encreInstaller) || "Le site";
      const dire = (t) => { if (etat) etat.textContent = t; };
      const installe = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
      const ios = /iphone|ipad|ipod/i.test(navigator.userAgent)
        || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      if (installe) dire(`${nom} est installé sur cet appareil.`);
      else if (ios) dire("Sur iPhone et iPad, l'installation se fait depuis Safari : touche Partager, puis « Sur l'écran d'accueil ».");
      let invite = Parametres._invite;
      const proposer = () => { if (bouton) bouton.hidden = false; dire(`Ton navigateur peut installer ${nom} : touche « Installer ».`); };
      if (invite) proposer();
      addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); invite = Parametres._invite = e; proposer(); });
      addEventListener("appinstalled", () => {
        invite = Parametres._invite = null;
        if (bouton) bouton.hidden = true;
        dire(`C'est installé : ${nom} a maintenant son icône.`);
      });
      if (bouton) bouton.addEventListener("click", async () => {
        if (!invite) return;
        invite.prompt();
        const choix = await invite.userChoice;
        invite = Parametres._invite = null;
        bouton.hidden = true;
        if (choix && choix.outcome === "accepted") dire(`C'est installé : ${nom} a maintenant son icône.`);
      });
    },
  };
  // Le navigateur peut proposer l'installation avant que la page soit prête.
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); Parametres._invite = e; });

  function demarrer() {
    if (Encre._demarre) return;
    Encre._demarre = true;
    document.addEventListener("touchstart", () => {}, { passive: true });     // sans ça, l'iPhone n'affiche pas « appuyé » (:active)
    glisserInterrupteurs();
    Couches.init();
    Apparence.prefs = Apparence.lire();
    Apparence.appliquer();
    Apparence.brancher();
    Parametres.brancher();
    Nav.marquer();
    addEventListener("hashchange", () => Nav.marquer());

    // Barre du haut : un trait apparaît dès qu'on défile.
    const top = $(".top");
    if (top) {
      const maj = () => top.classList.toggle("ombre", scrollY > 4);
      addEventListener("scroll", maj, { passive: true });
      maj();
    }

    document.addEventListener("click", (e) => {
      // Bulles « ? » (avant tout le reste).
      const q = e.target.closest(".q");
      if (q) { e.preventDefault(); ouvrirBulle(q); return; }
      // Onglets et sections d'une même page (#…) : on change l'adresse SANS ajouter d'étape à l'historique.
      // Ainsi le bouton retour du navigateur ramène à la page d'avant, pas d'onglet en onglet (Noë, 17/12/2026).
      const onglet = e.target.closest('a[role="tab"][href^="#"], a[data-onglet][href^="#"], a[data-reg][href^="#"]');
      if (onglet && !Couches.ouvertes && !e.defaultPrevented && !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)) {
        e.preventDefault();
        const cible = onglet.getAttribute("href");
        if (cible !== location.hash) {
          history.replaceState(history.state, "", cible);
          dispatchEvent(new HashChangeEvent("hashchange"));
        }
        return;
      }
      // Bouton de recherche (menu de gauche, barre du haut…).
      const r = e.target.closest("[data-encre-recherche]");
      if (r && Recherche.active) { e.preventDefault(); Recherche.ouvrir(); return; }
      // Onglet « Plus ».
      const plus = e.target.closest("[data-encre-plus]");
      if (plus) { e.preventDefault(); Nav.plus(plus); return; }
      // Un lien touché dans une feuille ouverte : on referme d'abord, pour que
      // le bouton retour ne rouvre pas la feuille (#page, ou autre page du site).
      const a = e.target.closest("a[href]");
      if (!a || !Couches.ouvertes || e.defaultPrevented || a.target || a.hasAttribute("download")
        || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const href = a.getAttribute("href");
      if (href.startsWith("#")) {
        if (href.length > 1) { e.preventDefault(); Nav.aller(href); }
      } else if (a.origin === location.origin) {
        e.preventDefault();
        Couches.fermerTout().then(() => Encre.naviguer(a.href));
      }
    });
    addEventListener("scroll", placerBulle, { passive: true, capture: true });
    addEventListener("resize", placerBulle);

    // Ctrl K (⌘ K) ouvre ou ferme la recherche ; « / » l'ouvre hors d'un champ.
    addEventListener("keydown", (e) => {
      if (!Recherche.active) return;
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (Recherche.ouverte) Recherche.ouverte.fermer(); else Recherche.ouvrir();
      } else if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !enSaisie(document.activeElement)
        && !Couches.pile.some((c) => !c.vue)) {
        e.preventDefault();
        Recherche.ouvrir();
      }
    });

    // Ctrl , (⌘ ,) ouvre les Paramètres, partout pareil (charte, raccourcis communs).
    addEventListener("keydown", (e) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key !== ",") return;
      e.preventDefault();
      const a = $('.side a[href$="/parametres"], .tabbar a[href$="/parametres"], a[data-encre-parametres-lien]');
      const cible = (a && a.getAttribute("href")) || "/parametres";
      Couches.fermerTout().then(() => { if (location.pathname !== cible) Encre.naviguer(cible); });
    });

    // Échap ferme la bulle, sinon la couche du dessus.
    addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const dessus = Couches.pile[Couches.pile.length - 1];
      if (dessus && !dessus.croixSeule && !e.defaultPrevented) { e.preventDefault(); Couches.fermer(); }
    });
  }

  Object.assign(Encre, {
    version: "1.7",
    sprite: Encre.sprite ?? (h.dataset.encreSprite || ""),
    $, $$, ic, esc, sansAccents, vibrer, ecranOrdi, ecranLarge, pointeurFin,
    apparence: Apparence, parametres: Parametres, nav: Nav, recherche: Recherche, Couches, saisie: Saisie,
    feuille, confirmer, demander, menu, toast, toastErr, occupe,
    bulles: BULLES, ouvrirBulle, fermerBulle,
    /* Ouvrir une autre page. Le hub le remplace pour changer de page sans tout recharger (naviguer.js). */
    naviguer: (adresse) => { location.href = adresse; },
    copier, animerEntree, appuiLong, demarrer, ancre,
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
