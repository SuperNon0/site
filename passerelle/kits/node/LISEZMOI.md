# Kit Node (Express)

`passerelle-kit.ts` donne à un site Node **exactement** ce que le kit Python donne à un site Flask : mêmes
adresses (ARCHITECTURE.md §7), même HTML, même comportement. La liste de cas commune `kits/cas.json` passe sur
les deux (`python3 kits/tester.py node`).

- vérification de la personne (clé du site dans `site.json`, sinon `PASSERELLE_CLE`), module Identité ;
- interface commune servie depuis la copie de l'agent (`/commun/v1/…`), manifeste, icônes, `/sw.js` ;
- page Paramètres commune : le site déclare ses sections et réglages (`reglage(...)`) ;
- `/sante`, `/statut`, `/api/commun/contrat|version|reglages|apparence|mes-sites|comptes|erreurs|nouveautes`,
  `/api/commun/donnees/export|import`, `/reglages` → `/parametres` ;
- les **comptes du site** (modules qui se parlent, brique 1) : `kit.comptes(groupe?)`, `kit.compte(id)` rendent les personnes qui peuvent
  ouvrir le site (id = e-mail, comme `proprietaire`), pour CHOISIR une personne ; « Moi seul » : `moi` seul ;
- les **événements** (brique 3) : `kit.sur("tache.ajoute", (donnee, evt, req) => …)`, `kit.emettre(nom, donnee, req)` ;
  mêmes règles que le kit Python (journal `/api/commun/evenements`, 5 en chaîne au plus) ;
- le module à la carte **BotPanel** : `kit.notification(slug, titre, { variables, sur, message, boutons })`,
  `kit.notifier(slug, variables)`, `kit.action(nom, titre, donnees, (d, qui, req) => texte)` ;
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
- Express 4 ou 5, fourni par le site. Aucune autre dépendance.

Exemple complet : `site-essai/node/app.ts`. Les deux fichiers se téléchargent aussi depuis le hub :
`https://<domaine>/kit/node/passerelle-kit.ts` et `https://<domaine>/kit/node/passerelle-auth.ts`.

## Next.js

Pour un site Next.js (RecipeLog), `passerelle-auth.ts` reste le kit (middleware + route handlers) ; les adresses
communes se recopient du kit Node, route par route, avec la même liste de cas pour vérifier.
