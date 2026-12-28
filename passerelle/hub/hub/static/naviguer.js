/* naviguer.js : passer d'une page du hub à l'autre sans tout recharger (Noë, 22/12/2026).
   Le moteur est commun aux sites depuis le 28/12/2026 (commun/v1/naviguer.js) ; ici, ce qui est propre au hub :
   quelles pages, comment les reconnaître (même version, même personne, même menu) et comment les poser. */
Hub.uneFois(() => {
  "use strict";
  const { $, $$ } = Hub;
  const h = document.documentElement;
  if (!$(".app main.pages > .page") || !h.dataset.hubVersion || !window.Commun || !Commun.navigation) return;

  const liens = (doc) => $$(".side a", doc).map((a) => a.getAttribute("href")).join("|");
  const personne = (doc) => `${($("#hub-contexte", doc) || {}).textContent}|${doc.body.dataset.compte}|`
    + (($(".side-compte", doc) || {}).innerHTML || "").replace(/\s+/g, " ");
  function lire(doc) {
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

  const nav = Commun.navigation({
    // Ce qui n'est pas une page ordinaire du hub : toujours un chargement normal.
    dehors: /^\/(api|static|commun|kit|marque|agent|telephone|hote-essai|deconnexion|outpost\.goauthentik\.io)(\/|$)/,
    avance: ".side a[href], .tabbar a[href], .hub-onglets a[href]",
    // Pages qui notent la visite : jamais demandées d'avance.
    sansAvance: (u) => /^\/panel\/nouveautes\/?$/.test(u.pathname),
    lire, poser, apres: (arrivee) => Hub.nouvellePage(arrivee),
    marquer: () => Encre.nav && Encre.nav.marquer(document.body.dataset.rubrique || document.body.dataset.page),
  });
  if (nav) Object.assign(Hub, { aller: nav.aller, recharger: nav.recharger, etape: nav.etape });
});
