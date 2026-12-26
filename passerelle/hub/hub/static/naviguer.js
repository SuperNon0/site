/* naviguer.js : passer d'une page du hub à l'autre sans tout recharger (Noë, 22/12/2026).
   Un clic va chercher la page entière sur le serveur (mêmes vérifications d'identité et de droits qu'avant), garde
   le menu et la page actuelle à l'écran, puis remplace d'un coup le contenu, le titre et les pastilles.
   Au moindre doute, chargement normal : page refusée ou en erreur, connexion à refaire (Authentik renvoie ailleurs),
   autre personne, menu différent, hub mis à jour, page avec ses propres fichiers, trop long, réseau coupé.
   Aucune page n'est gardée en mémoire : au plus, une page demandée au survol du lien et montrée dans les 4 secondes. */
Hub.uneFois(() => {
  "use strict";
  const { $, $$ } = Hub;
  const h = document.documentElement;
  if (!$(".app main.pages > .page") || !window.AbortController || !window.DOMParser || !h.dataset.hubVersion) return;

  const DELAI_MS = 8000, SURVOL_MS = 60, FRAICHE_MS = 4000, LENT_MS = 350;
  // Ce qui n'est pas une page ordinaire du hub : toujours un chargement normal.
  const DEHORS = /^\/(api|static|commun|kit|marque|agent|telephone|hote-essai|deconnexion|outpost\.goauthentik\.io)(\/|$)/;
  // Pages qui notent la visite : jamais demandées d'avance.
  const SANS_AVANCE = /^\/panel\/nouveautes\/?$/;

  const cle = (u) => u.pathname + u.search;
  const possible = (u) => u.origin === location.origin && !DEHORS.test(u.pathname);
  let courante = cle(location);           // la page affichée (l'adresse, elle, change avant l'affichage sur Retour)
  let etape = (history.state && history.state.i) || 0;       // combien de pages du hub derrière celle-ci
  let voyage = null;                      // le changement en cours
  let avance = null;                      // la page demandée au survol

  /* ---------------------------------------------------------------- défilement (Retour revient au même endroit) */
  const CLE_Y = "hub-defilement";
  let hauteurs = {};
  try { hauteurs = JSON.parse(sessionStorage.getItem(CLE_Y) || "{}") || {}; } catch (e) { hauteurs = {}; }
  const nouvelId = () => Math.random().toString(36).slice(2, 9);
  let id = (history.state && history.state.p) || nouvelId();
  const noterHauteur = () => {
    delete hauteurs[id];
    hauteurs[id] = Math.round(scrollY);
    Object.keys(hauteurs).slice(0, -40).forEach((k) => delete hauteurs[k]);
    try { sessionStorage.setItem(CLE_Y, JSON.stringify(hauteurs)); } catch (e) { /* stockage coupé */ }
  };
  history.replaceState({ ...(history.state || {}), n: 0, p: id, i: etape }, "", location.href);
  if ("scrollRestoration" in history) {
    history.scrollRestoration = "manual";
    // En quittant pour de bon (ou en rechargeant), le navigateur reprend la main sur le défilement.
    addEventListener("pagehide", () => { noterHauteur(); history.scrollRestoration = "auto"; });
    addEventListener("pageshow", () => { history.scrollRestoration = "manual"; });
  }
  addEventListener("pageshow", (e) => { if (e.persisted) { voyage = null; charge(false); marquerIci(); } });

  /* ---------------------------------------------------------------- aller chercher une page */
  function demander(u) {
    const arret = new AbortController();
    const d = { cle: cle(u), quand: Date.now(), arret };
    const minuteur = setTimeout(() => arret.abort(), DELAI_MS);
    // redirect: manual → une redirection (la connexion d'Authentik surtout) n'est jamais suivie en cachette.
    d.reponse = fetch(u.pathname + u.search, { credentials: "same-origin", cache: "no-store", redirect: "manual",
      headers: { Accept: "text/html" }, signal: arret.signal })
      .then(async (r) => (r.status === 200 && /^text\/html/.test(r.headers.get("Content-Type") || "") ? r.text() : null))
      .catch(() => null)
      .finally(() => clearTimeout(minuteur));
    return d;
  }
  function demanderDAvance(u) {
    if (!possible(u) || SANS_AVANCE.test(u.pathname) || cle(u) === courante || voyage) return;
    if (avance && avance.cle === cle(u) && Date.now() - avance.quand < FRAICHE_MS) return;
    if (avance) avance.arret.abort();
    avance = demander(u);
  }

  /* ---------------------------------------------------------------- vérifier puis poser la page reçue */
  const liens = (doc) => $$(".side a", doc).map((a) => a.getAttribute("href")).join("|");
  const personne = (doc) => `${($("#hub-contexte", doc) || {}).textContent}|${doc.body.dataset.compte}|`
    + (($(".side-compte", doc) || {}).innerHTML || "").replace(/\s+/g, " ");
  function lire(html) {
    if (!html) return null;
    const doc = new DOMParser().parseFromString(html, "text/html");
    const page = $(".app main.pages > .page", doc);
    if (!page || doc.documentElement.dataset.hubVersion !== h.dataset.hubVersion) return null;
    if (personne(doc) !== personne(document) || liens(doc) !== liens(document)) return null;
    // Un script ou un style que cette page-ci n'a pas : seul un vrai chargement le met en route.
    const ici = new Set($$("script[src], link[rel=stylesheet]").map((x) => x.getAttribute("src") || x.getAttribute("href")));
    if ($$("script[src], link[rel=stylesheet]", doc).some((x) => !ici.has(x.getAttribute("src") || x.getAttribute("href")))) return null;
    return { doc, page };
  }

  function pastilles(doc) {
    $$(".side-it[data-page], .tab[data-page]").forEach((a) => {
      const zone = a.classList.contains("tab") ? $(".ti", a) : a;
      const classe = a.classList.contains("tab") ? "tab" : "side-it";
      const autre = $(`.${classe}[data-page="${a.dataset.page}"]`, doc);
      if (!zone || !autre) return;
      const avant = $(".hub-n, .hub-pastille", a), apres = $(".hub-n, .hub-pastille", autre);
      const monte = apres && +apres.textContent > +((avant || {}).textContent || 0);
      if (avant && apres) { if (avant.outerHTML !== apres.outerHTML) avant.replaceWith(document.importNode(apres, true)); }
      else if (avant) avant.remove();
      else if (apres) zone.append(document.importNode(apres, true));
      if (monte && window.Anim) Anim.nouveau(a);
    });
  }

  function poser({ doc, page }) {
    const vieille = $(".app main.pages > .page");
    // Les bandeaux communs (maintenance, « le hub a été mis à jour ») restent.
    const bandeaux = $$(":scope > .cm-bandeau", vieille);
    const neuve = document.importNode(page, true);
    neuve.prepend(...bandeaux);
    const rac = $("#hub-raccourcis"), racNeufs = $("#hub-raccourcis", doc);
    if (rac && racNeufs) rac.textContent = racNeufs.textContent;
    pastilles(doc);
    document.body.dataset.page = doc.body.dataset.page || "";
    document.body.dataset.rubrique = doc.body.dataset.rubrique || "";
    vieille.replaceWith(neuve);
    if (document.title !== doc.title) document.title = doc.title;
  }

  /* ---------------------------------------------------------------- changer de page */
  /* Le trait fin en haut, seulement quand la page tarde. */
  let finTrait = null;
  function charge(oui) {
    if (oui && !finTrait && window.Anim) finTrait = Anim.fil();
    else if (!oui && finTrait) { finTrait(); finTrait = null; }
  }
  const allumer = (u) => {
    // Le menu répond au clic tout de suite, avant même que la page arrive.
    const a = $$(".side-it[data-page], .tab[data-page]").find((x) => x.getAttribute("href") === u.pathname);
    if (a && Encre.nav) Encre.nav.marquer(a.dataset.page);
  };
  /* genre : « lien » (nouvelle étape de l'historique), « retour » (l'adresse a déjà changé), « meme » (recharger). */
  async function changer(u, genre, etat = null, effet = "approche") {
    if (voyage) { voyage.annule = true; voyage.arret.abort(); }
    const pris = avance && avance.cle === cle(u) && Date.now() - avance.quand < FRAICHE_MS && genre === "lien" ? avance : null;
    if (avance && !pris) avance.arret.abort();
    avance = null;
    const moi = voyage = pris || demander(u);
    moi.genre = genre;
    noterHauteur();
    if (genre !== "meme") allumer(u);
    const lent = setTimeout(() => charge(true), LENT_MS);
    const html = await moi.reponse;
    clearTimeout(lent);
    if (moi.annule) return;               // un autre clic est passé devant
    voyage = null;
    let recue = null;
    try { recue = lire(html); } catch (e) { console.error(e); }
    if (!recue) {
      if (genre === "lien") location.assign(u.href); else location.reload();
      return;
    }
    charge(false);
    if (Encre.fermerBulle) Encre.fermerBulle();
    if (genre === "lien") {
      id = nouvelId();
      etape += 1;
      history.pushState({ n: 0, p: id, i: etape }, "", u.href);
    } else if (genre === "retour") {
      id = (etat && etat.p) || nouvelId();
      etape = (etat && etat.i) || 0;
    }
    courante = cle(u);
    const montrer = () => {
      poser(recue);
      Hub.nouvellePage(genre === "lien");
      let ancre = "";
      try { ancre = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* adresse abîmée : pas d'endroit précis */ }
      const cible = genre === "lien" && ancre ? document.getElementById(ancre) : null;
      if (cible) cible.scrollIntoView();
      else scrollTo({ top: genre === "lien" ? 0 : hauteurs[id] || 0, behavior: "instant" });
    };
    // Une page qui se met à jour (« meme ») change sans mouvement ; les autres passent comme sur l'iPhone (gestes.js).
    if (genre === "meme" || !window.Anim) montrer();
    else await Anim.passer(montrer, genre === "retour" ? "retour" : effet);
    if (genre === "lien") {
      const principal = $("main.pages");  // lecteurs d'écran et clavier : on repart du début de la page
      principal.tabIndex = -1;
      principal.focus({ preventScroll: true });
    }
  }

  const saisie = () => !!(Encre.saisie && Encre.saisie.modifiee());
  function aller(adresse, effet = "approche") {
    let u;
    if (Encre.Couches.ouvertes) { Encre.Couches.fermerTout().then(() => aller(adresse, effet)); return; }
    try { u = new URL(adresse, location.href); } catch (e) { return; }
    // Une saisie pas enregistrée : chargement normal, le navigateur demande s'il faut quitter.
    if (!possible(u) || saisie()) { location.href = u.href; return; }
    if (cle(u) === courante && !voyage) {
      if (u.hash) { location.hash = u.hash; return; }
      if (location.hash) history.replaceState(history.state, "", u.href);
      changer(u, "meme");
      return;
    }
    changer(u, "lien", null, effet);
  }
  /* Après une action (« Enregistré »…) : la même page, à jour, sans éclair ni perte du défilement. */
  function recharger() {
    if (Encre.Couches.ouvertes) { Encre.Couches.fermerTout().then(recharger); return; }
    if (voyage) return;                   // une page fraîche arrive déjà
    if (saisie() || !possible(new URL(location.href))) { location.reload(); return; }
    changer(new URL(location.href), "meme");
  }

  // Sur window : après tous les gestes des modules et d'Encre (posés sur document), qui peuvent garder le clic.
  addEventListener("click", (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
    const u = new URL(a.href, location.href);
    if (!possible(u) || saisie() || (cle(u) === courante && u.hash)) return;     // #… : la page s'en occupe
    e.preventDefault();
    aller(u.href, window.Anim ? Anim.effetDe(a) : undefined);
  });

  addEventListener("popstate", (e) => {
    const u = new URL(location.href);
    if (cle(u) === courante) {            // fenêtre refermée, onglet : même page
      if (voyage && voyage.genre === "retour") { voyage.annule = true; voyage.arret.abort(); voyage = null; charge(false); marquerIci(); }
      if (e.state && e.state.p) { id = e.state.p; etape = e.state.i || 0; }
      return;
    }
    if (saisie() && !confirm("Ce que tu as changé n'est pas enregistré. Quitter la page ?")) {
      history.pushState({ n: 0, p: id, i: etape }, "", courante);
      return;
    }
    if (saisie()) Encre.saisie.forms.clear();
    changer(u, "retour", e.state);
  });
  const marquerIci = () => Encre.nav && Encre.nav.marquer(document.body.dataset.rubrique || document.body.dataset.page);

  // D'avance : la souris qui s'arrête sur une page du menu, le doigt qui se pose. Le serveur vérifie comme pour un clic.
  let survol = 0;
  const duMenu = (e) => e.target.closest && e.target.closest(".side a[href], .tabbar a[href], .hub-onglets a[href]");
  addEventListener("pointerover", (e) => {
    clearTimeout(survol);
    const a = e.pointerType === "mouse" && duMenu(e);
    if (a && !a.target) survol = setTimeout(() => demanderDAvance(new URL(a.href)), SURVOL_MS);
  }, { passive: true });
  addEventListener("pointerdown", (e) => {
    const a = e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && duMenu(e);
    if (a && !a.target) demanderDAvance(new URL(a.href));
  }, { passive: true });

  Object.assign(Hub, { aller, recharger, etape: () => etape });
  Encre.naviguer = aller;                 // recherche, feuille « Plus », Ctrl , et l'hôte (logiciel, téléphone)
});
