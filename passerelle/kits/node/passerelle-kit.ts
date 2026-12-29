/**
 * passerelle-kit.ts : le kit Node d'un site de la Passerelle (Express 4 ou 5). Même rôle, mêmes adresses,
 * même comportement que le kit Python (kits/python/passerelle_kit.py) : la liste de cas commune
 * (kits/cas.json) passe sur les deux.
 *
 *   import express from "express";
 *   import { creerKit, reglage } from "./passerelle-kit.ts";
 *   const app = express();
 *   const kit = creerKit(app, { id: "essai", nom: "Essai", identite: "plusieurs" });
 *   kit.section({ id: "essai", titre: "Essai", icone: "sparkle", reglages: [
 *     reglage("essai_titre", "texte", "Bonjour", "Titre de l'accueil", { aide: "Le grand titre." }),
 *   ] });
 *   app.get("/", (req, res) => res.send(page(kit.reglage("essai_titre"))));
 *   kit.terminer();                      // À LA FIN : erreurs notées dans le journal du site
 *   app.listen(8101);
 *
 * Sans Express (serveur node:http nu) : appHttp() plus bas prend la place d'Express.
 *
 * Chaque page met deux lignes dans son <head> :
 *   <link rel="stylesheet" href="/commun/v1/commun.css">
 *   <script src="/commun/v1/commun.js"></script>
 * et la page Paramètres un seul élément : <div data-commun-parametres></div>.
 *
 * Node 22.18 ou plus (le TypeScript se lance tel quel), ou tsx / Next.js. Besoin de passerelle-auth.ts
 * (kit d'identification et MCP, hub/hub/static/kit/) à côté. Aucune autre dépendance : Express, s'il y en a un, vient du site.
 *
 * Variables : PASSERELLE_SITE_JSON (site.json écrit par l'agent ; la copie de l'interface commune est à côté,
 * dossier commun/), PASSERELLE_DONNEES (dossier des données du kit), et celles de passerelle-auth.ts.
 */

import { createHash, randomBytes, timingSafeEqual } from "node:crypto";
import { createRequire } from "node:module";
import { appendFileSync, chmodSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { basename, dirname, extname, isAbsolute, join, resolve } from "node:path";
import { parse as lireQuestion } from "node:querystring";
import { gzipSync } from "node:zlib";
import * as pa from "./passerelle-auth.ts";

const TYPES_INTERFACE: Record<string, string> = { ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".svg": "image/svg+xml; charset=utf-8", ".json": "application/json" };
export const VERSION_KIT = "1.6.0";   // même numéro que le kit Python
export const VERSIONS_COMMUNES = ["v1"];
const TYPES = ["texte", "nombre", "interrupteur", "liste", "secret"];   // secret : une clé, un mot de passe ; ne ressort jamais du site
export const MODULES_COMMUNS = ["parametres", "apparence", "identite", "ecran_accueil", "donnees", "maj", "version",
  "journal", "statut", "aide", "maintenance", "mcp", "botpanel"];
/** Les seuls modules que le hub peut couper (onglet Modules) ; les autres sont la base, toujours là. */
export const MODULES_A_LA_CARTE = ["mcp", "botpanel"];
const VERSIONS_MCP = ["2025-06-18", "2025-03-26", "2024-11-05"];
const PUBLICS_MCP = ["/api/mcp", "/api/mcp/oauth/inscription", "/api/mcp/oauth/jeton",
  "/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource"];

/** Message d'un outil MCP montré tel quel à Claude (en français simple). */
export class ErreurOutil extends Error {}
/** Donnée refusée (champ manquant, valeur invalide, pas à toi) : message lisible, montré tel quel. */
export class ErreurDonnees extends ErreurOutil {}

// ------------------------------------------------------------------ registre (modules qui se parlent, 2)
export const TYPES_CHAMPS = ["texte", "nombre", "date", "oui_non", "liste", "compte"];
const RESERVES = ["id", "type", "proprietaire", "auteur", "via", "cree", "modifie"];
const RE_NOM_DONNEE = /^[a-z][a-z0-9_]{0,30}$/;
const RE_DATE = /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?Z?)?$/;
const SCHEMA_REGISTRE = `
CREATE TABLE IF NOT EXISTS registre (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    type         TEXT NOT NULL,
    proprietaire TEXT NOT NULL,
    auteur       TEXT NOT NULL,
    via          TEXT NOT NULL,
    cree         TEXT NOT NULL,
    modifie      TEXT NOT NULL,
    valeurs      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS registre_type ON registre (type, id);
`;
export const OUTIL_DONNEES = {
  name: "donnees", description: "Lire les données du site : types (la liste et leurs champs), liste (type, filtres), lire (type, id).",
  inputSchema: { type: "object", properties: {
    action: { type: "string", enum: ["types", "liste", "lire"] },
    type: { type: "string" }, id: { type: "integer" }, filtres: { type: "object" } }, required: ["action"] },
  annotations: { readOnlyHint: true },
};

/** Un champ d'un type de données : texte, nombre, date, oui_non, liste (avec choix), compte (une personne). */
// ------------------------------------------------------------------ événements et BotPanel (modules qui se parlent, 3)
const RE_EVENEMENT = /^[a-z][a-z0-9_]{0,30}\.[a-z][a-z0-9_]{0,30}$/;
const RE_ABONNEMENT = /^(\*|[a-z][a-z0-9_]{0,30}\.(\*|[a-z][a-z0-9_]{0,30}))$/;
const RE_SLUG = /^[a-z][a-z0-9_]{0,40}$/;
const PROFONDEUR_MAX = 5;    // un événement qui en déclenche un autre… au plus 5 de suite (pas de boucle sans fin)
const ATTENTES_NOTIFICATION = [10, 60, 300];     // le hub ne répond pas : on renvoie après 10 s, 1 min, 5 min, puis on arrête
export interface Evenement { nom: string; quand: string; qui: string; via: string; donnee: Donnee }
export type Abonne = (donnee: Donnee, evt: Evenement, req?: any) => unknown;
/** Une notification BotPanel déclarée par le site (kit.notification). slug : court, sans le préfixe du site. */
export interface Notification { slug: string; titre: string; variables: Record<string, string>; sur: string; message: string; boutons: [string, string][];
  /** Champs de l'embed Discord (BotPanel → « Champs ») : [nom, valeur avec {var:…}, en ligne ?]. */
  champs: [string, string, boolean][] }
/** Une action que BotPanel peut lancer sur le site (bouton ou commande), par le hub (kit.action). */
export interface Action { nom: string; titre: string; donnees: Record<string, string>; f: (d: Record<string, string>, qui: string, req: any) => unknown }

export interface Champ { nom: string; type: string; titre: string; requis: boolean; choix: unknown[] }
export function champ(nom: string, type = "texte", o: { titre?: string; requis?: boolean; choix?: unknown[] } = {}): Champ {
  if (!RE_NOM_DONNEE.test(nom) || RESERVES.includes(nom)) throw new Error(`Nom de champ invalide ou réservé : ${nom}`);
  if (!TYPES_CHAMPS.includes(type)) throw new Error(`Type de champ inconnu : ${type} (${TYPES_CHAMPS.join(", ")})`);
  if (type === "liste" && !(o.choix ?? []).length) throw new Error(`Le champ liste « ${nom} » a besoin de choix`);
  const titre = o.titre || (nom.replace(/_/g, " ").charAt(0).toUpperCase() + nom.replace(/_/g, " ").slice(1));
  return { nom, type, titre, requis: !!o.requis, choix: [...(o.choix ?? [])] };
}

export type Donnee = Record<string, any>;

/** Un type de données rangé par le kit (registre.sqlite dans le dossier des données du site). Chaque donnée
 *  garde id, type, proprietaire, auteur, via (site, claude, hub), cree, modifie et ses champs ; elle passe
 *  seule dans Mes données, les sauvegardes du panel et l'outil Claude « donnees » (lecture). */
export class TypeDonnees {
  kit: Kit; nom: string; titre: string; champs: Champ[]; besoin: string[];
  constructor(kit: Kit, nom: string, titre: string, champs: Champ[], besoin: string[]) {
    this.kit = kit; this.nom = nom; this.titre = titre; this.champs = champs; this.besoin = besoin;
  }

  schema() {
    return { nom: this.nom, titre: this.titre, besoin: [...this.besoin],
      champs: this.champs.map((c) => {
        const d: Record<string, unknown> = { nom: c.nom, type: c.type, titre: c.titre, requis: c.requis };
        if (c.choix.length) d.choix = c.choix;
        return d;
      }) };
  }

  // ---------------------------------------------------------- valeurs
  valider(valeurs: any, avant: Record<string, unknown> | null = null, souple = false): Record<string, unknown> {
    if (!valeurs || typeof valeurs !== "object" || Array.isArray(valeurs)) throw new ErreurDonnees("Les valeurs vont dans un objet {champ: valeur}.");
    const connus = new Map(this.champs.map((c) => [c.nom, c]));
    const inconnus = Object.keys(valeurs).filter((k) => !connus.has(k));
    if (inconnus.length) throw new ErreurDonnees(`Champ inconnu pour « ${this.titre} » : ${inconnus.join(", ")}. Champs : ${[...connus.keys()].join(", ")}.`);
    const out: Record<string, unknown> = { ...(avant ?? {}) };
    for (const [k, v] of Object.entries(valeurs)) out[k] = this.valeur(connus.get(k) as Champ, v, souple);
    const manquants = this.champs.filter((c) => c.requis && (out[c.nom] === null || out[c.nom] === undefined || out[c.nom] === "")).map((c) => c.titre);
    if (manquants.length) throw new ErreurDonnees(`À remplir : ${manquants.join(", ")}.`);
    return out;
  }

  private valeur(c: Champ, v: any, souple: boolean): unknown {
    if (v === null || v === undefined || v === "") return null;
    if (c.type === "texte") {
      if (!["string", "number"].includes(typeof v)) throw new ErreurDonnees(`« ${c.titre} » : un texte.`);
      return String(v).slice(0, 5000);
    }
    if (c.type === "nombre") {
      if (typeof v === "boolean") throw new ErreurDonnees(`« ${c.titre} » : un nombre.`);
      const t = String(v).replace(",", ".").trim();
      const n = Number(t);
      if (!t || !Number.isFinite(n)) throw new ErreurDonnees(`« ${c.titre} » : un nombre.`);
      return n;
    }
    if (c.type === "date") {
      if (typeof v !== "string" || !RE_DATE.test(v)) throw new ErreurDonnees(`« ${c.titre} » : une date AAAA-MM-JJ.`);
      return v;
    }
    if (c.type === "oui_non") {
      if (typeof v === "boolean") return v;
      const t = String(v).toLowerCase();
      if (["oui", "true", "1"].includes(t)) return true;
      if (["non", "false", "0"].includes(t)) return false;
      throw new ErreurDonnees(`« ${c.titre} » : oui ou non.`);
    }
    if (c.type === "liste") {
      if (!c.choix.includes(v)) throw new ErreurDonnees(`« ${c.titre} » : un de ${c.choix.map(String).join(", ")}.`);
      return v;
    }
    // compte : une personne du site (kit.comptes()) ; sans liste encore reçue, une adresse suffit
    const x = String(v).trim().toLowerCase();
    const ids = new Set(this.kit.comptes().map((p) => p.id));
    if ((ids.size && !ids.has(x) && !souple) || !x || x.length > 200) {
      throw new ErreurDonnees(`« ${c.titre} » : une personne du site (action comptes de l'outil site).`);
    }
    return x;
  }

  // ---------------------------------------------------------- qui
  private qui(req?: any): [string, string, string] {
    const seul = this.kit.modeIdentite() === "seul";
    if (!req) return [seul ? "moi" : "site", "site", "site"];
    if (this.kit.hub(req)) {
      const via = etat(req).via ?? "hub";     // « botpanel » : une action lancée depuis Discord
      return [seul ? "moi" : via, via, via];
    }
    const u = this.kit.utilisateur(req);
    const auteur = seul ? "moi" : (u ? u.email.toLowerCase() : "site");
    return [this.kit.proprietaire(req), auteur, etat(req).via ?? "site"];
  }

  /** La personne de req peut lire et changer cette donnée : la sienne, celle qui la nomme dans un champ
   *  « compte », ou n'importe laquelle pour un admin, le hub, ou en « Moi seul ». Sans req : oui. */
  peut(d: Donnee, req?: any): boolean {
    if (!req || this.kit.modeIdentite() === "seul" || this.kit.hub(req) || this.kit.estAdmin(req)) return true;
    const moi = this.kit.proprietaire(req);
    return d.proprietaire === moi || this.champs.some((c) => c.type === "compte" && d[c.nom] === moi);
  }

  // ---------------------------------------------------------- base
  private ligne(r: any): Donnee {
    let valeurs: any = {};
    try { valeurs = JSON.parse(r.valeurs); } catch { /* illisible */ }
    const d: Donnee = { id: Number(r.id), type: r.type };
    for (const c of this.champs) d[c.nom] = valeurs?.[c.nom] ?? null;
    return { ...d, proprietaire: r.proprietaire, auteur: r.auteur, via: r.via, cree: r.cree, modifie: r.modifie };
  }

  private brut(id: unknown): Donnee | null {
    const n = Number.parseInt(String(id), 10);
    if (!Number.isInteger(n)) return null;
    const r = this.kit.registre().prepare("SELECT * FROM registre WHERE type = ? AND id = ?").get(this.nom, n);
    return r ? this.ligne(r) : null;
  }

  ajouter(valeurs: any, req?: any): Donnee {
    const v = this.valider(valeurs);
    const [proprietaire, auteur, via] = this.qui(req);
    const t = maintenantIso();
    const r = this.kit.registre().prepare("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) VALUES (?, ?, ?, ?, ?, ?, ?)")
      .run(this.nom, proprietaire, auteur, via, t, t, JSON.stringify(v));
    const d = this.brut(r.lastInsertRowid) as Donnee;
    this.kit.emettre(`${this.nom}.ajoute`, d, req);
    return d;
  }

  lire(id: unknown, req?: any, tous = false): Donnee | null {
    const d = this.brut(id);
    return d && (tous || this.peut(d, req)) ? d : null;
  }

  changer(id: unknown, valeurs: any, req?: any): Donnee {
    const d = this.brut(id);
    if (!d || !this.peut(d, req)) throw new ErreurDonnees(`${this.titre} n° ${id} : introuvable.`);
    const avant: Record<string, unknown> = {};
    for (const c of this.champs) avant[c.nom] = d[c.nom];
    const v = this.valider(valeurs, avant);
    const [, auteur, via] = this.qui(req);
    this.kit.registre().prepare("UPDATE registre SET valeurs = ?, modifie = ?, auteur = ?, via = ? WHERE type = ? AND id = ?")
      .run(JSON.stringify(v), maintenantIso(), auteur, via, this.nom, d.id);
    const apres = this.brut(d.id) as Donnee;
    this.kit.emettre(`${this.nom}.change`, apres, req);
    return apres;
  }

  supprimer(id: unknown, req?: any): Donnee {
    const d = this.brut(id);
    if (!d || !this.peut(d, req)) throw new ErreurDonnees(`${this.titre} n° ${id} : introuvable.`);
    this.kit.registre().prepare("DELETE FROM registre WHERE type = ? AND id = ?").run(this.nom, d.id);
    this.kit.emettre(`${this.nom}.supprime`, d, req);
    return d;
  }

  /** Les données visibles par la personne de req (tous : toutes), les plus récentes d'abord ; filtres : champ → valeur. */
  liste(req?: any, filtres: Record<string, unknown> = {}, o: { tous?: boolean; limite?: number } = {}): Donnee[] {
    const connus = new Set([...this.champs.map((c) => c.nom), "proprietaire", "auteur", "via"]);
    const inconnus = Object.keys(filtres).filter((k) => !connus.has(k));
    if (inconnus.length) throw new ErreurDonnees(`Filtre inconnu : ${inconnus.join(", ")}.`);
    const limite = Math.max(1, Math.min(Math.trunc(Number(o.limite ?? 200)) || 200, 5000));
    const out: Donnee[] = [];
    // Ligne par ligne : on s'arrête dès qu'il y en a assez.
    for (const r of this.kit.registre().prepare("SELECT * FROM registre WHERE type = ? ORDER BY id DESC").iterate(this.nom)) {
      const d = this.ligne(r);
      if ((o.tous || this.peut(d, req)) && Object.entries(filtres).every(([k, v]) => d[k] === v)) {
        out.push(d);
        if (out.length >= limite) break;
      }
    }
    return out;
  }

  /** Toutes les données, sans limite (export « Mes données ») : une ligne oubliée ici serait perdue à l'import. */
  tout(): Donnee[] {
    return this.kit.registre().prepare("SELECT * FROM registre WHERE type = ? ORDER BY id").all(this.nom).map((r: any) => this.ligne(r));
  }
}

/** UN SEUL outil commun, description courte (chaque outil est redécrit à Claude à chaque conversation). */
export const MOI = { id: "moi", nom: "Moi", email: "", groupes: [] as string[], admin: true };
export interface Compte { id: string; nom: string; email: string; groupes: string[]; admin: boolean }
/** Ce que Claude peut faire, montré dans Paramètres → Claude (MCP), rangé par genre (même liste dans les deux kits). */
export const GENRES_OUTIL = ["lire", "modifier", "supprimer"] as const;
export type GenreOutil = typeof GENRES_OUTIL[number];
export const CAPACITES_SITE: [string, GenreOutil, string][] = [
  ["Voir l'état du site", "lire", "site"],
  ["Lire le journal des erreurs", "lire", "site"],
  ["Vérifier que les pages s'ouvrent", "lire", "site"],
  ["Voir les personnes du site", "lire", "site"],
  ["Mettre à jour le site, après ton accord", "modifier", "site"],
  ["Revenir à la version d'avant, après ton accord", "modifier", "site"],
];

export const OUTIL_SITE = {
  name: "site", description: "Gérer le site : etat, journal (erreurs récentes), verifier (ouvre chaque page), "
    + "comptes (les personnes du site, avec leur id), mettre_a_jour, revenir (version précédente). Ces deux-là : confirm=\"OUI\".",
  inputSchema: { type: "object", properties: {
    action: { type: "string", enum: ["etat", "journal", "verifier", "comptes", "mettre_a_jour", "revenir"] },
    confirm: { type: "string" } }, required: ["action"] },
};

// ------------------------------------------------------------------ réglages et sections
export interface Reglage {
  cle: string; type: string; defaut: unknown; phrase: string; aide?: string;
  choix?: Array<[unknown, string]>; min?: number | null; max?: number | null; sous?: string;
}

/** Un réglage déclaré en une ligne (mêmes règles que Reglage du kit Python). */
export function reglage(cle: string, type: string, defaut: unknown, phrase: string,
  plus: { aide?: string; choix?: Array<[unknown, string] | string>; min?: number; max?: number; sous?: string } = {}): Reglage {
  if (!/^[a-z][a-z0-9_]{0,40}$/.test(cle)) throw new Error(`Réglage « ${cle} » : nom en minuscules, chiffres et _ seulement`);
  if (!TYPES.includes(type)) throw new Error(`Réglage « ${cle} » : type « ${type} » inconnu (${TYPES.join(", ")})`);
  const choix = (plus.choix ?? []).map((c) => (Array.isArray(c) ? [c[0], c[1]] : [c, c]) as [unknown, string]);
  if (type === "liste" && !choix.length) throw new Error(`Réglage « ${cle} » : une liste a besoin de choix`);
  return { cle, type, defaut, phrase, aide: plus.aide ?? "", choix, min: plus.min ?? null, max: plus.max ?? null, sous: plus.sous ?? "" };
}

class Refus extends Error {}

function lireTexte(r: Reglage, brut: string): unknown {
  if (r.type === "interrupteur") return ["1", "oui", "true", "vrai", "on"].includes(brut.trim().toLowerCase());
  return verifier(r, brut);
}

function verifier(r: Reglage, v: unknown): unknown {
  if (r.type === "interrupteur") {
    if (typeof v !== "boolean") throw new Refus("oui ou non attendu");
    return v;
  }
  if (r.type === "nombre") {
    if (typeof v === "boolean" || v === null || v === "" || Array.isArray(v)) throw new Refus("un nombre attendu");
    const n = Number(v);
    if (!Number.isFinite(n)) throw new Refus("un nombre attendu");
    if ((r.min != null && n < r.min) || (r.max != null && n > r.max)) throw new Refus(`entre ${r.min} et ${r.max}`);
    return n;
  }
  if (r.type === "liste") {
    const c = (r.choix ?? []).find((x) => String(x[0]) === String(v));
    if (!c) throw new Refus("un des choix proposés");
    return c[0];
  }
  if (typeof v !== "string" || v.length > 2000) throw new Refus("un texte de 2000 signes au plus");
  return v.trim();
}

export interface Section {
  id: string; titre: string; icone?: string; groupe?: string; sous?: string; intro?: string;
  reglages?: Reglage[]; libre?: boolean; admin?: boolean;
}

export interface Options {
  id: string; nom: string; donnees?: string; identite?: "seul" | "plusieurs"; nouveautes?: string;
  icones?: string; couleurFond?: string; modules?: Record<string, Record<string, unknown> | false>;
  publics?: string[]; racine?: string;
}

/** Une page du site dans la barre commune (dessinée par le hub, charte 24). */
export interface Menu {
  nom: string; adresse: string; icone?: string;
  /** vide = liste principale ; sinon un titre (ex. « Outils ») au-dessus d'un groupe */
  groupe?: string;
  /** true = un des 3 onglets du bas sur téléphone (sinon les 3 premiers de la liste) */
  onglet?: boolean;
  /** le data-page de <body> qui allume ce menu (défaut : tiré de l'adresse) */
  page?: string;
  /** montré aux admins seulement */
  admin?: boolean;
  /** un nombre à côté du menu (ex. captures), lu à chaque contrat */
  pastille?: () => number;
}
/** « / » → accueil ; « /films/12 » → films ; « /#bibliotheque » → bibliotheque (site à une seule page). */
const pageDe = (adresse: string) => {
  const [avant, ...reste] = adresse.split("?")[0].split("#");
  const chemin = avant.replace(/^\/+|\/+$/g, ""), ancre = reste.join("#").replace(/^\/+|\/+$/g, "");
  if (!chemin && ancre) return ancre.split("/")[0];
  return chemin ? chemin.split("/")[0] : "accueil";
};

const maintenantIso = () => new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
/** Le type d'une photo d'après ses premiers octets (jamais d'après son nom). */
function typeImage(octets: Uint8Array): string {
  const b = Buffer.from(octets.buffer, octets.byteOffset, octets.byteLength), debut = b.toString("latin1", 0, 12);
  if (debut.startsWith("\xff\xd8\xff")) return "image/jpeg";
  if (debut.startsWith("\x89PNG\r\n\x1a\n")) return "image/png";
  if (debut.startsWith("GIF8")) return "image/gif";
  if (debut.startsWith("RIFF") && debut.slice(8) === "WEBP") return "image/webp";
  throw new Error("Photo illisible : JPEG, PNG, WebP ou GIF seulement.");
}

function ecrireAtomique(chemin: string, contenu: string) {
  const tmp = `${chemin}.${process.pid}.tmp`;       // un fichier par processus : jamais mélangés
  writeFileSync(tmp, contenu, "utf8");
  renameSync(tmp, chemin);
}

/** Ce qui change quand un fichier change : le fichier lui-même (remplacé), sa date, sa taille. */
function etatFichier(chemin: string): { cle: string; taille: number } | null {
  const s = statSync(chemin, { bigint: true, throwIfNoEntry: false });
  return s ? { cle: `${s.ino}-${s.mtimeNs}-${s.size}`, taille: Number(s.size) } : null;
}
const JSON_LUS = new Map<string, { cle: string; valeur: any }>();
/** Le contenu d'un fichier JSON, relu seulement quand il a changé (ne pas modifier ce qui est rendu). */
function lireJson(chemin: string): any {
  try {
    const e = etatFichier(chemin);
    if (!e) return undefined;
    let lu = JSON_LUS.get(chemin);
    if (!lu || lu.cle !== e.cle) {
      lu = { cle: e.cle, valeur: undefined };
      try { lu.valeur = JSON.parse(readFileSync(chemin, "utf8")); } catch { /* illisible */ }
      JSON_LUS.set(chemin, lu);
    }
    return lu.valeur;
  } catch { return undefined; }
}

/** Un journal du site (erreurs, événements) : une ligne JSON par entrée, ajoutée à la fin du fichier.
 *  Un site tourne parfois en plusieurs processus : chacun ajoute sa ligne, personne ne réécrit le travail des autres
 *  (avant le kit 1.5.0, le dernier qui écrivait effaçait ce que les autres avaient noté). Le fichier est raccourci aux
 *  200 dernières lignes quand il devient gros. */
class Journal {
  private memoire: any[] = [];
  private vu = "";
  private readonly fichier: string;
  private readonly gros: number;
  constructor(fichier: string, gros: number) { this.fichier = fichier; this.gros = gros; }

  ajouter(x: any) {
    const octets = Buffer.from(JSON.stringify(x) + "\n");
    this.relire();
    this.memoire = [...this.memoire, x].slice(-200);
    try {
      const avant = etatFichier(this.fichier);
      appendFileSync(this.fichier, octets);
      const apres = etatFichier(this.fichier);
      if (apres && apres.taille > this.gros) {
        this.relire();
        ecrireAtomique(this.fichier, this.memoire.map((y) => JSON.stringify(y) + "\n").join(""));
        this.vu = etatFichier(this.fichier)?.cle ?? "";
      } else if (apres && this.vu === (avant?.cle ?? "") && apres.taille === (avant?.taille ?? 0) + octets.length) {
        this.vu = apres.cle;             // seule notre ligne est arrivée : rien à relire
      }
    } catch { /* disque plein : l'entrée reste au moins en mémoire */ }
  }

  lignes(): any[] { this.relire(); return this.memoire; }

  private relire() {
    try {
      const e = etatFichier(this.fichier);
      if (!e || e.cle === this.vu) return;
      const lues: any[] = [];
      for (const l of readFileSync(this.fichier, "utf8").split("\n").filter(Boolean).slice(-200)) {
        try { const x = JSON.parse(l); if (x && typeof x === "object") lues.push(x); } catch { /* ligne abîmée */ }
      }
      this.memoire = lues; this.vu = e.cle;
    } catch { /* illisible : ce qu'on a en mémoire */ }
  }
}
const esc = (s: string) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] as string));

// État de la requête en cours (personne, hub) : gardé sur l'objet req lui-même.
const ETAT = Symbol("passerelle-kit");
function etat(req: any): any {
  return req[ETAT] ?? (req[ETAT] = {});
}

// ------------------------------------------------------------------ sans Express : un serveur node:http nu
// appHttp() donne au kit ce qu'il attend d'Express, et rien de plus, pour un site qui n'a que node:http :
//   const app = appHttp({ ouverts: { "/jouer": joueurs } });   // joueurs(req, res) : jamais dans le kit
//   const kit = creerKit(app, { … });  kit.terminer();
//   createServer((req, res) => app(req, res, hote)).listen(3000);   // hote(req, res) : la personne est vérifiée
// Les cas communs (kits/cas.json) passent aussi sans Express : python3 kits/tester.py node-http.
export type GestionHttp = (req: any, res: any) => unknown;
type Etape = { methode: string; chemin: string | RegExp | null; f: (...a: any[]) => unknown; erreur: boolean };
const TYPES_HTTP: Record<string, string> = { ...TYPES_INTERFACE, ".json": "application/json; charset=utf-8", ".html": "text/html; charset=utf-8",
  ".txt": "text/plain; charset=utf-8", ".webmanifest": "application/manifest+json", ".png": "image/png", ".jpg": "image/jpeg",
  ".webp": "image/webp", ".ico": "image/x-icon", ".woff2": "font/woff2" };
/** Les adresses du kit : jamais dans « ouverts », elles échapperaient à la vérification de la personne. */
const ADRESSES_KIT = ["/commun", "/api/commun", "/api/mcp", "/.well-known", "/parametres", "/reglages", "/sante", "/statut",
  "/manifest.webmanifest", "/sw.js", "/favicon.ico"];

/** L'adresse demandée, telle quelle (ni décodée ni raccourcie : « .. » n'est jamais suivi). */
function cheminHttp(url: string): [string, string] {
  const u = url.replace(/^https?:\/\/[^/?#]*/i, "").split("#")[0], q = u.indexOf("?");
  return [(q < 0 ? u : u.slice(0, q)) || "/", q < 0 ? "" : u.slice(q + 1)];
}

function habillerRequete(req: any, chemin: string, question: string) {
  req.path = chemin;
  req.query = lireQuestion(question);
  req.originalUrl ??= req.url;
  req.params = {};
  req.acceptsEncodings = (nom: string) => String(req.headers["accept-encoding"] ?? "").split(",").some((x) => {
    const [n, ...o] = x.trim().toLowerCase().split(/\s*;\s*/);
    return n === nom && !o.some((y) => /^q=0(\.0*)?$/.test(y));
  }) ? nom : false;
}

function habillerReponse(req: any, res: any) {
  const pasChange = (): boolean => {          // le navigateur a déjà cette version : 304
    if (!["GET", "HEAD"].includes(req.method) || res.statusCode !== 200 || /no-cache/.test(String(req.headers["cache-control"] ?? ""))) return false;
    const vus = req.headers["if-none-match"], etag = String(res.getHeader("ETag") ?? "").replace(/^W\//, "");
    if (vus !== undefined) return vus.trim() === "*" || (!!etag && vus.split(",").some((x: string) => x.trim().replace(/^W\//, "") === etag));
    const depuis = Date.parse(req.headers["if-modified-since"] ?? ""), date = Date.parse(String(res.getHeader("Last-Modified") ?? ""));
    return depuis >= date;
  };
  const partir = (corps: Buffer) => {
    if (pasChange()) res.statusCode = 304;
    if ([204, 304].includes(res.statusCode)) {
      for (const h of ["Content-Type", "Content-Length", "Content-Encoding"]) res.removeHeader(h);
      return res.end();
    }
    res.setHeader("Content-Length", corps.length);
    return req.method === "HEAD" ? res.end() : res.end(corps);
  };
  res.status = (n: number) => { res.statusCode = n; return res; };
  res.get = (nom: string) => res.getHeader(nom);
  res.set = (a: string | Record<string, any>, v?: any) => {
    for (const [k, x] of typeof a === "string" ? [[a, v]] : Object.entries(a)) res.setHeader(k, x);
    return res;
  };
  res.type = (t: string) => {
    const s = t.includes("/") ? t : TYPES_HTTP["." + t.replace(/^\./, "")] ?? "application/octet-stream";
    return res.set("Content-Type", /^text\/[a-z]+$/.test(s) ? s + "; charset=utf-8" : s);
  };
  res.send = (corps: any) => {
    if (corps !== null && typeof corps === "object" && !(corps instanceof Uint8Array)) return res.json(corps);
    const texte = !(corps instanceof Uint8Array);
    const b = texte ? Buffer.from(String(corps ?? "")) : Buffer.from(corps);
    if (!res.getHeader("Content-Type")) res.type(texte ? "html" : "bin");
    if (!res.getHeader("ETag")) res.setHeader("ETag", `W/"${createHash("sha256").update(b).digest("hex").slice(0, 32)}"`);
    return partir(b);
  };
  res.json = (d: unknown) => {
    if (!res.getHeader("Content-Type")) res.set("Content-Type", "application/json; charset=utf-8");
    return res.send(JSON.stringify(d) ?? "null");
  };
  res.redirect = (a: number | string, b?: string) => {
    res.statusCode = typeof a === "number" ? a : 302;
    res.setHeader("Location", String(typeof a === "number" ? b : a));
    res.end();
  };
  res.sendFile = (fichier: string, o: { headers?: Record<string, string> } = {}) => {
    const s = basename(fichier).startsWith(".") ? undefined : statSync(fichier, { throwIfNoEntry: false });
    if (!s?.isFile()) return res.status(404).type("text/plain").send("Introuvable.");
    res.type(extname(fichier)).set({ "Last-Modified": s.mtime.toUTCString(), ETag: `W/"${s.size.toString(16)}-${Math.floor(s.mtimeMs).toString(16)}"`,
      ...o.headers });
    return partir(readFileSync(fichier));
  };
}

/** L'« app » à donner à creerKit quand le site n'a pas Express. À appeler pour chaque demande : app(req, res, suite).
 *  suite(req, res) : les pages du site, une fois la personne vérifiée par le kit ; sans elle, 404.
 *  ouverts : { "/jouer": gestion } : ce chemin et tout ce qui est dessous vont droit à « gestion », avant le kit : ni
 *  vérification, ni identité, ni maintenance, et req et res tels que Node les donne. */
export function appHttp(o: { ouverts?: Record<string, GestionHttp> } = {}): any {
  const ouverts = Object.entries(o.ouverts ?? {}).map(([p, f]) => {
    const c = p.replace(/\/+$/, "");
    if (!/^(\/[A-Za-z0-9_-][A-Za-z0-9._-]*)+$/.test(c)) throw new Error(`ouverts : « ${p} » n'est pas un chemin simple comme « /jouer »`);
    const touche = ADRESSES_KIT.find((a) => a === c || a.startsWith(c + "/") || c.startsWith(a + "/"));
    if (touche) throw new Error(`ouverts : « ${p} » ouvrirait une adresse du kit (${touche})`);
    if (typeof f !== "function") throw new Error(`ouverts : il faut une fonction (req, res) pour « ${p} »`);
    return [c, f] as const;
  });
  const etapes: Etape[] = [];

  const correspond = (e: Etape, req: any): boolean => {
    if (e.chemin === null) return true;
    if (e.methode !== "ALL" && e.methode !== req.method && !(e.methode === "GET" && req.method === "HEAD")) return false;
    if (e.chemin instanceof RegExp) { req.params = {}; return e.chemin.test(req.path); }
    const voulu = e.chemin.split("/"), recu = req.path.replace(/(.)\/$/, "$1").split("/");
    if (voulu.length !== recu.length) return false;
    const params: Record<string, string> = {};
    for (let i = 0; i < voulu.length; i++) {
      if (!voulu[i].startsWith(":")) { if (voulu[i] !== recu[i]) return false; continue; }
      try { params[voulu[i].slice(1)] = decodeURIComponent(recu[i]); } catch { return false; }
      if (!recu[i]) return false;
    }
    req.params = params;
    return true;
  };

  /** Personne n'a pris l'erreur (kit.terminer() pas appelé, ou réponse déjà commencée). */
  const perdue = (err: any, res: any) => {
    console.error(err);
    if (!res.headersSent) { res.statusCode = 500; res.setHeader("Content-Type", "text/plain; charset=utf-8"); res.end("Erreur du site."); }
    else if (!res.writableEnded) res.destroy();
  };

  const app: any = async (req: any, res: any, suite?: GestionHttp) => {
    const [chemin, question] = cheminHttp(String(req.url ?? "/"));
    const ouvert = ouverts.find(([p]) => chemin === p || chemin.startsWith(p + "/"));
    if (ouvert) {
      // « /jouer/../api/… » : un site qui raccourcit l'adresse croirait recevoir une page vérifiée. Refusé.
      if (/\/\.{1,2}(\/|$)|\/\/|\\|%2e|%2f|%5c/i.test(chemin)) { res.statusCode = 400; return void res.end("Adresse refusée."); }
      try { await ouvert[1](req, res); } catch (e) { perdue(e, res); }
      return;
    }
    habillerRequete(req, chemin, question);
    habillerReponse(req, res);
    // Une étape à la fois ; une erreur saute aux étapes d'erreur (kit.terminer), où qu'elles soient. Ne rejette jamais.
    const avancer = async (i: number, err?: any): Promise<void> => {
      while (i < etapes.length && !(err ? etapes[i].erreur : !etapes[i].erreur && correspond(etapes[i], req))) i++;
      const e = etapes[i];
      if (!e && err) return perdue(err, res);
      let passe = false;
      const suivant = (x?: any) => {
        if (passe) return Promise.resolve();
        passe = true;
        return x ? avancer(err ? i + 1 : 0, x) : avancer(i + 1);
      };
      try {
        if (e) await (err ? e.f(err, req, res, suivant) : e.f(req, res, suivant));
        else if (suite) await suite(req, res);
        else res.status(404).type("text/plain").send("Introuvable.");
      } catch (x) {
        const erreur = x || new Error("Erreur sans détail");
        if (passe) perdue(erreur, res); else await suivant(erreur);
      }
    };
    await avancer(0);
  };
  app.use = (f: any) => { etapes.push({ methode: "ALL", chemin: null, f, erreur: f.length === 4 }); return app; };
  for (const m of ["get", "post", "put", "patch", "delete", "all"]) {
    app[m] = (chemin: string | RegExp, ...fs: any[]) => {
      for (const f of fs) etapes.push({ methode: m.toUpperCase(), chemin, f, erreur: false });
      return app;
    };
  }
  return app;
}

// ------------------------------------------------------------------ le kit
export class Kit {
  app: any; id: string; nom: string; identiteDefaut: string; dossier: string; fichierNouveautes: string;
  dossierIcones: string; couleurFond: string; publics: string[]; sections: Section[] = []; menus: Menu[] = [];
  modules: Record<string, Record<string, unknown>> = {};
  outils: Record<string, { f: (args: any, req: any) => unknown; schema: unknown; genre: GenreOutil; titre: string }> = {};
  /** Pages ouvertes par l'action « verifier » de l'outil site (charte E14) : le site AJOUTE les siennes. */
  parcours: string[] = ["/", "/parametres", "/statut", "/manifest.webmanifest", "/sw.js", "/api/commun/contrat", "/api/commun/version"];
  types: Record<string, TypeDonnees> = {};
  private baseRegistre: any = null;
  private exporter: (() => unknown) | null = null;
  private importer: ((d: unknown, confirmer: boolean) => string | Promise<string>) | null = null;
  private journalErreurs!: Journal;
  private abonnes: Record<string, Abonne[]> = {};
  private journalEvenements!: Journal;
  private profondeur = 0;
  notifications: Record<string, Notification> = {};
  actions: Record<string, Action> = {};

  constructor(app: any, o: Options) {
    const identite = o.identite ?? "plusieurs";
    if (!["seul", "plusieurs"].includes(identite)) throw new Error("identite : « seul » (Moi seul) ou « plusieurs » (Plusieurs personnes)");
    this.app = app; this.id = o.id; this.nom = o.nom; this.identiteDefaut = identite;
    const racine = o.racine ?? process.cwd();
    this.dossier = resolve(process.env.PASSERELLE_DONNEES || o.donnees || join(racine, "donnees"));
    mkdirSync(this.dossier, { recursive: true });
    const nv = o.nouveautes ?? "nouveautes.json";
    this.fichierNouveautes = isAbsolute(nv) ? nv : join(racine, nv);
    this.dossierIcones = o.icones ? resolve(racine, o.icones) : join(racine, "static", "icones");
    this.couleurFond = o.couleurFond ?? "#0b0f17";
    this.publics = o.publics ?? [];
    for (const m of MODULES_COMMUNS) if (m !== "donnees") this.modules[m] = {};
    for (const [m, opts] of Object.entries(o.modules ?? {})) {
      if (opts === false) delete this.modules[m]; else this.modules[m] = { ...(opts || {}) };
    }
    this.journalErreurs = new Journal(join(this.dossier, "erreurs.jsonl"), 2 << 20);
    this.journalEvenements = new Journal(join(this.dossier, "evenements.jsonl"), 256 << 10);
    this.preparerMcp();
    this.brancher();
  }

  // -------------------------------------------------------------- déclarations du site
  section(s: Section): Section {
    if (this.sections.some((x) => x.id === s.id)) throw new Error(`Section « ${s.id} » déjà déclarée`);
    const propre = { icone: "gear", groupe: "site", sous: "", intro: "", reglages: [], libre: false, admin: true, ...s };
    this.sections.push(propre);
    return propre;
  }

  /** Ajoute une page dans la barre commune, dans l'ordre des appels (charte 24). Le hub dessine toute la barre
   *  (menu de gauche, barre du haut, onglets du téléphone, « Plus », bas de barre) : le site ne la dessine plus.
   *  Paramètres et Se déconnecter sont déjà en bas : ne pas les déclarer. Une page d'aide à lui (« /aide ») se déclare :
   *  le bouton Aide du bas de barre l'ouvre au lieu de l'aide commune. */
  menu(m: Menu): Menu {
    const nom = (m.nom ?? "").trim(), adresse = m.adresse ?? "";
    if (!nom || nom.length > 40) throw new Error("menu : un nom de 1 à 40 signes");
    if (!(adresse.startsWith("/") && !adresse.startsWith("//")) && !adresse.startsWith("https://"))
      throw new Error(`menu « ${nom} » : une adresse qui commence par / (ou https:// pour un lien externe)`);
    if (["parametres", "reglages"].includes(pageDe(adresse))) throw new Error(`menu « ${nom} » : Paramètres est déjà en bas de la barre`);
    if (this.menus.some((x) => x.adresse === adresse)) throw new Error(`menu « ${nom} » : adresse déjà déclarée`);
    const propre: Menu = { icone: "dot", groupe: "", onglet: false, admin: false, ...m, nom };
    if (!propre.icone) propre.icone = "dot";
    if (!propre.page) propre.page = adresse.startsWith("https://") ? "" : pageDe(adresse);
    this.menus.push(propre);
    return propre;
  }

  /** Module « Mes données » : exporter() rend les données ; importer(donnees, confirmer) rend l'aperçu puis le message. */
  donnees(exporter: () => unknown, importer?: (d: unknown, confirmer: boolean) => string | Promise<string>, options: Record<string, unknown> = {}) {
    this.exporter = exporter; this.importer = importer ?? null;
    this.modules.donnees = { import: !!importer, ...options };
  }

  /** Un outil MCP propre au site (description courte). f(args, req) rend un objet ou un texte ; ErreurOutil pour un message.
   *  options.genre : lire, modifier (défaut) ou supprimer ; options.titre : ce que la personne lit dans Paramètres → Claude. */
  outil(nom: string, description: string, proprietes: Record<string, unknown>, requis: string[], f: (args: any, req: any) => unknown,
    options: { genre?: GenreOutil; titre?: string } = {}) {
    if (!/^[a-z][a-z0-9_]{1,40}$/.test(nom) || nom === "site" || nom === "donnees") throw new Error(`Nom d'outil invalide : ${nom}`);
    const genre = options.genre ?? "modifier";
    if (!GENRES_OUTIL.includes(genre)) throw new Error(`Genre d'outil invalide : ${genre} (lire, modifier ou supprimer)`);
    const titre = options.titre || description.replace(/\.$/, "");
    this.outils[nom] = { f, genre, titre, schema: { name: nom, description, inputSchema: { type: "object", properties: proprietes, required: requis },
      annotations: { title: titre, readOnlyHint: genre === "lire", destructiveHint: genre === "supprimer" } } };
  }

  /** Ce que Claude peut faire sur ce site : [{titre, genre, outil}], communs d'abord puis ceux du site. */
  capacitesMcp(): { titre: string; genre: GenreOutil; outil: string }[] {
    const out = CAPACITES_SITE.map(([titre, genre, outil]) => ({ titre, genre, outil }));
    const types = Object.values(this.types);
    if (types.length) out.push({ titre: "Lire les données : " + types.map((t) => t.titre).join(", "), genre: "lire", outil: "donnees" });
    for (const n of Object.keys(this.outils).sort()) out.push({ titre: this.outils[n].titre, genre: this.outils[n].genre, outil: n });
    return out;
  }

  /** Déclare un type de données rangé par le kit (modules qui se parlent, brique 2) :
   *    const taches = kit.typeDonnees("tache", "Tâches", { titre: champ("titre", "texte", { requis: true }), pour: "compte" });
   *    taches.ajouter({ titre: "Pain", pour: "lea@exemple.fr" }, req);
   *  champs : { nom: type } ou { nom: champ(...) } ; types : texte, nombre, date, oui_non, liste (choix), compte. */
  typeDonnees(nom: string, titre = "", champs: Record<string, string | Champ> | Champ[] = {}, besoin: string[] = []): TypeDonnees {
    if (!RE_NOM_DONNEE.test(nom) || nom in this.types) throw new Error(`Nom de type invalide ou déjà pris : ${nom}`);
    const liste: Champ[] = Array.isArray(champs) ? champs.map((c) => champ(c.nom, c.type, c))
      : Object.entries(champs).map(([k, c]) => typeof c === "string" ? champ(k, c) : champ(k, c.type, c));
    if (!liste.length) throw new Error(`Le type « ${nom} » a besoin d'au moins un champ`);
    const t = new TypeDonnees(this, nom, titre || nom.charAt(0).toUpperCase() + nom.slice(1), liste, [...besoin]);
    this.types[nom] = t;
    return t;
  }

  /** La base du registre (registre.sqlite, dans le dossier des données : sauvegardée par le panel). */
  registre(): any {
    if (!this.baseRegistre) {
      const { DatabaseSync } = createRequire(import.meta.url)("node:sqlite");
      this.baseRegistre = new DatabaseSync(join(this.dossier, "registre.sqlite"));
      this.baseRegistre.exec("PRAGMA busy_timeout = 15000;" + SCHEMA_REGISTRE);
    }
    return this.baseRegistre;
  }

  // -------------------------------------------------------------- événements (modules qui se parlent, 3)
  /** Abonne une fonction à un événement : « tache.ajoute », « tache.* » (tout un type) ou « * ».
   *    kit.sur("tache.ajoute", (tache, evt, req) => { ... });     // evt : { nom, quand, qui, via, donnee }
   *  Une erreur dans un abonné est notée dans le journal du site et n'empêche jamais l'action. */
  sur(evenement: string, f: Abonne): Abonne {
    if (!RE_ABONNEMENT.test(evenement)) throw new Error(`Événement invalide : ${evenement} (type.quoi, type.* ou *)`);
    (this.abonnes[evenement] ??= []).push(f);
    return f;
  }

  /** Émet un événement (« type.quoi ») : noté dans le journal des événements, puis chaque abonné est appelé,
   *  dans l'ordre. Le registre émet tout seul <type>.ajoute, <type>.change, <type>.supprime. */
  emettre(evenement: string, donnee: Donnee = {}, req?: any): Evenement {
    if (!RE_EVENEMENT.test(evenement)) throw new Error(`Événement invalide : ${evenement} (type.quoi)`);
    let qui = "site", via = "site";
    if (req) {
      if (this.hub(req)) { qui = "hub"; via = etat(req).via ?? "hub"; }
      else {
        const u = this.utilisateur(req);
        qui = this.modeIdentite() === "seul" ? "moi" : (u ? u.email.toLowerCase() : "site");
        via = etat(req).via ?? "site";
      }
    }
    const evt: Evenement = { nom: evenement, quand: maintenantIso(), qui, via, donnee: { ...(donnee ?? {}) } };
    this.noterEvenement(evt);
    if (this.profondeur >= PROFONDEUR_MAX) {
      this.noterErreur(`Événement ${evenement} : trop d'événements en chaîne, arrêt (boucle ?)`);
      return evt;
    }
    const type = evenement.split(".")[0];
    const abonnes = [...(this.abonnes[evenement] ?? []), ...(this.abonnes[`${type}.*`] ?? []), ...(this.abonnes["*"] ?? [])];
    this.profondeur++;
    try {
      for (const f of abonnes) {
        try {
          const r: any = f(evt.donnee, evt, req);
          if (r && typeof r.catch === "function") {
            r.catch((e: any) => this.noterErreur(`Événement ${evenement} : ${f.name || "abonné"} a échoué (${e?.message ?? e})`, String(e?.stack ?? "")));
          }
        } catch (e: any) {
          this.noterErreur(`Événement ${evenement} : ${f.name || "abonné"} a échoué (${e?.message ?? e})`, String(e?.stack ?? ""));
        }
      }
    } finally { this.profondeur--; }
    return evt;
  }

  /** Le journal garde le nom, qui, par où, et seulement le numéro et le type de la donnée (pas son contenu). */
  private noterEvenement(evt: Evenement) {
    const d = evt.donnee, trace: Record<string, unknown> = { nom: evt.nom, quand: evt.quand, qui: evt.qui, via: evt.via };
    for (const k of ["id", "type", "action"]) {
      if (typeof d[k] === "number" && Number.isInteger(d[k])) trace[k] = d[k];
      else if (typeof d[k] === "string") trace[k] = d[k].slice(0, 60);
    }
    this.journalEvenements.ajouter(trace);
  }

  /** Les derniers événements, les plus récents d'abord (Journal du site, fiche du hub). */
  evenements(): any[] { return [...this.journalEvenements.lignes()].reverse().slice(0, 50); }

  // -------------------------------------------------------------- BotPanel (module à la carte)
  /** Le début de chaque slug de ce site (« essai »), pour ne jamais se mélanger avec un autre site. */
  prefixeBotpanel(): string {
    const sj = this.siteJson() ?? {};
    return String(sj.site ?? this.id).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "site";
  }
  slugBotpanel(slug: string): string { return `${this.prefixeBotpanel()}_${slug}`; }

  /** Déclare une notification BotPanel (module à la carte « botpanel ») :
   *    kit.notification("tache_ajoutee", "Nouvelle tâche", { sur: "tache.ajoute",
   *      variables: { titre: "Titre de la tâche", pour: "Personne concernée" }, boutons: [["Marquer faite", "tache_faite"]],
   *      champs: [["Pour", "{var:pour}"], ["Numéro", "{var:id}"]] });
   *  champs : les champs de l'embed Discord, [nom, valeur] ou [nom, valeur, en_ligne] (en ligne par défaut).
   *  sur : un événement qui l'envoie toute seule, avec les champs de la donnée du même nom que les variables
   *  (un champ « compte » donne le nom de la personne). Sinon : kit.notifier(slug, variables). */
  notification(slug: string, titre: string, o: { variables?: Record<string, string>; sur?: string; message?: string; boutons?: [string, string][]; champs?: ([string, string] | [string, string, boolean])[] } = {}): Notification {
    if (!RE_SLUG.test(slug) || this.notifications[slug]) throw new Error(`Slug de notification invalide ou déjà pris : ${slug}`);
    const variables: Record<string, string> = {};
    for (const [k, v] of Object.entries(o.variables ?? {})) {
      if (!RE_NOM_DONNEE.test(k)) throw new Error(`Nom de variable invalide : ${k}`);
      variables[k] = String(v);
    }
    const boutons = (o.boutons ?? []).map((b) => [String(b[0]), String(b[1])] as [string, string]);
    for (const b of boutons) if (!RE_SLUG.test(b[1])) throw new Error("boutons : [[libellé, action déclarée avec kit.action]]");
    const champs = (o.champs ?? []).map((c) => {
      if (!Array.isArray(c) || ![2, 3].includes(c.length) || !String(c[0]).trim()) throw new Error("champs : [[nom, valeur]] ou [[nom, valeur, en_ligne]]");
      return [String(c[0]), String(c[1]), c.length === 3 ? !!c[2] : true] as [string, string, boolean];
    });
    if (champs.length > 25) throw new Error("champs : 25 au plus (limite de Discord)");
    const n: Notification = { slug, titre, variables, sur: o.sur ?? "", message: o.message ?? "", boutons, champs };
    this.notifications[slug] = n;
    if (n.sur) {
      const envoyer = (donnee: Donnee, evt: Evenement) => { this.notifier(n.slug, this.variablesDe(n, donnee, evt)); };
      Object.defineProperty(envoyer, "name", { value: `botpanel_${slug}` });
      this.sur(n.sur, envoyer);
    }
    return n;
  }

  private variablesDe(n: Notification, donnee: Donnee, evt: Evenement): Record<string, unknown> {
    const out: Record<string, unknown> = {};
    const comptes = new Set(Object.values(this.types).flatMap((t) => t.champs.filter((c) => c.type === "compte").map((c) => c.nom)));
    for (const k of Object.keys(n.variables)) {
      let v: unknown = donnee[k];
      if (comptes.has(k) && typeof v === "string") { const c = this.compte(v); v = c ? c.nom : v; }
      else if (k === "site") v = this.nom;
      else if (k === "qui" && (v === undefined || v === null)) v = evt.qui;
      out[k] = v === undefined || v === null ? "" : v === true ? "oui" : v === false ? "non" : v;
    }
    return out;
  }

  /** Envoie une notification déclarée, par le hub puis BotPanel. Sans effet si le module est coupé.
   *  Par défaut l'envoi part en arrière-plan, et recommence si la Passerelle ne répond pas (elle se met à jour, le
   *  réseau coupe) ; attendre: true rend [ok, message] une fois fait, sans recommencer. */
  notifier(slug: string, variables: Record<string, unknown> = {}, o: { attendre?: boolean } = {}): Promise<[boolean, string]> {
    if (!this.notifications[slug]) throw new Error(`Notification non déclarée : ${slug} (kit.notification)`);
    if (!this.actif("botpanel")) return Promise.resolve([false, "Le module BotPanel est coupé pour ce site."]);
    const vars: Record<string, string> = {};
    for (const [k, v] of Object.entries(variables)) vars[k] = String(v).slice(0, 1000);
    // cle : la même notification renvoyée (réponse perdue en route) n'est envoyée qu'une fois par la Passerelle.
    const corps = { slug: this.slugBotpanel(slug), vars, cle: randomBytes(12).toString("hex") };
    const envoi = this.notifierSansPerdre(corps, o.attendre ? [] : ATTENTES_NOTIFICATION);
    if (!o.attendre) envoi.catch(() => undefined);
    return envoi;
  }

  private async notifierSansPerdre(corps: unknown, attentes: number[]): Promise<[boolean, string]> {
    for (let i = 0; ; i++) {
      const [code, d] = await this.appelerHub("POST", "/api/site/v1/botpanel/notifier", corps, null, attentes.length ? 15000 : 4000);
      if (![429, 502, 503, 504].includes(code) || i >= attentes.length || !(this.siteJson() ?? {}).jeton) {
        return [code === 200, String(d?.message ?? d?.erreur ?? "")];
      }
      await new Promise((f) => { setTimeout(f, attentes[i] * 1000).unref(); });      // n'empêche pas le site de s'arrêter
    }
  }

  /** Une petite demande à Claude, par le hub (il garde la clé et compte la dépense) :
   *    const r = await kit.ia("Donne le total et la date de ce ticket.", { images: [photo], usage: "lire un ticket",
   *      schema: { type: "object", properties: { total: { type: "number" }, date: { type: "string" } },
   *                required: ["total", "date"], additionalProperties: false } });
   *    if (r.ok) r.donnees.total;      // sans schema : r.texte
   *    else r.message;                 // à montrer à la personne ; r.raison pour le code
   *  images : octets (Buffer) de photos JPEG, PNG, WebP ou GIF, 5 au plus, 3,5 Mo chacune. La réponse peut prendre
   *  plus d'une minute : montre une attente. Ne lève pas d'erreur si l'IA ne répond pas. */
  async ia(consigne: string, o: { texte?: string; images?: Uint8Array[]; schema?: Record<string, unknown>; usage?: string } = {}):
    Promise<{ ok: boolean; texte: string; donnees: any; raison: string; message: string }> {
    const images = (o.images ?? []).map((i) => ({ type: typeImage(i), donnees: Buffer.from(i).toString("base64") }));
    const [code, d] = await this.appelerHub("POST", "/api/site/v1/ia",
      { consigne, texte: o.texte ?? "", usage: o.usage ?? "", schema: o.schema ?? null, images }, null, 100_000);
    const ok = code === 200 && !!d?.ok;
    return { ok, texte: String(d?.texte ?? ""), donnees: d?.donnees ?? null, raison: ok ? "" : String(d?.raison || "erreur"),
      message: ok ? "" : String(d?.message || d?.erreur || "L'IA n'a pas répondu.") };
  }

  /** Déclare une action que BotPanel peut lancer (bouton d'une notification, commande), par le hub :
   *    kit.action("tache_faite", "Marquer la tâche faite", { id: "Numéro de la tâche" }, (d, qui, req) => {
   *      taches.changer(d.id, { faite: true }, req); return "Tâche marquée faite"; });
   *  d : les données envoyées par BotPanel (textes) ; qui : le nom Discord de la personne qui a cliqué.
   *  Le texte rendu s'affiche dans Discord. throw new ErreurOutil("…") pour un refus lisible. */
  action(nom: string, titre: string, donnees: Record<string, string>, f: Action["f"]): Action {
    if (!RE_SLUG.test(nom) || this.actions[nom]) throw new Error(`Nom d'action invalide ou déjà pris : ${nom}`);
    const d: Record<string, string> = {};
    for (const [k, v] of Object.entries(donnees ?? {})) d[k] = String(v);
    return (this.actions[nom] = { nom, titre, donnees: d, f });
  }

  private adresseAction(nom: string): string {
    const hub = String((this.siteJson() ?? {}).hub ?? "").replace(/\/$/, "");
    return `${hub}/api/botpanel/action/${this.prefixeBotpanel()}/${nom}`;
  }

  /** Quand la notification part, en une phrase simple (montrée dans la bulle « ? »). */
  private quand(sur: string): string {
    if (!sur) return "Envoyée par le site quand il en a besoin.";
    const [type, quoi] = sur.split(".");
    const mots: Record<string, string> = { ajoute: "ajout", change: "changement", supprime: "suppression" };
    const t = this.types[type];
    if (t && mots[quoi]) return `Part toute seule à chaque ${mots[quoi]} dans « ${t.titre} ».`;
    return `Part toute seule à chaque événement « ${sur} ».`;
  }

  /** Ce que montre Paramètres → BotPanel : chaque notification (slug complet, variables, message proposé,
   *  boutons) et chaque action (adresse du webhook, données à envoyer). */
  fichesBotpanel() {
    const modele = (d: Record<string, string>) => Object.fromEntries(Object.keys(d).map((k) => [k, `{var:${k}}`]));
    const notifications = Object.values(this.notifications).map((n) => ({
      slug: this.slugBotpanel(n.slug), court: n.slug, titre: n.titre, sur: n.sur, quand: this.quand(n.sur),
      message: n.message || Object.entries(n.variables).map(([k, v]) => `${v} : {var:${k}}`).join("\n") || n.titre,
      boutons: n.boutons.map(([libelle, act]) => ({ libelle, action: act, url: this.adresseAction(act),
        donnees: modele(this.actions[act]?.donnees ?? {}) })),
      champs: n.champs.map(([nom, valeur, en_ligne]) => ({ nom, valeur, en_ligne })), pied: this.nom,
      variables: Object.entries(n.variables).map(([nom, texte]) => ({ nom, texte })),
    }));
    const actions = Object.values(this.actions).map((a) => ({ nom: a.nom, titre: a.titre, url: this.adresseAction(a.nom),
      donnees: Object.entries(a.donnees).map(([nom, texte]) => ({ nom, texte })), modele: modele(a.donnees) }));
    return { actif: this.actif("botpanel"), prefixe: this.prefixeBotpanel(), notifications, actions };
  }

  async lancerAction(nom: string, donnees: any, qui: string, req: any): Promise<[number, any]> {
    const a = this.actions[nom];
    if (!a || !this.actif("botpanel")) return [404, { ok: false, message: "Action inconnue sur ce site." }];
    const src = donnees && typeof donnees === "object" && !Array.isArray(donnees) ? donnees : {};
    const d: Record<string, string> = {};
    for (const k of Object.keys(a.donnees)) d[k] = String(src[k] ?? "");
    etat(req).via = "botpanel";
    let texte: unknown;
    try { texte = await a.f(d, qui, req); } catch (e) {
      if (e instanceof ErreurOutil) return [200, { ok: false, message: `❌ ${e.message}` }];
      throw e;
    }
    this.emettre("botpanel.action", { action: nom }, req);
    return [200, { ok: true, message: String(texte || `${a.titre} : fait.`).slice(0, 1500) }];
  }

  private exporterRegistre(): Record<string, Donnee[]> {
    const out: Record<string, Donnee[]> = {};
    for (const [nom, t] of Object.entries(this.types)) out[nom] = t.tout();
    return out;
  }

  private importerRegistre(registre: any, confirmer: boolean): string {
    if (!registre || typeof registre !== "object" || Array.isArray(registre)) throw new ErreurDonnees("Le registre du fichier est illisible.");
    const aFaire: Record<string, Array<[any, Record<string, unknown>]>> = {};
    for (const [nom, lignes] of Object.entries(registre)) {
      const t = this.types[nom];
      if (!t || !Array.isArray(lignes)) continue;
      const propres: Array<[any, Record<string, unknown>]> = [];
      for (const d of lignes) {
        if (!d || typeof d !== "object") continue;
        const v: Record<string, unknown> = {};
        for (const c of t.champs) if (c.nom in d) v[c.nom] = d[c.nom];
        try { propres.push([d, t.valider(v, null, true)]); } catch (e) {
          throw new ErreurDonnees(`${t.titre} n° ${d.id} : ${(e as Error).message}`);
        }
      }
      aFaire[nom] = propres;
    }
    const resume = Object.entries(aFaire).map(([n, l]) => `${l.length} ${this.types[n].titre.toLowerCase()}`).join(", ") || "rien";
    if (!confirmer) return `Remplacer par : ${resume}.`;
    const t0 = maintenantIso(), db = this.registre();
    const coupe = (x: unknown, n: number, defaut: string) => String(x || defaut).slice(0, n);
    db.exec("BEGIN");
    try {
      for (const [nom, lignes] of Object.entries(aFaire)) {
        db.prepare("DELETE FROM registre WHERE type = ?").run(nom);
        const ins = db.prepare("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) VALUES (?, ?, ?, ?, ?, ?, ?)");
        for (const [d, v] of lignes) {
          ins.run(nom, coupe(d.proprietaire, 200, "moi"), coupe(d.auteur, 200, "import"), coupe(d.via, 20, "import"),
            coupe(d.cree, 40, t0), coupe(d.modifie, 40, t0), JSON.stringify(v));
        }
      }
      db.exec("COMMIT");
    } catch (e) { db.exec("ROLLBACK"); throw e; }
    return `Importé : ${resume}.`;
  }

  /** L'outil Claude « donnees » (lecture seule), avec les droits de la personne qui a branché Claude. */
  outilDonnees(args: any, req: any): unknown {
    const action = String(args?.action ?? "");
    if (action === "types") return { types: Object.values(this.types).map((t) => t.schema()) };
    const t = this.types[String(args?.type ?? "")];
    if (!t) throw new ErreurOutil(`Type inconnu : ${args?.type || "(vide)"}. Types : ${Object.keys(this.types).join(", ") || "aucun"}.`);
    if (action === "liste") {
      const f = args?.filtres && typeof args.filtres === "object" && !Array.isArray(args.filtres) ? args.filtres : {};
      return { type: t.nom, donnees: t.liste(req, f) };
    }
    if (action === "lire") {
      const d = t.lire(args?.id, req);
      if (!d) throw new ErreurOutil(`${t.titre} n° ${args?.id} : introuvable.`);
      return d;
    }
    throw new ErreurOutil("Action inconnue : types, liste ou lire.");
  }

  // -------------------------------------------------------------- site.json et modules
  siteJson(): any { return pa.siteJson(); }

  module(m: string): { actif: boolean; options: Record<string, unknown> } | null {
    if (!(m in this.modules)) return null;
    const sj = this.siteJson() ?? {};
    const venu = sj.modules && typeof sj.modules === "object" ? sj.modules[m] : undefined;
    const options = { ...this.modules[m] };
    let actif = true;
    if (venu && typeof venu === "object") {
      if (MODULES_A_LA_CARTE.includes(m)) actif = venu.actif === undefined ? true : !!venu.actif;
      if (venu.options && typeof venu.options === "object") Object.assign(options, venu.options);
    }
    return { actif, options };
  }

  actif(m: string): boolean { return !!this.module(m)?.actif; }

  /** Change quand un module est allumé ou coupé, ou que l'identité change : les pages ouvertes se
   *  rechargent alors toutes seules (Veille de l'interface commune). */
  empreinteEtat(): string {
    const trier = (v: any): any => Array.isArray(v) ? v.map(trier) : v && typeof v === "object"
      ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, trier(v[k])])) : v;
    const etat = { modules: Object.fromEntries(Object.keys(this.modules).sort().map((m) => [m, this.module(m)])),
      identite: this.modeIdentite(), maintenance: !!this.maintenance().actif };
    return createHash("sha256").update(JSON.stringify(trier(etat))).digest("hex").slice(0, 12);
  }

  modeIdentite(): string {
    const x = this.module("identite");
    const mode = x && x.actif ? (x.options.mode ?? this.identiteDefaut) : "seul";
    return mode === "seul" || mode === "plusieurs" ? (mode as string) : this.identiteDefaut;
  }

  groupeAdmins(): string {
    const sj = this.siteJson() ?? {};
    return (sj.groupes && typeof sj.groupes === "object" && sj.groupes.admins) || process.env.PASSERELLE_GROUPE_ADMINS || "authentik Admins";
  }

  // -------------------------------------------------------------- comptes du site (modules qui se parlent, 1)
  /** Les personnes qui peuvent ouvrir ce site, venues d'Authentik par le hub (site.json « comptes ») :
   *  id = e-mail en minuscules (comme proprietaire()). Pour CHOISIR une personne, jamais pour entrer.
   *  En « Moi seul » : une seule entrée, « moi ». groupe : ce groupe seulement. */
  comptes(groupe?: string | null): Compte[] {
    if (this.modeIdentite() === "seul") return [{ ...MOI, groupes: [] }];
    const sj = this.siteJson() ?? {};
    const out: Compte[] = [];
    for (const c of Array.isArray(sj.comptes) ? sj.comptes : []) {
      if (!c || typeof c !== "object" || typeof c.id !== "string" || !c.id) continue;
      const gs = (Array.isArray(c.groupes) ? c.groupes : []).filter((x: unknown) => typeof x === "string");
      if (groupe && !gs.includes(groupe)) continue;
      out.push({ id: c.id.toLowerCase(), nom: String(c.nom || c.id), email: String(c.email ?? ""), groupes: gs, admin: !!c.admin });
    }
    return out;
  }

  /** Une personne du site par son id (e-mail, ou « moi »), sinon null. */
  compte(id: string): Compte | null {
    const x = String(id ?? "").trim().toLowerCase();
    return this.comptes().find((c) => c.id === x) ?? null;
  }

  maintenance(): { actif: boolean; message: string; fin: unknown } {
    const m = (this.siteJson() ?? {}).maintenance;
    const x = m && typeof m === "object" ? m : {};
    return { actif: !!x.actif, message: String(x.message ?? ""), fin: x.fin ?? null };
  }

  version(): string {
    const l = lireJson(this.fichierNouveautes);
    return Array.isArray(l) && l.length ? String(l[0]?.version ?? "") : "";
  }

  // -------------------------------------------------------------- qui appelle
  /** Le hub, avec le jeton du site (Authorization: Bearer), comparé à temps constant. */
  hub(req: any): boolean {
    const e = etat(req);
    if (e.hub === undefined) {
      const auth = String(req.headers.authorization ?? "");
      const jeton = String((this.siteJson() ?? {}).jeton ?? "");
      const recu = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
      const a = Buffer.from(recu), b = Buffer.from(jeton);
      e.hub = jeton.length >= 20 && a.length === b.length && timingSafeEqual(a, b);
    }
    return e.hub;
  }

  /** La personne connectée (clé du site vérifiée), ou null. */
  utilisateur(req: any): pa.Utilisateur | null {
    const e = etat(req);
    if (e.u === undefined) e.u = pa.lireUtilisateur(req.headers);
    return e.u;
  }

  estAdmin(req: any): boolean {
    const u = this.utilisateur(req);
    return !!u && u.groupes.includes(this.groupeAdmins());
  }

  /** À qui sont les données : « moi » en mode Moi seul, l'adresse de la personne sinon. */
  proprietaire(req: any): string {
    const u = this.utilisateur(req);
    return this.modeIdentite() === "seul" || !u ? "moi" : u.email.toLowerCase();
  }

  moi(req: any) {
    const u = this.utilisateur(req);
    if (!u) return null;
    if (this.modeIdentite() === "seul") return { email: "", nom: "", admin: this.estAdmin(req), seul: true };
    return { email: u.email, nom: u.nom, admin: this.estAdmin(req), seul: false };
  }

  // -------------------------------------------------------------- réglages
  private fichierReglages() { return join(this.dossier, "reglages.json"); }
  private enregistres(): Record<string, unknown> {
    const d = lireJson(this.fichierReglages());
    return d && typeof d === "object" && !Array.isArray(d) ? d : {};
  }
  private tousReglages(): Map<string, Reglage> {
    const m = new Map<string, Reglage>();
    for (const s of this.sections) for (const r of s.reglages ?? []) m.set(r.cle, r);
    return m;
  }

  /** Enregistré (Paramètres, depuis le site ou le hub) > .env (CLE en majuscules) > défaut. */
  reglage(cle: string): any {
    const r = this.tousReglages().get(cle);
    if (!r) throw new Error(`Réglage inconnu : ${cle}`);
    const enr = this.enregistres();
    if (cle in enr) return enr[cle];
    const env = process.env[cle.toUpperCase()];
    if (env !== undefined) {
      try { return lireTexte(r, env); } catch { /* valeur du .env refusée : le défaut */ }
    }
    return r.defaut;
  }

  /** Les valeurs montrées dans Paramètres. Un réglage « secret » y est toujours vide (kit.reglage donne le vrai). */
  valeurs(admin = true): Record<string, unknown> {
    const out: Record<string, unknown> = {};
    for (const s of this.sections) if (admin || !s.admin) for (const r of s.reglages ?? []) out[r.cle] = r.type === "secret" ? "" : this.reglage(r.cle);
    return out;
  }

  /** Vérifie puis enregistre ; Refus (message lisible) si un réglage est refusé. */
  enregistrer(changes: Record<string, unknown>) {
    const tous = this.tousReglages();
    const propres: Record<string, unknown> = {};
    for (const [cle, v] of Object.entries(changes)) {
      const r = tous.get(cle);
      if (!r) throw new Refus(`Réglage inconnu : ${cle}`);
      try { propres[cle] = verifier(r, v); } catch (e) { throw new Refus(`${r.phrase} : ${(e as Error).message}`); }
    }
    const enr: Record<string, unknown> = { ...this.enregistres(), ...propres };
    for (const [cle, v] of Object.entries(propres)) {
      if (v === "" && tous.get(cle)?.type === "secret") delete enr[cle];      // effacé : le .env reprend, s'il en a un
    }
    ecrireAtomique(this.fichierReglages(), JSON.stringify(enr, null, 1));
    return propres;
  }

  // -------------------------------------------------------------- erreurs (Journal et erreurs, /statut)
  noterErreur(message: string, detail = "", chemin = "") {
    this.journalErreurs.ajouter({ quand: maintenantIso(), t: Date.now() / 1000, message: message.slice(0, 500),
      detail: detail.slice(-4000), chemin: chemin.slice(0, 200), version: this.version() });
  }

  /** Les 50 dernières erreurs, les plus récentes d'abord ; depuis (l'heure « t » de la dernière que le hub connaît) :
   *  seulement celles d'après, toutes. */
  erreurs(depuis = 0): any[] {
    const l = [...this.journalErreurs.lignes()].reverse();
    return depuis ? l.filter((e) => (e.t ?? 0) > depuis) : l.slice(0, 50);
  }

  private erreurs1h(): number {
    const limite = Date.now() / 1000 - 3600;
    return this.journalErreurs.lignes().filter((e) => (e.t ?? 0) > limite).length;
  }

  // -------------------------------------------------------------- relais vers le hub
  /** Au nom de la personne connectée (le hub lit qui dans X-Passerelle-Pour). */
  async relayer(req: any, methode: string, chemin: string, corps?: unknown): Promise<[number, any]> {
    const u = this.utilisateur(req);
    if (!u) return [503, { ok: false, erreur: "La Passerelle n'est pas branchée à ce site." }];
    return this.appelerHub(methode, chemin, corps, u);
  }

  /** Le site parle au hub avec son jeton (site.json) ; u : la personne pour qui, si besoin. */
  async appelerHub(methode: string, chemin: string, corps?: unknown, u?: pa.Utilisateur | null,
    delaiMs = 4000): Promise<[number, any]> {
    const sj = this.siteJson() ?? {};
    const hub = String(sj.hub ?? ""), jeton = String(sj.jeton ?? "");
    if (!/^(https:\/\/|http:\/\/127\.0\.0\.1|http:\/\/localhost)/.test(hub) || !jeton) {
      return [503, { ok: false, erreur: "La Passerelle n'est pas branchée à ce site." }];
    }
    const entetes: Record<string, string> = { Authorization: `Bearer ${jeton}`, "Content-Type": "application/json",
      Accept: "application/json", "User-Agent": `passerelle-kit-node/${VERSION_KIT}` };
    if (u) { entetes["X-Passerelle-Pour"] = u.email; entetes["X-Passerelle-Groupes"] = u.groupes.join("|"); }
    try {
      const r = await fetch(hub.replace(/\/$/, "") + chemin, {
        method: methode, body: corps !== undefined ? JSON.stringify(corps) : undefined, signal: AbortSignal.timeout(delaiMs),
        headers: entetes,
      });
      let d: any;
      try { d = await r.json(); } catch { d = { ok: false, erreur: `La Passerelle a répondu ${r.status}.` }; }
      return [r.status, d];
    } catch {
      return [502, { ok: false, erreur: "La Passerelle ne répond pas." }];
    }
  }

  // -------------------------------------------------------------- contrat
  contrat(req: any) {
    const hub = this.hub(req), admin = hub || this.estAdmin(req);
    const sj = this.siteJson() ?? {};
    const sections = this.sections.filter((s) => !s.admin || admin).map((s) => ({
      ...s, reglages: (s.reglages ?? []).map((r) => {
        const d: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(r)) if (!(v === null || v === "" || (Array.isArray(v) && !v.length))) d[k] = v;
        return r.type === "secret" ? { ...d, defaut: "", defini: !!this.reglage(r.cle) } : { ...d, defaut: r.defaut };
      }),
    }));
    const modules: Record<string, unknown> = {};
    for (const m of Object.keys(this.modules)) modules[m] = this.module(m);
    return { ok: true, format: 1, kit: `node-${VERSION_KIT}`,
      site: { id: String(sj.site ?? this.id), nom: this.nom, version: this.version(), hub: String(sj.hub ?? "") },
      moi: hub ? null : this.moi(req), identite: { mode: this.modeIdentite() }, modules, sections,
      valeurs: this.valeurs(admin), maintenance: this.maintenance(),
      types: Object.values(this.types).map((t) => t.schema()),
      botpanel: { notifications: Object.keys(this.notifications).length, actions: Object.keys(this.actions).length },
      mcp: { capacites: this.capacitesMcp() },
      menus: this.menus.filter((m) => admin || !m.admin).map((m) => {
        const d: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(m)) if (k !== "admin" && k !== "pastille" && v !== "" && v !== false && v !== undefined) d[k] = v;
        if (m.pastille) {
          let n = 0;
          try { n = Math.trunc(Number(m.pastille()) || 0); } catch { n = 0; }   // une pastille cassée ne casse pas la barre
          if (n) d.pastille = n;
        }
        return d;
      }) };
  }

  // -------------------------------------------------------------- pages d'attente
  page(titre: string, texte: string, statut: number, res: any) {
    res.status(statut).set({ "Content-Type": "text/html; charset=utf-8", "Retry-After": "120", "Cache-Control": "no-store" })
      .send(`<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${esc(titre)} · ${esc(this.nom)}</title>
<link rel="stylesheet" href="/commun/v1/commun.css"><script src="/commun/v1/commun.js"></script></head>
<body><main class="cm-attente"><div class="carte"><svg class="i s22 acc" aria-hidden="true"><use href="/commun/v1/icones.svg#i-wrench"/></svg>
<h1>${esc(titre)}</h1><p>${esc(texte)}</p></div></main></body></html>`);
  }

  // -------------------------------------------------------------- branchement Express
  estPublic(chemin: string): boolean {
    if (["/sante", "/statut", "/manifest.webmanifest", "/sw.js", "/favicon.ico", "/apple-touch-icon.png"].includes(chemin)) return true;
    if (chemin.startsWith("/commun/") || /^\/icone-(192|512|maskable)\.png$/.test(chemin)) return true;
    if (PUBLICS_MCP.includes(chemin) || chemin.startsWith("/.well-known/oauth-protected-resource/")) return true;
    return this.publics.some((p) => chemin === p || chemin.startsWith(p.replace(/\/$/, "") + "/"));
  }

  dossierCommun(): string {
    return join(dirname(process.env.PASSERELLE_SITE_JSON ?? "/var/lib/passerelle-agent/site.json"), "commun");
  }

  // -------------------------------------------------------------- interface commune : copie de secours
  // Sans agent (site pas encore branché au panel), le site s'affiche quand même : le kit prend lui-même
  // l'interface commune sur le hub (/commun/<version>/, ouverte sans connexion), vérifie chaque fichier avec
  // le manifeste (SHA-256) et la garde dans PASSERELLE_DONNEES/commun-secours/. Dès que l'agent a copié la
  // sienne, c'est elle qui est servie. Adresse du hub : PASSERELLE_HUB_URL, sinon déduite de
  // PASSERELLE_URL_SITE (https://botpanel.super-nono.cc → https://super-nono.cc). Jamais de l'en-tête Host.
  static SECOURS_FRAIS = 6 * 3600;
  static SECOURS_REESSAI = 60;
  private secoursEssai: Record<string, number> = {};

  // ---------------------------------------------------------------- logo dessiné par le hub (module logos)
  // site.json « icone » : {empreinte, fichiers: {"icone-192.png": "https://hub/marque/site-3-192.png?v=…"}}. Le kit
  // prend chaque image une fois sur le hub (ouverte sans connexion), la garde dans PASSERELLE_DONNEES/icones-hub/<empreinte>/
  // et la sert lui-même. Hub injoignable : les icônes du site. Même comportement que le kit Python.
  static ICONES_HUB = ["icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png"];
  private iconesEssai: Record<string, number> = {};

  async iconeDuHub(nom: string): Promise<string | null> {
    const sj = this.siteJson() ?? {};
    const ic = sj.icone;
    if (!Kit.ICONES_HUB.includes(nom) || !ic || typeof ic !== "object") return null;
    const e = String(ic.empreinte ?? "");
    const url = ic.fichiers && typeof ic.fichiers === "object" ? String(ic.fichiers[nom] ?? "") : "";
    const hub = String(sj.hub ?? "").replace(/\/+$/, "");
    if (!/^[0-9a-f]{10}$/.test(e) || !hub || !url.startsWith(hub + "/marque/")) return null;
    const racine = join(this.dossier, "icones-hub");
    const p = join(racine, e, nom);
    if (existsSync(p)) return p;
    const cle = `${e}/${nom}`;
    if (Date.now() / 1000 - (this.iconesEssai[cle] ?? 0) < 60) return null;   // dernier essai raté il y a moins d'une minute
    this.iconesEssai[cle] = Date.now() / 1000;
    try {
      const r = await fetch(url, { headers: { "User-Agent": "passerelle-kit" }, signal: AbortSignal.timeout(5000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const b = Buffer.from(await r.arrayBuffer());
      if (b.length > 1 << 20 || !b.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))) {
        throw new Error("ce n'est pas une image PNG");
      }
      mkdirSync(dirname(p), { recursive: true });
      const tmp = `${p}.${process.pid}.tmp`;
      writeFileSync(tmp, b);
      renameSync(tmp, p);
      // Les anciens logos (autre couleur, autre symbole) ne servent plus.
      for (const vieux of readdirSync(racine)) if (vieux !== e) rmSync(join(racine, vieux), { recursive: true, force: true });
      return p;
    } catch (ex: any) {
      this.noterErreur(`Logo du hub : ${ex?.message ?? ex}`, "", "/" + nom);
      return null;
    }
  }
  private secoursEnCours: Record<string, Promise<void> | undefined> = {};

  /** Le dossier d'où servir /commun/<version>/ : la copie de l'agent, sinon celle de secours (null : aucune). */
  async dossierInterface(version: string): Promise<string | null> {
    const agent = join(this.dossierCommun(), version);
    if (existsSync(join(agent, "manifeste.json"))) return agent;
    return this.communSecours(version);
  }

  hubPublic(): string {
    const u = (process.env.PASSERELLE_HUB_URL ?? "").trim().replace(/\/+$/, "");
    if (/^https?:\/\/[A-Za-z0-9.-]+(:[0-9]+)?$/.test(u)) return u;
    const m = /^(https?):\/\/[A-Za-z0-9-]+\.([A-Za-z0-9.-]+\.[A-Za-z]{2,})\/?$/.exec((process.env.PASSERELLE_URL_SITE ?? "").trim());
    return m ? `${m[1]}://${m[2]}` : "";
  }

  private async communSecours(version: string): Promise<string | null> {
    const dossier = join(this.dossier, "commun-secours", version);
    const present = () => existsSync(join(dossier, "manifeste.json"));
    const attente = present() ? Kit.SECOURS_FRAIS : Kit.SECOURS_REESSAI;
    if (Date.now() / 1000 - (this.secoursEssai[version] ?? 0) >= attente && !this.secoursEnCours[version]) {
      this.secoursEssai[version] = Date.now() / 1000;
      this.secoursEnCours[version] = this.telechargerInterface(version, dossier)
        .catch((e: any) => this.noterErreur(`Interface commune de secours : ${e?.message ?? e}`, "", "/commun/" + version))
        .finally(() => { this.secoursEnCours[version] = undefined; });
    }
    if (this.secoursEnCours[version]) await this.secoursEnCours[version];
    return present() ? dossier : null;
  }

  private async telechargerInterface(version: string, dossier: string): Promise<void> {
    const hub = this.hubPublic();
    if (!hub) throw new Error("adresse du hub inconnue (PASSERELLE_HUB_URL ou PASSERELLE_URL_SITE)");
    const lire = async (chemin: string, maxi: number): Promise<Buffer> => {
      const r = await fetch(`${hub}/commun/${version}/${chemin}`, { headers: { "User-Agent": "passerelle-kit" },
        signal: AbortSignal.timeout(15000) });
      if (!r.ok) throw new Error(`${chemin} : HTTP ${r.status}`);
      const b = Buffer.from(await r.arrayBuffer());
      if (b.length > maxi) throw new Error(`${chemin} trop lourd`);
      return b;
    };
    const brut = await lire("manifeste.json", 1 << 20);
    const m = JSON.parse(brut.toString("utf8"));
    const fichiers = m && typeof m === "object" ? m.fichiers : null;
    if (m?.format !== 1 || m?.version !== version || !fichiers || typeof fichiers !== "object" || Array.isArray(fichiers)
        || !(Object.keys(fichiers).length > 0 && Object.keys(fichiers).length <= 500) || !/^[0-9a-f]{16}$/.test(String(m.empreinte ?? ""))) {
      throw new Error("manifeste invalide");
    }
    let total = 0;
    for (const [c, f] of Object.entries<any>(fichiers)) {
      if (!/^[a-z0-9][a-z0-9._-]*(\/[a-z0-9][a-z0-9._-]*)*$/.test(c) || c.includes("..") || c === "manifeste.json"
          || !f || typeof f !== "object" || !/^[0-9a-f]{64}$/.test(String(f.sha256 ?? ""))
          || !Number.isInteger(f.taille) || f.taille < 0 || f.taille > 8 << 20) {
        throw new Error(`manifeste : fichier refusé « ${c} »`);
      }
      total += f.taille;
    }
    if (total > 40 << 20) throw new Error("interface trop lourde");
    if (lireJson(join(dossier, "manifeste.json"))?.empreinte === m.empreinte) return;   // déjà à jour
    const neuf = join(dirname(dossier), `.${version}-neuf`), vieux = join(dirname(dossier), `.${version}-vieux`);
    rmSync(neuf, { recursive: true, force: true });
    for (const [c, f] of Object.entries<any>(fichiers)) {
      const b = await lire(c, f.taille);
      if (b.length !== f.taille || createHash("sha256").update(b).digest("hex") !== f.sha256) {
        throw new Error(`« ${c} » ne correspond pas au manifeste`);
      }
      mkdirSync(dirname(join(neuf, c)), { recursive: true });
      writeFileSync(join(neuf, c), b);
    }
    writeFileSync(join(neuf, "manifeste.json"), brut);
    rmSync(vieux, { recursive: true, force: true });
    if (existsSync(dossier)) renameSync(dossier, vieux);
    renameSync(neuf, dossier);
    rmSync(vieux, { recursive: true, force: true });
  }

  /** Les versions de l'interface commune copiées par l'agent, avec leur empreinte (vérification 2.8). */
  communCopie(): Record<string, string> {
    const out: Record<string, string> = {};
    const racine = this.dossierCommun();
    let noms: string[] = [];
    try { noms = readdirSync(racine).filter((n) => /^v\d+$/.test(n)).sort(); } catch { /* pas encore copiée */ }
    for (const n of noms) out[n] = String(lireJson(join(racine, n, "manifeste.json"))?.empreinte ?? "");
    return out;
  }

  private brancher() {
    const app = this.app, kit = this;
    const refus = (req: any, res: any, code: number, texte: string) => {
      if (req.path.startsWith("/api/")) return res.status(code).json({ ok: false, erreur: texte });
      return kit.page(code === 401 ? "Connexion requise" : "Accès refusé", texte, code, res);
    };
    const corps = (req: any) => new Promise<any>((ok) => {
      if (req.body !== undefined && typeof req.body === "object" && !Buffer.isBuffer(req.body)) return ok(req.body);
      const morceaux: Buffer[] = [];
      let taille = 0;
      req.on("data", (c: Buffer) => { taille += c.length; if (taille <= 2 << 20) morceaux.push(c); });
      req.on("end", () => {
        const brut = Buffer.concat(morceaux).toString("utf8");
        req.texteBrut = brut;
        try { ok(brut ? JSON.parse(brut) : {}); } catch { ok(null); }
      });
      req.on("error", () => ok(null));
    });
    const hubOuAdmin = (f: (req: any, res: any) => unknown) => (req: any, res: any, next: any) => {
      if (!(kit.hub(req) || kit.estAdmin(req))) return refus(req, res, 403, "Réservé aux administrateurs.");
      return Promise.resolve(f(req, res)).catch(next);
    };
    const envoyer = (res: any, dossier: string, fichier: string, cache: string, entetes: Record<string, string> = {}) => {
      const chemin = join(dossier, fichier);
      if (!chemin.startsWith(dossier + "/") || !existsSync(chemin)) return res.status(404).type("text/plain").send("Introuvable.");
      res.sendFile(chemin, { headers: { "Cache-Control": cache, ...entetes }, lastModified: true, cacheControl: false, dotfiles: "deny" });
    };

    // --- « ?v=<empreinte> » ajouté aux fichiers communs de chaque page (voir versionner)
    app.use((_req: any, res: any, next: any) => {
      const envoi = res.send.bind(res);
      res.send = (corps: any) => {
        const type = String(res.get("Content-Type") ?? "text/html");
        const garde = String(res.get("Cache-Control") ?? "no-cache");
        // Une page que le site laisse garder par le navigateur ne reçoit pas l'empreinte : elle vieillirait avec.
        if (typeof corps === "string" && type.startsWith("text/html") && !res.get("Content-Encoding") && /no-(cache|store)/.test(garde)) {
          const apres = kit.versionner(corps);
          if (apres !== corps) {
            corps = apres;
            // La page porte l'empreinte : elle doit toujours être redemandée, sinon elle garderait l'ancien style.
            res.removeHeader("ETag"); res.removeHeader("Last-Modified");
            if (!res.get("Cache-Control")) res.set("Cache-Control", "no-cache");
          }
        }
        return envoi(corps);
      };
      next();
    });

    // --- la garde : personne vérifiée, X-Site, maintenance
    app.use((req: any, res: any, next: any) => {
      const chemin = req.path;
      if (kit.estPublic(chemin)) return next();
      const hub = chemin.startsWith("/api/commun/") && kit.hub(req);
      if (!hub && !kit.utilisateur(req)) return refus(req, res, 401, "Passe par la Passerelle pour ouvrir ce site.");
      if (!["GET", "HEAD", "OPTIONS"].includes(req.method) && chemin.startsWith("/api/commun/") && !hub && req.headers["x-site"] !== "1") {
        return refus(req, res, 403, "Appel refusé (en-tête X-Site manquant).");
      }
      const mt = kit.maintenance();
      if (mt.actif && kit.actif("maintenance") && !hub && !kit.estAdmin(req)) {
        if (chemin.startsWith("/api/")) return res.status(503).json({ ok: false, erreur: "Maintenance en cours.", maintenance: mt });
        return kit.page("Maintenance en cours", mt.message || "Le site revient très vite.", 503, res);
      }
      next();
    });

    // --- ancienne adresse de la page Paramètres (charte C1)
    app.get("/reglages", (_req: any, res: any) => res.redirect(301, "/parametres"));

    // --- santé et statut (le hub, par l'adresse locale)
    app.get("/sante", (_req: any, res: any) => res.type("text/plain").send("ok"));
    app.get("/statut", async (_req: any, res: any) => {
      const problemes: string[] = [];
      // site.json illisible ou agent coupé : le site repasse sur PASSERELLE_CLE ; sans elle, personne n'entre.
      if (kit.siteJson() !== null && pa.clesAcceptees().length === 0)
        problemes.push("Aucune clé d'entrée (agent coupé et pas de PASSERELLE_CLE) : personne n'entre");
      if (!(await kit.dossierInterface("v1"))) problemes.push("Interface commune introuvable (pas d'agent, hub injoignable)");
      res.json({ ok: !problemes.length, version: kit.version(), maintenance: kit.maintenance().actif, problemes,
        erreurs_1h: kit.erreurs1h() });
    });

    // --- contrat, version, réglages
    app.get("/api/commun/contrat", (req: any, res: any) => res.json(kit.contrat(req)));
    app.get("/api/commun/version", (_req: any, res: any) => res.json({ ok: true, version: kit.version(), commun: kit.communCopie(), etat: kit.empreinteEtat() }));
    const reglages = hubOuAdmin(async (req, res) => {
      if (req.method === "GET") return res.json({ ok: true, valeurs: kit.valeurs() });
      const c = await corps(req);
      const changes = c && typeof c.valeurs === "object" && c.valeurs && !Array.isArray(c.valeurs) ? c.valeurs : null;
      if (!changes || !Object.keys(changes).length) return res.status(422).json({ ok: false, erreur: "Aucun réglage reçu." });
      try { kit.enregistrer(changes); } catch (e) {
        if (e instanceof Refus) return res.status(422).json({ ok: false, erreur: e.message });
        throw e;
      }
      res.json({ ok: true, valeurs: kit.valeurs() });
    });
    app.get("/api/commun/reglages", reglages);
    app.put("/api/commun/reglages", reglages);

    // --- relais vers la Passerelle (compte de la personne)
    const apparence = async (req: any, res: any) => {
      if (!kit.utilisateur(req) || !kit.actif("apparence")) return res.status(403).json({ ok: false, erreur: "Personne connectée requise." });
      const [code, d] = req.method === "GET" ? await kit.relayer(req, "GET", "/api/site/v1/apparence")
        : await kit.relayer(req, "PUT", "/api/site/v1/apparence", (await corps(req)) ?? {});
      res.status(code).json(d);
    };
    app.get("/api/commun/apparence", apparence);
    app.put("/api/commun/apparence", apparence);
    app.get("/api/commun/mes-sites", async (req: any, res: any) => {
      if (!kit.utilisateur(req)) return res.status(403).json({ ok: false, erreur: "Personne connectée requise." });
      const [code, d] = await kit.relayer(req, "GET", "/api/site/v1/mes-sites");
      res.status(code).json(d);
    });
    app.get("/api/commun/comptes", (req: any, res: any) => {
      if (!kit.utilisateur(req) && !kit.hub(req)) return res.status(403).json({ ok: false, erreur: "Personne connectée requise." });
      const groupe = typeof req.query?.groupe === "string" && req.query.groupe ? req.query.groupe : null;
      res.json({ ok: true, comptes: kit.comptes(groupe).map((c) => ({ id: c.id, nom: c.nom, groupes: c.groupes, admin: c.admin })) });
    });

    // --- erreurs et nouveautés
    app.get("/api/commun/erreurs", hubOuAdmin((req, res) => res.json({ ok: true, erreurs: kit.erreurs(Number(req.query?.depuis) || 0) })));
    app.get("/api/commun/nouveautes", (_req: any, res: any) => {
      const l = lireJson(kit.fichierNouveautes);
      res.json({ ok: true, nouveautes: Array.isArray(l) ? l : [] });
    });

    // --- événements (modules qui se parlent, 3)
    app.get("/api/commun/evenements", hubOuAdmin((_req, res) => res.json({ ok: true, evenements: kit.evenements() })));

    // --- BotPanel (module à la carte) : fiches, essai, création, actions lancées par le hub
    app.get("/api/commun/botpanel", hubOuAdmin(async (req, res) => {
      const f: any = kit.fichesBotpanel();
      if (f.actif && !kit.hub(req) && (f.notifications.length || f.actions.length)) {
        const [code, d] = await kit.appelerHub("GET", "/api/site/v1/botpanel/existe");
        f.existe = code === 200 ? d.slugs : null;
        f.botpanel = code === 200 ? "" : String(d?.message || d?.erreur || "BotPanel injoignable.");
      }
      res.json({ ok: true, ...f });
    }));
    const personneAdmin = (req: any) => !!kit.utilisateur(req) && kit.estAdmin(req);
    app.post("/api/commun/botpanel/essai", async (req: any, res: any, next: any) => {
      try {
        if (!personneAdmin(req)) return refus(req, res, 403, "Réservé aux administrateurs.");
        const slug = String(((await corps(req)) ?? {}).slug ?? "");
        const n = Object.values(kit.notifications).find((x) => kit.slugBotpanel(x.slug) === slug);
        if (!n) return res.status(404).json({ ok: false, erreur: "Notification inconnue." });
        const vars = Object.fromEntries(Object.entries(n.variables).map(([k, v]) => [k, `(${v})`]));
        const [ok, texte] = await kit.notifier(n.slug, vars, { attendre: true });
        if (!ok) return res.status(502).json({ ok: false, erreur: texte || "Pas envoyée." });
        res.json({ ok: true, message: `« ${slug} » est partie : regarde Discord.` });
      } catch (e) { next(e); }
    });
    app.post("/api/commun/botpanel/essai-action", async (req: any, res: any, next: any) => {
      try {
        if (!personneAdmin(req)) return refus(req, res, 403, "Réservé aux administrateurs.");
        const c = (await corps(req)) ?? {};
        const u = kit.utilisateur(req) as pa.Utilisateur;
        const [code, d] = await kit.lancerAction(String(c.action ?? ""), c.donnees, `essai (${u.nom || u.email})`, req);
        res.status(code).json({ ...d, ok: !!d.ok && code === 200 });
      } catch (e) { next(e); }
    });
    // --- Mise à jour du site, depuis ses propres Paramètres (comme depuis le panel) : le hub donne l'ordre à l'agent.
    app.get("/api/commun/maj", async (req: any, res: any, next: any) => {
      try {
        if (!personneAdmin(req)) return refus(req, res, 403, "Réservé aux administrateurs.");
        const [code, d] = await kit.relayer(req, "GET", "/api/site/v1/maj");
        res.status(code).json(d);
      } catch (e) { next(e); }
    });
    app.post("/api/commun/maj/:action", async (req: any, res: any, next: any) => {
      try {
        if (!personneAdmin(req)) return refus(req, res, 403, "Réservé aux administrateurs.");
        const action = String(req.params.action);
        if (!["mettre_a_jour", "revenir"].includes(action)) return refus(req, res, 404, "Action inconnue.");
        const [code, d] = await kit.relayer(req, "POST", "/api/site/v1/ordres", { action, via: "site" });
        res.status(code).json(d);
      } catch (e) { next(e); }
    });
    app.post("/api/commun/botpanel/action/:nom", async (req: any, res: any, next: any) => {
      try {
        if (!kit.hub(req)) return refus(req, res, 403, "Seule la Passerelle lance une action BotPanel.");
        const c = (await corps(req)) ?? {};
        const [code, d] = await kit.lancerAction(String(req.params.nom), c.donnees, String(c.qui ?? "BotPanel").slice(0, 80), req);
        res.status(code).json(d);
      } catch (e) { next(e); }
    });

    // --- Mes données (format commun <site>-export/1)
    app.get("/api/commun/donnees/export", hubOuAdmin(async (req, res) => {
      if (!kit.actif("donnees") || (!kit.exporter && !Object.keys(kit.types).length)) return refus(req, res, 404, "Mes données est coupé pour ce site.");
      const c: Record<string, unknown> = { format: `${kit.id}-export/1`, site: kit.id, version: kit.version(), date: maintenantIso(),
        donnees: kit.exporter ? await kit.exporter() : {} };
      if (Object.keys(kit.types).length) c.registre = kit.exporterRegistre();
      const nom = `${kit.id}-export-${new Date().toISOString().slice(0, 10)}.json`;
      res.set({ "Content-Disposition": `attachment; filename="${nom}"`, "Cache-Control": "no-store" }).type("application/json")
        .send(JSON.stringify(c, null, 1));
    }));
    app.post("/api/commun/donnees/import", hubOuAdmin(async (req, res) => {
      const m = kit.module("donnees");
      const avecRegistre = Object.keys(kit.types).length > 0;
      if (!m || !m.actif || (!kit.importer && !avecRegistre) || m.options.import === false) return res.status(403).json({ ok: false, erreur: "L'import est coupé pour ce site." });
      const c = (await corps(req)) ?? {};
      const d = c.donnees;
      if (!d || typeof d !== "object" || d.format !== `${kit.id}-export/1`) {
        return res.status(422).json({ ok: false, erreur: `Ce fichier n'est pas un export de ${kit.nom}.` });
      }
      const confirmer = c.confirmer === true;
      try {
        const textes: string[] = [];
        const registre = avecRegistre && "registre" in d;
        if (registre) textes.push(kit.importerRegistre(d.registre, false));      // tout vérifier avant d'écrire
        if (kit.importer) textes.push((await kit.importer(d.donnees, confirmer)) || (confirmer ? "Import fait." : ""));
        if (confirmer && registre) textes[0] = kit.importerRegistre(d.registre, true);
        const texte = textes.filter(Boolean).join(" ");
        if (confirmer) return res.json({ ok: true, message: texte || "Import fait." });
        res.json({ ok: true, apercu: texte || "Importer ce fichier ?" });
      } catch (e) {
        if (e instanceof Refus || e instanceof ErreurOutil) return res.status(422).json({ ok: false, erreur: e.message });
        throw e;
      }
    }));

    // --- interface commune, depuis la copie de l'agent
    app.get(/^\/commun\/(v\d+)\/(.+)$/, async (req: any, res: any) => {
      const m = /^\/commun\/(v\d+)\/(.+)$/.exec(req.path);
      const version = m?.[1] ?? "", chemin = m?.[2] ?? "";
      if (!VERSIONS_COMMUNES.includes(version) || !/^[a-z0-9][a-z0-9._-]*(\/[a-z0-9][a-z0-9._-]*)*$/.test(chemin)) {
        return res.status(404).type("text/plain").send("Introuvable.");
      }
      // La copie de l'agent d'abord ; sans agent, la copie de secours prise sur le hub par le kit.
      const dossier = await kit.dossierInterface(version);
      if (!dossier) return res.status(503).type("text/plain").send("Interface commune introuvable : ni l'agent, ni le hub ne l'ont donnée.");
      // Le dossier réel, une fois pour toutes : l'agent peut changer le lien entre l'empreinte et le fichier.
      const reel = realpathSync(dossier), comprimable = /\.(css|js|svg|json)$/.test(chemin);
      let cache = "no-cache";
      if (!["manifeste.json", "sw.js"].includes(chemin) && kit.empreinteConnue(reel, chemin, req.query.v)) {
        cache = "public, max-age=31536000, immutable";
      }
      const entetes: Record<string, string> = chemin === "sw.js" ? { "Service-Worker-Allowed": "/" } : {};
      if (comprimable) entetes.Vary = "Accept-Encoding";
      const c = comprimable && req.acceptsEncodings("gzip") ? kit.comprime(join(reel, chemin)) : null;
      if (!c) return envoyer(res, reel, chemin, cache, entetes);
      res.set({ ...entetes, "Cache-Control": cache, "Content-Encoding": "gzip", "Content-Type": TYPES_INTERFACE[extname(chemin)], ETag: c.etag });
      res.send(c.corps);                    // Express répond 304 tout seul si le navigateur l'a déjà
    });

    // --- appli sur l'écran d'accueil (règle PWA de la charte)
    app.get("/manifest.webmanifest", (_req: any, res: any) => {
      res.type("application/manifest+json").send(JSON.stringify({
        name: kit.nom, short_name: kit.nom.slice(0, 12), start_url: "/", scope: "/", display: "standalone", lang: "fr",
        theme_color: kit.couleurFond, background_color: kit.couleurFond, icons: [
          { src: "/icone-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
          { src: "/icone-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
          { src: "/icone-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" }] }));
    });
    // Le logo dessiné par le hub (site.json « icone »), sinon les icônes du site lui-même.
    const icone = async (res: any, nom: string) => {
      const p = await kit.iconeDuHub(nom);
      if (p) return envoyer(res, dirname(p), nom, "public, max-age=3600");
      envoyer(res, resolve(kit.dossierIcones), nom, "public, max-age=86400");
    };
    for (const nom of ["icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png"]) {
      app.get(`/${nom}`, (_req: any, res: any, next: any) => icone(res, nom).catch(next));
    }
    app.get("/favicon.ico", (_req: any, res: any, next: any) => icone(res, "icone-192.png").catch(next));
    app.get("/sw.js", async (_req: any, res: any) => {
      const dossier = await kit.dossierInterface("v1");
      if (!dossier) return res.status(503).type("text/plain").send("Interface commune introuvable : ni l'agent, ni le hub ne l'ont donnée.");
      envoyer(res, resolve(dossier), "sw.js", "no-cache", { "Service-Worker-Allowed": "/" });
    });

    kit.brancherMcp(corps);
  }

  /** À appeler À LA FIN (après les routes du site) : une erreur est notée dans le journal du site. */
  terminer() {
    this.app.use((err: any, req: any, res: any, next: any) => {
      if (res.headersSent) return next(err);
      this.noterErreur(`${err?.name ?? "Error"} : ${err?.message ?? err}`, String(err?.stack ?? ""), req.path);
      if (req.path.startsWith("/api/")) return res.status(500).json({ ok: false, erreur: "Erreur du site : elle est notée dans le journal." });
      this.page("Oups", "Une erreur est arrivée. Elle est notée dans le journal du site.", 500, res);
    });
  }

  // -------------------------------------------------------------- MCP (Claude) : un lien, un outil commun « site »
  /** https://essai.super-nono.cc : PASSERELLE_URL_SITE, sinon l'adresse donnée par le hub (site.json). */
  basePublique(req: any): string {
    const fixe = (process.env.PASSERELLE_URL_SITE ?? "").trim().replace(/\/$/, "");
    const lien = String((this.siteJson() ?? {}).lien ?? "").replace(/\/$/, "");
    return fixe || (lien.startsWith("https://") ? lien : "") || pa.baseSite(req.headers);
  }

  /** Clé du guichet OAuth : PASSERELLE_MCP_SECRET, sinon une clé tirée une fois et gardée dans les données. */
  private preparerMcp() {
    if (!process.env.PASSERELLE_MCP_SECRET) {
      const f = join(this.dossier, "mcp-secret");
      let s = "";
      try { s = readFileSync(f, "utf8").trim(); } catch { /* première fois */ }
      if (s.length < 32) {
        s = randomBytes(32).toString("base64url");
        ecrireAtomique(f, s);
        chmodSync(f, 0o600);
      }
      process.env.PASSERELLE_MCP_SECRET = s;
    }
    process.env.PASSERELLE_MCP_FICHIER ??= join(this.dossier, "mcp-oauth.json");
  }

  /** La requête Express en Request standard, avec l'adresse publique du site (pour passerelle-auth.ts). */
  private versRequest(req: any): Request {
    const base = new URL(this.basePublique(req));
    const h = new Headers();
    for (const [k, v] of Object.entries(req.headers)) if (v !== undefined) h.set(k, Array.isArray(v) ? v.join(", ") : String(v));
    h.set("x-forwarded-host", base.host);
    h.set("x-forwarded-proto", base.protocol.replace(":", ""));
    const avecCorps = !["GET", "HEAD"].includes(req.method);
    return new Request(base.origin + req.originalUrl, { method: req.method, headers: h, body: avecCorps ? (req.texteBrut ?? "") : undefined });
  }

  private async renvoyer(r: Response, res: any) {
    res.status(r.status);
    r.headers.forEach((v, k) => res.setHeader(k, v));
    res.send(Buffer.from(await r.arrayBuffer()));
  }

  async outilSite(args: any, req: any): Promise<unknown> {
    const action = String(args?.action ?? ""), confirm = String(args?.confirm ?? "");
    if (action === "etat") {
      const [code, hub] = await this.relayer(req, "GET", "/api/site/v1/etat");
      return { site: this.nom, version: this.version(), maintenance: this.maintenance().actif,
        erreurs_1h: this.erreurs1h(),
        modules: Object.keys(this.modules).filter((m) => this.actif(m)).sort(), outils: ["site", ...Object.keys(this.outils).sort()],
        passerelle: code === 200 ? hub : { erreur: hub.erreur ?? hub.message } };
    }
    if (action === "journal") {
      const [code, hub] = await this.relayer(req, "GET", "/api/site/v1/etat");
      return { erreurs_recentes: this.erreurs().slice(0, 30), dernieres_actions: code === 200 ? hub.dernieres_actions ?? [] : [] };
    }
    if (action === "verifier") return this.parcourir(req);
    if (action === "comptes") return { comptes: this.comptes().map((c) => ({ id: c.id, nom: c.nom, groupes: c.groupes })) };
    if (action === "mettre_a_jour" || action === "revenir") {
      if (confirm !== "OUI") throw new ErreurOutil("Demande d'abord l'accord de Noë, puis relance avec confirm=\"OUI\".");
      const [code, d] = await this.relayer(req, "POST", "/api/site/v1/ordres", { action });
      if (code !== 200) throw new ErreurOutil(d.message ?? d.erreur ?? `La Passerelle a répondu ${code}.`);
      return d.message ?? "C'est demandé.";
    }
    throw new ErreurOutil("Action inconnue : etat, journal, verifier, comptes, mettre_a_jour ou revenir.");
  }

  // Interface commune servie vite (24/12/2026). Une page demande /commun/v1/commun.css?v=<empreinte> (ajouté tout seul) : le
  // navigateur garde le fichier, sans revérifier à chaque page. Une nouvelle interface = une nouvelle adresse. Une
  // empreinte qui n'est pas celle de la copie servie n'est jamais gardée. Sans « ?v= » : toujours revérifié.
  private manifesteDuDossier(dossier: string): any {
    try { return JSON.parse(readFileSync(join(dossier, "manifeste.json"), "utf8")) ?? {}; } catch { return {}; }
  }

  empreinteDuDossier(dossier: string): string {
    const e = this.manifesteDuDossier(dossier).empreinte;
    return typeof e === "string" && /^[0-9a-f]{3,64}$/.test(e) ? e : "";
  }

  /** v = l'empreinte de toute l'interface, ou le début de celle de ce fichier (polices : posée par le hub dans
      commun.css, pour ne pas reprendre toutes les polices quand seule une couleur change). */
  empreinteConnue(dossier: string, chemin: string, v: unknown): boolean {
    if (typeof v !== "string" || !/^[0-9a-f]{3,64}$/.test(v)) return false;
    const m = this.manifesteDuDossier(dossier), f = m.fichiers;
    const sha = f && Object.hasOwn(f, chemin) ? String(f[chemin]?.sha256 ?? "") : "";
    return v === m.empreinte || (v.length >= 12 && sha.startsWith(v));
  }

  /** Ajoute l'empreinte aux fichiers communs d'une page (fait tout seul par res.send et res.render ; une page envoyée
      par res.sendFile reste comme avant, revérifiée à chaque fois). */
  versionner(html: string): string {
    if (!html.includes("/commun/v")) return html;
    const empreintes: Record<string, string> = {};
    return html.replace(/(["'])\/commun\/(v[0-9]+)\/(?:commun\.css|commun\.js|icones\.svg)(?=["'#])/g, (tout, _g, v: string) => {
      if (!(v in empreintes)) {
        // Seulement une copie déjà là : jamais de téléchargement pendant qu'une page s'affiche.
        const d = [join(this.dossierCommun(), v), join(this.dossier, "commun-secours", v)].find((x) => existsSync(join(x, "manifeste.json")));
        empreintes[v] = d ? this.empreinteDuDossier(d) : "";
      }
      return empreintes[v] ? `${tout}?v=${empreintes[v]}` : tout;
    });
  }

  private gzip = new Map<string, { etat: string; etag: string; corps: Buffer }>();
  /** Le fichier compressé, gardé en mémoire tant qu'il ne change pas ; null : à envoyer tel quel. */
  comprime(fichier: string) {
    try {
      const s = statSync(fichier), etat = `${fichier}|${s.ino}|${s.mtimeMs}|${s.size}`, nom = basename(fichier);
      let c = this.gzip.get(nom);
      if (!c || c.etat !== etat) {
        const brut = readFileSync(fichier);
        c = { etat, etag: `"${createHash("sha256").update(brut).digest("hex").slice(0, 32)}-gz"`, corps: gzipSync(brut, { level: 6 }) };
        this.gzip.set(nom, c);
      }
      return c;
    } catch { return null; }
  }

  /** Ouvre chaque page de this.parcours et de la barre (kit.menu) (adresse locale du site), comme la personne connectée. */
  async parcourir(req: any) {
    const u = this.utilisateur(req);
    const cles = ((this.siteJson() ?? {}).cles ?? []).map((c: any) => c?.valeur).filter(Boolean);
    const entetes: Record<string, string> = { "X-Passerelle-Cle": cles[0] ?? (process.env.PASSERELLE_CLE ?? ""),
      "X-Authentik-Email": u?.email ?? "verification@site", "X-Authentik-Username": u?.email ?? "verification",
      "X-Authentik-Groups": u ? u.groupes.join("|") : this.groupeAdmins() };
    const ici = `http://127.0.0.1:${req.socket.localPort}`;
    const pages: any[] = [];
    let echecs = 0;
    const barre = this.menus.filter((m) => m.adresse.startsWith("/") && (!m.admin || !u || this.estAdmin(req))).map((m) => m.adresse.split("#")[0]);
    for (const chemin of new Set([...this.parcours, ...barre])) {
      const t0 = performance.now();
      let statut = 500;
      try { statut = (await fetch(ici + chemin, { headers: entetes, redirect: "manual", signal: AbortSignal.timeout(8000) })).status; } catch { /* plantée */ }
      if (statut >= 400) echecs++;
      pages.push({ page: chemin, statut, ok: statut < 400, ms: Math.round(performance.now() - t0) });
    }
    return { bilan: echecs ? `${echecs} page(s) en échec` : "tout est OK", pages };
  }

  private async mcpTraiter(m: any, req: any): Promise<any> {
    const id = m.id, methode = m.method, p = m.params ?? {};
    if (id === undefined || id === null) return null;
    const ok = (result: unknown) => ({ jsonrpc: "2.0", id, result });
    if (methode === "initialize") {
      return ok({ protocolVersion: VERSIONS_MCP.includes(p.protocolVersion) ? p.protocolVersion : VERSIONS_MCP[0],
        capabilities: { tools: { listChanged: false } }, serverInfo: { name: this.nom, version: this.version() || "0" },
        instructions: `Accès à ${this.nom}. Réponds en français. Pour tester le site : outil site, action etat puis verifier. `
          + "Demande toujours confirmation avant une suppression ou une mise à jour (confirm=\"OUI\")." });
    }
    if (methode === "ping") return ok({});
    if (methode === "tools/list") {
      return ok({ tools: [OUTIL_SITE, ...(Object.keys(this.types).length ? [OUTIL_DONNEES] : []), ...Object.values(this.outils).map((o) => o.schema)] });
    }
    if (methode === "tools/call") {
      const nom = p.name, args = p.arguments ?? {};
      const f = nom === "site" ? (a: any, r: any) => this.outilSite(a, r)
        : nom === "donnees" && Object.keys(this.types).length ? (a: any, r: any) => this.outilDonnees(a, r) : this.outils[nom]?.f;
      if (!f) return { jsonrpc: "2.0", id, error: { code: -32602, message: `Outil inconnu : ${nom}` } };
      try {
        const r = await f(args, req);
        return ok({ content: [{ type: "text", text: typeof r === "string" ? r : JSON.stringify(r, null, 1) }], isError: false });
      } catch (e) {
        if (e instanceof ErreurOutil) return ok({ content: [{ type: "text", text: e.message }], isError: true });
        this.noterErreur(`Outil MCP ${nom} : ${(e as Error).name} : ${(e as Error).message}`, String((e as Error).stack ?? ""), "/api/mcp");
        return ok({ content: [{ type: "text", text: "Erreur du site : elle est notée dans le journal." }], isError: true });
      }
    }
    return { jsonrpc: "2.0", id, error: { code: -32601, message: `Méthode inconnue : ${methode}` } };
  }

  private brancherMcp(corps: (req: any) => Promise<any>) {
    const app = this.app, kit = this;
    const ouvert = (req: any, res: any) => {
      if (!kit.actif("mcp")) { res.status(404).type("text/plain").send("Introuvable."); return false; }
      return true;
    };
    app.all("/api/mcp", async (req: any, res: any, next: any) => {
      try {
        if (!ouvert(req, res)) return;
        if (req.method === "OPTIONS") return res.status(204).set(pa.CORS).end();
        const base = kit.basePublique(req);
        const u = await pa.verifierJetonMcp(base, req.headers.authorization);
        if (!u) return kit.renvoyer(pa.refusMcp(base, !!req.headers.authorization), res);
        etat(req).u = u;                        // la personne de Claude, pour les relais vers le hub
        etat(req).via = "claude";
        if (req.method !== "POST") return res.status(405).set({ Allow: "POST", ...pa.CORS }).end();
        const c = await corps(req);
        res.set(pa.CORS);
        if (Array.isArray(c)) {
          const rep = (await Promise.all(c.slice(0, 20).filter((m) => m && typeof m === "object").map((m) => kit.mcpTraiter(m, req)))).filter(Boolean);
          return rep.length ? res.json(rep) : res.status(202).end();
        }
        if (!c || typeof c !== "object") return res.status(400).json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "JSON illisible" } });
        const r = await kit.mcpTraiter(c, req);
        return r ? res.json(r) : res.status(202).end();
      } catch (e) { next(e); }
    });
    // Le guichet OAuth (fiches, inscription, autorisation, jeton, déconnexion) : passerelle-auth.ts.
    const guichet = async (req: any, res: any, next: any) => {
      try {
        if (!ouvert(req, res)) return;
        if (!["GET", "HEAD", "OPTIONS"].includes(req.method) && req.texteBrut === undefined) {
          await new Promise<void>((ok) => {
            const morceaux: Buffer[] = [];
            req.on("data", (x: Buffer) => morceaux.push(x));
            req.on("end", () => { req.texteBrut = Buffer.concat(morceaux).toString("utf8"); ok(); });
          });
        }
        if (req.path === "/api/mcp/oauth/deconnecter") {
          // En-tête posé par nos pages : le formulaire d'un autre site ne peut pas l'envoyer.
          if (!req.headers["x-site"] && !req.headers["x-hub"]) return res.status(403).json({ ok: false, erreur: "Demande refusée : recharge la page." });
          if (!(kit.hub(req) || kit.estAdmin(req))) return res.status(403).json({ ok: false, erreur: "Réservé aux administrateurs." });
          return res.json({ ok: true, generation: await pa.toutDeconnecter() });
        }
        const r = await pa.guichetMcp(kit.versRequest(req), kit.nom);
        if (!r) return next();
        return kit.renvoyer(r, res);
      } catch (e) { next(e); }
    };
    app.all(/^\/\.well-known\/oauth-(protected-resource|authorization-server)(\/.*)?$/, guichet);
    app.all(/^\/api\/mcp\/oauth\/(inscription|autoriser|jeton|deconnecter)$/, guichet);
  }
}

export function creerKit(app: any, options: Options): Kit {
  return new Kit(app, options);
}

/** Empreinte courte d'un fichier, pour « ?v= » sur les CSS et JS du site (charte E8). */
export function empreinte(chemin: string): string {
  try { return createHash("sha256").update(readFileSync(chemin)).digest("hex").slice(0, 10); } catch { return "0"; }
}
