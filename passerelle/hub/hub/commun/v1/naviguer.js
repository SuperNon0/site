/* =========================================================================
   Interface commune v1 : passer d'une page à l'autre sans tout recharger (hub, 22/12/2026 ; sites, 28/12/2026).

   Un seul moteur. Commun.navigation({…}) est réglé par le hub (static/naviguer.js) et par les sites (pages.js).
   Un clic va chercher la page entière sur le serveur (mêmes vérifications d'identité et de droits qu'avant), garde
   le menu et la page actuelle à l'écran, puis remplace d'un coup le contenu.
   Au moindre doute, chargement normal : page refusée ou en erreur, connexion à refaire (Authentik renvoie ailleurs),
   page que « lire » ne reconnaît pas, saisie pas enregistrée, trop long, réseau coupé.
   Aucune page n'est gardée en mémoire : au plus, une page demandée au survol du lien et montrée dans les 4 secondes.

   Réglages : dehors (adresses toujours chargées normalement), possible(u), suivreRedirection, avance (liens demandés
   d'avance), sansAvance(u, lien), lire(doc, u) → ce qu'il faut pour poser, ou null, poser(recu), apres(arrivee),
   marquer() (menu allumé), auSite(e) → vrai si ce Retour est l'affaire du site.
   ========================================================================= */
(() => {
  "use strict";
  const C = (window.Commun = window.Commun || {});
  const DELAI_MS = 8000, SURVOL_MS = 60, FRAICHE_MS = 4000, LENT_MS = 350;

  C.navigation = function (o) {
    if (!window.AbortController || !window.DOMParser || !window.Encre) return null;
    const E = window.Encre, A = () => window.Anim;
    const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
    const cle = (u) => u.pathname + u.search;
    const possible = (u) => u.origin === location.origin && !o.dehors.test(u.pathname) && (!o.possible || o.possible(u));
    let courante = cle(location);           // la page affichée (l'adresse, elle, change avant l'affichage sur Retour)
    let etape = (history.state && history.state.i) || 0;       // combien de pages derrière celle-ci
    let voyage = null;                      // le changement en cours
    let avance = null;                      // la page demandée au survol

    /* -------------------------------------------------------------- défilement (Retour revient au même endroit) */
    const CLE_Y = "cm-defilement";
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
    addEventListener("pageshow", (e) => { if (e.persisted) { voyage = null; charge(false); o.marquer(); } });

    /* -------------------------------------------------------------- aller chercher une page */
    function demander(u) {
      const arret = new AbortController();
      const d = { cle: cle(u), quand: Date.now(), arret };
      const minuteur = setTimeout(() => arret.abort(), DELAI_MS);
      // « manual » : une redirection n'est jamais suivie en cachette (le hub). « follow » (les sites) : une adresse qui
      // fait quelque chose puis renvoie ailleurs ne doit pas être ouverte deux fois ; vers un autre domaine (la
      // connexion d'Authentik), le navigateur refuse et on charge normalement.
      d.reponse = fetch(u.pathname + u.search, { credentials: "same-origin", cache: "no-store",
        redirect: o.suivreRedirection ? "follow" : "manual", headers: { Accept: "text/html" }, signal: arret.signal })
        .then(async (r) => {
          const bon = r.status === 200 && /^text\/html/.test(r.headers.get("Content-Type") || "") && !/attachment/i.test(r.headers.get("Content-Disposition") || "");
          if (!bon) { arret.abort(); return null; }             // un fichier : le navigateur le prendra, pas nous
          const ou = r.redirected ? new URL(r.url) : u;
          if (ou.origin !== location.origin) return null;
          return { html: await r.text(), u: r.redirected ? new URL(ou.pathname + ou.search + (ou.hash || u.hash), location.origin) : u };
        })
        .catch(() => null)
        .finally(() => clearTimeout(minuteur));
      return d;
    }
    function demanderDAvance(u, lien) {
      if (!possible(u) || (o.sansAvance && o.sansAvance(u, lien)) || cle(u) === courante || voyage) return;
      if (avance && avance.cle === cle(u) && Date.now() - avance.quand < FRAICHE_MS) return;
      if (avance) avance.arret.abort();
      avance = demander(u);
    }

    /* -------------------------------------------------------------- changer de page */
    /* Le trait fin en haut, seulement quand la page tarde. */
    let finTrait = null;
    function charge(oui) {
      if (oui && !finTrait && A()) finTrait = A().fil();
      else if (!oui && finTrait) { finTrait(); finTrait = null; }
    }
    const allumer = (u) => {
      // Le menu répond au clic tout de suite, avant même que la page arrive.
      const a = $$(".side-it[data-page], .tab[data-page]").find((x) => x.getAttribute("href") === u.pathname);
      if (a && E.nav) E.nav.marquer(a.dataset.page);
    };
    const normal = (u, genre) => { if (genre === "lien") location.assign(u.href); else location.reload(); };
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
      const reponse = await moi.reponse;
      let recu = null;
      if (!moi.annule && reponse && (!reponse.u || possible(reponse.u))) {
        try { recu = await o.lire(new DOMParser().parseFromString(reponse.html, "text/html"), reponse.u); } catch (e) { console.error(e); }
      }
      clearTimeout(lent);
      if (moi.annule) return;             // un autre clic est passé devant
      voyage = null;
      if (!recu) { normal(u, genre); return; }
      const ou = reponse.u;
      charge(false);
      if (E.fermerBulle) E.fermerBulle();
      if (genre === "lien") {
        id = nouvelId();
        etape += 1;
        history.pushState({ n: 0, p: id, i: etape }, "", ou.href);
      } else if (genre === "retour") {
        id = (etat && etat.p) || nouvelId();
        etape = (etat && etat.i) || 0;
        if (!etat || !etat.p) history.replaceState({ ...(etat || {}), n: 0, p: id, i: etape }, "", ou.href);
      }
      courante = cle(ou);
      const montrer = () => {
        o.poser(recu);
        const suite = o.apres(genre === "lien");
        const ancre = genre === "lien" ? E.ancre() : "", cible = ancre ? document.getElementById(ancre) : null;
        if (cible) cible.scrollIntoView();
        else scrollTo({ top: genre === "lien" ? 0 : hauteurs[id] || 0, behavior: "instant" });
        return suite;
      };
      // Une page qui se met à jour (« meme ») change sans mouvement ; les autres passent comme sur l'iPhone (gestes.js).
      if (genre === "meme" || !A() || !A().passer) await montrer();
      else await A().passer(montrer, genre === "retour" ? "retour" : effet);
      if (genre === "lien") {
        const principal = $("main.pages") || $("main") || $(".pages");  // lecteurs d'écran et clavier : le début de la page
        if (!principal || principal.contains(document.activeElement)) return;    // la page a déjà choisi son champ
        principal.tabIndex = -1;
        principal.focus({ preventScroll: true });
      }
    }

    const saisie = () => !!((E.saisie && E.saisie.modifiee()) || (o.retenir && o.retenir()));
    /* Une saisie pas enregistrée : on demande dans la page (l'iPhone n'affiche pas la question du navigateur). */
    const modifiee = () => !!(E.saisie && E.saisie.modifiee());
    let question = false;
    async function quitter() {
      if (question) return false;
      question = true;
      $$("#toasts .toast").forEach((t) => t.remove());      // un message encore là couvrirait la question
      const oui = await E.confirmer("Ce que tu as changé n'est pas enregistré.", { titre: "Quitter la page ?", ok: "Quitter", danger: true });
      question = false;
      if (oui) E.saisie.forms.clear();
      return oui;
    }
    function aller(adresse, effet = "approche") {
      let u;
      if (E.Couches.ouvertes) { E.Couches.fermerTout().then(() => aller(adresse, effet)); return; }
      try { u = new URL(adresse, location.href); } catch (e) { return; }
      if (modifiee()) { quitter().then((oui) => { if (oui) aller(adresse, effet); }); return; }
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
      if (E.Couches.ouvertes) { E.Couches.fermerTout().then(recharger); return; }
      if (voyage) return;                   // une page fraîche arrive déjà
      if (saisie() || !possible(new URL(location.href))) { location.reload(); return; }
      changer(new URL(location.href), "meme");
    }

    // Sur window : après tous les gestes de la page et d'Encre (posés sur document), qui peuvent garder le clic.
    addEventListener("click", (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const a = e.target.closest && e.target.closest("a[href]");
      if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download") || a.hasAttribute("data-recharger")) return;
      const u = new URL(a.href, location.href);
      if (cle(u) === courante && u.hash) return;                                    // #… : la page s'en occupe
      if (modifiee() && /^https?:$/.test(u.protocol)) { e.preventDefault(); quitter().then((oui) => { if (oui) aller(u.href); }); return; }
      if (!possible(u) || saisie()) return;
      e.preventDefault();
      aller(u.href, A() && A().effetDe ? A().effetDe(a) : undefined);
    });

    addEventListener("popstate", (e) => {
      const u = new URL(location.href);
      if (o.auSite && o.auSite(e, id)) { courante = cle(u); return; }
      if (cle(u) === courante) {            // fenêtre refermée, onglet : même page
        if (voyage && voyage.genre === "retour") { voyage.annule = true; voyage.arret.abort(); voyage = null; charge(false); o.marquer(); }
        if (e.state && e.state.p) { id = e.state.p; etape = e.state.i || 0; }
        return;
      }
      if (modifiee()) {                     // on reste d'abord, puis on repart en arrière si la réponse est oui
        history.pushState({ n: 0, p: id, i: etape }, "", courante);
        quitter().then((oui) => { if (oui) history.back(); });
        return;
      }
      if (!possible(u)) { location.reload(); return; }
      changer(u, "retour", e.state);
    });

    // D'avance : la souris qui s'arrête sur une page du menu, le doigt qui se pose. Le serveur vérifie comme pour un clic.
    let survol = 0;
    const duMenu = (e) => e.target.closest && e.target.closest(o.avance);
    const adresse = (a) => { try { return new URL(a.href); } catch (e) { return null; } };
    addEventListener("pointerover", (e) => {
      clearTimeout(survol);
      const a = e.pointerType === "mouse" && duMenu(e), u = a && !a.target && adresse(a);
      if (u) survol = setTimeout(() => demanderDAvance(u, a), SURVOL_MS);
    }, { passive: true });
    addEventListener("pointerdown", (e) => {
      const a = e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && duMenu(e), u = a && !a.target && adresse(a);
      if (u) demanderDAvance(u, null);
    }, { passive: true });

    E.naviguer = aller;                     // recherche, feuille « Plus », Ctrl , et l'hôte (logiciel, téléphone)
    return { aller, recharger, etape: () => etape, noter: (adresseIci) => { courante = adresseIci; } };
  };
})();
