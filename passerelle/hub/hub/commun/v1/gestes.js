/* =========================================================================
   Interface commune v1 : ce qui bouge TOUT SEUL sur chaque site (Noë, 26/12/2026), avec les blocs d'anim.js.
   Aucun site n'a rien à écrire : boutons sous le doigt, choix qui glisse, bulle et taille de la barre du bas, menus
   qui sortent de leur bouton, blocs qu'on déplie, curseurs, trait de chargement, passage d'une page à l'autre, titre
   et tuiles à l'arrivée. Et data-anim="…" dans le HTML pour poser un bloc sans script (docs/animations.md).

   Règle : rien n'est ajouté dans les éléments du site (il peut les redessiner ou les relire à tout moment) ; on joue
   sur l'élément lui-même ou sur son ::before, et on enlève tout après.
   ========================================================================= */
(() => {
  "use strict";
  const A = window.Anim, E = window.Encre;
  if (!A || !E) return;
  const h = document.documentElement, { joue, VIF, DOUX, SORTIE } = A.outils;
  const dodo = (ms) => new Promise((f) => setTimeout(f, ms * A.vitesse));
  const lire = (cle) => { try { return sessionStorage.getItem(cle); } catch (e) { return null; } };
  const noter = (cle, v) => { try { sessionStorage.setItem(cle, v); } catch (e) { /* stockage coupé */ } };

  /* ------------------------------------------------ bouton sous le doigt */
  /* Il gonfle, une lumière suit le doigt, il se laisse un peu tirer, puis revient comme un ressort. */
  const APPUI = ".btn, .ib, .chip, .qt";
  let tenu = null;
  const lampe = (e) => {
    const { el, r } = tenu;
    el.style.setProperty("--an-lx", `${(e.clientX - r.left).toFixed(0)}px`);
    el.style.setProperty("--an-ly", `${(e.clientY - r.top).toFixed(0)}px`);
  };
  function lacher() {
    if (!tenu) return;
    const { el, lumiere } = tenu, s = getComputedStyle(el), de = { scale: s.scale, translate: s.translate };
    tenu = null;
    el.style.scale = el.style.translate = "";
    joue(el, [de, { scale: "1", translate: "0px 0px" }], 520, { courbe: VIF });
    if (!lumiere) return;
    const fin = () => {
      if (tenu && tenu.el === el) return;
      el.classList.remove("an-tenu-b");
      ["--an-l", "--an-lx", "--an-ly"].forEach((n) => el.style.removeProperty(n));
      if (!el.getAttribute("style")) el.removeAttribute("style");
    };
    el.style.setProperty("--an-l", "0");
    joue(el, [{ "--an-l": 1 }, { "--an-l": 0 }], 260).finished.then(fin, fin);
  }
  document.addEventListener("pointerdown", (e) => {
    const el = e.button === 0 && e.target.closest && e.target.closest(APPUI);
    if (!el || el.disabled || el.dataset.occupe || A.reduit()) return;
    lacher();
    const r = el.getBoundingClientRect(), g = 1 + Math.min(.07, 14 / Math.max(1, r.width));
    // Un bouton qui a déjà une image de fond (dessin du site) garde la sienne : il gonfle, sans la lumière.
    const lumiere = el.classList.contains("an-tenu-b") || getComputedStyle(el).backgroundImage === "none";
    tenu = { el, r, x: e.clientX, y: e.clientY, g, lumiere };
    if (lumiere) { el.classList.add("an-tenu-b"); el.style.setProperty("--an-l", "1"); lampe(e); joue(el, [{ "--an-l": 0 }, { "--an-l": 1 }], 70); }
    el.style.scale = String(g);
    joue(el, [{ scale: "1" }, { scale: String(g) }], 110);
  }, { passive: true });
  document.addEventListener("pointermove", (e) => {
    if (!tenu) return;
    const { el, r, x, y, g, lumiere } = tenu, dx = e.clientX - x, dy = e.clientY - y;
    if (e.clientX < r.left - 30 || e.clientX > r.right + 30 || e.clientY < r.top - 30 || e.clientY > r.bottom + 30) { lacher(); return; }
    if (lumiere) lampe(e);
    el.style.translate = `${(dx * .09).toFixed(1)}px ${(dy * .12).toFixed(1)}px`;
    el.style.scale = `${(g + Math.min(.03, Math.abs(dx) / 1800)).toFixed(3)} ${(g - Math.min(.03, Math.abs(dx) / 1800)).toFixed(3)}`;
  }, { passive: true });
  for (const n of ["pointerup", "pointercancel", "blur"]) addEventListener(n, lacher, { passive: true });

  /* Le bouton qui attend une réponse (Encre.occupe) : rond, puis coche, puis il se rouvre. */
  A.resserrer = (btn) => {
    if (A.reduit() || !btn.classList.contains("btn")) return null;
    btn.classList.remove("an-fait");
    let forme = null, large = "", rond = "";
    // Une réponse immédiate : le bouton n'a pas le temps de se fermer, il ne bouge pas.
    const attente = setTimeout(() => {
      const w = btn.offsetWidth, H = btn.offsetHeight;
      if (!btn.isConnected || w < H + 10) return;
      large = `inset(0px 0px round ${getComputedStyle(btn).borderTopLeftRadius})`;
      rond = `inset(0px ${(w - H) / 2}px round ${H / 2}px)`;
      forme = joue(btn, [{ clipPath: large }, { clipPath: rond }], 380, { courbe: DOUX, garder: true });
    }, 140);
    return { async fini(bon, erreur) {
      clearTimeout(attente);
      if (!btn.isConnected) return;
      if (forme && bon) {
        btn.classList.add("an-fait");
        btn.animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 -4px -4px 0)" }], { duration: 300 * A.vitesse, easing: SORTIE, pseudoElement: "::after" });
        joue(btn, [{ scale: ".9" }, { scale: "1" }], 480, { courbe: VIF });
        await dodo(520);
        btn.classList.remove("an-fait");
      }
      if (forme) { joue(btn, [{ clipPath: rond }, { clipPath: large }], 420, { courbe: DOUX }); forme.cancel(); }
      if (erreur) A.secouer(btn);
    } };
  };

  /* ------------------------------------------------ ce qui glisse d'un choix à l'autre */
  /* el::before est la pastille du nouveau choix ; de = { l, w } la place de l'ancien, dans le même repère. */
  function glisser(el, de, icone = null) {
    if (A.reduit() || !el.offsetWidth) return;
    const v = { l: el.offsetLeft, w: el.offsetWidth }, bords = getComputedStyle(el, "::before");
    const g0 = parseFloat(bords.left) || 0, d0 = parseFloat(bords.right) || 0;
    const g = de.l - v.l, d = v.l + v.w - de.l - de.w, long = Math.abs(g) * .06;
    if (Math.abs(g) < 1 && Math.abs(d) < 1) return;
    const place = (a, b, t = "none") => ({ left: `${a + g0}px`, right: `${b + d0}px`, transform: t });
    el.animate([place(g, d), { ...place(Math.min(g, 0) + long, Math.min(d, 0) + long, "scaleY(.86)"), offset: .38 }, { ...place(0, 0, "scaleY(1.05)"), offset: .74 }, place(0, 0)],
      { duration: 540 * A.vitesse, easing: "cubic-bezier(.35, .7, .25, 1)", pseudoElement: "::before" });
    if (icone) joue(icone, [{ scale: ".7" }, { scale: "1" }], 560, { courbe: VIF, delai: 100 });
  }

  /* Segments : au clic, au doigt qui glisse dessus, ou quand la page change le choix elle-même après un clic. */
  const choix = (seg) => seg.querySelector("button.on");
  const place = (el) => ({ l: el.offsetLeft, w: el.offsetWidth });
  function suivreChoix(seg) {
    const avant = choix(seg);
    if (!avant || seg._anSuivi) return;
    const de = place(avant), quoi = avant.textContent;
    let n = 0;
    seg._anSuivi = true;
    const voir = () => {
      const b = seg.isConnected && choix(seg);
      if (b && b !== avant && (b.textContent !== quoi || b.offsetLeft !== de.l)) { seg._anSuivi = false; glisser(b, de); return; }
      if (seg.isConnected && ++n < 40) requestAnimationFrame(voir); else seg._anSuivi = false;
    };
    requestAnimationFrame(voir);
  }
  document.addEventListener("click", (e) => { const s = e.target.closest && e.target.closest(".seg button"); if (s) suivreChoix(s.closest(".seg")); }, true);
  let segTenu = null;
  document.addEventListener("pointerdown", (e) => { const b = e.target.closest && e.target.closest(".seg button.on"); segTenu = b ? b.closest(".seg") : null; }, { passive: true });
  document.addEventListener("pointermove", (e) => {
    if (!segTenu) return;
    const b = [...segTenu.querySelectorAll("button")].find((x) => { const r = x.getBoundingClientRect(); return e.clientX >= r.left && e.clientX < r.right; });
    if (b && !b.disabled && !b.classList.contains("on") && !segTenu._anSuivi) b.click();
  }, { passive: true });
  for (const n of ["pointerup", "pointercancel"]) addEventListener(n, () => { segTenu = null; }, { passive: true });

  /* Barre du bas : la bulle part de l'onglet d'avant, même si la page vient de changer pour de bon. */
  const CLE_ONGLET = "an-onglet";
  let onglet = null;
  try { const g = JSON.parse(lire(CLE_ONGLET) || "null"); if (g && Date.now() - g.t < 15000) onglet = g; } catch (e) { onglet = null; }
  function bulle() {
    const t = document.querySelector(".tabbar .tab.on");
    if (!t || !t.offsetWidth) return;
    const v = place(t);
    if (onglet && onglet.l !== v.l && onglet.b === t.parentElement.offsetWidth) glisser(t, onglet, t.querySelector("svg"));
    onglet = { ...v, b: t.parentElement.offsetWidth, t: Date.now() };
    noter(CLE_ONGLET, JSON.stringify(onglet));
  }
  document.addEventListener("encre:onglet", bulle);
  addEventListener("pagehide", () => { if (onglet) noter(CLE_ONGLET, JSON.stringify({ ...onglet, t: Date.now() })); });

  /* La barre se fait petite quand on descend, et revient quand on remonte ou qu'on la touche. */
  let y0 = scrollY;
  const petite = (oui) => document.querySelectorAll(".tabbar").forEach((t) => t.classList.toggle("petite", oui));
  addEventListener("scroll", () => {
    const y = Math.max(0, Math.min(scrollY, h.scrollHeight - innerHeight)), d = y - y0;
    if (Math.abs(d) < 8) return;
    y0 = y;
    petite(d > 0 && y > 90);
  }, { passive: true });
  document.addEventListener("pointerdown", (e) => { if (e.target.closest && e.target.closest(".tabbar")) petite(false); }, { passive: true });

  /* Un nombre qui monte sur un onglet ou un menu : la cloche balance et le nombre en sort (Commun.pastille, hub). */
  A.nouveau = (lien) => {
    if (!lien) return;
    const i = lien.querySelector("svg"), n = lien.querySelector(".hub-pastille, .hub-n");
    if (i) A.sonner(i);
    if (n) joue(n, [{ transform: "translate(-12px, 12px) scale(0)" }, { transform: "translate(2px, -3px) scale(.85, 1.3)", offset: .3 }, { transform: "none" }], 800, { delai: 160, courbe: VIF });
  };

  /* ------------------------------------------------ menus (Encre.menu) */
  /* Un petit bouton devient le menu, et le menu redevient le bouton ; sinon il grandit depuis l'endroit touché. */
  A.sortir = (el, ancre) => {
    const dedans = el.firstElementChild, R = el.getBoundingClientRect(), b = ancre.getBoundingClientRect();
    const petit = b.width <= 72 && b.height <= 72, px = (r, arrondi) => ({ left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`, minWidth: "0px", borderRadius: arrondi });
    const opacite = ancre.style.opacity;
    const origine = `${Math.max(0, Math.min(R.width, b.left + b.width / 2 - R.left))}px ${b.top < R.top ? 0 : R.height}px`;
    let ouvre = null;
    if (petit) {
      dedans.style.width = `${dedans.offsetWidth}px`;
      el.classList.add("bouge");
      if (!A.reduit()) ancre.style.opacity = "0";
      ouvre = joue(el, [px(b, `${b.height / 2}px`), px(R, "20px")], 440, { courbe: DOUX });
      const fini = () => { el.classList.remove("bouge"); };
      ouvre.finished.then(fini, fini);
    } else {
      el.style.transformOrigin = origine;
      ouvre = joue(el, [{ transform: "scale(.55)", opacity: 0 }, { transform: "none", opacity: 1 }], 420, { courbe: DOUX });
    }
    [...dedans.children].forEach((x, i) => joue(x, [{ opacity: 0, transform: "translateY(-10px) scale(.94)" }, { opacity: 1, transform: "none" }], 340, { delai: 40 + i * 28, courbe: DOUX }));
    return { rentrer: async () => {
      const de = el.getBoundingClientRect(), la = ancre.getBoundingClientRect();
      ouvre.cancel();
      el.style.pointerEvents = "none";
      el.classList.add("bouge");
      joue(dedans, [{ opacity: 1 }, { opacity: 0 }], 130, { garder: true });
      const f = petit && ancre.isConnected && la.width
        ? joue(el, [px(de, "20px"), px(la, `${la.height / 2}px`)], 220, { garder: true })
        : joue(el, [{ transform: "none", opacity: 1 }, { transform: "scale(.7)", opacity: 0 }], 160, { garder: true });
      await f.finished.catch(() => {});
      ancre.style.opacity = opacite;
      if (petit) joue(ancre, [{ scale: ".85" }, { scale: "1" }], 380, { courbe: VIF });
    } };
  };

  /* ------------------------------------------------ blocs qu'on déplie (<details>) */
  function deplier(d, ouvrir) {
    const s = d.querySelector("summary"), de = d.getBoundingClientRect().height;
    if (d._anPli) d._anPli.cancel();
    d.open = ouvrir;
    const vers = d.offsetHeight;
    d.open = true;                     // on replie sous les yeux, puis on ferme vraiment à la fin
    d.style.overflow = "hidden";
    const flou = { opacity: 0, transform: "translateY(-10px) scale(.98)", filter: "blur(6px)" }, net = { opacity: 1, transform: "none", filter: "blur(0px)" };
    [...d.children].forEach((x) => { if (x !== s) joue(x, ouvrir ? [flou, net] : [net, flou], ouvrir ? 420 : 180, { garder: !ouvrir }); });
    const a = d._anPli = joue(d, [{ height: `${de}px` }, { height: `${vers}px` }], ouvrir ? 480 : 260, { garder: true, courbe: ouvrir ? DOUX : SORTIE });
    d._anVers = ouvrir;
    a.finished.then(() => {
      if (d._anPli !== a) return;
      if (!ouvrir) d.open = false;
      d._anPli = null; d.style.overflow = "";
      a.cancel();
      [...d.children].forEach((x) => x.getAnimations().forEach((y) => y.cancel()));
    }, () => {});
  }
  // Sur window : après les gestes du site, qui peut garder le clic pour lui.
  addEventListener("click", (e) => {
    const s = e.target.closest && e.target.closest("summary");
    if (!s || e.defaultPrevented || A.reduit() || e.target.closest("a, button, input, select, label")) return;
    const d = s.parentElement;
    if (!d || d.localName !== "details" || "sansAnim" in d.dataset) return;
    e.preventDefault();
    deplier(d, !(d._anPli ? d._anVers : d.open));
  });

  /* ------------------------------------------------ curseurs */
  const curseurs = new Set();
  const remplir = (c) => {
    if (c._anV === c.value) return;
    c._anV = c.value;
    const min = +c.min || 0, max = c.max === "" ? 100 : +c.max, k = max > min ? (c.value - min) / (max - min) : 0;
    c.style.setProperty("--an-k", `calc(20px + (100% - 40px) * ${k.toFixed(4)})`);
  };
  function habiller(c) {
    if (curseurs.has(c) || getComputedStyle(c).appearance === "none" || c.closest(".an-curseur")) return;      // déjà dessiné par le site
    c.classList.add("an-range");
    curseurs.add(c);
    remplir(c);
  }
  document.addEventListener("input", (e) => { if (curseurs.has(e.target)) remplir(e.target); });
  // Une valeur changée par le script du site ne prévient pas : on regarde de temps en temps (rien sans curseur).
  setInterval(() => curseurs.forEach((c) => { if (c.isConnected) remplir(c); else curseurs.delete(c); }), 400);

  /* ------------------------------------------------ data-anim="…" */
  const nombre = (el) => parseFloat(String(el.dataset.v || "0").replace(",", ".")) || 0;
  const liste = (el) => String(el.dataset.v || "").split(/[;\s]+/).map((x) => parseFloat(x.replace(",", "."))).filter((x) => !Number.isNaN(x));
  const BLOCS = {
    cascade: (el) => { A.cascade(el); },
    mots: (el) => { titre(el); },
    reflet: (el) => { A.reflet(el); },
    dessiner: (el) => { A.dessiner(el); },
    incliner: (el) => { A.incliner(el); },
    attendre: (el) => { if (window.Commun && Commun.attente) Commun.attente(el); },
    anneau: (el) => () => A.anneau(el, nombre(el)),
    anneaux: (el) => () => A.anneaux(el, liste(el)),
    courbe: (el) => () => { const v = liste(el); if (v.length > 1) A.courbe(el, v, (x) => x.toLocaleString("fr-FR") + (el.dataset.unite || "")); },
    rouler: (el) => () => A.rouler(el, el.dataset.v || ""),
    cadran: (el) => { const f = A.cadran(el); return () => f(nombre(el)); },
    tube: (el) => { const f = A.tube(el); return () => f(nombre(el)); },
  };
  function poser(el) {
    if (el._anBloc) return;
    const b = BLOCS[el.dataset.anim];
    if (!b) return;
    el._anBloc = b(el) || (() => {});
    el._anBloc();
  }

  /* ------------------------------------------------ clair ou sombre, ombres qui bougent */
  const nuit = (c) => { c.checked = h.dataset.theme === "dark"; };
  document.addEventListener("encre:apparence", () => document.querySelectorAll("[data-an-nuit]").forEach(nuit));
  const CLE_OMBRES = "an-ombres", demandeIci = () => !!(window.DeviceOrientationEvent && DeviceOrientationEvent.requestPermission);
  const ombresVoulues = () => { try { return localStorage.getItem(CLE_OMBRES) === "1"; } catch (e) { return false; } };
  function ombres(oui) {
    try { localStorage.setItem(CLE_OMBRES, oui ? "1" : "0"); } catch (e) { /* stockage coupé */ }
    if (oui) h.dataset.ombres = ""; else delete h.dataset.ombres;
    const zone = document.querySelector(".pages") || document.body;
    if (oui && !A.lumiere.zones.has(zone)) A.lumiere.suivre(zone);
  }
  document.addEventListener("change", async (e) => {
    const c = e.target;
    if (!c.matches) return;
    if (c.matches("[data-an-nuit]")) E.apparence.choisir({ theme: c.checked ? "sombre" : "clair" });
    if (!c.matches("[data-an-ombres]")) return;
    ombres(c.checked);
    if (!c.checked || E.pointeurFin()) return;                  // sur ordinateur, la lumière suit la souris
    if (!(await A.lumiere.demarrer())) E.toast("Ce téléphone ne donne pas son mouvement ici : les ombres restent fixes.");
  });
  function reprendreOmbres() {
    if (!ombresVoulues() || A.reduit()) return;
    ombres(true);
    if (E.pointeurFin()) return;
    if (!demandeIci()) { A.lumiere.demarrer(); return; }
    // iPhone : la permission se redemande par un appui, une fois par ouverture.
    addEventListener("click", () => A.lumiere.demarrer(), { once: true });
  }

  /* ------------------------------------------------ ce qui arrive dans la page */
  function preparer(racine) {
    if (racine.nodeType !== 1) return;
    const tous = (sel, fn) => { if (racine.matches(sel)) fn(racine); racine.querySelectorAll(sel).forEach(fn); };
    tous("input[type=range]", habiller);
    tous("[data-anim]", poser);
    tous("[data-an-nuit]", nuit);
    tous("[data-an-ombres]", (c) => { c.checked = ombresVoulues(); });
  }
  const guetter = () => {
    preparer(document.body);
    new MutationObserver((l) => l.forEach((m) => {
      if (m.type === "attributes") { if (m.target._anBloc) m.target._anBloc(); return; }
      m.addedNodes.forEach(preparer);
    })).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-v"] });
  };

  /* Titre mot à mot, puis le texte redevient comme avant. */
  function titre(el) {
    if (A.reduit() || !el || el.childElementCount || !el.textContent.trim()) return;
    const texte = el.textContent;
    A.mots(el);
    const mots = [...el.children];
    dodo(780 + mots.length * 95).then(() => { if (mots.length && el.children[0] === mots[0]) el.textContent = texte; });
  }
  /* Au chargement : une page déjà affichée depuis un moment ne se cache pas pour réapparaître. */
  A.dejaVue = () => {
    const vue = performance.getEntriesByName("first-contentful-paint")[0];
    return !!vue && performance.now() - vue.startTime >= 180;
  };
  /* À l'arrivée sur une page seulement, jamais quand elle se met à jour toute seule. */
  A.arrivee = (racine = document) => {
    if (A.reduit()) return;
    titre(racine.querySelector(".page.on .page-t, .page-t"));
    racine.querySelectorAll(".page.on .tuiles").forEach((t) => A.cascade(t));
  };

  /* ------------------------------------------------ d'une page à l'autre */
  const CLE_PAGE = "an-page";
  /* L'effet d'un lien : un onglet ou une page du menu s'approche ; un lien dans la page fait glisser. */
  A.effetDe = (a) => (a && a.dataset.anPage) || (a && a.closest(".tabbar, .side, .q-tuiles, .palette, .top") ? "approche" : "glisse");
  /* Change de page sur place : changer() pose le nouveau contenu. effet : approche, glisse, retour, pile. */
  A.passer = (changer, effet = "approche") => {
    if (A.reduit() || !document.startViewTransition || document.hidden) { changer(); return Promise.resolve(); }
    h.dataset.anPage = effet;
    const t = document.startViewTransition(changer);
    t.ready.catch(() => {});
    const fin = () => { if (h.dataset.anPage === effet) delete h.dataset.anPage; };
    t.finished.then(fin, fin);
    return t.updateCallbackDone;
  };
  /* Vrai changement de page (les sites) : le navigateur garde l'ancienne image et la fait partir. */
  addEventListener("pagereveal", (e) => {
    if (!e.viewTransition) return;
    // Barre pas encore dessinée : l'ancienne s'effacerait pour revenir aussitôt.
    if (A.reduit() || (document.readyState === "loading" && !document.querySelector(".tabbar, .side"))) { e.viewTransition.skipTransition(); return; }
    const n = window.navigation && navigation.activation, retour = n && n.navigationType === "traverse"
      && n.from && n.entry && n.entry.index < n.from.index;
    h.dataset.anPage = retour ? "retour" : (n && n.navigationType === "reload") ? "approche" : lire(CLE_PAGE) || "approche";
    const fin = () => { delete h.dataset.anPage; };
    e.viewTransition.finished.then(fin, fin);
  });

  /* Le trait fin en haut : un lien du site a été touché, la page suivante arrive. */
  let trait = null;
  const finTrait = () => { if (trait) { const f = trait; trait = null; f(); } };
  addEventListener("click", (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
    let u;
    try { u = new URL(a.href, location.href); } catch (x) { return; }
    if (u.origin !== location.origin || (u.pathname + u.search === location.pathname + location.search && u.hash)) return;
    noter(CLE_PAGE, A.effetDe(a));
    setTimeout(() => { if (!trait && !e.defaultPrevented) { trait = A.fil(); setTimeout(finTrait, 8000); } }, 180);
  });
  addEventListener("pageshow", (e) => { if (e.persisted) finTrait(); });

  function demarrer() {
    guetter();
    bulle();
    reprendreOmbres();
    if (!A.dejaVue()) A.arrivee();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
