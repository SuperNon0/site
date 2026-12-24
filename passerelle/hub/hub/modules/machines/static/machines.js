/* machines.js : page Machines (processeur et mémoire de chaque machine, disques du serveur) et courbes de la fiche.
   Les courbes sont dessinées par Hub.courbe (hub.js). */
(() => {
  "use strict";
  const { api, $, $$ } = window.Hub;
  const esc = (t) => Encre.esc(t);
  const ic = (n, c = "") => `<svg class="i ${c}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const pct = (v) => `${String(Math.round(v)).replace(".", ",")} %`;
  const duree = (s) => (s < 3600 ? `${Math.max(1, Math.floor(s / 60))} min` : s < 86400 ? `${Math.floor(s / 3600)} h` : `${Math.floor(s / 86400)} j`);

  const barre = (nom, v, titre) => `<span class="mc-b" title="${esc(titre)}"><span class="mc-n">${nom}</span><span class="mc-t"><i style="width:${Math.max(1, Math.min(100, v || 0))}%"${v >= 90 ? ' class="haut"' : ""}></i></span><span class="mc-v">${pct(v || 0)}</span></span>`;
  function entete(m) {
    return `<span class="li-ic${m.marche ? " acc" : ""}">${ic(m.genre === "qemu" ? "tv" : "layers")}</span>
      <span class="tx"><b>${esc(m.nom)}</b><small>${m.genre === "qemu" ? "Machine virtuelle" : "Conteneur"} ${m.vmid}${m.marche ? `<span class="mc-dep"> · allumé${m.genre === "qemu" ? "e" : ""} depuis ${duree(m.uptime)}</span>` : m.genre === "qemu" ? " · éteinte" : " · éteint"}</small></span>
      ${m.marche ? `<span class="mc-bs">${barre("CPU", m.cpu, "Processeur")}${barre("RAM", m.mem, `Mémoire : ${m.mem_go} Go sur ${m.maxmem_go} Go`)}</span>` : ""}${ic("chev", "s18 chev")}`;
  }

  async function machines() {
    const zone = $("[data-mc-liste]");
    if (!zone || document.hidden) return;
    let liste;
    try { liste = (await api("GET", "/api/panel/machines")).machines; } catch (e) {
      if (!$(".mc", zone)) zone.innerHTML = `<div class="bandeau-c hub-bandeau-err">${ic("alert", "s18")}<span>${esc(e.message)}</span></div>`;
      return;
    }
    if (!zone.isConnected) return;
    if (!liste.length) { zone.innerHTML = `<div class="carte"><div class="vide">${ic("cloud")}<b>Aucune machine visible</b><span>Vérifie les droits du jeton dans Paramètres → Proxmox.</span></div></div>`; return; }
    const la = new Map($$(".mc", zone).map((d) => [d.dataset.mc, d]));
    const memes = la.size === liste.length && liste.every((m) => la.has(m.cle));
    if (!memes) {
      zone.innerHTML = liste.map((m) => `<details class="mc carte" data-mc="${esc(m.cle)}"${m.site !== null ? ` data-site="${m.site}"` : ""}><summary>${entete(m)}</summary><div class="mc-corps"></div></details>`).join("");
    } else liste.forEach((m) => { Hub.morph($("summary", la.get(m.cle)), entete(m)); });     // l'ordre ne bouge pas sous le doigt
  }

  /* Deux courbes (processeur, mémoire) et le choix 24 heures / 30 jours. */
  function courbes(el, cle, site) {
    if (el.dataset.pret) return;
    el.dataset.pret = "1";
    el.innerHTML = `<div class="ligne mc-outils"><div class="seg" role="group" aria-label="Période"><button type="button" data-p="24h" class="on">24 heures</button><button type="button" data-p="30j">30 jours</button></div>
      ${site ? `<a class="btn sm" href="/panel/sites/${site}">${ic("eye", "s16")}Fiche du site</a>` : ""}</div><div class="mc-courbes"><div data-c="cpu"></div><div data-c="mem"></div></div>`;
    const charger = async (p) => {
      const zone = $(".mc-courbes", el);
      zone.classList.add("attend");
      try {
        const d = await api("GET", `/api/panel/machines/${cle}/courbes?p=${p}`);
        Hub.courbe($("[data-c=cpu]", el), { nom: "Processeur", points: d.cpu, max: 100, texte: pct });
        Hub.courbe($("[data-c=mem]", el), { nom: "Mémoire", points: d.mem, max: 100, texte: pct });
      } catch (e) { $("[data-c=cpu]", el).innerHTML = `<p class="statut err">${esc(e.message)}</p>`; $("[data-c=mem]", el).innerHTML = ""; }
      zone.classList.remove("attend");
    };
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-p]");
      if (!b || b.classList.contains("on")) return;
      $$("[data-p]", el).forEach((x) => x.classList.toggle("on", x === b));
      charger(b.dataset.p);
    });
    charger("24h");
  }
  Hub.courbesMachine = courbes;

  document.addEventListener("toggle", (e) => {
    const d = e.target;
    if (d.matches && d.matches("details.mc") && d.open) courbes($(".mc-corps", d), d.dataset.mc, d.dataset.site || "");
  }, true);

  document.addEventListener("click", async (e) => {
    const r = e.target.closest("[data-mc-relever]");
    if (r) {
      await Encre.occupe(r, async () => {
        try { $("#mc-disques").innerHTML = (await api("POST", "/api/panel/machines/disques")).html; } catch (err) { Encre.toastErr(err); }
      });
      return;
    }

    const c = e.target.closest("[data-mc-copier]");
    if (c) Encre.copier(c.dataset.mcCopier, c);
  });

  Hub.pret(() => {
    if (!$("[data-mc-liste]")) return;
    machines();
    Hub.chaque(15000, machines);
    Hub.ecouter(document, "visibilitychange", () => { if (!document.hidden) machines(); });
  });
})();
