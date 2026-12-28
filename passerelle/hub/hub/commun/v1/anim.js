/* =========================================================================
   Interface commune v1 : les blocs d'animation (choisis un à un par Noë, 26/12/2026).

   Mode d'emploi, un exemple par bloc : passerelle/docs/animations.md. Les mêmes sur tous les sites : un site
   s'en sert (Anim.xxx), il n'en écrit pas. S'il en manque une, on la demande au projet Hub, qui l'ajoute ici.
   Ce qui bouge tout seul (boutons, menus, pages…) est posé par gestes.js.

   Règles : aucune bibliothèque ; on n'anime que la position, la taille à l'écran et l'opacité (fluide sur
   téléphone) ; « Moins d'animations » (réglage d'Encre ou de l'appareil) montre tout de suite le résultat ;
   sans ce fichier, la page reste lisible ; jamais de style="…" dans le HTML (sites à la sécurité stricte).
   ========================================================================= */
(() => {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg";
  const Anim = { vitesse: 1, forcer: false };      // 1.5 (« calme ») le 26/12 ; 1 depuis le 27/12 : Noë sentait une attente
  Anim.reduit = () => !Anim.forcer && (document.documentElement.dataset.mouvement === "reduit"
    || matchMedia("(prefers-reduced-motion: reduce)").matches);

  /* Un vrai ressort (masse 1) écrit en courbe CSS linear() ; courbe simple pour un vieux navigateur. */
  const sait = window.CSS && CSS.supports && CSS.supports("transition-timing-function", "linear(0, 1)");
  function ressort(amorti) {
    if (!sait) return "cubic-bezier(.3, 1.4, .5, 1)";
    const w = 6.9 / amorti, wd = w * Math.sqrt(1 - amorti * amorti), pts = [];
    for (let i = 0; i <= 40; i++) {
      const t = i / 40;
      pts.push(i === 40 ? 1 : +(1 - Math.exp(-amorti * w * t) * (Math.cos(wd * t) + (amorti * w / wd) * Math.sin(wd * t))).toFixed(4));
    }
    return `linear(${pts.join(", ")})`;
  }
  const VIF = ressort(.45), DOUX = ressort(.7), SORTIE = "cubic-bezier(.2, .8, .2, 1)";

  function joue(el, images, duree, o = {}) {
    if (!el || Anim.reduit()) return { finished: Promise.resolve(), cancel() {} };
    const a = el.animate(images, { duration: duree * Anim.vitesse, delay: (o.delai || 0) * Anim.vitesse, easing: o.courbe || SORTIE,
      fill: o.garder ? "both" : "backwards", iterations: o.fois || 1, direction: o.sens || "normal" });
    a.finished.catch(() => {});       // une animation annulée n'est pas une erreur
    return a;
  }
  const creer = (cls, dans, tag = "span") => { const e = document.createElement(tag); e.className = cls; e.setAttribute("aria-hidden", "true"); dans.append(e); return e; };
  const trait = (el) => { el.setAttribute("pathLength", "1"); el.style.strokeDasharray = "1"; };

  /* ---------------------------------------------------------------- boutons */
  /* Le bouton gonfle sous le doigt, une lumière suit le doigt dessous, et il se laisse un peu tirer (comme les boutons d'iOS 26). */
  Anim.appui = (el) => {
    el.classList.add("an-hote");
    const l = creer("an-lampe", el); let x0 = 0, y0 = 0, tient = false, pose = "";
    const mettre = (t, d) => { el.style.transition = `transform ${d}s cubic-bezier(.2, .8, .2, 1)`; el.style.transform = pose = t; };
    const lampe = (x, y) => { l.style.left = x + "px"; l.style.top = y + "px"; };
    const bas = (x, y) => { tient = true; x0 = x; y0 = y; lampe(x, y); l.classList.add("on"); if (!Anim.reduit()) mettre("scale(1.07)", .16); };
    const haut = () => { if (!tient) return; tient = false; l.classList.remove("on"); el.style.transition = "none"; el.style.transform = ""; joue(el, [{ transform: pose || "none" }, { transform: "none" }], 700, { courbe: VIF }); pose = ""; };
    const ici = (e) => { const r = el.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * el.offsetWidth, (e.clientY - r.top) / r.height * el.offsetHeight]; };
    el.addEventListener("pointerdown", (e) => bas(...ici(e)));
    el.addEventListener("pointermove", (e) => { if (!tient || Anim.reduit()) return; const [x, y] = ici(e); lampe(x, y); const dx = x - x0, dy = y - y0; mettre(`translate(${dx * .09}px, ${dy * .12}px) scale(${1.07 + Math.min(.05, Math.abs(dx) / 1600)}, ${1.07 - Math.min(.04, Math.abs(dx) / 1800)})`, .08); });
    for (const e of ["pointerup", "pointercancel", "pointerleave"]) el.addEventListener(e, haut);
    return () => { const w = el.offsetWidth, h = el.offsetHeight; bas(w * .25, h / 2); let i = 0; const t = setInterval(() => { if (!tient || ++i > 12) return clearInterval(t); lampe(w * (.25 + i * .045), h / 2); }, 28); setTimeout(haut, 460); };
  };
  /* Le bouton se resserre en rond, un anneau tourne, la coche se dessine, puis il se rouvre (« non » si la promesse échoue). */
  Anim.repondre = async (btn, promesse) => {
    if (btn.dataset.anOccupe) return;
    btn.dataset.anOccupe = "1"; btn.classList.add("an-hote");
    const dedans = [...btn.childNodes].filter((n) => !(n.classList && n.classList.contains("an-lampe"))), boite = document.createElement("span");
    boite.className = "an-mot"; boite.append(...dedans); btn.append(boite);
    const couche = creer("an-couche", btn), h = btn.offsetHeight, w = btn.offsetWidth;
    const dessin = (d) => { couche.innerHTML = `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`; return couche.firstChild; };
    const large = `inset(0px 0px round ${getComputedStyle(btn).borderTopLeftRadius})`, rond = `inset(0px ${(w - h) / 2}px round ${h / 2}px)`;
    boite.style.opacity = "0";
    joue(boite, [{ opacity: 1, transform: "none", filter: "blur(0px)" }, { opacity: 0, transform: "scale(.7)", filter: "blur(5px)" }], 220);
    const forme = joue(btn, [{ clipPath: large }, { clipPath: rond }], 520, { courbe: DOUX, garder: true });
    const tour = joue(dessin("M12 4a8 8 0 1 0 8 8"), [{ transform: "rotate(0)" }, { transform: "rotate(360deg)" }], 750, { courbe: "linear", fois: Infinity });
    let bon = true, r;
    try { r = await promesse; } catch (e) { bon = false; r = e; }
    tour.cancel();
    if (bon) {
      const c = dessin("m5 12.5 4.5 4.5L19 7.5").firstChild;
      trait(c);
      joue(btn, [{ transform: "scale(.88)" }, { transform: "none" }], 650, { courbe: VIF });
      joue(c, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], 320);
      await new Promise((f) => setTimeout(f, 900 * Anim.vitesse));
    }
    couche.remove(); boite.style.opacity = "";
    joue(btn, [{ clipPath: rond }, { clipPath: large }], 560, { courbe: DOUX }); forme.cancel();
    joue(boite, [{ opacity: 0, transform: "scale(.7)", filter: "blur(5px)" }, { opacity: 1, transform: "none", filter: "blur(0px)" }], 320);
    if (!bon) Anim.secouer(btn);
    boite.replaceWith(...boite.childNodes); delete btn.dataset.anOccupe;
    if (!bon) throw r;
    return r;
  };
  /* Un anneau s'ouvre et des gouttes filent autour. */
  Anim.eclater = (el, n = 10) => {
    if (Anim.reduit()) return;
    const teintes = ["--accent", "--sw-rose", "--sw-or", "--sw-corail"], rond = creer("an-eclat an-cercle", el);
    joue(rond, [{ transform: "scale(.3)", opacity: 1 }, { transform: "scale(1.35)", opacity: 0 }], 560).finished.then(() => rond.remove(), () => rond.remove());
    for (let i = 0; i < n; i++) {
      const p = creer("an-eclat", el), a = (i / n) * 360 + 18, d = i % 2 ? 40 : 54, t = (x, l, h) => `rotate(${a}deg) translateX(${x}px) scale(${l}, ${h})`;
      p.style.background = `var(${teintes[i % 4]})`;
      joue(p, [{ transform: t(16, .3, .3), opacity: 1 }, { transform: t(d * .72, 2.3, .8), opacity: 1, offset: .35 }, { transform: t(d, .2, .2), opacity: 0 }], 720).finished.then(() => p.remove(), () => p.remove());
    }
  };
  Anim.gonfler = (el) => joue(el, [{ transform: "scale(.35, .2)" }, { transform: "none" }], 800, { courbe: VIF });
  Anim.secouer = (el) => joue(el, [0, -16, 14, -11, 8, -5, 2, 0].map((x) => ({ transform: `translateX(${x}px)`, easing: "ease-in-out" })), 560, { courbe: "linear" });
  Anim.sonner = (el) => { el.style.transformOrigin = "50% 12%"; return joue(el, [0, 20, -17, 13, -9, 5, -2, 0].map((d) => ({ transform: `rotate(${d}deg)` })), 950, { courbe: "ease-in-out" }); };

  /* ---------------------------------------------------------------- arrivée */
  /* Les cartes arrivent floues et se posent une à une. */
  /* Tout ce qui se voit arrive ensemble, dans l'ordre, sans oublier personne : plus il y en a, plus elles se suivent de
     près (la dernière part toujours vite), et sans flou au-delà de 8. Jamais de trou dans la page. */
  Anim.cascade = (el) => {
    const vus = [...el.children].filter((e) => { const r = e.getBoundingClientRect(); return r.height && r.top < innerHeight && r.bottom > 0; });
    const pas = Math.min(40, 200 / Math.max(1, vus.length - 1)), flou = (n) => (vus.length > 8 ? {} : { filter: `blur(${n}px)` });
    vus.forEach((e, i) => {
      if (e._anCascade > performance.now() - 700) return;       // le site et le hub l'ont demandée ensemble : une seule fois
      e._anCascade = performance.now();
      joue(e, [{ opacity: 0, transform: "translateY(20px) scale(.95)", ...flou(5) }, { opacity: 1, ...flou(0), offset: .5 },
      { opacity: 1, transform: "none", ...flou(0) }], 460, { delai: i * pas, courbe: DOUX });
    });
  };
  Anim.mots = (el) => {
    if (!el.querySelector(".an-mot")) {
      const mots = el.textContent.trim().split(/\s+/);
      el.textContent = "";
      mots.forEach((m, i) => { if (i) el.append(" "); const s = document.createElement("span"); s.className = "an-mot"; s.textContent = m; el.append(s); });
    }
    [...el.children].forEach((s, i) => joue(s, [{ opacity: 0, transform: "translateY(.35em) scale(.96)", filter: "blur(11px)" }, { opacity: 1, transform: "none", filter: "blur(0px)" }], 460, { delai: i * 50 }));
  };
  Anim.dessiner = (svg) => [...svg.querySelectorAll("path, circle, rect, line")].forEach((p, i) => {
    trait(p); joue(p, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], 900, { delai: i * 180, courbe: "ease-in-out" }).finished.then(() => { p.style.strokeDasharray = ""; }, () => {});
  });
  /* Une lumière de la couleur choisie fait le tour du bord. */
  Anim.reflet = (el) => {
    if (Anim.reduit()) return;
    el.classList.add("an-hote");
    const r = creer("an-contour", el), i = creer("", r, "i"), fin = () => r.remove();
    joue(r, [{ opacity: 0 }, { opacity: 1, offset: .18 }, { opacity: 1, offset: .72 }, { opacity: 0 }], 2000, { courbe: "linear" });
    joue(i, [{ transform: "rotate(0deg)" }, { transform: "rotate(400deg)" }], 2000, { courbe: "cubic-bezier(.4, .1, .4, 1)" }).finished.then(fin, fin);
  };

  /* --------------------------------------------------------------- chiffres */
  Anim.compter = (el, vers, { de = 0, decimales = 0, avant = "", apres = "" } = {}) => {
    const ecrire = (v) => { el.textContent = avant + v.toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales }) + apres; };
    const n = el.anTour = (el.anTour || 0) + 1, duree = 1100 * Anim.vitesse;
    if (Anim.reduit()) return ecrire(vers);
    let debut = 0;
    const pas = (t) => {
      if (el.anTour !== n) return;              // relancé entre-temps
      debut = debut || t;
      const k = Math.min(1, (t - debut) / duree);
      ecrire(de + (vers - de) * (1 - (1 - k) ** 4));
      if (k < 1) requestAnimationFrame(pas);
    };
    ecrire(de); requestAnimationFrame(pas);
  };
  /* Seuls les chiffres qui changent bougent : l'ancien part flou, le nouveau arrive de l'autre côté. */
  Anim.rouler = (el, texte) => {
    texte = String(texte);
    const avant = el.dataset.anTexte || "", nombre = (t) => +t.replace(/[^\d,]/g, "").replace(",", "."), sens = nombre(texte) >= nombre(avant) ? 1 : -1;
    el.classList.add("an-rouler"); el.dataset.anTexte = texte;
    el.setAttribute("role", "img"); el.setAttribute("aria-label", texte); el.textContent = "";
    let rang = 0;
    [...texte].reverse().forEach((c, k) => {
      const boite = document.createElement("span"), neuf = document.createElement("i"), v = avant[avant.length - 1 - k];
      boite.setAttribute("aria-hidden", "true"); neuf.textContent = c; boite.append(neuf); el.prepend(boite);
      if (!avant || v === c) return;
      const delai = rang++ * 45, loin = (n) => ({ opacity: 0, transform: `translateY(${n * .62}em) scale(.7)`, filter: "blur(6px)" }), la = { opacity: 1, transform: "none", filter: "blur(0px)" };
      joue(neuf, [loin(sens), la], 620, { delai, courbe: DOUX });
      if (v && !Anim.reduit()) { const vieux = document.createElement("i"); vieux.textContent = v; boite.append(vieux); joue(vieux, [la, loin(-sens)], 300, { delai, garder: true }).finished.then(() => vieux.remove(), () => vieux.remove()); }
    });
  };
  /* Anneaux l'un dans l'autre, comme sur une montre : valeurs = [82, 64, 40]. */
  Anim.anneaux = (el, valeurs) => {
    const c = valeurs.map((_, i) => `<circle cx="50" cy="50" r="${43 - i * 13}"/><circle class="v v${i}" cx="50" cy="50" r="${43 - i * 13}" pathLength="100"/>`).join("");
    el.innerHTML = `<svg class="an-anneaux" viewBox="0 0 100 100" aria-hidden="true">${c}</svg>`;
    el.querySelectorAll(".v").forEach((e, i) => { const v = Math.max(0, Math.min(100, valeurs[i])); e.style.strokeDasharray = `${v} 100`; joue(e, [{ strokeDasharray: "0 100" }, { strokeDasharray: `${v} 100` }], 1300, { delai: i * 130, courbe: DOUX }); });
  };
  /* Où en est un pourcentage (Noë, 28/12/2026) : « bon », « moyen » (orange) ou « bas » (corail). seuils = [20, 50] : corail
     sous 20, orange sous 50. Dans l'autre sens ([90, 75], un disque REMPLI) : corail à partir de 90, orange à partir de 75. */
  Anim.niveau = (v, seuils) => {
    const s = (Array.isArray(seuils) ? seuils : String(seuils ?? "").replace(/,/g, ".").split(/[;\s]+/)).filter((x) => x !== "").map(Number).filter(Number.isFinite);
    const [bas, moyen] = s.length > 1 ? s : s.length ? [s[0], s[0]] : [20, 50], trop = (x) => (bas > moyen ? v >= x : v < x);
    return trop(bas) ? "bas" : trop(moyen) ? "moyen" : "bon";
  };
  /* Une seule couleur (celle choisie), ou trois avec { seuils: [20, 50] }. Un nouveau chiffre repart de l'ancien. */
  Anim.anneau = (el, pour100, { seuils = null } = {}) => {
    const v = Math.max(0, Math.min(100, +pour100 || 0));
    let svg = el.querySelector(".an-anneau");
    const avant = svg ? +svg.dataset.v || 0 : 0;
    if (!svg) {
      el.innerHTML = `<svg class="an-anneau" viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="44"/><circle cx="50" cy="50" r="44" pathLength="100"/></svg>`;
      svg = el.firstChild;
    }
    const c = svg.lastChild;
    svg.dataset.v = v;
    if (seuils === null) delete svg.dataset.niveau; else svg.dataset.niveau = Anim.niveau(v, seuils);
    c.style.strokeDasharray = `${v} 100`;
    if (avant !== v) joue(c, [{ strokeDasharray: `${avant} 100` }, { strokeDasharray: `${v} 100` }], 1100);
  };
  Anim.courbe = (el, valeurs, dire = (v) => v) => {
    const l = el.clientWidth, h = el.clientHeight, m = 7, min = Math.min(...valeurs), max = Math.max(...valeurs);
    const pts = valeurs.map((v, i) => [m + i * (l - 2 * m) / (valeurs.length - 1), h - m - (v - min) / (max - min || 1) * (h - 2 * m)]);
    const d = pts.map(([x, y], i) => { if (!i) return `M${x} ${y}`; const [px, py] = pts[i - 1], c = (px + x) / 2; return `C${c} ${py} ${c} ${y} ${x} ${y}`; }).join("");
    const [fx, fy] = pts[pts.length - 1];
    el.innerHTML = `<svg class="an-courbe" viewBox="0 0 ${l} ${h}" aria-hidden="true"><path class="a" d="${d}V${h}H${m}Z"/><path class="t" d="${d}"/><circle class="b" cx="${fx}" cy="${fy}" r="6"/></svg>`;
    const [a, t, p] = el.firstChild.children;
    trait(t);
    joue(t, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], 520, { courbe: "ease-out" });
    joue(a, [{ opacity: 0 }, { opacity: 1 }], 300, { delai: 300 });
    joue(p, [{ transform: "scale(0)" }, { transform: "none" }], 400, { delai: 420, courbe: VIF });
    /* le doigt suit la courbe : un trait et la valeur dans une bulle */
    const regle = creer("an-regle", el), bulle = creer("an-valeur an-verre", el); let tient = false, rang = -1;
    const voir = (x) => {
      const r = Math.max(0, Math.min(1, (x - m) / (l - 2 * m))) * (pts.length - 1), i = Math.round(r); if (i === rang) return; rang = i;
      const [cx, cy] = pts[i], L = 58, bx = Math.max(0, Math.min(l - L, cx - L / 2));
      bulle.textContent = dire(valeurs[i], i); regle.style.transform = `translateX(${cx}px)`; bulle.style.transform = `translateX(${bx}px)`; p.style.transition = "cx .22s, cy .22s"; p.setAttribute("cx", cx); p.setAttribute("cy", cy); p.style.cx = cx + "px"; p.style.cy = cy + "px";
    };
    const lache = () => { if (!tient) return; tient = false; el.classList.remove("an-tenu"); voir(l); rang = -1; };
    el.classList.add("an-suivi"); el.classList.remove("an-tenu");
    el.onpointerdown = (e) => { tient = true; el.classList.add("an-tenu"); voir(e.clientX - el.getBoundingClientRect().left); };
    el.onpointermove = (e) => { if (e.pointerType === "mouse" && !tient) el.onpointerdown(e); else if (tient) voir(e.clientX - el.getBoundingClientRect().left); };
    el.onpointerup = el.onpointercancel = el.onpointerleave = lache;
    return { montrer: (k) => { tient = true; el.classList.add("an-tenu"); voir(k * l); }, lacher: lache };
  };

  /* -------------------------------------------------------- listes et menus */
  /* La pastille s'étire comme une goutte jusqu'au choix ; on peut aussi la faire glisser au doigt. */
  Anim.segments = (seg) => {
    seg.classList.add("an-seg");
    const p = creer("an-pilule", seg);
    let avant = null, tient = false;
    const placer = (glisse) => {
      const b = seg.querySelector("button.on");
      if (!b) return;
      const x = { l: b.offsetLeft, w: b.offsetWidth }, t = (n) => `translateX(${n}px)`;
      Object.assign(p.style, { width: x.w + "px", height: b.offsetHeight + "px", top: b.offsetTop + "px", transform: t(x.l) });
      if (glisse && avant && avant.l !== x.l) { const g = Math.min(avant.l, x.l), w = Math.abs(avant.l - x.l) + x.w;
        joue(p, [{ transform: t(avant.l), width: avant.w + "px" }, { transform: `${t(g + w * .05)} scaleY(.84)`, width: w * .9 + "px", offset: .36 }, { transform: t(x.l) + " scaleY(1.06)", width: x.w + "px", offset: .72 }, { transform: t(x.l), width: x.w + "px" }], 580, { courbe: "cubic-bezier(.35, .7, .25, 1)" }); }
      avant = x;
    };
    seg.addEventListener("pointerdown", () => { tient = true; });
    seg.addEventListener("pointermove", (e) => { if (!e.buttons) tient = false; if (!tient) return; const b = [...seg.querySelectorAll("button")].find((x) => { const r = x.getBoundingClientRect(); return e.clientX >= r.left && e.clientX < r.right; }); if (b && !b.classList.contains("on")) b.click(); });
    for (const n of ["pointerup", "pointercancel"]) seg.addEventListener(n, () => { tient = false; });
    placer(); new ResizeObserver(() => placer()).observe(seg);
    return () => placer(true);
  };
  /* Change l'ordre (ou le contenu) d'une liste dans fn() : chaque ligne glisse de son ancienne place à la nouvelle. */
  Anim.ranger = (liste, fn) => {
    const avant = new Map([...liste.children].map((e) => [e, e.getBoundingClientRect().top]));
    fn();
    [...liste.children].forEach((e, i) => {
      if (!avant.has(e)) return joue(e, [{ opacity: 0, transform: "scale(.94)" }, { opacity: 1, transform: "none" }], 420, { courbe: DOUX });
      const dy = avant.get(e) - e.getBoundingClientRect().top;
      if (dy) joue(e, [{ transform: `translateY(${dy}px)` }, { transform: "none" }], 560, { delai: i * 15, courbe: DOUX });
    });
  };
  Anim.retirer = async (el) => {
    const liste = el.parentElement;
    await joue(el, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(-100%)" }], 260, { courbe: "cubic-bezier(.4, 0, .8, .6)", garder: true }).finished.catch(() => {});
    if (el.isConnected) Anim.ranger(liste, () => el.remove());
  };
  /* Tirer une ligne vers la gauche montre « Supprimer » ; tirée loin, elle part. ligne : .an-ligne > button.an-suppr + .li */
  Anim.balayer = (ligne, faire = () => Anim.retirer(ligne)) => {
    const [b, li] = ligne.children, REPOS = 72; let x = 0, dep = 0, x0 = 0, y0 = 0, tient = false, sur = false, parti = false;
    const poser = () => { li.style.transform = `translateX(${x}px)`; b.style.width = Math.max(0, -x) + "px"; };
    const vers = (n) => { const de = x; x = n; poser(); joue(li, [{ transform: `translateX(${de}px)` }, { transform: `translateX(${n}px)` }], 520, { courbe: DOUX }); joue(b, [{ width: Math.max(0, -de) + "px" }, { width: Math.max(0, -n) + "px" }], 520, { courbe: SORTIE }); };
    const partir = async () => { if (parti) return; parti = true; vers(-ligne.offsetWidth - 20); await new Promise((f) => setTimeout(f, Anim.reduit() ? 0 : 230 * Anim.vitesse)); faire(); };
    li.addEventListener("pointerdown", (e) => { tient = true; sur = false; x0 = e.clientX; y0 = e.clientY; dep = x; });
    li.addEventListener("pointermove", (e) => {
      if (!tient || parti) return;
      const d = e.clientX - x0;
      if (!sur) { if (Math.abs(d) < 6 || Math.abs(d) < Math.abs(e.clientY - y0)) return; sur = true; li.setPointerCapture(e.pointerId); }
      x = dep + d; if (x > 0) x = Math.sqrt(x) * 2; poser(); ligne.classList.toggle("loin", x < -ligne.offsetWidth * .55);
    });
    const lache = () => { if (!tient) return; tient = false; if (!sur || parti) return; if (x < -ligne.offsetWidth * .55) partir(); else vers(x < -REPOS / 2 ? -REPOS : 0); };
    li.addEventListener("pointerup", lache); li.addEventListener("pointercancel", lache); b.addEventListener("click", partir);
    return { montrer: () => vers(-REPOS), fermer: () => vers(0), partir };
  };
  /* Ranger une liste au doigt : on prend la ligne par sa poignée, elle se soulève, les autres font la place. */
  Anim.deplacer = (liste, poignee = ".an-poignee", fini = () => {}) => {
    let el = null, y0 = 0, y = 0;
    liste.addEventListener("pointerdown", (e) => { const p = e.target.closest(poignee); if (!p || el) return; e.preventDefault(); el = p.closest(".li"); y0 = e.clientY; y = 0; liste.classList.add("an-tri"); el.classList.add("an-leve"); p.setPointerCapture(e.pointerId); });
    liste.addEventListener("pointermove", (e) => {
      if (!el) return;
      y = e.clientY - y0;
      for (const [v, bas] of [[el.previousElementSibling, false], [el.nextElementSibling, true]]) {
        if (!v || (bas ? y < v.offsetHeight / 2 : y > -v.offsetHeight / 2)) continue;
        const a = v.offsetTop, h = el.offsetTop;
        if (bas) el.before(v); else el.after(v);          // on bouge la voisine, jamais la ligne tenue
        const saut = el.offsetTop - h; y0 += saut; y -= saut;
        joue(v, [{ transform: `translateY(${a - v.offsetTop}px)` }, { transform: "none" }], 460, { courbe: DOUX });
        break;
      }
      el.style.transform = `translateY(${y}px) scale(1.03)`;
    });
    const lache = () => { if (!el) return; const e = el; el = null; e.style.transform = ""; e.classList.remove("an-leve"); joue(e, [{ transform: `translateY(${y}px) scale(1.03)` }, { transform: "none" }], 520, { courbe: DOUX }).finished.then(() => { if (!el) liste.classList.remove("an-tri"); }, () => {}); fini(); };
    for (const n of ["pointerup", "pointercancel"]) liste.addEventListener(n, lache);
  };
  Anim.plier = (el, ouvrir) => {
    const de = el.hidden ? 0 : el.getBoundingClientRect().height;
    if (el.anPli) el.anPli.cancel();
    el.hidden = false; el.style.overflow = "hidden";
    const vers = ouvrir ? el.scrollHeight : 0, flou = { opacity: 0, transform: "translateY(-12px) scale(.97)", filter: "blur(7px)" }, net = { opacity: 1, transform: "none", filter: "blur(0px)" };
    const a = el.anPli = joue(el, [{ height: de + "px" }, { height: vers + "px" }], ouvrir ? 560 : 320, { garder: true, courbe: ouvrir ? DOUX : SORTIE });
    [...el.children].forEach((x, i) => joue(x, ouvrir ? [flou, net] : [net, flou], ouvrir ? 460 : 220, { delai: ouvrir ? 50 + i * 40 : 0 }));
    a.finished.then(() => { el.hidden = !ouvrir; el.style.overflow = ""; a.cancel(); el.anPli = null; }, () => {});
  };

  /* --------------------------------------------------------- grands moments */
  Anim.confettis = (x, y) => {
    if (Anim.reduit()) return;
    const c = creer("an-fete", document.body, "canvas"), q = c.getContext("2d"), s = getComputedStyle(document.documentElement);
    const k = Math.min(2, devicePixelRatio || 1), l = innerWidth, h = innerHeight;
    c.width = l * k; c.height = h * k; q.scale(k, k);
    const teintes = ["--accent", "--sw-rose", "--sw-or", "--sw-corail", "--ok"].map((n) => s.getPropertyValue(n).trim());
    const bouts = Array.from({ length: 90 }, (_, i) => {
      const a = -Math.PI / 2 + (Math.random() - .5) * 2, v = 380 + Math.random() * 520;
      return { x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: Math.random() * 6, vr: (Math.random() - .5) * 14, t: 5 + Math.random() * 6, c: teintes[i % 5], f: i % 3 === 0, s: Math.random() * 6 };
    });
    let t0 = 0, avant = 0;
    const pas = (t) => {
      t0 = t0 || t; const dt = Math.min(.032, (t - (avant || t)) / 1000) / Anim.vitesse, age = (t - t0) / 1000 / Anim.vitesse; avant = t;
      q.clearRect(0, 0, l, h); q.globalAlpha = Math.max(0, Math.min(1, (2.2 - age) * 2));
      for (const b of bouts) {
        b.vy += 1150 * dt; b.vx *= 1 - 1.4 * dt; b.vy *= 1 - .9 * dt; b.x += (b.vx + Math.sin(age * 5 + b.s) * 45) * dt; b.y += b.vy * dt; b.r += b.vr * dt;
        q.save(); q.translate(b.x, b.y); q.rotate(b.r); q.scale(1, Math.cos(b.r * 1.7)); q.fillStyle = b.c; q.beginPath(); if (b.f) q.ellipse(0, 0, b.t * .42, b.t * .42, 0, 0, 7); else q.roundRect ? q.roundRect(-b.t / 2, -b.t / 4, b.t, b.t / 2, b.t / 5) : q.rect(-b.t / 2, -b.t / 4, b.t, b.t / 2); q.fill(); q.restore();
      }
      if (age < 2.2) requestAnimationFrame(pas); else c.remove();
    };
    requestAnimationFrame(pas);
  };
  Anim.incliner = (el, force = 14) => {
    el.classList.add("an-incline");
    const lueur = creer("an-lueur", el);
    let cadre = null, e = null;
    const poser = (px, py, r) => {
      el.style.transition = "transform .1s linear";
      el.style.transform = `perspective(600px) rotateX(${(.5 - py) * force}deg) rotateY(${(px - .5) * force}deg) scale(1.03)`;
      el.style.boxShadow = `${(.5 - px) * 34}px ${18 + (.5 - py) * 22}px 34px -6px rgba(0, 0, 0, .45)`; el.style.setProperty("--an-px", (px - .5).toFixed(3)); el.style.setProperty("--an-py", (py - .5).toFixed(3));
      Object.assign(lueur.style, { opacity: "1", left: px * r.width + "px", top: py * r.height + "px" });
    };
    const lacher = () => { cancelAnimationFrame(cadre); cadre = null; cadreRect = null; el.style.transition = "transform .6s cubic-bezier(.2, .8, .2, 1)"; el.style.transform = el.style.boxShadow = ""; el.style.setProperty("--an-px", 0); el.style.setProperty("--an-py", 0); lueur.style.opacity = "0"; };
    let cadreRect = null;
    const borne = (v) => Math.max(0, Math.min(1, v));
    const bouge = (ev) => {
      if (Anim.reduit()) return;
      e = ev; cadreRect = cadreRect || el.getBoundingClientRect();
      cadre = cadre || requestAnimationFrame(() => { cadre = null; if (cadreRect) poser(borne((e.clientX - cadreRect.left) / cadreRect.width), borne((e.clientY - cadreRect.top) / cadreRect.height), cadreRect); });
    };
    el.addEventListener("pointerdown", bouge); el.addEventListener("pointermove", bouge);
    for (const n of ["pointerup", "pointerleave", "pointercancel"]) el.addEventListener(n, lacher);
    return () => {              // un petit tour tout seul, pour montrer
      if (Anim.reduit()) return;
      const r = { width: el.offsetWidth, height: el.offsetHeight }, v = Anim.vitesse;
      [[.1, .2], [.9, .2], [.9, .85], [.15, .85]].forEach(([x, y], i) => setTimeout(() => { poser(x, y, r); el.style.transition = `transform ${.3 * v}s ease-in-out`; }, i * 300 * v));
      setTimeout(lacher, 1250 * v);
    };
  };
  Anim.attendre = (el) => {
    el.innerHTML = '<span class="an-points" aria-hidden="true"><i></i><i></i><i></i></span>';
    const l = [...el.querySelectorAll("i")].map((p, i) => joue(p, [{ transform: "none", opacity: .45 }, { transform: "translateY(-11px)", opacity: 1, offset: .3 }, { transform: "none", opacity: .45, offset: .6 }, { transform: "none", opacity: .45 }], 1150, { delai: i * 140, courbe: "ease-in-out", fois: Infinity }));
    return () => l.forEach((a) => a.cancel());
  };
  Anim.flotter = (el) => { const a = joue(el, [{ transform: "translateY(5px) rotate(-3deg)" }, { transform: "translateY(-7px) rotate(3deg)" }], 1900, { courbe: "ease-in-out", fois: Infinity, sens: "alternate" }); return () => a.cancel(); };

  Anim.outils = { joue, creer, trait, VIF, DOUX, SORTIE };

  document.documentElement.style.setProperty("--an-ressort", DOUX);
  const borne = (v, a, b) => Math.max(a, Math.min(b, v));

  /* ------------------------------------------------------------------ pages */
  const EFFETS = {
    glisse: [[{ transform: "none", opacity: 1 }, { transform: "translateX(-28%)", opacity: .45 }], [{ transform: "translateX(100%)" }, { transform: "none" }]],
    approche: [[{ transform: "none", opacity: 1 }, { transform: "scale(1.07)", opacity: 0 }], [{ transform: "scale(.92)", opacity: 0 }, { transform: "none", opacity: 1 }]],
    pile: [[{ transform: "none", opacity: 1, borderRadius: "0px" }, { transform: "scale(.9) translateY(-2%)", opacity: .35, borderRadius: "24px" }], [{ transform: "translateY(100%)", borderRadius: "28px" }, { transform: "none", borderRadius: "0px" }]],
  };
  /* Passe de l'ancienne page à la nouvelle. retour = true rejoue l'effet à l'envers. Un nouvel appel coupe le précédent. */
  Anim.page = (ancienne, nouvelle, effet = "glisse", retour = false) => {
    if (ancienne === nouvelle) return;
    const boite = nouvelle.parentElement;
    if (boite.anPage) boite.anPage();
    const [sort, entre] = EFFETS[effet], env = (l) => [...l].reverse(), o = { courbe: "cubic-bezier(.3, .75, .15, 1)" };
    nouvelle.hidden = false;
    ancienne.style.zIndex = retour ? 2 : 1; nouvelle.style.zIndex = retour ? 1 : 2;
    const l = [joue(ancienne, retour ? env(entre) : sort, 480, o), joue(nouvelle, retour ? env(sort) : entre, 480, o)];
    const fin = boite.anPage = () => { if (boite.anPage !== fin) return; boite.anPage = null; ancienne.hidden = true; ancienne.style.zIndex = nouvelle.style.zIndex = ""; l.forEach((a) => a.cancel()); };
    l[1].finished.then(fin, () => {});
  };

  /* « grand » s'ouvre depuis « petit » et y retourne : le contenu grandit d'un bloc, les coins restent ronds, et on peut
     refermer en plein mouvement. Rend { fermer }. */
  Anim.deployer = (grand, petit, { rayon = 18, rayonFin = 0, duree = 520 } = {}) => {
    if (grand.anFin) grand.anFin();
    grand.hidden = false;
    const g = grand.getBoundingClientRect(), p = petit.getBoundingClientRect(), s = p.width / g.width;
    const bas = Math.max(0, g.height - p.height / s);
    const copie = petit.cloneNode(true);
    copie.removeAttribute("id"); copie.setAttribute("aria-hidden", "true"); copie.tabIndex = -1;
    Object.assign(copie.style, { position: "absolute", zIndex: "50", left: "0", top: "0", margin: "0", width: p.width + "px", height: p.height + "px", transform: `scale(${1 / s})`, transformOrigin: "0 0", pointerEvents: "none", opacity: "0" });
    grand.append(copie); petit.style.visibility = "hidden";
    grand.style.transformOrigin = "0 0";
    const o = { garder: true, courbe: "cubic-bezier(.32, .72, 0, 1)" };
    const l = [joue(grand, [{ transform: `translate(${p.left - g.left}px, ${p.top - g.top}px) scale(${s})`, clipPath: `inset(0px 0px ${bas}px 0px round ${rayon / s}px)` },
      { transform: "none", clipPath: `inset(0px 0px 0px 0px round ${rayonFin}px)` }], duree, o),
    joue(copie, [{ opacity: 1 }, { opacity: 0, offset: .45 }, { opacity: 0 }], duree, { garder: true, courbe: "linear" })];
    const ranger = (ouvert) => { l.forEach((a) => a.cancel()); copie.remove(); if (!ouvert) { grand.hidden = true; petit.style.visibility = ""; } grand.style.transformOrigin = ""; };
    let ferme = false;
    grand.anFin = () => { ranger(false); grand.anFin = null; };
    return { fermer: () => new Promise((fait) => {
      if (ferme) return fait();
      ferme = true;
      const fini = () => { if (grand.anFin) grand.anFin(); fait(); };
      if (!l[0].reverse) return fini();
      grand.style.transformOrigin = "0 0";
      l.forEach((a) => { a.playbackRate = -1.25; a.play(); });
      l[0].finished.then(fini, fini);
    }) };
  };

  /* ------------------------------------------------------------- chargements */
  const boucle = (el, images, duree, courbe = "linear", o = {}) => joue(el, images, duree, { courbe, fois: Infinity, ...o });
  /* Le logo d'un site se dessine au trait, se remplit, puis s'efface et recommence, tant qu'on attend. Rend stop(). */
  Anim.logo = (el, logo) => {
    el.innerHTML = `<div class="an-logo">${logo}</div>`;
    if (Anim.reduit()) return () => {};
    const f = [...el.querySelector("svg").children], n = Math.max(1, f.length - 1), doux = "cubic-bezier(.45, 0, .3, 1)";
    const l = f.map((e, i) => {
      const L = Math.ceil(e.getTotalLength()) || 300, ligne = e.localName === "line";
      if (!ligne) { e.style.stroke = e.getAttribute("fill"); e.style.strokeWidth = i ? 2 : 3; }
      e.style.strokeDasharray = L;
      const a = i ? .17 + .32 * (i - 1) / n : .001, b = a + .17, c = i ? .8 + .05 * (n - i) / n : .87, d = c + .1, plein = { strokeDashoffset: 0, opacity: 1, fillOpacity: 1 }, vide = { strokeDashoffset: L, opacity: 0, fillOpacity: 0 };
      return boucle(e, [{ ...vide, offset: 0 }, { ...vide, offset: a }, { ...vide, opacity: 1, offset: a + .001, easing: doux }, { ...plein, fillOpacity: 0, offset: b }, { ...plein, offset: b + .07 }, { ...plein, offset: c, easing: doux }, { ...vide, opacity: 1, offset: d }, { ...vide, offset: d + .001 }, { ...vide, offset: 1 }], 3600);
    });
    return () => { l.forEach((a) => a.cancel()); f.forEach((e) => { e.style.strokeDasharray = ""; if (e.localName !== "line") e.style.stroke = ""; }); };
  };
  /* Le logo général (les réglages de la Passerelle) : ses trois boutons glissent sans fin. */
  Anim.reglages = (el, logo) => {
    el.innerHTML = `<div class="an-logo">${logo}</div>`;
    const c = [...el.querySelectorAll("circle")], ou = [[0, -24, 0], [0, 24, 0], [0, -22, 12, 0]];
    const l = c.map((e, i) => { const k = i >> 1; return boucle(e, ou[k].map((x) => ({ transform: `translateX(${x}px)`, easing: "cubic-bezier(.6, 0, .25, 1)" })), 2400, "linear", { delai: -k * 260 }); });
    return () => l.forEach((a) => a.cancel());
  };
  /* Barre de chargement : anTube(el) rend aller(pourcent). */
  Anim.tube = (el) => {
    el.classList.add("an-tube"); el.setAttribute("role", "progressbar"); el.innerHTML = "<i><b></b></i>";
    const b = el.querySelector("b"); let v = 0;
    return (n) => { n = borne(n, 0, 100); const t = (x) => `translateX(${x - 100}%)`; el.setAttribute("aria-valuenow", Math.round(n)); b.style.transform = t(n); joue(b, [{ transform: t(v) }, { transform: t(n) }], 650, { courbe: DOUX }); v = n; };
  };
  /* Cadran à petits traits, pour un disque ou une mémoire. Rend aller(pourcent). */
  Anim.cadran = (el, n = 41) => {
    el.classList.add("an-cadran"); el.setAttribute("role", "progressbar");
    el.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true">${`<line x1="50" y1="4" x2="50" y2="14"/>`.repeat(n)}</svg><b></b>`;
    const l = [...el.querySelectorAll("line")]; let v = 0, passage = 0;
    l.forEach((e, i) => { const k = i / (n - 1); e.style.transform = `rotate(${-135 + 270 * k}deg)`; e.style.setProperty("--an-t", `color-mix(in srgb, var(--accent) ${Math.round(45 + 55 * k)}%, var(--card))`); });
    return (x) => {
      x = borne(x, 0, 100); el.setAttribute("aria-valuenow", Math.round(x)); Anim.compter(el.lastChild, x, { de: v, apres: " %" });
      const moi = ++passage, de = Math.round(v / 100 * n), a = Math.round(x / 100 * n), t0 = performance.now(), duree = Anim.reduit() ? 1 : 900 * Anim.vitesse; v = x;
      const pas = (t) => { if (moi !== passage) return; const k = Math.min(1, Math.max(0, t - t0) / duree), ici = Math.round(de + (a - de) * (1 - (1 - k) ** 3)); l.forEach((e, i) => { e.classList.toggle("on", i < ici); e.classList.toggle("tete", i === ici - 1); }); if (k < 1) requestAnimationFrame(pas); };
      requestAnimationFrame(pas);
    };
  };
  Anim.fil = (boite = document.body) => {      // le trait fin en haut de la page pendant un chargement ; rend fin()
    const f = creer(boite === document.body ? "an-fil an-fil-page" : "an-fil", boite, "div"), i = creer("", f, "i"); let v = 0;
    const aller = (n, d) => { const a = joue(i, [{ transform: `scaleX(${v})` }, { transform: `scaleX(${n})` }], d, { garder: true, courbe: "cubic-bezier(.1, .7, .3, 1)" }); v = n; return a; };
    aller(.82, 2600);
    return () => aller(1, 260).finished.then(() => joue(f, [{ opacity: 1 }, { opacity: 0 }], 260, { garder: true }).finished).then(() => f.remove(), () => f.remove());
  };
  /* Écran de lancement : le logo arrive, respire, puis s'ouvre sur la page quand « pret » est tenue. */
  Anim.lancement = async (ecran, pret) => {
    ecran.hidden = false;
    const o = ecran.querySelector(".objet"), h = ecran.querySelector(".halo"), b = ecran.querySelector("b");
    joue(o, [{ transform: "scale(.35)", opacity: 0 }, { transform: "none", opacity: 1 }], 750, { courbe: VIF });
    joue(b, [{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], 500, { delai: 220 });
    const l = [boucle(h, [{ transform: "scale(1)", opacity: .8 }, { transform: "scale(1.9)", opacity: 0 }], 1300, "ease-out", { delai: 350 })];
    await Promise.all([pret, new Promise((f) => setTimeout(f, Anim.reduit() ? 0 : 750 * Anim.vitesse))]);
    l.forEach((a) => a.cancel());
    const sortie = [joue(o, [{ transform: "none", opacity: 1 }, { transform: "scale(.86)", opacity: 1, offset: .3 }, { transform: "scale(5)", opacity: 0 }], 520, { garder: true, courbe: "ease-in" }),
      joue(b, [{ opacity: 1 }, { opacity: 0 }], 180, { garder: true }), joue(ecran, [{ opacity: 1 }, { opacity: 1, offset: .5 }, { opacity: 0 }], 540, { garder: true, courbe: "linear" })];
    await sortie[2].finished.catch(() => {});
    ecran.hidden = true; sortie.forEach((a) => a.cancel());
  };
  /* La pastille et sa coche sont ajoutées si le site ne les a pas mises. */
  Anim.etape = (li, etat) => {
    li.className = etat;
    let p = li.querySelector("i path");
    if (!p) {
      const i = li.querySelector("i") || document.createElement("i");
      i.setAttribute("aria-hidden", "true"); i.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M5 13l4 4L19 7"/></svg>';
      li.prepend(i); p = i.querySelector("path");
    }
    if (etat !== "fait") return;
    trait(p);
    joue(p, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], 350); joue(li.querySelector("i"), [{ transform: "scale(.7)" }, { transform: "none" }], 600, { courbe: VIF });
  };

  /* ------------------------------------------------------------------- menus */
  /* Le bouton (les 3 points) devient le menu, et le menu redevient le bouton. menu : .an-menu > div > button. */
  Anim.menu = (bouton, menu) => {
    const dedans = menu.firstElementChild; let ouvert = false, mouv = null;
    const basculer = (o = !ouvert) => {
      if (o === ouvert) return;
      ouvert = o; bouton.setAttribute("aria-expanded", o);
      const cadre = menu.offsetParent || menu.parentElement;
      const de = menu.hidden ? null : menu.getBoundingClientRect();
      if (mouv) mouv.cancel();
      menu.hidden = false;
      const c = cadre.getBoundingClientRect(), b = bouton.getBoundingClientRect(), L = dedans.offsetWidth, H = dedans.offsetHeight;
      const droite = b.left + b.width / 2 > c.left + c.width / 2, haut = b.top - c.top;
      Object.assign(dedans.style, droite ? { right: "0", left: "auto", top: "0" } : { left: "0", right: "auto", top: "0" });
      Object.assign(menu.style, { top: haut + "px", [droite ? "right" : "left"]: (droite ? c.right - b.right : b.left - c.left) + "px", width: L + "px", height: H + "px" });
      const petit = { width: b.width + "px", height: b.height + "px", borderRadius: b.height / 2 + "px" }, grand = { width: L + "px", height: H + "px", borderRadius: "22px" };
      const depart = de ? { width: de.width + "px", height: de.height + "px", borderRadius: "22px" } : petit;
      const a = mouv = joue(menu, o ? [depart, grand] : [depart, petit], o ? 480 : 260, { garder: true, courbe: o ? DOUX : SORTIE });
      bouton.style.opacity = o ? "0" : "";
      if (o) [...dedans.children].forEach((e, i) => joue(e, [{ opacity: 0, transform: "translateY(-10px) scale(.94)" }, { opacity: 1, transform: "none" }], 380, { delai: 60 + i * 35, courbe: DOUX }));
      else joue(dedans, [{ opacity: 1 }, { opacity: 0 }], 170, { garder: true }).finished.then(function () { dedans.getAnimations().forEach((x) => x.cancel()); }, () => {});
      a.finished.then(() => { if (mouv !== a) return; if (!o) menu.hidden = true; a.cancel(); mouv = null; }, () => {});
    };
    bouton.addEventListener("click", () => basculer());
    menu.addEventListener("click", (e) => { if (e.target.closest("button")) basculer(false); });
    document.addEventListener("pointerdown", (e) => { if (ouvert && !menu.contains(e.target) && !bouton.contains(e.target)) basculer(false); });
    menu.addEventListener("keydown", (e) => { if (e.key === "Escape") { basculer(false); bouton.focus(); } });
    return basculer;
  };
  /* Le « + » lance ses actions en éventail. */
  Anim.eventail = (plus, actions) => {
    let ouvert = false;
    const f = () => {
      ouvert = !ouvert; plus.setAttribute("aria-expanded", ouvert);
      const t = (o) => `rotate(${o ? 135 : 0}deg)`;
      const signe = plus.firstElementChild;        // l'icône tourne ; un « + » écrit en texte reste droit
      if (signe) signe.style.transform = t(ouvert);
      joue(signe, [{ transform: t(!ouvert) }, { transform: t(ouvert) }], 450, { courbe: DOUX });
      actions.forEach((e, i) => {
        const a = Math.PI + (i + .5) * Math.PI / actions.length, la = `translate(${Math.cos(a) * 88}px, ${Math.sin(a) * 88}px)`, ici = "scale(.2)";
        e.tabIndex = ouvert ? 0 : -1; Object.assign(e.style, { transform: ouvert ? la : ici, opacity: ouvert ? "1" : "0", pointerEvents: ouvert ? "" : "none" });
        joue(e, ouvert ? [{ transform: ici, opacity: 0 }, { opacity: 1, offset: .3 }, { transform: la, opacity: 1 }] : [{ transform: la, opacity: 1 }, { transform: ici, opacity: 0 }], ouvert ? 560 : 220, { delai: i * 45, courbe: ouvert ? DOUX : "ease-in" });
      });
    };
    plus.addEventListener("click", f);
    return f;
  };
  /* Fenêtre du bas : suit le doigt, résiste vers le haut, se ferme si on la lance vers le bas. */
  Anim.feuille = (f, quandFermee = () => {}) => {
    let y = 0, y0 = 0, t0 = 0, tient = false, ouverte = false;
    const place = () => `translateY(${y}px)`, hors = () => f.offsetHeight + 40;
    const vers = (n, d, c) => { const de = place(); y = n; f.style.transform = place(); return joue(f, [{ transform: de }, { transform: place() }], d, { courbe: c }); };
    const fermer = () => { if (!ouverte) return; ouverte = false; quandFermee(); vers(hors(), 260, "ease-in").finished.then(() => { if (!ouverte) f.hidden = true; }, () => {}); };
    f.addEventListener("pointerdown", (e) => { if (e.target.closest("button")) return; tient = true; y0 = e.clientY - y; t0 = e.timeStamp; f.setPointerCapture(e.pointerId); });
    f.addEventListener("pointermove", (e) => { if (!tient) return; const d = e.clientY - y0; y = d > 0 ? d : -Math.sqrt(-d) * 2; f.style.transform = place(); });
    const lache = (e) => { if (!tient) return; tient = false; const v = y / Math.max(1, e.timeStamp - t0); if (y > f.offsetHeight * .35 || (v > .5 && y > 24)) fermer(); else vers(0, 520, DOUX); };
    f.addEventListener("pointerup", lache); f.addEventListener("pointercancel", lache);
    return { ouvrir: () => { if (ouverte) return; ouverte = true; f.hidden = false; y = hors(); vers(0, 560, DOUX); }, fermer, get ouverte() { return ouverte; } };
  };
  /* Capsule en haut de l'écran, qui grandit pour montrer un travail en cours. taille(l, h) */
  Anim.capsule = (c) => {
    let l = 96, h = 28; Object.assign(c.style, { width: l + "px", height: h + "px" });
    return (nl, nh) => { const a = [{ width: l + "px", height: h + "px" }, { width: nl + "px", height: nh + "px" }]; l = nl; h = nh; Object.assign(c.style, a[1]); return joue(c, a, 560, { courbe: DOUX }); };
  };

  /* ----------------------------------------------------------- verre teinté */
  /* Courbe ce qui passe sous le bord, comme une lentille. Seuls Chrome et Edge savent (Safari : WebKit 245510) ; ailleurs, le flou suffit. */
  const lentille = !!(navigator.userAgentData && navigator.userAgentData.brands.some((b) => b.brand === "Chromium"));
  let num = 0;
  Anim.verre = (el, { bord = 18, force = 16, flou = 2 } = {}) => {
    el.classList.add("an-verre");
    if (!lentille || !force) return;
    const id = "an-lentille-" + ++num, svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    Object.assign(svg.style, { position: "absolute", width: "0", height: "0" }); svg.setAttribute("aria-hidden", "true"); svg.setAttribute("class", "an-defs"); document.body.append(svg);
    const dessiner = () => {
      const l = el.offsetWidth, h = el.offsetHeight; if (!l || !h) return;
      const r = Math.min(parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0, l / 2, h / 2), c = document.createElement("canvas"), q = c.getContext("2d");
      c.width = l; c.height = h; const im = q.createImageData(l, h), d = im.data;
      for (let y = 0; y < h; y++) for (let x = 0; x < l; x++) {
        const px = x + .5 - l / 2, py = y + .5 - h / 2, qx = Math.abs(px) - (l / 2 - r), qy = Math.abs(py) - (h / 2 - r);
        const mx = Math.max(qx, 0), my = Math.max(qy, 0), loin = Math.hypot(mx, my), dist = -(loin + Math.min(Math.max(qx, qy), 0) - r);
        let nx = 0, ny = 0; if (loin > 0) { nx = mx / loin; ny = my / loin; } else if (qx > qy) nx = 1; else ny = 1;
        const k = borne(1 - dist / bord, 0, 1) ** 2, i = (y * l + x) * 4;
        d[i] = 128 - nx * Math.sign(px) * k * 127; d[i + 1] = 128 - ny * Math.sign(py) * k * 127; d[i + 2] = 128; d[i + 3] = 255;
      }
      q.putImageData(im, 0, 0);
      svg.innerHTML = `<filter id="${id}" filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" x="0" y="0" width="${l}" height="${h}" color-interpolation-filters="sRGB"><feImage href="${c.toDataURL()}" x="0" y="0" width="${l}" height="${h}" result="carte"/><feGaussianBlur in="SourceGraphic" stdDeviation="${flou}" result="f"/><feDisplacementMap in="f" in2="carte" scale="${force}" xChannelSelector="R" yChannelSelector="G"/></filter>`;
      el.style.setProperty("--an-lentille", `url(#${id})`);
    };
    // Une sécurité stricte (CSP) peut refuser l'image de la lentille : on garde alors le verre simple.
    const essai = new Image();
    essai.onload = () => { let t = 0; new ResizeObserver(() => { clearTimeout(t); t = setTimeout(dessiner, 60); }).observe(el); };
    const un = document.createElement("canvas"); un.width = un.height = 1; essai.src = un.toDataURL();
  };
  /* Barre d'onglets : la bulle s'étire puis se pose sous l'onglet choisi. Rend placer(anime). */
  Anim.barre = (barre) => {
    const b = creer("an-bulle", barre); let x = null;
    const placer = (anime = true) => {
      const o = barre.querySelector("button.on"); if (!o || !o.offsetWidth) return;
      const n = { l: o.offsetLeft, w: o.offsetWidth }, t = (p) => `translateX(${p.l}px)`;
      b.style.width = n.w + "px"; b.style.transform = t(n);
      if (anime && x && x.l !== n.l) { const g = Math.min(x.l, n.l), w = Math.abs(x.l - n.l) + n.w;
        joue(b, [{ transform: t(x), width: x.w + "px" }, { transform: `translateX(${g + w * .06}px) scaleY(.88)`, width: w * .88 + "px", offset: .38 }, { transform: t(n), width: n.w + "px" }], 560, { courbe: "cubic-bezier(.35, .7, .25, 1)" });
        joue(o.querySelector("svg"), [{ transform: "scale(.7)" }, { transform: "none" }], 620, { courbe: VIF, delai: 120 }); }
      x = n;
    };
    new ResizeObserver(() => placer(false)).observe(barre);
    return placer;
  };
  Anim.curseur = (c, dire = () => {}) => {
    const e = c.querySelector("input"), i = c.querySelector(".rail i"), b = c.querySelector(".bouton");
    const f = () => { const k = (e.value - e.min) / (e.max - e.min); i.style.transform = `scaleX(${k})`; b.style.transform = `translateX(${k * (c.clientWidth - 40)}px)`; dire(+e.value); };
    e.addEventListener("input", f); new ResizeObserver(f).observe(c); return f;
  };
  /* Un objet qu'on promène au doigt dans sa zone. */
  Anim.promener = (el, zone) => {
    let x = 0, y = 0, dx = 0, dy = 0, tient = false;
    const poser = (nx, ny) => { x = borne(nx, 0, zone.clientWidth - el.offsetWidth); y = borne(ny, 0, zone.clientHeight - el.offsetHeight); el.style.left = x + "px"; el.style.top = y + "px"; };
    el.addEventListener("pointerdown", (e) => { tient = true; dx = e.clientX - x; dy = e.clientY - y; el.setPointerCapture(e.pointerId); joue(el, [{ transform: "none" }, { transform: "scale(1.12, .94)" }, { transform: "none" }], 500); });
    el.addEventListener("pointermove", (e) => tient && poser(e.clientX - dx, e.clientY - dy));
    for (const n of ["pointerup", "pointercancel"]) el.addEventListener(n, () => { if (tient) joue(el, [{ transform: "scale(.94, 1.08)" }, { transform: "none" }], 600, { courbe: VIF }); tient = false; });
    return poser;
  };

  /* --------------------------------------------------- mouvement du téléphone */
  /* Une seule lumière pour toute la page : --an-x et --an-y (-1 à 1) sur la zone. Le téléphone penché la déplace ;
     sans capteur, c'est le doigt ou la souris. */
  const lumiere = Anim.lumiere = { x: 0, y: 0, cx: 0, cy: 0, zones: new Set(), actif: false, recu: false, base: null, cadre: 0 };
  const tic = () => {
    lumiere.cadre = 0;
    lumiere.x += (lumiere.cx - lumiere.x) * .16; lumiere.y += (lumiere.cy - lumiere.y) * .16;
    for (const z of lumiere.zones) { z.style.setProperty("--an-x", lumiere.x.toFixed(3)); z.style.setProperty("--an-y", lumiere.y.toFixed(3)); }
    if (Math.abs(lumiere.cx - lumiere.x) + Math.abs(lumiere.cy - lumiere.y) > .004) lumiere.cadre = requestAnimationFrame(tic);
  };
  lumiere.viser = (x, y) => { if (Anim.reduit()) return; lumiere.cx = borne(x, -1, 1); lumiere.cy = borne(y, -1, 1); if (!lumiere.cadre) lumiere.cadre = requestAnimationFrame(tic); };
  lumiere.suivre = (zone) => {
    lumiere.zones.add(zone);
    zone.addEventListener("pointermove", (e) => { if (lumiere.recu) return; const r = zone.getBoundingClientRect(); lumiere.viser((e.clientX - r.left) / r.width * 2 - 1, (e.clientY - r.top) / r.height * 2 - 1); });
  };
  /* À appeler depuis un appui (l'iPhone demande la permission). Rend true si le téléphone répond. */
  lumiere.demarrer = async () => {
    try { for (const T of [window.DeviceOrientationEvent, window.DeviceMotionEvent]) if (T && T.requestPermission && (await T.requestPermission()) !== "granted") return false; } catch (e) { return false; }
    if (!lumiere.actif) { lumiere.actif = true; addEventListener("deviceorientation", (e) => {
      if (e.gamma == null) return;
      lumiere.recu = true; const b = lumiere.base = lumiere.base || { g: e.gamma, b: e.beta };
      b.g += (e.gamma - b.g) * .004; b.b += (e.beta - b.b) * .004;          // la position de repos suit doucement
      lumiere.viser((e.gamma - b.g) / 22, (e.beta - b.b) / 22);
    }); }
    await new Promise((f) => setTimeout(f, 1000));
    return lumiere.recu;
  };

  window.Anim = Anim;
})();
