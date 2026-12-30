/* =========================================================================
   Interface commune v1 : ouvrir un site sans réseau (choix de Noë, 29/12/2026).

   Réglé site par site dans le panel (fiche du site → Paramètres), éteint au départ. Allumé : le service worker commun
   (sw.js) garde sur l'appareil la dernière page d'accueil et ses fichiers. Ici, le côté page :
   - dire au service worker si c'est allumé, qui est connecté, et de quels fichiers l'accueil se sert ;
   - sur une copie : le dire (bandeau), et reprendre la vraie page dès que le réseau revient ;
   - effacer la copie quand on se déconnecte, d'ici ou d'un autre site (cookie « cm-sortie » du domaine).
   ========================================================================= */
(() => {
  "use strict";
  const C = window.Commun, E = window.Encre;
  if (!C || !E) return;
  const h = document.documentElement;
  const CLE = "cm-hors-ligne", CACHE = "hors-ligne-v1", COOKIE = "cm-sortie", REESSAI_MS = 15000, CALME_MS = 1500;
  const allume = () => { try { return localStorage.getItem(CLE) === "1"; } catch (e) { return false; } };
  const effacer = () => (window.caches ? caches.delete(CACHE) : Promise.resolve(false));
  const possible = "serviceWorker" in navigator && window.isSecureContext;

  const quand = +h.dataset.cmCopie || 0;        // l'heure de la copie ; 0 : la vraie page
  delete h.dataset.cmCopie;                     // pages.js compare les attributs de <html>
  const H = C.horsLigne = { copie: quand, enregistrer() {}, demarrer() {}, async regler() {} };

  /* Déconnecté depuis (sur un autre site, sur le hub) : la copie ne se montre pas, elle s'efface. */
  const sortie = +(/(?:^|;\s*)cm-sortie=(\d+)/.exec(document.cookie) || [])[1] || 0;
  if (quand && sortie >= quand) {
    h.style.display = "none";
    effacer().then(() => location.reload(), () => {});
    return;
  }

  H.enregistrer = () => (possible ? navigator.serviceWorker.register(`/sw.js${allume() ? "?hors-ligne=1" : ""}`).catch(() => null) : Promise.resolve(null));

  /* Les fichiers dont la page s'est servie : styles, scripts, images, polices ; jamais ses données (/api). */
  const fichiers = () => [...new Set(performance.getEntriesByType("resource").filter((r) => {
    const u = new URL(r.name);
    return u.origin === location.origin && !/^\/(api|mcp)\//.test(u.pathname) && !u.pathname.endsWith("/manifeste.json")
      && (/^\/(commun|static)\//.test(u.pathname) || !/^(fetch|xmlhttprequest|beacon|iframe|navigation)$/.test(r.initiatorType));
  }).map((r) => r.name.split("#")[0]))];
  const pret = () => new Promise((f) => {
    const apres = () => setTimeout(f, CALME_MS);
    if (document.readyState === "complete") apres(); else addEventListener("load", apres, { once: true });
  });

  /* Le contrat vient d'arriver : le réglage du panel, et la personne. */
  H.regler = async (k) => {
    const x = k && k.modules && k.modules.apparence, oui = !!(x && x.options && x.options.hors_ligne), avant = allume();
    try { if (oui) localStorage.setItem(CLE, "1"); else localStorage.removeItem(CLE); } catch (e) { return; }
    if (!possible || quand || (!oui && !avant)) return;
    const accueil = location.pathname === "/" && !location.search;
    const reg = await H.enregistrer();
    if (!oui) { await effacer(); return; }
    const sw = reg && (reg.installing || reg.waiting || reg.active);
    if (!sw) return;
    await pret();
    sw.postMessage({ commun: "hors-ligne", qui: (k.moi && k.moi.email) || "", fichiers: accueil ? fichiers() : null });
  };

  /* « Se déconnecter », sur n'importe quel site : la copie d'ici s'en va, et les autres sites le sauront. */
  addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || !/\/(deconnexion|logout|outpost\.goauthentik\.io\/sign_out)\/?$/.test(new URL(a.href, location.href).pathname)) return;
    const d = h.dataset.encrePartage || "";
    document.cookie = `${COOKIE}=${Date.now()}; Path=/; Max-Age=34560000; SameSite=Lax${d ? `; Domain=${d}` : ""}${location.protocol === "https:" ? "; Secure" : ""}`;
    effacer().catch(() => {});
  }, true);

  /* Sur une copie : le dire, et reprendre la vraie page dès que le réseau revient (jamais au milieu d'une saisie). */
  H.demarrer = () => {
    if (!quand) return;
    const d = new Date(quand), jour = d.toDateString() === new Date().toDateString() ? "" : `le ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" })} `;
    const heure = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    C.bandeau("copie", { ton: "alerte", html: `<b>Pas de réseau.</b> Page gardée ${jour}à ${heure}.` });
    C.connexion.vue = true;                     // cette personne était connectée : une connexion expirée se dit
    let enCours = false;
    const essayer = async () => {
      if (enCours || document.hidden) return;
      enCours = true;
      const { d: la } = await C.connexion.verifier();
      if (la) await new Promise((f) => setTimeout(f, CALME_MS));        // le site envoie d'abord ce qu'il avait gardé
      enCours = false;
      if (!la) return;
      if (!C.veille.occupe()) { location.reload(); return; }
      C.bandeau("copie", { ton: "info", html: "<b>Le réseau est revenu.</b>", action: { texte: "Recharger", fn: () => location.reload() } });
    };
    addEventListener("online", essayer);
    document.addEventListener("visibilitychange", essayer);
    setInterval(essayer, REESSAI_MS);
  };
})();
