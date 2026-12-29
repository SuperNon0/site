# Module « socle » (hub seulement)

Ce que toutes les pages du hub partagent :

- le contexte des gabarits (`v` le visiteur, `cfg`, la marque, le menu `nav` et les scripts des modules) ;
- la garde des API : un appel qui modifie (`POST`, `PUT`, `DELETE` sur `/api/…`) doit porter `X-Hub: 1`
  (sauf le webhook signé de BotPanel) ;
- les pages d'erreur 401, 403, 404 (JSON sur `/api/…`) ;
- `/deconnexion` (sortie d'Authentik) et `/admin` (renvoie vers les sites).

Dans un site, ce rôle est tenu par son kit (Python ou Node).

## Changer de page sans recharger (22/12/2026)

Le moteur est commun au hub et aux sites depuis le 28/12/2026 : `commun/v1/naviguer.js` (`Commun.navigation`). Les réglages
propres au hub sont dans `static/naviguer.js`.

Un clic sur un lien du hub va chercher la page entière sur le serveur, puis remplace le contenu (`main.pages > .page`), le
titre et les pastilles ; le menu reste. L'historique, les ancres (`#…`) et le défilement sont tenus. Chargement normal si la
page n'est pas un 200 HTML du hub, si la personne, le menu ou la version du hub ont changé, si la page a ses propres fichiers
(`<script src>`), après 8 s, ou pour `/telephone/`, `/hote-essai`, `/deconnexion`, `/api/…`. Rien n'est gardé en mémoire.

Règles pour le JavaScript d'un module :

- `Hub.pret(fn)` est relancé **à chaque page** : `fn` cherche ses éléments et s'arrête s'ils n'y sont pas ;
- ce qui est posé hors de la page dans `fn` passe par `Hub.ecouter(cible, type, fn)` et `Hub.chaque(ms, fn)`, enlevés en
  quittant la page (sinon tout double) ; `Hub.uneFois(fn)` pour ce qui ne se fait qu'au premier chargement ;
- après une action : `Hub.recharger()` (pas `location.reload()`) ; pour ouvrir une page : `Hub.aller(adresse)`.

L'hôte (logiciel, appli du téléphone) passe par le même chemin : `Encre.naviguer`, posé par le moteur. Sur les sites, c'est
`commun/v1/pages.js`, allumé site par site (`modules/commun/LISEZMOI.md`).
