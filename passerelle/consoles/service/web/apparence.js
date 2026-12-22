/* Avant l'affichage : couleur, thème et confort choisis sur le hub (cookie du domaine). Le même petit script que
   les autres sites (Encre 1.5), dans un fichier : ici aucun script n'est accepté dans la page (CSP). */
try {
  var p = JSON.parse(localStorage.getItem("encre-apparence") || "{}") || {}, h = document.documentElement,
      m = document.cookie.match(/(?:^|;\s*)encre-apparence=([^;]*)/), k;
  if (m) { var c = JSON.parse(decodeURIComponent(m[1])) || {}; if ((c.t || 0) >= (p.t || 0)) for (k in c) p[k] = c[k]; }
  if (p.accent) h.dataset.accent = p.accent === "menthe" ? "rose" : p.accent;
  if (p.theme === "sombre") h.dataset.theme = "dark";
  else if (p.theme === "clair") h.dataset.theme = "light";
  else { h.dataset.theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"; h.dataset.encreAuto = ""; }
  if (/^(grande|plus-grande|tres-grande)$/.test(p.taille)) h.dataset.taille = p.taille;
  if (p.contraste === "renforce") h.dataset.contraste = "renforce";
  if (p.mouvement === "reduit") h.dataset.mouvement = "reduit";
} catch (e) { /* page affichée avec les couleurs par défaut */ }
