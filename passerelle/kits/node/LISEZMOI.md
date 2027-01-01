# Kit Node (Express, ou `node:http` nu)

`passerelle-kit.ts` donne à un site Node **exactement** ce que le kit Python donne à un site Flask : mêmes
adresses (ARCHITECTURE.md §7), même HTML, même comportement. La liste de cas commune `kits/cas.json` passe sur
les deux (`python3 kits/tester.py node`).

- vérification de la personne (clé du site dans `site.json`, sinon `PASSERELLE_CLE`), module Identité ;
- interface commune servie depuis la copie de l'agent (`/commun/v1/…`), manifeste, icônes, `/sw.js` ;
- page Paramètres commune : le site déclare ses sections et réglages (`reglage(...)`), type `secret` pour une clé (1.5.0 :
  la valeur ne ressort jamais du site) ;
- `/sante`, `/statut`, `/api/commun/contrat|version|reglages|apparence|mes-sites|comptes|erreurs|nouveautes`,
  `/api/commun/donnees/export|import`, `/reglages` → `/parametres` ;
- les **comptes du site** (modules qui se parlent, brique 1) : `kit.comptes(groupe?)`, `kit.compte(id)` rendent les personnes qui peuvent
  ouvrir le site (id = e-mail, comme `proprietaire`), pour CHOISIR une personne ; « Moi seul » : `moi` seul ;
- les **événements** (brique 3) : `kit.sur("tache.ajoute", (donnee, evt, req) => …)`, `kit.emettre(nom, donnee, req)` ;
  mêmes règles que le kit Python (journal `/api/commun/evenements`, 5 en chaîne au plus) ;
- le module à la carte **BotPanel** : `kit.notification(slug, titre, { variables, sur, message, boutons })`,
  `kit.notifier(slug, variables)`, `kit.action(nom, titre, donnees, (d, qui, req) => texte)` ;
- **rien ne se perd** (1.5.0) : export complet, erreurs et événements ajoutés à la fin d'un fichier (plusieurs processus peuvent
  écrire), notification renvoyée toute seule quand le hub redevient joignable ; rien à changer dans le site ;
- l'**IA par le hub** (1.4.0) : `const r = await kit.ia("Lis ce ticket.", { texte, images: [octets], schema, usage })` rend toujours
  `{ ok, texte, donnees, raison, message }`, jamais d'exception ; mêmes règles que le kit Python ;
- le **registre de données** (brique 2) : `const taches = kit.typeDonnees("tache", "Tâches", [champ("titre", "texte", { requis: true }),
  champ("pour", "compte"), champ("pour_le", "date"), champ("priorite", "liste", { choix: [...] }), champ("faite", "oui_non")])`
  puis `taches.ajouter(valeurs, req)`, `lire(id, req)`, `changer(id, valeurs, req)`, `supprimer(id, req)`, `liste(req, filtres)`.
  Mêmes types, mêmes règles « qui voit quoi » et même outil Claude `donnees` que le kit Python (`node:sqlite`, Node 22.5+) ;
- maintenance, journal des erreurs ;
- MCP : `/api/mcp` + guichet OAuth, outil commun `site` (etat, journal, verifier, comptes, mettre_a_jour, revenir),
  outils propres au site avec `kit.outil(...)` ; chaque outil dit son genre (`lire`, `modifier` ou `supprimer`) et
  un titre simple : Paramètres → Claude (MCP) range ainsi ce que Claude peut faire (`kit.capacitesMcp()`).

```ts
import express from "express";
import { creerKit, reglage } from "./passerelle-kit.ts";

const app = express();
const kit = creerKit(app, { id: "cine", nom: "Ciné", racine: import.meta.dirname, identite: "plusieurs" });
kit.section({ id: "cine", titre: "Ciné", icone: "film", reglages: [
  reglage("cine_tri", "liste", "date", "Tri par défaut", { choix: [["date", "Date"], ["titre", "Titre"]] }),
] });
kit.donnees(() => ({ films: lireFilms() }), (d, confirmer) => confirmer ? importer(d) : "Remplacer les films ?");
kit.outil("chercher", "Cherche un film.", { texte: { type: "string" } }, ["texte"], (a) => chercher(a.texte),
  { genre: "lire", titre: "Chercher un film" });

// … les routes du site : kit.utilisateur(req), kit.estAdmin(req), kit.proprietaire(req), kit.reglage("cine_tri")

kit.terminer();          // À LA FIN : les erreurs sont notées dans le journal du site
app.listen(3000);
```

Le kit se branche **avant** les routes du site (garde : personne vérifiée, `X-Site: 1`, maintenance) ;
`kit.terminer()` se met **après** (gestion des erreurs d'Express).

## Ce qu'il faut

- Node 22.18 ou plus (le TypeScript se lance tel quel : `node app.ts`). Avec Next.js ou tsx, rien à faire.
- `passerelle-auth.ts` à côté (kit d'identification et MCP, `hub/hub/static/kit/` ; ici un lien).
- Express 4 ou 5, fourni par le site, **ou rien** : `appHttp()` le remplace pour un serveur `node:http` nu
  (1.6.0, [`docs/site-node-sans-express.md`](../../docs/site-node-sans-express.md)). Aucune autre dépendance.

Exemple complet : `site-essai/node/app.ts`. Les deux fichiers se téléchargent aussi depuis le hub :
`https://<domaine>/kit/node/passerelle-kit.ts` et `https://<domaine>/kit/node/passerelle-auth.ts`.

## Next.js

Pour un site Next.js (RecipeLog), `passerelle-auth.ts` reste le kit (middleware + route handlers) ; les adresses
communes se recopient du kit Node, route par route, avec la même liste de cas pour vérifier.

## Le style : par-dessus Encre, jamais à la place

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : celui de la barre du bas est réglé par Encre (pas de `backdrop-filter`
  dans un site).
Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**.
