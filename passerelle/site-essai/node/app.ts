/**
 * Site d'essai (Node) : la même chose que site-essai/python, avec le kit Node. Identique à l'écran :
 * mêmes pages, même HTML, mêmes fichiers (static/ et icônes repris de la version Python).
 *
 * Lancer en local :  npm install && PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1 node app.ts
 * (Node 22.18 ou plus : le TypeScript se lance tel quel.)
 */

import express from "express";
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { ErreurOutil, champ, creerKit, reglage } from "../../kits/node/passerelle-kit.ts";

const ICI = dirname(fileURLToPath(import.meta.url));
const STATIQUE = join(ICI, "..", "python", "static");     // mêmes fichiers que la version Python
const PORT = Number(process.env.PORT ?? 8101);

const app = express();
app.disable("x-powered-by");
const kit = creerKit(app, {
  id: "essai", nom: "Essai", racine: ICI, donnees: process.env.ESSAI_DONNEES ?? join(ICI, "donnees"),
  identite: process.env.ESSAI_IDENTITE === "seul" ? "seul" : "plusieurs", icones: join(STATIQUE, "icones"),
});

kit.section({ id: "essai", titre: "Essai", icone: "sparkle", sous: "Trois réglages pour essayer",
  intro: "Les réglages propres à ce site. Ils s'enregistrent dès que tu les changes, ici ou depuis la Passerelle.",
  reglages: [
    reglage("essai_titre", "texte", "Bonjour", "Titre de l'accueil",
      { aide: "Le grand titre en haut de la page d'accueil du site d'essai." }),
    reglage("essai_carte", "interrupteur", true, "Montrer la carte d'essai",
      { aide: "La carte colorée sous le titre. Coupe-la pour voir l'accueil sans elle." }),
    reglage("essai_couleur", "liste", "lavande", "Couleur de la carte",
      { aide: "Juste pour l'essai : la couleur de la carte d'accueil.", choix: [["lavande", "Lavande"], ["rose", "Rose"], ["or", "Or"]] }),
  ] });
kit.section({ id: "dessin", titre: "Section libre", icone: "edit", sous: "Dessinée par le site",
  intro: "Cette section est dessinée par le site lui-même (static/essai.js).", libre: true,
  reglages: [reglage("essai_taille", "liste", "moyenne", "Taille de la carte",
    { choix: [["petite", "Petite"], ["moyenne", "Moyenne"], ["grande", "Grande"]], aide: "La hauteur de la carte d'accueil." })] });

// ------------------------------------------------------------------ une note par personne (module Identité)
const fichierNotes = () => join(kit.dossier, "notes.json");
function notes(): Record<string, string> {
  try {
    const d = JSON.parse(readFileSync(fichierNotes(), "utf8"));
    return d && typeof d === "object" && !Array.isArray(d) ? d : {};
  } catch { return {}; }
}
function ecrireNotes(d: Record<string, string>) {
  writeFileSync(fichierNotes() + ".tmp", JSON.stringify(d, null, 1));
  renameSync(fichierNotes() + ".tmp", fichierNotes());
}

kit.donnees(() => ({ notes: notes() }), (donnees: any, confirmer: boolean) => {
  const n = donnees?.notes;
  if (!n || typeof n !== "object" || Array.isArray(n) || !Object.entries(n).every(([k, v]) => typeof k === "string" && typeof v === "string")) {
    throw new ErreurOutil("Le fichier ne contient pas de notes lisibles.");
  }
  if (!confirmer) return `Remplacer les ${Object.keys(notes()).length} notes actuelles par les ${Object.keys(n).length} du fichier ?`;
  ecrireNotes(n);
  return `${Object.keys(n).length} notes importées.`;
});

// Un outil MCP propre au site, en plus de l'outil commun « site » (exemple à recopier).
kit.outil("essai_bonjour", "Dit bonjour (outil d'exemple du site d'essai).",
  { nom: { type: "string", description: "À qui dire bonjour" } }, ["nom"], (a) => ({ message: `Bonjour ${a.nom} !` }),
  { genre: "lire", titre: "Dire bonjour" });

// ------------------------------------------------------------------ des tâches rangées par le kit (registre)
// Modules qui se parlent, brique 2 : déclarées en une ligne, elles passent seules dans Mes données, les
// sauvegardes et l'outil Claude « donnees ». Un champ « compte » = une personne du site (kit.comptes()).
const taches = kit.typeDonnees("tache", "Tâches", {
  titre: champ("titre", "texte", { requis: true }),
  pour: "compte",
  pour_le: champ("pour_le", "date", { titre: "Pour le" }),
  priorite: champ("priorite", "liste", { titre: "Priorité", choix: ["basse", "normale", "haute"] }),
  faite: "oui_non",
}, ["comptes", "mcp"]);

// Recherche commune (Ctrl K, lanceur MultiOutils) : les pages du site et les tâches de la personne.
const PAGES = [["Accueil", "La page d'accueil du site d'essai", "/"], ["Paramètres", "Réglages du site d'essai", "/parametres"]];
kit.recherche((texte, req) => {
  const q = texte.toLowerCase();
  return [
    ...PAGES.filter(([t]) => t.toLowerCase().includes(q)).map(([titre, sous_titre, adresse]) => ({ titre, sous_titre, adresse })),
    ...taches.liste(req, {}, { limite: 50 }).filter((t: any) => String(t.titre ?? "").toLowerCase().includes(q))
      .map((t: any) => ({ titre: t.titre, sous_titre: `Tâche n° ${t.id}`, adresse: `/#tache-${t.id}` })),
  ];
});

kit.outil("ajouter_tache", "Ajoute une tâche (titre, pour = id d'une personne du site, pour_le AAAA-MM-JJ).",
  { titre: { type: "string" }, pour: { type: "string" }, pour_le: { type: "string" },
    priorite: { type: "string", enum: ["basse", "normale", "haute"] } }, ["titre"], (a, req) => {
    const t = taches.ajouter(a, req);
    return { message: `Tâche n° ${t.id} ajoutée.`, tache: t };
  }, { titre: "Ajouter une tâche" });

kit.outil("finir_tache", "Marque une tâche faite (son id).", { id: { type: "integer" } }, ["id"], (a, req) => {
  const t = taches.changer(a.id, { faite: true }, req);
  return { message: `Tâche n° ${t.id} faite.`, tache: t };
}, { titre: "Marquer une tâche faite" });

kit.outil("supprimer_tache", "Supprime une tâche (son id), confirm=\"OUI\".",
  { id: { type: "integer" }, confirm: { type: "string" } }, ["id"], (a, req) => {
    if (a.confirm !== "OUI") throw new ErreurOutil("Demande d'abord l'accord de Noë, puis relance avec confirm=\"OUI\".");
    taches.supprimer(a.id, req);
    return { message: `Tâche n° ${a.id} supprimée.` };
  }, { genre: "supprimer", titre: "Supprimer une tâche, après ton accord" });

// ------------------------------------------------------------------ BotPanel (modules qui se parlent, brique 3)
// Une notification qui part toute seule quand une tâche arrive (événement « tache.ajoute »), avec un bouton
// « Marquer faite » qui lance l'action « tache_faite » du site, par le hub (qui vérifie la signature de BotPanel).
kit.notification("tache_ajoutee", "Nouvelle tâche", {
  sur: "tache.ajoute",
  variables: { titre: "Titre de la tâche", pour: "Personne concernée", id: "Numéro de la tâche" },
  message: "📝 **{var:titre}** pour {var:pour} (tâche n° {var:id})",
  boutons: [["Marquer faite", "tache_faite"]],
  champs: [["Pour", "{var:pour}"], ["Numéro", "{var:id}"]],
});

kit.action("tache_faite", "Marquer la tâche faite", { id: "Numéro de la tâche" }, (d, qui, req) => {
  const t = taches.changer(d.id, { faite: true }, req);
  return `✅ Tâche n° ${t.id} « ${t.titre} » faite (par ${qui}).`;
});

// ------------------------------------------------------------------ pages (même HTML que les gabarits Python)
const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] as string));
const icone = (nom: string, classe = "") => `<svg class="i${classe ? " " + classe : ""}" aria-hidden="true"><use href="/commun/v1/icones.svg#i-${nom}"/></svg>`;

function base(page: string, titre: string, contenu: string): string {
  return `<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>${esc(titre)}</title>
  <link rel="stylesheet" href="/commun/v1/commun.css">
  <script src="/commun/v1/commun.js"></script>
  <link rel="stylesheet" href="/static/essai.css">
  <script defer src="/static/essai.js"></script>
</head>
<body data-page="${page}">
<div class="app">
  <aside class="side" aria-label="Menu principal">
    <div class="ligne"><a class="brand" href="/" data-commun-marque></a></div>
    <nav aria-label="Pages">
      <a class="side-it" href="/" data-page="accueil">${icone("home")}<span class="nom">Accueil</span></a>
      <a class="side-it" href="/parametres" data-page="parametres">${icone("gear")}<span class="nom">Paramètres</span></a>
    </nav>
  </aside>
  <div class="main">
    <header class="top">
      <a class="brand" href="/" data-commun-marque></a>
      <span class="esp"></span>
      <span class="essai-nom">${esc(kit.nom)}</span>
    </header>
    <main class="pages">
      <section class="page on">
${contenu}
      </section>
    </main>
  </div>
</div>
<nav class="tabbar" aria-label="Navigation">
  <a class="tab" href="/" data-page="accueil"><span class="ti">${icone("home", "s22")}</span>Accueil</a>
  <a class="tab" href="/parametres" data-page="parametres"><span class="ti">${icone("gear", "s22")}</span>Paramètres</a>
</nav>
</body>
</html>`;
}

app.get("/", (req, res) => {
  const couleur = String(kit.reglage("essai_couleur")), taille = String(kit.reglage("essai_taille"));
  const moi = kit.moi(req), mode = kit.modeIdentite();
  const carte = kit.reglage("essai_carte") ? `
<div class="essai-carte essai-${esc(couleur)} essai-${esc(taille)}" role="img" aria-label="Carte d'essai, ${esc(couleur)}, ${esc(taille)}">
  <b>Carte d'essai</b><span>${esc(couleur.charAt(0).toUpperCase() + couleur.slice(1))} · ${esc(taille)}</span>
</div>` : "";
  const intro = mode === "plusieurs"
    ? `Chaque personne a sa propre note${moi?.email ? ` : celle-ci est à ${esc(moi.email)}` : ""}.`
    : "Mode « Moi seul » : une seule note pour le site, personne n'est lu.";
  res.type("html").set("Cache-Control", "no-store").send(base("accueil", kit.nom, `<div class="page-h"><h1 class="page-t">${esc(kit.reglage("essai_titre"))}</h1></div>${carte}
<section class="carte essai-bloc">
  <h2 class="sec-t">Ma note</h2>
  <p class="intro-p">${intro}</p>
  <textarea class="input" id="essai-note" rows="3" maxlength="2000" placeholder="Écris quelque chose…">${esc(notes()[kit.proprietaire(req)] ?? "")}</textarea>
  <div class="essai-actions"><button type="button" class="btn pri sm" id="essai-garder">Garder la note</button></div>
</section>
<section class="carte essai-bloc">
  <h2 class="sec-t">Pour les essais</h2>
  <p class="intro-p">Une vraie erreur, notée dans le journal du site (Paramètres → Journal et erreurs), pour voir qu'elle remonte bien.</p>
  <div class="essai-actions"><button type="button" class="btn dn sm" id="essai-erreur">Provoquer une erreur</button></div>
</section>`));
});

app.get("/parametres", (_req, res) => {
  res.type("html").set("Cache-Control", "no-store").send(base("parametres", `Paramètres · ${kit.nom}`,
    `<div class="page-h"><h1 class="page-t">Paramètres</h1></div>\n<div data-commun-parametres></div>`));
});

app.use("/static", express.static(STATIQUE, { index: false, setHeaders: (r) => r.setHeader("Cache-Control", "no-cache") }));

app.put("/api/essai/note", express.json({ limit: "64kb" }), (req, res) => {
  if (req.headers["x-site"] !== "1") return res.status(403).json({ ok: false, erreur: "Appel refusé." });
  const d = notes();
  d[kit.proprietaire(req)] = String(req.body?.note ?? "").slice(0, 2000);
  ecrireNotes(d);
  res.json({ ok: true });
});

app.post("/api/essai/erreur", (req, res) => {
  if (req.headers["x-site"] !== "1") return res.status(403).json({ ok: false, erreur: "Appel refusé." });
  throw new Error("Erreur provoquée exprès depuis le site d'essai");
});

kit.terminer();
app.listen(PORT, () => console.log(`Site d'essai (Node) sur le port ${PORT}`));
