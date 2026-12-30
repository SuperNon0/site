# Prompt : le RecipeLog de Noë (« noe ») rejoint le hub

À donner au projet **RecipeLog** (dépôt SuperNon0/recipelogs). Écrit le 30/12/2026 par le projet Hub, après lecture du
code (`beta-instance`, commit 3d19655) et un essai de Next.js 15 avec le kit du hub.

---

Bonjour Claude. Noë veut que **son instance `noe`** (https://noe.recipelog.cc, canal `beta-instance`) devienne **un site du
hub comme les autres** (Ciné, FuelLog…), **en gardant toutes ses recettes**. Réponds et écris en français simple.

**Seulement cette instance.** Ne touche pas aux autres clients, à la plateforme, au panel, à la vitrine, ni aux branches
`instance`, `beta-instance`, `plateforme`, `site-vitrine`, `main`, `stable`.

## 1. Ce que ça veut dire

Le **hub** (https://super-nono.cc, dépôt public SuperNon0/site, dossier `passerelle/`) gère les sites de Noë : connexion
(Authentik), mises à jour, retour en arrière, maintenance, surveillance, et la même interface partout. Pour y entrer, un site a :

- **son conteneur LXC** à lui sur Proxmox, avec son code pris directement sur GitHub ;
- le **kit** Node, qui apporte Paramètres, connexion, Claude, export, erreurs, version ;
- l'**agent**, un petit programme qui reçoit les ordres du hub (mettre à jour, redémarrer, revenir en arrière) ;
- la **barre et le style du hub**, jamais les siens.

| | Aujourd'hui | Après |
|---|---|---|
| Adresse | `noe.recipelog.cc` | `recipelog.super-nono.cc` (proposition, à confirmer avec Noë) |
| Où | Docker, dans la machine de la plateforme | un LXC à part, service `recipelog`, port 3000 |
| Base | PostgreSQL 16 partagé | PostgreSQL 16 ou plus dans ce LXC |
| Connexion | `auth.recipelog.cc` (OIDC, cookie `rl_session`) | la Passerelle, par en-têtes vérifiés |
| Mises à jour, sauvegardes | panel RecipeLog | hub, par l'agent |
| Modules, offre, lecture seule | panel RecipeLog | plus d'offre : tout est ouvert |
| IA | clé de la plateforme | `kit.ia(…)`, par le hub |

À garder (vu le 30/12) : 248 recettes, 244 ingrédients, 26 dossiers, 61 catégories, 4 cahiers, 1 liste de courses, les
fichiers envoyés, les thèmes PDF, le robot CookLog. Aucun fournisseur, aucune facture. Aucun autre membre dans l'équipe.
**Recompte juste avant le passage** : ces nombres auront bougé.

## 2. Où travailler

La branche **`hub`** existe déjà dans le dépôt, identique à `beta-instance` le 30/12. Nous ne l'avons pas créée : vérifie à
quoi elle sert. Si elle est bien pour ça, c'est la branche suivie par ce site. Travaille sur une branche à part, ouvre une
pull request **vers `hub`** en brouillon, et ne fusionne que quand Noë dit « fusionne ». Les nouveautés de l'appli
passeront ensuite de `beta-instance` vers `hub` par une fusion ; jamais dans l'autre sens. Mets donc le plus possible du
travail dans des fichiers à part et derrière un mode, `RECIPELOG_AUTH_MODE=hub`, pour que ces fusions restent faciles.

Lis d'abord, dans SuperNon0/site (branche `main`) :
- `passerelle/kits/node/LISEZMOI.md`, et `passerelle/site-essai/node/app.ts` (exemple complet) ;
- `passerelle/docs/modules-nouveau-site.md`, `barre-commune.md`, `mcp-oauth.md`, `animations.md` ;
- `passerelle/charte/CLAUDE-charte.md` et `VERIFICATION.md` (la liste que le hub vérifie) ;
- `passerelle/panel/ARCHITECTURE.md`, §4 à §7 (agent, `passerelle.json`, `site.json`, adresses communes).

## 3. Questions à poser à Noë

Une à la fois, avec la réponse proposée. Note ses réponses en haut de `docs/IDEES.md`. N'attends pas pour commencer le reste.

1. **L'adresse ?** `recipelog.super-nono.cc`.
2. **Toi seul, ou d'autres personnes ?** Toi seul (`identite: "seul"`), puisque l'équipe est vide. Sinon `"plusieurs"`, avec la
   bibliothèque de recettes commune, comme aujourd'hui.
3. **À part les alertes du robot CookLog, veux-tu être prévenu sur Discord d'autre chose ?** Non. (Les alertes du robot sont déjà prévues, §7.)
4. **Quelles 4 pages en bas du téléphone ?** Accueil, Recettes, Cahiers, Courses, comme aujourd'hui.
5. **Que devient `noe.recipelog.cc` ensuite ?** La garder en pause un mois, puis décider. Ne supprime rien toi-même.

## 4. Le kit avec Next.js

Le kit est fait pour Express. **Next.js peut tourner derrière lui** : un fichier `serveur.ts` lance Express, le kit, puis
Next.js. Nous l'avons essayé avec un petit site (Next 15.5.29, React 19.3.1, Express 5, Node 22, kit 1.5.0) : pages, Server
Actions, routes d'API, robot sans connexion, refus des faux en-têtes, tout marche. Le `LISEZMOI` du kit conseille encore de
recopier les adresses une par une pour Next.js : cette façon-ci est meilleure.

```bash
mkdir -p src/passerelle && cd src/passerelle
for f in passerelle-kit.ts passerelle-auth.ts LISEZMOI.md cas.json; do curl -fsSLO https://super-nono.cc/kit/node/$f; done
```
Si ta machine ne joint pas super-nono.cc : `passerelle/kits/node/` et `passerelle/hub/hub/static/kit/passerelle-auth.ts` du dépôt
site. Garde ces noms et **ne modifie jamais ces fichiers** : l'agent les remplace tout seul par ceux du hub.

```ts
// serveur.ts (racine du dépôt), lancé par « node serveur.ts » (Node 22.18 ou plus)
import express from "express";
import next from "next";
import { creerKit } from "./src/passerelle/passerelle-kit.ts";

const port = Number(process.env.PORT ?? 3000);
const app = express();
app.disable("x-powered-by");
const kit = creerKit(app, {
  id: "recipelog", nom: "RecipeLog", racine: import.meta.dirname, donnees: "donnees/kit",
  identite: "seul",                                    // réponse de Noë
  publics: ["/api/cooklog/v1", "/api/mcp/fichier"],    // protégés par leur propre clé, voir §7
});
// kit.menu(...), kit.section(...), kit.donnees(...), kit.outil(...) : ici
(globalThis as any).__kit = kit;                       // relu dans Next.js, même processus
const site = next({ dev: false, dir: import.meta.dirname, hostname: "0.0.0.0", port });
await site.prepare();
const suite = site.getRequestHandler();
app.use((req, res) => suite(req, res));                // jamais de express.json() avant : Next.js lit le corps lui-même
kit.terminer();
app.listen(port, "0.0.0.0");
```

- Retire `output: "standalone"` sur cette branche : il ne va pas avec un serveur à soi. `express` devient une dépendance.
- Le kit prend `/parametres`, `/reglages`, `/manifest.webmanifest`, `/sw.js`, `/sante`, `/statut`, `/api/commun/…`, `/commun/v1/…`,
  `/api/mcp` et son guichet. **`/parametres` est une page à toi**, dans Next.js, qui contient `<div data-commun-parametres></div>`.
- Retire `src/app/manifest.ts`, `public/sw.js`, `DemarrageRapide` et `HorsLigne` : le kit a les siens. Le `sw.js` du kit doit bien
  remplacer l'ancien. Icônes : `icones` du kit (192, 512, maskable, apple-touch 180 sans transparence, favicon).

## 5. La connexion

Dans `src/lib/auth/`, ajoute le mode `hub` à côté de `cloudflare` et `oidc` :

- `verifiedEmail()` lit la personne avec `lireUtilisateur(await headers())` de `passerelle-auth.ts`. Un en-tête `X-Authentik-*` ne
  vaut **que** si `X-Passerelle-Cle` est une clé acceptée. C'est cette fonction qui le vérifie : ne la contourne pas.
- Garde les comptes et rôles existants dans la base, sans les effacer. En mode `hub`, `u.admin` donne tous les droits et le
  compte est retrouvé par l'e-mail (ou créé). **Aucune liste de personnes autorisées dans le site** : c'est réglé dans le hub.
- Les gardes `requireAccess`, `apiDenied`, `requireModule` restent. Relis chaque test `authMode() === "oidc"` (`config.ts`,
  `guard.ts`, `viewer.ts`, `layout.tsx`, `mcp/http.ts`, `cooklog/robot.ts`) et décide du cas `hub`. `RECIPELOG_AUTH_OFF` doit y
  être ignoré, comme en `oidc`.
- Disparaissent dans ce mode : `/auth/*`, `/acces`, `SessionKeeper`, invitations, Réglages Comptes, Mon offre, Support, bandeaux
  de la plateforme. Se déconnecter est déjà dans la barre du hub.
- **Pas** de `RECIPELOG_PASSERELLE_URL`, `RECIPELOG_PASSERELLE_CLE` ni `OIDC_*` dans le `.env` : sans elles, `droits()` ouvre déjà
  tous les modules. (La « passerelle » de RecipeLog et la « Passerelle » du hub sont deux choses différentes.)

## 6. L'interface

Règle ferme de Noë : **le site ne redéfinit jamais l'interface commune**, pour qu'un changement du hub arrive partout seul.

- Retire la copie d'Encre (`src/encre/`, `public/encre/`, polices). `/commun/v1/commun.css` et `commun.js` les remplacent.
- Retire `AppSidebar`, `AppTopBar`, `AppTabBar`. Déclare les pages : `kit.menu({ nom: "Recettes", adresse: "/recipes", icone: "lib",
  onglet: true, page: "recipes" })`. Ni Paramètres, ni Se déconnecter (déjà en bas). La recherche Ctrl K reste réservée au hub : garde
  la recherche de recettes dans la page.
- Squelette de page : `<div class="app"><div class="main"><main class="pages"><section class="page on">…`.
- Lavande par défaut (plus l'ambre), apparence partagée par tous les sites, **aucun vert**, aucun `backdrop-filter`, aucune règle sur
  une classe commune (`.btn`, `.tabbar`, `.top`, `.feuille`…) ni sur un jeton (`--accent`, `--bg`…). Vérifie surtout `globals.css`,
  `settings.css` et `suppliers.css`. Les composants de RecipeLog gardent des classes à eux, avec un préfixe.
- Attention à l'ordre : aujourd'hui Encre est dans une couche `@layer`, donc plus faible que tes styles. `commun.css` arrive **hors
  couche**, donc plus fort que Tailwind. Revois chaque écran.
- Toute explication va dans une bulle « ? », jamais écrite sur la page. Pages sur toute la largeur. Animations : seulement
  celles du hub ; s'il en manque une, demande-la au projet Hub.

**Piège prouvé : `commun.js` ne va pas dans le `<head>`.** Il ajoute la barre dans la page pendant que React démarre : erreur React
418, et la barre disparaît au premier chargement. Charge-le après, ainsi (essayé, plus d'erreur, la barre reste) :

```tsx
"use client";   // <Commun /> en premier dans <body> ; suppressHydrationWarning sur <html> et <body>
export function Commun() {
  const chemin = usePathname(), routeur = useRouter();
  useEffect(() => {
    if (document.querySelector("script[data-commun]")) return;
    const s = document.createElement("script");
    s.src = "/commun/v1/commun.js"; s.dataset.commun = ""; document.head.append(s);
  }, []);
  useEffect(() => {                       // allume la bonne page dans la barre
    const page = chemin === "/" ? "accueil" : chemin.split("/")[1];
    document.body.dataset.page = page;
    (window as any).Encre?.nav?.marquer?.(page);
  }, [chemin]);
  useEffect(() => {                       // la barre change de page sans recharger
    const clic = (e: MouseEvent) => {
      const a = (e.target as Element).closest?.<HTMLAnchorElement>(".side a.side-it, .tabbar a.tab");
      if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || a.target
        || a.origin !== location.origin || a.pathname === "/parametres") return;
      e.preventDefault(); routeur.push(a.pathname + a.search);
    };
    document.addEventListener("click", clic);
    return () => document.removeEventListener("click", clic);
  }, [routeur]);
  return null;
}
```

Va vers `/parametres` et en reviens par un vrai chargement (`<a>`, pas `<Link>`). Le petit script qui pose le thème avant l'affichage
reste. Dans la fiche du site, « Changer de page sans attendre » reste **éteint** : il remplacerait la page sous React.

**Paramètres** : une seule page. Les réglages simples deviennent des `reglage(...)` dans `kit.section(...)` ; les écrans riches (dossiers,
catégories, ingrédients, thèmes PDF, imports, CookLog) restent des pages de RecipeLog, ouvertes depuis une section `libre: true`.
Apparence, Écran d'accueil, Mise à jour, Version, Mes données, Claude, Journal viennent du kit : retire les tiens.

## 7. Claude, robot, IA, données

**Claude.** Adresse : `https://recipelog.super-nono.cc/api/mcp`. Le guichet et la connexion viennent du kit ; retire
`/api/mcp`, `/api/mcp/[token]`, `/api/mcp/oauth/*` et l'ancienne clé secrète. **Mêmes noms d'outils, mêmes paramètres.**
`etat_du_site` est remplacé par l'outil commun `site`.
- Les outils vivent dans Next.js, le kit est dehors. Façon proposée : une route interne (`/api/interne/outils`) qui donne la liste et
  lance un outil avec `runAsService`. `serveur.ts` déclare chacun avec `kit.outil(...)`, dont la fonction appelle cette route sur
  `127.0.0.1`. Elle exige un secret tiré au hasard à chaque démarrage et les en-têtes de la Passerelle, sinon 404.
- Genre : `readOnlyHint` donne `"lire"`, `destructiveHint` donne `"supprimer"`, le reste `"modifier"`. Une suppression exige
  `confirm="OUI"`.
- `kit.outil` rend du texte : vérifie les outils qui rendent une image ou un fichier (`lire_video`, factures) et dis au projet Hub si
  ça bloque.

**Robot CookLog.** `/api/cooklog/v1` reste ouvert, protégé par la clé `clk_…` du robot. Les clés sont dans la base, elles suivent.
L'adresse, elle, change : prévois avec Noë comment l'appli du robot prend la nouvelle, ou relie-le de nouveau.
`/cooklog/relier` reste derrière la connexion. `/share` reste fermé.

**Alertes du robot (30/12/2026).** Noë préfère les régler dans RecipeLog. Le chemin retenu : robot, puis RecipeLog, puis hub, puis
BotPanel, puis Discord. Le robot n'a donc **aucune clé BotPanel** : il prévient RecipeLog avec sa clé `clk_…`, sous `/api/cooklog/v1`, et
RecipeLog envoie avec `kit.notification`. Dans les Paramètres de RecipeLog, une partie « CookLog » permet de choisir les alertes.
Ni RecipeLog ni le hub ne crée les notifications dans BotPanel. Le détail (liste, noms, messages) arrive dans un texte à part :
attends-le avant de coder cette partie.

**IA** (factures, mercuriales). **Jamais de clé d'IA dans le site** : `kit.ia(consigne, { texte, images, schema, usage })`, par
`globalThis.__kit`. Limites : 5 photos de 3,5 Mo, pas de PDF (convertis les pages en images), réponse en 100 s au plus. Trop long :
propose de passer par Claude. La personne vérifie toujours avant d'enregistrer, et tout reste faisable à la main.

**Mes données.** `kit.donnees(exporter, importer)` : tout, pas seulement les recettes. L'import montre d'abord ce qu'il va remplacer.

**Versions.** Trois nombres, dans `nouveautes.json` à la racine (`[{"version", "date", "titre", "points", "corrections"}]`, la plus
récente d'abord), reprises de `changelog.ts`. Propose **3.4.0** à Noë pour ce passage. Chaque envoi fait monter la version :
+0.1.0 pour une nouveauté, +0.0.1 pour une correction.

## 8. `passerelle.json` et la base

```json
{
  "format": 1,
  "nom": "RecipeLog",
  "langage": "node",
  "utilisateur": "recipelog",
  "service": {"type": "systemd", "nom": "recipelog"},
  "installer": ["deploy/hub/installer-version.sh"],
  "sante": "http://127.0.0.1:3000/sante",
  "sauvegarde": {"avant": ["deploy/hub/sauver-base.sh"], "chemins": ["donnees/"], "exclure": []},
  "modules": ["parametres", "apparence", "identite", "compte", "ecran_accueil", "donnees", "maj", "version", "journal", "statut", "aide", "maintenance", "mcp", "botpanel"],
  "nouveautes": "nouveautes.json",
  "idees": "docs/IDEES.md"
}
```
Garde `botpanel` : les alertes du robot passent par lui (§7). `donnees/` (avec `donnees/uploads/`, `UPLOAD_DIR`) est dans `.gitignore`.

**L'agent sauvegarde des fichiers, il ne connaît pas PostgreSQL.** Sans précaution, une mise à jour ratée remettrait l'ancien code
sur une base déjà changée. Il faut donc :
- `sauver-base.sh` : `pg_dump -Fc` vers `donnees/sauvegarde/base.dump`, sous un nom provisoire, contrôlé (`pg_restore --list`), puis renommé ;
- que la base soit **remise** quand l'agent remet une sauvegarde, et **jamais** dans les autres cas (mise à jour normale, simple
  redémarrage, conteneur restauré par Proxmox).

Proposition (pas essayée avec l'agent, à prouver par des tests) : `sauver-base.sh` écrit le même numéro dans
`donnees/sauvegarde/a-remettre` (part dans l'archive) et dans `/var/lib/recipelog/en-cours` (n'y part pas). La **première** chose que
font `installer-version.sh` et le démarrage du service (`ExecStartPre`) : mêmes numéros, c'est la vie normale, on efface les
deux ; `a-remettre` seul ou d'un autre numéro, l'agent vient de remettre une sauvegarde, on recharge `base.dump` dans une base neuve, on
compte les recettes, puis on échange. Dans l'agent, l'ordre est : sauvegarde, nouveau code, `installer`, redémarrage ; en cas
d'échec : ancien code, fichiers remis, `installer`, redémarrage. « Restaurer » remet les fichiers et redémarre **sans** `installer`.

`installer-version.sh`, sous le compte `recipelog`, relançable : dépendances, `prisma generate`, le site construit, puis
`prisma migrate deploy`. Construis dans un dossier à part (`NEXT_DIST_DIR`) et échange à la fin : le site en ligne tourne encore à ce
moment-là. Construire sur ce serveur prend 15 min et plus : fais construire la branche `hub` par GitHub (modèle : `server-build.yml`)
et télécharge le paquet, avec contrôle de son empreinte. Le site doit répondre en moins de 2 minutes après le redémarrage.

## 9. Le conteneur et le passage

**Noë veut une seule commande dans le Shell de Proxmox (30/12/2026).** Ce que le script doit garantir, et les essais à livrer :
[`recipelog-installation-une-commande.md`](recipelog-installation-une-commande.md). En cas de différence, c'est ce texte-là qui compte.

Écris `deploy/hub/installer.sh`, lancé une seule fois en root dans un **LXC neuf** (Debian 12 ou 13, nesting, 2 cœurs, 4 Go de mémoire,
16 Go de disque, adresse IP fixe). Il installe Node 22.18+, PostgreSQL, Chromium, ffmpeg et yt-dlp, clone le dépôt dans `/opt/recipelog`
(branche en paramètre), crée la base et le compte, écrit le `.env`, importe l'archive, démarre et vérifie. Le code
appartient à `recipelog`. PostgreSQL n'écoute que sur la machine.

```
DATABASE_URL=postgresql://recipelog:…@127.0.0.1:5432/recipelog
RECIPELOG_AUTH_MODE=hub
UPLOAD_DIR=/opt/recipelog/donnees/uploads
PORT=3000
PASSERELLE_URL_SITE=https://recipelog.super-nono.cc
PASSERELLE_CLE=            # demandée à Noë pendant l'installation, jamais écrite dans le dépôt ni dans un message
PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
```

Les données viennent d'une copie, **l'instance actuelle n'est jamais modifiée** : sauvegarde faite dans le panel RecipeLog, puis sur la
machine de la plateforme `recipelog-instance exporter noe <sauvegarde> > noe.tar.gz` (contient `base.dump`, `infos.json` et les
fichiers). Le script refuse une archive incomplète, compte recettes, ingrédients, dossiers, cahiers et fichiers avant et après, et
s'arrête si un nombre diffère. Il efface ensuite de la **copie** les anciens réglages de la plateforme (clé `droits`, clé
Claude), pas les recettes.

Ordre du passage, avec Noë :
1. Installer avec une première copie, et tout essayer pendant que `noe.recipelog.cc` marche encore.
2. Dans le hub : Sites, Ajouter. Nom RecipeLog, `recipelog`, IP du LXC et port 3000, « avec agent », Node, code existant, dépôt
   SuperNon0/recipelogs, dossier `/opt/recipelog`, service et compte `recipelog`, branche `hub`, « Moi seul ». Coller la commande de
   l'agent dans le LXC.
3. Chemins ouverts sans connexion : garder ceux proposés par le hub (`/api/mcp$` et le guichet) et ajouter `/api/cooklog/v1` et
   `/api/mcp/fichier`. **Jamais `/api/mcp/oauth/autoriser`, ni `/api` entier.** `/api/notify` et `/mcp` ne servent pas ici.
4. Pare-feu Proxmox : seul le LXC de la Passerelle joint le port 3000. Vérifier son IP avec `pct exec 115 -- hostname -I`.
5. Le jour du vrai passage : `noe` en **lecture seule** dans le panel RecipeLog, nouvelle copie, import, comparaison des nombres.
6. Reconnecter Claude sur la nouvelle adresse, le robot, et l'appli de l'écran d'accueil du téléphone (enlever l'ancienne, ajouter la nouvelle).
7. Essayer une mise à jour depuis le hub, puis « fusionne ». L'ancienne instance reste en lecture seule ou en pause : c'est Noë
   qui décidera de la supprimer.

Retour possible jusqu'au bout : rendre l'écriture à `noe.recipelog.cc`. Dis à Noë que ce qu'il aura ajouté entre-temps sur le nouveau
site n'y sera pas.

## 10. À vérifier avant de livrer

- `cas.json` du kit, `pnpm typecheck`, `pnpm test`, `pnpm robot`.
- En local, `PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1` : chaque page, `/parametres`, `/sante`, `/statut`, `/api/commun/contrat`.
- Un faux `X-Authentik-Email` sans la bonne clé : 401, sur les pages, les routes d'API **et les Server Actions**. Une Server Action envoyée
  sur `/api/cooklog/v1` ou `/api/mcp` : refusée.
- Robot sans connexion mais avec sa clé : accepté ; sans clé : 401.
- Envoi de 40 Mo, PDF d'un cahier, import d'une vidéo.
- Dans un conteneur jetable : installation avec une fausse archive, script relancé, copie coupée en route ; mise à jour qui réussit ;
  **mise à jour qui rate après une migration** (la base doit revenir) ; « Restaurer » ; simple redémarrage (la base ne doit pas bouger).
- Ordinateur et téléphone, clair et sombre, premier chargement et suivants : aucune erreur dans la console, la barre toujours là.

Livre une pull request en brouillon vers `hub`, avec des captures, et un pas à pas court pour Noë : une commande à la fois, en disant
**où** la coller (hôte Proxmox, machine de la plateforme ou LXC). Il est souvent sur son téléphone.

**Une question sur le hub, ou quelque chose qui manque au kit ?** Demande au projet Hub, ne contourne pas.
