/* Module Mise à jour (hub.js fournit Hub : api, apres, filtre, $, $$). */
(() => {
  "use strict";
  const { $, $$, api, apres, filtre } = Hub;

  /* ------------------------------------------------------------ réglages : mise à jour */
  function miseAJour() {
    const zone = $("#maj");
    if (!zone) return;
    const el = (id) => $("#" + id);
    const dateFr = (iso) => {
      if (!iso) return "";
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    };
    let minuterie = null, versionAvant = null, enCours = false, injoignable = 0;

    function afficher(e) {
      injoignable = 0;
      const v = e.version || {}, dispo = e.dispo || {}, m = e.maj || {};
      el("maj-version").textContent = v.id ? `${v.id}${v.date ? " · " + dateFr(v.date) : ""}${v.titre ? " · " + v.titre : ""}` : "inconnue";
      if (versionAvant === null) versionAvant = v.id || "";
      let texte = "", badge = "", classe = "";
      const etat = m.etat || "";
      if (!e.service && e.mode === "agent") { texte = "L'agent de la Passerelle ne répond pas"; badge = "Hors ligne"; classe = "err"; }
      else if (!e.service) { texte = "Service pas installé"; badge = "À installer"; }
      else if (etat === "en_attente") { texte = "Démarrage de la mise à jour…"; badge = "En cours"; classe = "warn"; }
      else if (etat === "en_cours") { texte = "Mise à jour en cours depuis " + dateFr(m.debut) + "…"; badge = "En cours"; classe = "warn"; }
      else if (etat === "echec") { texte = m.message || ("La dernière mise à jour a échoué" + (m.fin ? " (" + dateFr(m.fin) + ")" : "") + ". Le journal est ci-dessous."); badge = "Échec"; classe = "err"; }
      else if (e.verification_demandee) { texte = "Vérification en cours…"; badge = "…"; }
      else if (dispo.etat === "nouveau") { texte = `${dispo.nombre} nouveauté${dispo.nombre > 1 ? "s" : ""} (vérifié ${dateFr(dispo.verifie_le)})`; badge = "Nouveau"; classe = "ok"; }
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
      el("maj-sans-service").hidden = !!e.service || e.mode === "agent";
      el("maj-plus").hidden = e.mode !== "agent";
      el("maj-plus").dataset.precedente = e.precedente && !enCours ? "1" : "";
      const resume = $("#reg-sous-maj");
      if (resume) resume.textContent = enCours ? "Mise à jour en cours…" : (dispo.etat === "nouveau" ? texte.split(" (")[0] + " disponible" + (dispo.nombre > 1 ? "s" : "") : (v.id ? "Version " + v.id : "Version du hub"));
      planifier(enCours || e.verification_demandee ? 3000 : 0);
    }

    async function charger() {
      try { afficher(await api("GET", "/api/maj")); }
      catch (err) {
        // Pendant la mise à jour, le hub redémarre : on attend qu'il revienne.
        if (enCours && ++injoignable < 200) {
          el("maj-statut-texte").textContent = "Le hub redémarre… la page reprend toute seule.";
          planifier(3000);
        } else { el("maj-statut-texte").textContent = "Statut illisible : " + err.message; Encre.toastErr(err); }
      }
    }
    function planifier(ms) { clearTimeout(minuterie); if (ms) minuterie = setTimeout(charger, ms); }

    el("maj-verifier").addEventListener("click", async () => {
      try { await api("POST", "/api/maj/verifier"); Encre.toast("Vérification lancée."); charger(); }
      catch (err) { Encre.toastErr(err); }
    });
    el("maj-lancer").addEventListener("click", async (ev) => {
      const b = ev.currentTarget;
      if (b.dataset.sur !== "1") {
        b.dataset.sur = "1"; const avant = b.innerHTML; b.textContent = "Sûr ? Touche encore";
        setTimeout(() => { b.dataset.sur = ""; b.innerHTML = avant; }, 3500);
        return;
      }
      b.dataset.sur = "";
      try { const r = await api("POST", "/api/maj/lancer"); Encre.toast(r.message); enCours = true; charger(); }
      catch (err) { Encre.toastErr(err); }
    });
    el("maj-plus").addEventListener("click", (ev) => {
      const b = ev.currentTarget;
      Encre.menu(b, [{ texte: "Revenir à la version d'avant", icone: "undo", action: async () => {
        if (!b.dataset.precedente) return Encre.toastErr(new Error("Aucune version d'avant gardée pour l'instant."));
        const ok = await Encre.confirmer("Revenir à la version d'avant ?", { titre: "Mise à jour", ok: "Revenir",
          detail: "Le hub redémarre pendant une minute." });
        if (!ok) return;
        try { const r = await api("POST", "/api/maj/revenir"); Encre.toast(r.message); enCours = true; charger(); }
        catch (err) { Encre.toastErr(err); }
      } }], { titre: "Mise à jour" });
    });
    charger();
  }

  Hub.pret(() => { miseAJour(); });
})();
