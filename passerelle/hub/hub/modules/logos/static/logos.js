/* Choix du logo ([data-logo-choix], gabarit templates/_logo.html) : dessine l'aperçu dans le navigateur avec
   les mêmes formes que logos.py (à garder ensemble), et garde le choix en JSON dans le champ caché « logo ».
   Si le formulaire a un champ « icone » (icône du menu), il suit le symbole choisi. */
(() => {
  "use strict";
  const TOUCHE = "#fbf7ef";
  const FOND = "var(--acc-d, #a99bff)", ENCRE = "var(--ink-d, #120d2e)";
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function arc(cx, cy, r, a1, a2) {
    const p = (a) => [cx + r * Math.cos(a * Math.PI / 180), cy + r * Math.sin(a * Math.PI / 180)];
    const [x1, y1] = p(a1), [x2, y2] = p(a2);
    const grand = ((a2 - a1) % 360 + 360) % 360 > 180 ? 1 : 0;
    return `M${x1.toFixed(2)} ${y1.toFixed(2)}A${r} ${r} 0 ${grand} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
  }

  function dessiner(symboles, logo) {
    const coul = { e: ENCRE, t: logo.touche ? TOUCHE : ENCRE, f: FOND };
    let corps = "";
    const perso = symboles.find((x) => x.id === logo.symbole && x.masque);
    if (perso) {
      // Icône de Multi-outils : sa silhouette, peinte en encre (même dessin que logos.py).
      const id = "m-" + perso.id.replace(/[^a-z0-9_-]/g, "");
      corps = `<mask id="${id}" style="mask-type:alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100"><image href="${esc(perso.masque)}" x="20" y="20" width="60" height="60" preserveAspectRatio="xMidYMid meet"/></mask><rect x="20" y="20" width="60" height="60" fill="${ENCRE}" mask="url(#${id})"/>`;
    } else if (logo.symbole === "lettre" || logo.symbole.startsWith("perso:")) {
      const t = (logo.lettre || "").length > 1 ? 42 : 58;
      corps = `<text x="50" y="51" font-family="DM Serif Display, Georgia, serif" font-style="italic" font-size="${t}" fill="${ENCRE}" text-anchor="middle" dominant-baseline="central">${esc(logo.lettre || "")}</text>`;
    } else {
      const s = symboles.find((x) => x.id === logo.symbole);
      (s ? s.formes : []).forEach((f) => {
        const c = coul[f.c], p = f.p;
        if (f.f === "trait") corps += `<line x1="${p[0]}" y1="${p[1]}" x2="${p[2]}" y2="${p[3]}" stroke="${c}" stroke-width="${f.l}" stroke-linecap="round"/>`;
        else if (f.f === "rond") {
          if (f.bord) corps += `<circle cx="${p[0]}" cy="${p[1]}" r="${p[2] + f.bord}" fill="${FOND}"/>`;
          corps += `<circle cx="${p[0]}" cy="${p[1]}" r="${p[2]}" fill="${c}"/>`;
        } else if (f.f === "carre") corps += `<rect x="${p[0]}" y="${p[1]}" width="${p[2]}" height="${p[3]}" rx="${f.r || 0}" fill="${c}"/>`;
        else if (f.f === "poly") {
          const pts = []; for (let i = 0; i < p.length; i += 2) pts.push(`${p[i]},${p[i + 1]}`);
          corps += `<polygon points="${pts.join(" ")}" fill="${c}"/>`;
        } else if (f.f === "arc") corps += `<path d="${arc(...p)}" stroke="${c}" stroke-width="${f.l}" fill="none" stroke-linecap="round"/>`;
      });
    }
    return `<svg class="logo" viewBox="0 0 100 100" aria-hidden="true" xmlns="http://www.w3.org/2000/svg"><rect width="100" height="100" rx="23" fill="${FOND}"/>${corps}</svg>`;
  }

  function brancher(zone) {
    const champ = zone.querySelector('input[name="logo"]');
    let symboles = [];
    try { symboles = JSON.parse(zone.querySelector("[data-logo-formes]").textContent); } catch (e) { return; }
    let logo = {};
    try { logo = JSON.parse(champ.value); } catch (e) { logo = { symbole: "lettre", touche: true, lettre: "" }; }
    const apercu = zone.querySelector("[data-logo-apercu]");
    const touche = zone.querySelector("[data-logo-touche]");
    const lettre = zone.querySelector("[data-logo-lettre]");
    const form = zone.closest("form");
    const boutons = [...zone.querySelectorAll("[data-symbole]")];

    function rendre() {
      champ.value = JSON.stringify(logo);
      apercu.innerHTML = dessiner(symboles, logo);
      boutons.forEach((b) => {
        const on = b.dataset.symbole === logo.symbole;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", String(on));
        b.innerHTML = dessiner(symboles, { ...logo, symbole: b.dataset.symbole });
      });
      const ic = form && form.elements.icone;
      const b = boutons.find((x) => x.dataset.symbole === logo.symbole);
      if (ic && b && logo.symbole !== "lettre") ic.value = b.dataset.icone;
      zone.dispatchEvent(new CustomEvent("logo:change", { bubbles: true, detail: { ...logo } }));
    }
    boutons.forEach((b) => b.addEventListener("click", () => { logo.symbole = b.dataset.symbole; rendre(); }));
    touche.addEventListener("change", () => { logo.touche = touche.checked; rendre(); });
    lettre.addEventListener("input", () => {
      logo.lettre = lettre.value.trim().slice(0, 2).toUpperCase() || logo.lettre;
      if (logo.symbole !== "lettre") logo.symbole = "lettre";
      rendre();
    });
    // La lettre par défaut suit le nom du site tant qu'on ne l'a pas touchée.
    const nom = form && form.elements.nom;
    let lettreTouchee = false;
    lettre.addEventListener("input", () => { lettreTouchee = true; });
    if (nom) nom.addEventListener("input", () => {
      if (lettreTouchee) return;
      const l = (nom.value.trim()[0] || "").toUpperCase();
      if (l) { logo.lettre = l; lettre.value = l; rendre(); }
    });
    zone.logo = () => ({ ...logo });
  }

  const go = () => document.querySelectorAll("[data-logo-choix]").forEach(brancher);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  window.HubLogos = { dessiner };
})();

/* Paramètres → Logo du hub : enregistrer le choix. */
(() => {
  "use strict";
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-logo-hub-enregistrer]");
    if (!b) return;
    const zone = b.closest("[data-logo-hub]").querySelector("[data-logo-choix]");
    Encre.occupe(b, async () => {
      try {
        const d = await Hub.api("PUT", "/api/logos/hub", zone.logo ? zone.logo() : {});
        document.querySelectorAll(".marque.logo-m").forEach((m) => { m.innerHTML = d.svg; });
        Encre.toast("Logo enregistré. Les sites le prennent à leur prochain passage.");
      } catch (err) { Encre.toastErr(err); }
    });
  });
})();
