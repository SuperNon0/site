/* =========================================================================
   Interface commune v1 — début de commun.js (lu dans l'en-tête, avant l'affichage).

   Une page de site n'a que deux lignes dans son <head> :
     <link rel="stylesheet" href="/commun/v1/commun.css">
     <script src="/commun/v1/commun.js"></script>
   (sans « defer » : ce début pose la couleur et le thème avant l'affichage, rien ne clignote).

   Ici : les attributs qu'Encre lit sur <html> (domaine partagé, icônes, accent par défaut),
   l'apparence choisie (cookie partagé par tous les sites), et les balises que la page n'a pas
   mises (écran, couleur de barre, manifeste, icônes, appli iPhone). Le reste (Encre, dessin
   commun, démarrage) suit dans le même fichier.
   ========================================================================= */
(function () {
  "use strict";
  var h = document.documentElement, d = h.dataset;
  // Domaine partagé (essai.super-nono.cc → super-nono.cc) : le choix d'apparence vaut pour tous les sites.
  if (!d.encrePartage) {
    var morceaux = location.hostname.split(".");
    if (morceaux.length > 2 && !/^[0-9.]+$/.test(location.hostname)) d.encrePartage = morceaux.slice(-2).join(".");
  }
  // L'empreinte mise par le kit sur l'adresse de ce script (?v=…) vaut aussi pour les icônes : gardées par le navigateur.
  var v = /[?&]v=([0-9a-f]+)/.exec((document.currentScript || {}).src || "");
  if (!d.encreSprite) d.encreSprite = "/commun/v1/icones.svg" + (v ? "?v=" + v[1] : "");
  if (!d.accentDefaut) d.accentDefaut = "lavande";
  if (!h.lang) h.lang = "fr";

  try {
    var p = JSON.parse(localStorage.getItem("encre-apparence") || "{}") || {}, k,
        m = document.cookie.match(/(?:^|;\s*)encre-apparence=([^;]*)/);
    if (m) { var c = JSON.parse(decodeURIComponent(m[1])) || {}; if ((c.t || 0) >= (p.t || 0)) for (k in c) p[k] = c[k]; }
    d.accent = p.accent === "menthe" ? "rose" : (p.accent || d.accentDefaut);
    if (p.theme === "sombre") d.theme = "dark";
    else if (p.theme === "clair") d.theme = "light";
    else { d.theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"; d.encreAuto = ""; }
    if (/^(grande|plus-grande|tres-grande)$/.test(p.taille)) d.taille = p.taille;
    if (p.contraste === "renforce") d.contraste = "renforce";
    if (p.mouvement === "reduit") d.mouvement = "reduit";
  } catch (e) { /* stockage coupé : valeurs par défaut */ }

  // Balises d'en-tête manquantes (règle PWA de la charte). Une balise écrite par la page gagne.
  var tete = document.head || document.getElementsByTagName("head")[0];
  function poser(sel, tag, attrs) {
    if (!tete || tete.querySelector(sel)) return;
    var el = document.createElement(tag);
    for (var a in attrs) el.setAttribute(a, attrs[a]);
    tete.appendChild(el);
  }
  poser('meta[name="viewport"]', "meta", { name: "viewport", content: "width=device-width, initial-scale=1, viewport-fit=cover" });
  poser('meta[name="color-scheme"]', "meta", { name: "color-scheme", content: "dark light" });
  poser('meta[name="theme-color"]', "meta", { name: "theme-color", content: "#0b0f17", media: "(prefers-color-scheme: dark)" });
  if (!tete.querySelector('meta[name="theme-color"][media*="light"]'))
    poser('meta[name="theme-color"][media*="light"]', "meta", { name: "theme-color", content: "#f5f3ee", media: "(prefers-color-scheme: light)" });
  poser('link[rel="manifest"]', "link", { rel: "manifest", href: "/manifest.webmanifest" });
  poser('link[rel="icon"]', "link", { rel: "icon", href: "/icone-192.png", type: "image/png" });
  poser('link[rel="apple-touch-icon"]', "link", { rel: "apple-touch-icon", href: "/apple-touch-icon.png" });
  poser('meta[name="apple-mobile-web-app-capable"]', "meta", { name: "apple-mobile-web-app-capable", content: "yes" });
  poser('meta[name="mobile-web-app-capable"]', "meta", { name: "mobile-web-app-capable", content: "yes" });
  poser('meta[name="apple-mobile-web-app-status-bar-style"]', "meta", { name: "apple-mobile-web-app-status-bar-style", content: "black-translucent" });
  poser('meta[name="robots"]', "meta", { name: "robots", content: "noindex, nofollow" });
  poser('link[href*="archivo-latin.woff2"]', "link", { rel: "preload", href: "/commun/v1/polices/archivo-latin.woff2", as: "font", type: "font/woff2", crossorigin: "" });
})();
