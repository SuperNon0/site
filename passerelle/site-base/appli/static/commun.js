/* commun.js : les fonctions communes à TOUS les sites faits avec le site de base.
   Le même fichier partout : ne pas le modifier dans un site (il vient de passerelle/site-base).
   Ce qui est propre au site va dans site.js.
   - Site.api() : appel à l'API du site (en-tête X-Site)
   - Paramètres : réglages du site, zone sensible, essai de notification, Claude (MCP), mise à jour
   - « Le site a été mis à jour : Recharger » pour tout le monde
   Jamais d'alert(), confirm() ni prompt() : Encre.toast, Encre.confirmer, Encre.demander. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  async function api(methode, url, corps) {
    const r = await fetch(url, {
      method: methode,
      headers: { "Content-Type": "application/json", "X-Site": "1", Accept: "application/json" },
      body: corps === undefined ? undefined : JSON.stringify(corps),
      credentials: "same-origin",
    });
    let data = {};
    try { data = await r.json(); } catch (e) { /* page HTML (session expirée…) */ }
    if (!r.ok || data.ok === false) {
      const err = new Error(data.message || data.erreur || (r.status === 401
        ? "Ta session a expiré : recharge la page." : `Le site a répondu ${r.status}.`));
      err.data = data;
      throw err;
    }
    return data;
  }
  window.Site = { api };

  /* ------------------------------------------------ Paramètres → Réglages du site */
  function reglagesSite() {
    const form = $("#form-parametres");
    if (form) form.addEventListener("submit", (e) => {
      e.preventDefault();
      const corps = {};
      $$("input", form).forEach((i) => { corps[i.name] = i.value; });
      $$(".site-err", form).forEach((p) => { p.hidden = true; p.textContent = ""; });
      $$(".site-champ", form).forEach((c) => c.classList.remove("erreur"));
      Encre.occupe(form.querySelector('button[type="submit"]'), async () => {
        try {
          const r = await api("POST", "/api/parametres", corps);
          Encre.toast(r.message);
          if (r.recharger) setTimeout(() => location.reload(), 600);
        } catch (err) {
          Object.entries((err.data && err.data.erreurs) || {}).forEach(([cle, texte]) => {
            const c = $(`[data-champ="${cle}"]`, form);
            if (c) { c.classList.add("erreur"); const p = $(".site-err", c); p.textContent = texte; p.hidden = false; }
          });
          Encre.toastErr(err);
        }
      });
    });
    const raz = $("#remise-a-zero");
    if (raz) raz.addEventListener("click", async () => {
      const ok = await Encre.confirmer("Tous les réglages du site reviennent aux valeurs du fichier .env.",
        { titre: "Remettre à zéro ?", ok: "Remettre à zéro", danger: true });
      if (!ok) return;
      try {
        Encre.toast((await api("POST", "/api/parametres/remettre-a-zero")).message);
        setTimeout(() => location.reload(), 600);
      } catch (err) { Encre.toastErr(err); }
    });
  }

  /* ------------------------------------------------ Paramètres → Notifications */
  function notifications() {
    const form = $("#form-notif");
    if (!form) return;
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      Encre.occupe(form.querySelector('button[type="submit"]'), async () => {
        try { Encre.toast((await api("POST", "/api/notifications/essai", { slug: form.slug.value })).message); }
        catch (err) { Encre.toastErr(err); }
      });
    });
  }

  /* ------------------------------------------------ Paramètres → Claude (MCP) */
  function claude() {
    const b = $("#mcp-deconnecter");
    if (!b) return;
    b.addEventListener("click", async () => {
      const ok = await Encre.confirmer("Claude n'aura plus accès à ce site tant que tu n'auras pas refait « Se connecter ».",
        { titre: "Déconnecter Claude ?", ok: "Déconnecter", danger: true });
      if (!ok) return;
      try {
        const r = await fetch("/api/mcp/oauth/deconnecter", { method: "POST", credentials: "same-origin" });
        if (!r.ok) throw new Error("Réservé aux administrateurs.");
        Encre.toast("Claude est déconnecté.");
      } catch (err) { Encre.toastErr(err); }
    });
  }

  /* ------------------------------------------------ Paramètres → Mise à jour (le même partout) */
  function miseAJour() {
    const zone = $("#maj");
    if (!zone) return;
    const el = (id) => $("#" + id);
    const dateFr = (iso) => {
      if (!iso) return "";
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    };
    let minuterie = null, enCours = false, injoignable = 0;

    function afficher(e) {
      injoignable = 0;
      const v = e.version || {}, dispo = e.dispo || {}, m = e.maj || {};
      if (v.id) el("maj-version").textContent = `${v.id}${v.date ? " · " + dateFr(v.date) : ""}${v.titre ? " · " + v.titre : ""}`;
      let texte = "", badge = "", classe = "";
      const etat = m.etat || "";
      if (!e.service) { texte = "Service pas installé"; badge = "À installer"; }
      else if (etat === "en_attente") { texte = "Démarrage de la mise à jour…"; badge = "En cours"; classe = "warn"; }
      else if (etat === "en_cours") { texte = "Mise à jour en cours depuis " + dateFr(m.debut) + "…"; badge = "En cours"; classe = "warn"; }
      else if (etat === "echec") { texte = "La dernière mise à jour a échoué (" + dateFr(m.fin) + "). Le journal est ci-dessous."; badge = "Échec"; classe = "err"; }
      else if (e.verification_demandee) { texte = "Vérification en cours…"; badge = "…"; }
      else if (dispo.etat === "nouveau") { texte = `Nouvelle version disponible : ${dispo.nombre} nouveauté${dispo.nombre > 1 ? "s" : ""} (vérifié ${dateFr(dispo.verifie_le)})`; badge = "Nouveau"; classe = "ok"; }
      else if (dispo.etat === "a_jour") { texte = "Tout est à jour (vérifié " + dateFr(dispo.verifie_le) + ")"; badge = "À jour"; classe = "ok"; }
      else if (dispo.etat === "erreur") { texte = dispo.message || "Vérification impossible"; badge = "Erreur"; classe = "err"; }
      else { texte = "Pas encore vérifié"; badge = "?"; }
      if (etat === "fini" && enCours) { Encre.toast("Mise à jour terminée."); setTimeout(() => location.reload(), 1200); }
      el("maj-statut-texte").textContent = texte;
      const b = el("maj-statut"); b.textContent = badge; b.className = "statut " + classe;
      const liste = el("maj-liste"); liste.innerHTML = "";
      (dispo.etat === "nouveau" ? dispo.nouveautes || [] : []).forEach((n) => {
        const li = document.createElement("li");
        const t = document.createElement("b"); t.textContent = n.titre;
        const s = document.createElement("span"); s.textContent = dateFr(n.date);
        li.append(t, s); liste.append(li);
      });
      el("maj-nouveautes").hidden = !liste.children.length;
      el("maj-journal").hidden = !e.journal; el("maj-journal").textContent = e.journal || "";
      enCours = etat === "en_attente" || etat === "en_cours";
      el("maj-lancer").disabled = !e.service || enCours;
      el("maj-verifier").disabled = !e.service || enCours || e.verification_demandee;
      el("maj-sans-service").hidden = !!e.service;
      planifier(enCours || e.verification_demandee ? 3000 : 0);
    }
    async function charger() {
      try { afficher(await api("GET", "/api/maj")); }
      catch (err) {
        if (enCours && ++injoignable < 200) {   // le site redémarre : on attend qu'il revienne
          el("maj-statut-texte").textContent = "Le site redémarre… la page reprend toute seule.";
          planifier(3000);
        } else { el("maj-statut-texte").textContent = "Statut illisible : " + err.message; }
      }
    }
    function planifier(ms) { clearTimeout(minuterie); if (ms) minuterie = setTimeout(charger, ms); }

    el("maj-verifier").addEventListener("click", async () => {
      try { await api("POST", "/api/maj/verifier"); Encre.toast("Vérification lancée."); charger(); }
      catch (err) { Encre.toastErr(err); }
    });
    el("maj-lancer").addEventListener("click", async () => {
      const ok = await Encre.confirmer("Une sauvegarde de la base est faite, puis le site redémarre pendant une minute.",
        { titre: "Mettre à jour maintenant ?", ok: "Mettre à jour" });
      if (!ok) return;
      try { const r = await api("POST", "/api/maj/lancer"); Encre.toast(r.message); enCours = true; charger(); }
      catch (err) { Encre.toastErr(err); }
    });
    charger();
  }

  /* ------------------------------------------------ « Le site a été mis à jour » (pour tout le monde) */
  function nouvelleVersion() {
    const ici = document.documentElement.dataset.version;
    if (!ici) return;
    let prevenu = false, dernier = 0;
    const verifier = async () => {
      if (prevenu || document.visibilityState !== "visible" || Date.now() - dernier < 60000) return;
      dernier = Date.now();
      try {
        const r = await fetch("/api/version", { cache: "no-store", credentials: "same-origin" });
        const v = (await r.json()).fichiers;
        if (v && v !== ici) {
          prevenu = true;
          Encre.toast("Une nouvelle version du site est en place.", {
            duree: Infinity, action: { texte: "Recharger", faire: () => location.reload() } });
        }
      } catch (e) { /* hors ligne, redémarrage : on réessaiera */ }
    };
    setInterval(verifier, 5 * 60000);
    document.addEventListener("visibilitychange", verifier);
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!window.Encre) return;
    reglagesSite();
    notifications();
    claude();
    miseAJour();
    nouvelleVersion();
    $$("[data-copier]").forEach((b) => b.addEventListener("click", () => Encre.copier(b.dataset.copier, b)));
    if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
})();
