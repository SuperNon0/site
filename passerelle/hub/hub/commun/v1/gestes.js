/* =========================================================================
   Interface commune v1 : ce qui bouge TOUT SEUL sur chaque site (Noë, 26/12/2026), avec les blocs d'anim.js.
   Aucun site n'a rien à écrire : boutons sous le doigt, choix qui glisse, bulle et taille de la barre du bas, blocs qu'on déplie, curseurs, trait de chargement, passage d'une page à l'autre, titre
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
    if (!e.buttons) { lacher(); return; }              // relâché hors de la fenêtre : on ne l'a pas su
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
    if (de.h !== undefined && Math.abs(de.h - el.offsetTop) > 4) return;       // des choix sur deux lignes : pas de glissade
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
  const place = (el) => ({ l: el.offsetLeft, w: el.offsetWidth, h: el.offsetTop });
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
    if (!e.buttons) { segTenu = null; return; }        // relâché hors de la fenêtre : ne rien choisir au survol
    const b = [...segTenu.querySelectorAll("button")].find((x) => { const r = x.getBoundingClientRect(); return e.clientX >= r.left && e.clientX < r.right && e.clientY >= r.top - 24 && e.clientY < r.bottom + 24; });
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

  /* ------------------------------------------------ blocs qu'on déplie (<details>) */
  /* La hauteur glisse vers sa vraie valeur, et la suit si le contenu arrive pendant ce temps (courbes, listes). */
  function deplier(d, ouvrir) {
    const s = d.querySelector("summary"), etat = d._anPli || (d._anPli = {});
    let haut = d.getBoundingClientRect().height;
    const finir = () => {
      if (etat.a) etat.a.cancel();
      if (etat.guet) etat.guet.disconnect();
      clearTimeout(etat.t);
      d.style.overflow = "";
      if (!d.getAttribute("style")) d.removeAttribute("style");
      d._anPli = null;
    };
    const viser = (vers, duree, fin) => {
      const a = etat.a = joue(d, [{ height: `${haut}px` }, { height: `${vers}px` }], duree, { garder: true, courbe: DOUX });
      a.finished.then(() => { if (etat.a === a) fin(); }, () => {});
    };
    if (etat.a) { etat.a.cancel(); etat.a = null; }
    if (etat.guet) etat.guet.disconnect();
    clearTimeout(etat.t);              // sinon la fin de l'ouverture tomberait pendant la fermeture et rouvrirait le bloc
    etat.vers = ouvrir;
    d.style.overflow = "hidden";
    if (!ouvrir) {
      // On replie sous les yeux jusqu'au titre seul, puis on ferme vraiment (sans fermer et rouvrir : le site le verrait).
      const c = getComputedStyle(d), px = (v) => parseFloat(v) || 0;
      const ferme = s.getBoundingClientRect().bottom - d.getBoundingClientRect().top + px(getComputedStyle(s).marginBottom) + px(c.paddingBottom) + px(c.borderBottomWidth);
      viser(ferme, 180, () => { d.open = false; finir(); });
      return;
    }
    d.open = true;
    const pose = () => { etat.a = null; d.style.overflow = ""; };
    viser(d.offsetHeight, 220, pose);
    [...d.children].forEach((x) => { if (x !== s) joue(x, [{ opacity: 0 }, { opacity: 1 }], 200); });
    let dernier = d.offsetHeight;
    etat.guet = new MutationObserver(() => {
      haut = etat.a ? Math.max(s.offsetHeight, etat.haut || 0) : dernier;
      if (etat.a) { const b = etat.a; etat.a = null; b.cancel(); }
      const vers = dernier = d.offsetHeight;
      if (Math.abs(vers - haut) < 2) { d.style.overflow = ""; return; }
      d.style.overflow = "hidden";
      viser(vers, 200, pose);
    });
    // La hauteur affichée, image par image : c'est de là qu'on repart si le contenu change.
    const suivre = () => { if (d._anPli !== etat) return; if (etat.a) etat.haut = d.getBoundingClientRect().height; requestAnimationFrame(suivre); };
    requestAnimationFrame(suivre);
    etat.guet.observe(d, { childList: true, subtree: true });
    etat.t = setTimeout(finir, 1500);
  }
  // Sur window : après les gestes du site, qui peut garder le clic pour lui.
  addEventListener("click", (e) => {
    const s = e.target.closest && e.target.closest("summary");
    if (!s || e.defaultPrevented || A.reduit() || e.target.closest("a, button, input, select, label")) return;
    const d = s.parentElement;
    if (!d || d.localName !== "details" || "sansAnim" in d.dataset) return;
    e.preventDefault();
    deplier(d, !(d._anPli ? d._anPli.vers : d.open));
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
    relire();
  }
  document.addEventListener("input", (e) => { if (curseurs.has(e.target)) remplir(e.target); });
  // Une valeur changée par le script du site ne prévient pas : on regarde de temps en temps, tant qu'il y a un curseur.
  let guetCurseurs = null;
  function relire() {
    if (guetCurseurs) return;
    guetCurseurs = setInterval(() => {
      if (document.hidden) return;
      curseurs.forEach((c) => { if (c.isConnected) remplir(c); else curseurs.delete(c); });
      if (!curseurs.size) { clearInterval(guetCurseurs); guetCurseurs = null; }
    }, 400);
  }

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
    anneau: (el) => () => A.anneau(el, nombre(el), { seuils: el.dataset.seuils ?? null }),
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

  /* ------------------------------------------------ nombres et graphiques */
  /* Les grands nombres (chiffres clés) comptent tout seuls : à l'arrivée sur la page ou quand ils apparaissent en
     descendant, depuis 0 ; quand le site les change, depuis l'ancien. Le site écrit son texte comme d'habitude
     (« 1 248,50 », « 12 h 30 ») : à la fin, c'est exactement le sien. data-sans-anim l'empêche. */
  const NOMBRES = ".tuile .v, .hist .v, .fl-jauge-t b, .fl-veh-total b, [data-nombre]";
  const BARRES = ".hb, .vb";                               // graphiques en barres faits de blocs : couchées, debout
  const RE_NOMBRE = /^(\D{0,4}?)(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:([.,])(\d+))?(?![\d.,:/-]*\d)(.*)$/s;
  function lireNombre(t) {
    const m = RE_NOMBRE.exec(t);
    if (!m || /\d{4}|\d[/:.]\d/.test(m[5])) return null;             // une date, une heure, une version : on n'y touche pas
    const sep = (/[ \u00a0\u202f]/.exec(m[2]) || [""])[0], dec = (m[4] || "").length;
    return { v: +(m[2].replace(/\D/g, "") + "." + (m[4] || "0")),
      dire: (x) => { const [e, d] = x.toFixed(dec).split("."); return m[1] + (sep ? e.replace(/\B(?=(\d{3})+$)/g, sep) : e) + (d ? m[3] + d : "") + m[5]; } };
  }
  /* Le texte du nombre dans l'élément (pas l'unité en <small>, ni une bulle « ? »). */
  function noeudNombre(el) {
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) if (/\S/.test(w.currentNode.data) && !w.currentNode.parentElement.closest("small, button, svg, select, input")) return w.currentNode;
    return null;
  }
  const aLEcran = (el) => { const r = el.getBoundingClientRect(); return r.height > 0 && r.top < innerHeight && r.bottom > 0; };
  /* Ce que la page a déjà montré, à la même place : un bloc redessiné pareil ne recompte pas. */
  const montres = new WeakMap();
  const memoire = (el) => {
    const page = el.closest(".page") || document.body;
    if (!montres.has(page)) montres.set(page, new Map());
    return { m: montres.get(page), cle: [...page.querySelectorAll(NOMBRES)].indexOf(el) };
  };
  function compter(el) {
    const n = noeudNombre(el);
    if (!n || el.closest("[data-sans-anim]")) return;
    const e = el._anN || (el._anN = {});
    if (e.court && (n.data === e.ecrit || n.data === e.cible)) return;       // le site a réécrit la même chose
    const lu = lireNombre(n.data), { m, cle } = memoire(el), avant = e.court ? e.vu : m.get(cle);
    e.tour = (e.tour || 0) + 1; e.court = false;
    if (!lu) return;
    if (!aLEcran(el)) { m.delete(cle); return; }            // il comptera quand on le verra
    m.set(cle, lu.v);
    if (A.reduit() || document.hidden || avant === lu.v) return;
    const de = avant === undefined ? 0 : avant, moi = e.tour, duree = 750 * A.vitesse, t0 = performance.now();
    e.court = true; e.cible = n.data;
    const poser = (k) => { const x = noeudNombre(el); if (!x) return false; e.vu = de + (lu.v - de) * (1 - (1 - k) ** 4); x.data = e.ecrit = k < 1 ? lu.dire(e.vu) : e.cible; return true; };
    const pas = (t) => {
      if (e.tour !== moi) return;
      const x = noeudNombre(el);
      if (!el.isConnected || !x || (x.data !== e.ecrit && x.data !== e.cible)) { e.court = false; if (el.isConnected) compter(el); return; }
      const k = Math.min(1, Math.max(0, t - t0) / duree);
      poser(k);
      if (k < 1) requestAnimationFrame(pas); else e.court = false;
    };
    poser(0); requestAnimationFrame(pas);
    // Page cachée en route : le vrai nombre tout de suite.
    setTimeout(() => { if (e.tour === moi && e.court && document.hidden) { poser(1); e.court = false; e.tour++; } }, duree + 100);
  }
  /* Ce qu'on découvre en descendant : le nombre compte, le graphique (<canvas>) se dessine de gauche à droite. */
  let arrive = -1e9;       // le moment de la dernière arrivée sur une page
  const oeil = window.IntersectionObserver && new IntersectionObserver((l) => l.forEach((x) => {
    const el = x.target;
    if (!x.isIntersecting) { if (!x.boundingClientRect.height) el._anVu = false; return; }
    if (el.matches(BARRES)) {
      if (el._anVu || el.closest("[data-sans-anim]")) return;
      el._anVu = true;
      const debout = el.matches(".vb");
      [...el.querySelectorAll(debout ? "i" : ".b")].forEach((b, i) => {
        b.style.transformOrigin = debout ? "50% 100%" : "0 50%";
        joue(b, [{ transform: debout ? "scaleY(0)" : "scaleX(0)" }, { transform: "none" }], 520, { delai: Math.min(i * 25, 300) });
      });
      return;
    }
    if (el.localName !== "canvas") { const { m, cle } = memoire(el); if (m.get(cle) === undefined) compter(el); return; }
    if (el._anVu) return;
    el._anVu = true;
    // À l'arrivée sur la page ou en descendant ; jamais quand le site redessine tout seul un graphique du haut.
    if (!el.closest("[data-sans-anim]") && (scrollY > 0 || performance.now() - arrive < 1500)) joue(el, [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }], 650, { courbe: "ease-out" });
  }), { rootMargin: "0px 0px -8% 0px" });
  const regarder = (el) => { if (oeil && !el._anOeil && !el.closest(".leaflet-container")) { el._anOeil = true; oeil.observe(el); } };
  /* On arrive sur la page : tout recompte. */
  function recompter(page) {
    montres.delete(page);
    page.querySelectorAll(NOMBRES).forEach((el) => { if (el._anN) { el._anN.tour++; if (el._anN.court) { const n = noeudNombre(el); if (n) n.data = el._anN.cible; el._anN.court = false; } } compter(el); });
  }
  /* Un site à plusieurs écrans dans la même page (#…) : l'écran qui s'allume (.page.on) arrive comme une page. */
  const ecrans = new MutationObserver((l) => l.forEach((m) => {
    if (m.target.classList.contains("on") && !/(^|\s)on(\s|$)/.test(m.oldValue || "")) A.arrivee(m.target);
  }));
  const surveiller = (p) => { if (!p._anEcran) { p._anEcran = true; ecrans.observe(p, { attributes: true, attributeFilter: ["class"], attributeOldValue: true }); } };

  /* ------------------------------------------------ ce qui arrive dans la page */
  function preparer(racine) {
    if (racine.nodeType !== 1) return;
    const tous = (sel, fn) => { if (racine.matches(sel)) fn(racine); racine.querySelectorAll(sel).forEach(fn); };
    tous("input[type=range]", habiller);
    tous("[data-anim]", poser);
    tous(".page", surveiller);
    tous(NOMBRES, (el) => { regarder(el); compter(el); });
    tous(".page canvas, " + BARRES, regarder);
    tous("[data-an-nuit]", nuit);
    tous("[data-an-ombres]", (c) => { c.checked = ombresVoulues(); });
  }
  const guetter = () => {
    preparer(document.body);
    new MutationObserver((l) => l.forEach((m) => {
      if (m.type === "attributes") { if (m.target._anBloc) m.target._anBloc(); return; }
      m.addedNodes.forEach(preparer);
      const n = m.target.closest && m.target.closest(NOMBRES);       // le site a changé le nombre
      if (n) compter(n);
    })).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-v", "data-seuils"] });
  };

  /* Titre mot à mot, puis le texte redevient comme avant. */
  function titre(el) {
    if (A.reduit() || !el || !el.textContent.trim()) return;
    if (el.childElementCount) {              // une bulle « ? » ou une icône à côté : seul le texte du début bouge
      const debut = el.firstChild;
      if (debut.nodeType !== 3 || !debut.data.trim()) return;
      const boite = document.createElement("span");
      debut.replaceWith(boite);
      boite.textContent = debut.data;
      A.mots(boite);
      if (/\s$/.test(debut.data)) boite.append(" ");      // l'espace avant la bulle ne saute pas
      dodo(480 + boite.childElementCount * 50).then(() => { if (boite.isConnected) boite.replaceWith(debut); });
      return;
    }
    const texte = el.textContent;
    A.mots(el);
    const mots = [...el.children];
    dodo(480 + mots.length * 50).then(() => { if (mots.length && el.children[0] === mots[0]) el.textContent = texte; });
  }
  /* Au chargement : une page déjà affichée depuis un moment ne se cache pas pour réapparaître. */
  A.dejaVue = () => {
    const vue = performance.getEntriesByName("first-contentful-paint")[0];
    return !!vue && performance.now() - vue.startTime >= 180;
  };
  /* À l'arrivée sur une page seulement, jamais quand elle se met à jour toute seule. */
  A.arrivee = (racine = document) => {
    arrive = performance.now();
    if (A.reduit()) return;
    titre(racine.querySelector(".page.on .page-t, .page-t"));
    const pages = racine.localName ? [racine] : [...racine.querySelectorAll(".page.on")];
    pages.forEach((p) => { p.querySelectorAll(".tuiles").forEach((t) => A.cascade(t)); recompter(p); });
  };

  /* ------------------------------------------------ d'une page à l'autre */
  const CLE_PAGE = "an-page";
  /* L'effet d'un lien : un onglet ou une page du menu s'approche ; un lien dans la page fait glisser. */
  A.effetDe = (a) => (a && a.dataset.anPage) || (a && a.closest(".tabbar, .side, .q-tuiles, .palette, .top") ? "approche" : "glisse");
  /* Garde-fou : un effet de page ne retient jamais la page plus d'une seconde (fenêtre cachée, appareil lent). */
  const limiter = (t) => { const m = setTimeout(() => t.skipTransition(), 1000), f = () => clearTimeout(m); t.finished.then(f, f); };
  /* Change de page sur place : changer() pose le nouveau contenu (et peut rendre une promesse, courte : l'écran est figé
     jusque-là). effet : approche, glisse, retour, pile. */
  A.passer = (changer, effet = "approche") => {
    if (A.reduit() || !document.startViewTransition || document.hidden) return Promise.resolve(changer());
    if (window.passerelleHote) {            // dans le logiciel : jamais d'image à attendre (integre.js), un simple fondu
      const suite = changer(), page = document.querySelector(".pages > .page.on, .pages > .page");
      if (page) joue(page, [{ opacity: 0 }, { opacity: 1 }], 160);
      return Promise.resolve(suite);
    }
    h.dataset.anPage = effet;
    const t = document.startViewTransition(changer);
    t.ready.catch(() => {});
    const fin = () => { if (h.dataset.anPage === effet) delete h.dataset.anPage; };
    t.finished.then(fin, fin);
    limiter(t);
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
    limiter(e.viewTransition);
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
