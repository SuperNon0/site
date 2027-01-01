# Un site Node sans Express (serveur `node:http` nu)

Depuis le kit **1.6.0**, `passerelle-kit.ts` marche sans Express : `appHttp()` prend sa place. Tout le reste du kit est pareil
(`kit.ia`, `kit.notification`, `kit.outil`, `kit.menu`, `/statut`, Paramètres…) : la liste de cas commune passe aussi sans Express.
Écrit pour Jeux (29/12/2026), qui a en plus une partie **ouverte sans connexion** (`/jouer`).

## Le code

```ts
import { createServer } from "node:http";
import { appHttp, creerKit } from "./passerelle-kit.ts";

// /jouer et tout ce qui est dessous : droit à « joueurs », jamais dans le kit.
const app = appHttp({ ouverts: { "/jouer": joueurs } });

const kit = creerKit(app, { id: "jeux", nom: "Jeux", racine: import.meta.dirname, identite: "seul" });
kit.menu({ nom: "Accueil", adresse: "/", icone: "home" });
kit.notification("partie_finie", "Partie finie", { variables: { gagnant: "Le gagnant" }, message: "🏆 {var:gagnant} a gagné" });
kit.outil("parties", "Liste les parties en cours.", {}, [], () => listerParties(), { genre: "lire", titre: "Voir les parties" });
kit.terminer();                       // à la fin : une erreur de « hote » est notée dans le journal du site

createServer((req, res) => app(req, res, hote)).listen(3000);

function joueurs(req, res) { /* pages et appels des joueurs : req et res tels que Node les donne */ }
async function hote(req, res) {       // appelé seulement si la personne est vérifiée et si le kit n'a pas déjà répondu
  if (req.path === "/parametres") return res.send(pageParametres());
  /* … le code d'avant : req.url, res.writeHead, res.end marchent comme toujours, le corps n'est pas lu */
}
```

`joueurs` et `hote` sont **deux fonctions séparées**. `joueurs` ne sert que les joueurs et n'appelle jamais `kit` : si une partie
finie doit envoyer une notification, c'est la logique de la partie, côté hôte, qui appelle `kit.notifier(…)`.

## Ce que `ouverts` garantit

- Une demande sous `/jouer` ne passe ni par la vérification, ni par la maintenance, ni par aucune fonction du kit, même si elle
  porte les en-têtes d'une personne connectée.
- `/jouer/../api/…` et ses variantes (`%2e`, `%2f`, `//`, `\`) sont refusées (400) : on ne sort pas de `/jouer`.
- `/Jouer`, `/jouerie` ne sont pas ouverts : 401 sans connexion.
- Le kit refuse de démarrer si on ouvre `/`, `/api` ou une de ses adresses.

Ce que les joueurs utilisent (images, scripts, appels) doit donc être **sous `/jouer/`**, ou dans une autre entrée d'`ouverts`. Une
page des joueurs ne charge pas `/commun/v1/commun.js` : il appelle des adresses réservées aux personnes connectées.
`ouverts` ne règle que le site : le même chemin doit être ouvert dans le hub (fiche du site → chemins ouverts).

## WebSocket : à vérifier soi-même

Une connexion WebSocket (`server.on("upgrade")`) **ne passe pas** par `app`. Côté hôte, la vérifier avant d'accepter :

```ts
serveur.on("upgrade", (req, socket, tete) => {
  if (estCheminJoueur(req.url)) return joueursWs(req, socket, tete);       // sans le kit
  const origine = req.headers.origin === process.env.PASSERELLE_URL_SITE;  // pas une page d'un autre site
  if (!origine || !kit.utilisateur(req)) return void socket.end("HTTP/1.1 401 Unauthorized\r\n\r\n");
  hoteWs(req, socket, tete);
});
```

## Ce qu'il faut

- Node 22.18 ou plus, `passerelle-kit.ts` et `passerelle-auth.ts` côte à côte (`https://<domaine>/kit/node/…`), jamais modifiés : l'agent les
  met à jour. Aucun paquet à installer.
- `PASSERELLE_CLE` et `PASSERELLE_URL_SITE` dans le `.env`. Le site doit être derrière la Passerelle : sans la bonne clé, tout sauf `ouverts` et les
  adresses publiques du kit répond 401. En local : `PASSERELLE_DEV_EMAIL`, sans `PASSERELLE_CLE`.
- **L'agent du panel** pour `kit.ia`, les notifications et la mise à jour : c'est lui qui donne au site son jeton pour parler au
  hub. Sans agent, le site s'affiche et marche ; `kit.ia` répond `{ ok: false, message }`, et rien ne part vers BotPanel.
- Le kit répond lui-même à `/manifest.webmanifest`, `/sw.js`, `/favicon.ico`, `/icone-*.png`, `/apple-touch-icon.png`, `/sante`, `/statut`,
  `/reglages`, `/commun/…`, `/api/commun/…`, `/api/mcp…` : retirer ces adresses du site. Icônes : dossier `static/icones`, ou `icones: "…"`.
- Le site garde une page `/parametres` avec `<div data-commun-parametres></div>`, et dans le `<head>` des pages de l'hôte les deux
  lignes communes (voir [`barre-commune.md`](barre-commune.md)).

## Ce que `appHttp` ne fait pas

Ce n'est pas Express : `hote` trie ses pages lui-même (ou `app.get("/films/:id", (req, res) => …)`, avant `kit.terminer()`). Pas de
lecture du corps, de cookies ni de dossier statique. Sur `req` : `path`, `query`, `params`. Sur `res` : `status`, `set`, `type`, `send`, `json`,
`redirect`, `sendFile`. Une page envoyée par `res.send` reçoit l'empreinte du style commun, donc s'affiche plus vite.

Essais : `python3 kits/tester.py node-http` et `kits/python/tests/sans_express.mjs`.
