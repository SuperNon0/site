/* Module Apparence : garde le choix sur le compte au hub.
   Encre (encre.js) applique déjà le choix et le partage avec tous les sites du
   domaine (cookie). Ici, on le recale sur le compte : un nouvel appareil
   retrouve ses réglages, et un choix fait sur un autre site remonte au hub. */
Hub.uneFois(async () => {
  const A = Encre.apparence;
  if (!A || !A.prefs || document.body.dataset.compte !== "1") return;
  const CLES = ["accent", "theme", "taille", "contraste", "mouvement"];
  const garder = (p) => Object.fromEntries(CLES.filter((k) => p[k]).map((k) => [k, p[k]]));
  let envoye = 0;
  const envoyer = async (p) => {
    if (!p.t || p.t <= envoye) return;
    envoye = p.t;
    try { await Hub.api("PUT", "/api/apparence", { ...garder(p), t: p.t }); } catch (e) { /* l'appareil garde le choix */ }
  };
  document.addEventListener("encre:apparence", (e) => envoyer(e.detail));
  try {
    const compte = (await Hub.api("GET", "/api/apparence")).apparence;
    if (compte && (compte.t || 0) > (A.prefs.t || 0)) { envoye = compte.t; A.recevoir(compte); }
    else if ((A.prefs.t || 0) > ((compte && compte.t) || 0)) envoyer(A.prefs);
  } catch (e) { /* hors ligne, session expirée : on réessaiera */ }
});
