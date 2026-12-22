/* Module Réparer : montre d'abord (disque, ce qui peut partir), fait ensuite, après confirmation.
   Le travail se fait hors du hub (maj/reparer.py) ; ici on ne fait que lire /api/reparer et le dessiner. */
(() => {
  "use strict";
  const { $, $$, api } = Hub;
  const esc = Encre.esc;
  const ic = (n, c = "") => `<svg class="i ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const q = (t, d) => `<button type="button" class="q" data-t="${esc(t)}" data-d="${esc(d)}" aria-label="Aide">?</button>`;
  /* En unités de 1 024, comme Proxmox. */
  const taille = (o) => {
    const go = o / 1073741824;
    return go >= 1 ? `${go.toFixed(1).replace(".", ",")} Go` : `${Math.round(o / 1048576)} Mo`;
  };
  const gain = (a) => `${a.au_plus ? "jusqu'à" : "environ"} ${taille(a.gain)}`;

  Hub.pret(() => {
    const zone = $("[data-rp]");
    if (!zone) return;
    let e = null, minuterie = 0, coupes = new Set(), dessine = "";

    const ouverte = () => { const p = zone.closest("[data-panneau]"); return !p || !p.hidden; };

    function disque(d) {
      const pct = Math.round(100 * (1 - d.libre / d.total));
      return `<div class="rp-disque"><div class="ligne"><b>${taille(d.libre)} libres</b><span class="muted petit">sur ${taille(d.total)}</span></div>
        <div class="pg epais acc" role="img" aria-label="Disque rempli à ${pct} %"><i style="width:${pct}%"></i></div></div>`;
    }

    function menage(m) {
      const mots = { attente: "En attente", en_cours: "En cours", fait: "Fait", refuse: "Pas fait", rate: "Raté" };
      const icone = { fait: "check", refuse: "minus", rate: "alert", attente: "clock" };
      const lignes = m.etapes.map((s) => `<div class="li"><span class="li-ic${s.etat === "rate" ? " err" : s.etat === "fait" ? " acc" : ""}">${s.etat === "en_cours" ? '<span class="pn-roue"></span>' : ic(icone[s.etat] || "clock")}</span>
        <span class="tx">${esc(s.titre)}${s.message ? ` ${q(mots[s.etat], s.message)}` : ""}</span><span class="v">${mots[s.etat] || ""}</span></div>`).join("");
      let tete = "";
      if (m.etat === "fini") {
        const rendu = m.avant && m.apres ? m.apres.libre - m.avant.libre : 0;
        const pb = m.problemes || [], rates = m.etapes.filter((s) => s.etat !== "fait").length;
        tete = `<div class="bandeau-c${pb.length || rates ? "" : " rp-ok"}">${ic(pb.length || rates ? "info" : "check", "s18")}<span><b>${rates ? "Ménage fini en partie." : "Ménage fini."}</b> ${rendu > 5e6 ? `${taille(rendu)} de plus sur le disque. ` : ""}${pb.length ? `Déjà là avant le ménage : ${esc(pb.join(" ; "))}.` : "Tout tourne encore."}</span></div>`;
      } else if (m.etat !== "en_cours") {
        tete = `<div class="bandeau-c hub-bandeau-err">${ic("alert", "s18")}<span>${esc(m.message || "Le ménage s'est arrêté.")}</span></div>`;
      }
      return tete + (lignes ? `<div class="liste-r">${lignes}</div>` : "");
    }

    function dessiner() {
      let h = "";
      const a = e.apercu;
      if (!e.service) {
        h = `<div class="vide">${ic("wrench")}<b>Bientôt prêt</b><span>Réparer s'installe avec la prochaine mise à jour de la Passerelle.</span></div>`;
      } else {
        if (e.message) h += `<div class="bandeau-c hub-bandeau-err">${ic("alert", "s18")}<span>${esc(e.message)}</span></div>`;
        if (a && a.disque) h += disque(a.disque);
        if (e.menage && (e.phase === "menage" || e.menage.etat !== "en_cours")) h += menage(e.menage);
        if (e.phase) {
          h += `<p class="rp-attente">${'<span class="pn-roue"></span>'}${e.phase === "mesure" ? "Je regarde le disque…" : "Ménage en cours…"}</p>`;
        } else if (a) {
          if (a.actions.length) {
            h += `<div class="lbl-mono">Peut partir sans risque</div><div class="liste-r">` + a.actions.map((x) => `<label class="li rp-l"><span class="tx">${esc(x.titre)} ${q(x.titre, x.aide + (x.bloque ? " Pas encore possible : il faut d'abord libérer de la place avec les autres lignes." : ""))}<small>${x.bloque ? "Pas assez de place pour l'instant" : gain(x)}</small></span>
              <input type="checkbox" class="sw" value="${x.id}" aria-label="${esc(x.titre)}"${x.bloque ? " disabled" : coupes.has(x.id) ? "" : " checked"}></label>`).join("") + `</div>`;
          } else if (!a.pas_mesure.length) {
            h += `<div class="bandeau-c rp-ok">${ic("check", "s18")}<span>Rien à nettoyer.</span></div>`;
          }
          if (a.pas_mesure.length) h += `<div class="bandeau-c">${ic("alert", "s18")}<span>Pas pu regarder : ${esc(a.pas_mesure.join(", "))}.</span></div>`;
          h += `<div class="ligne rp-bts">${a.actions.some((x) => !x.bloque) ? `<button type="button" class="btn pri" data-rp-lancer>${ic("wrench", "s18")}Réparer</button>` : ""}
            <button type="button" class="btn" data-rp-regarder>${ic("refresh", "s18")}Regarder à nouveau</button></div>
            <details class="pn-commits rp-postes"><summary>Ce qui prend de la place</summary><div class="liste-r">${a.postes.map((p) => `<div class="li"><span class="tx">${esc(p.titre)}</span><span class="v">${taille(p.taille)}</span></div>`).join("")}</div></details>`;
        } else {
          h += `<div class="ligne rp-bts"><button type="button" class="btn" data-rp-regarder>${ic("refresh", "s18")}Regarder le disque</button></div>`;
        }
      }
      if (h === dessine) return;      // rien de neuf : on ne referme pas ce qui est ouvert
      dessine = h;
      const ouvert = $(".rp-postes", zone)?.open;
      zone.innerHTML = h;
      if (ouvert && $(".rp-postes", zone)) $(".rp-postes", zone).open = true;
    }

    async function lire() {
      clearTimeout(minuterie);
      if (!zone.isConnected) return;      // on a changé de page
      try { e = await api("GET", "/api/reparer"); dessiner(); }
      catch (err) {
        // Pendant le ménage de la base, Authentik peut tarder : on réessaie sans rien effacer de l'écran.
        if (!e) { zone.innerHTML = `<p class="muted petit">${esc(err.message)}</p>`; return; }
      }
      if (e.phase) minuterie = setTimeout(lire, 2500);
    }

    async function regarder() {
      try { await api("POST", "/api/reparer/regarder"); } catch (err) { Encre.toastErr(err); }
      await lire();
    }

    async function lancer() {
      const choix = $$("input.sw:checked", zone).map((i) => i.value);
      if (!choix.length) { Encre.toast("Choisis au moins une ligne."); return; }
      const faits = e.apercu.actions.filter((x) => choix.includes(x.id));
      const ok = await Encre.confirmer(`Je vais effacer : ${faits.map((x) => `${x.titre.charAt(0).toLowerCase()}${x.titre.slice(1)} (${gain(x)})`).join(", ")}.`, {
        titre: "Faire le ménage ?", ok: "Réparer",
        detail: "Tes comptes, tes réglages, tes sites et les données du hub ne sont pas touchés."
          + (choix.includes("base") ? " Se connecter peut être lent pendant 1 à 5 minutes." : ""),
      });
      if (!ok) return;
      try { await api("POST", "/api/reparer/lancer", { apercu: e.apercu.id, actions: choix }); coupes = new Set(); }
      catch (err) { Encre.toastErr(err); }
      await lire();
    }

    zone.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-rp-lancer], [data-rp-regarder]");
      if (b) Encre.occupe ? Encre.occupe(b, () => (b.matches("[data-rp-lancer]") ? lancer() : regarder())) : null;
    });
    zone.addEventListener("change", (ev) => {
      if (ev.target.matches("input.sw")) coupes[ev.target.checked ? "delete" : "add"](ev.target.value);
    });

    /* La mesure se fait seule quand on ouvre la section, si la dernière est vieille. */
    async function ouvrir() {
      if (!ouverte()) return;
      await lire();
      if (e && e.service && !e.phase && !e.message && !(e.apercu && e.apercu.recent)) await regarder();
    }
    const p = zone.closest("[data-panneau]");
    if (p) new MutationObserver(ouvrir).observe(p, { attributes: true, attributeFilter: ["hidden"] });
    ouvrir();
  });
})();
