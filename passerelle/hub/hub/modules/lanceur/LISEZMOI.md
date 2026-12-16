# Module « Lanceur »

La liste des sites pour le **logiciel MultiOutils**, qui devient le lanceur de tous les sites (cahier
`passerelle/futur/multioutils-lanceur/partie-hub.md`, H3).

## `GET /api/lanceur/sites`

Derrière Authentik : le logiciel l'appelle avec sa session de connexion (gardée un mois).

```json
{"ok": true, "format": 1, "sites": [
  {"id": 0, "nom": "Passerelle", "adresse": "https://super-nono.cc/", "logo": "https://super-nono.cc/apple-touch-icon.png",
   "couleur": "lavande", "icone": "home", "ordre": 0, "etat": "ok", "version": "1.11.0", "nouvelle_version": ""},
  {"id": 3, "nom": "Ciné", "adresse": "https://cine.super-nono.cc/", "logo": "https://cine.super-nono.cc/apple-touch-icon.png",
   "couleur": "corail", "icone": "film", "ordre": 2, "etat": "panne", "version": "29.2.0", "nouvelle_version": "29.3.0"}
]}
```

- **Seulement les sites qui ont un agent branché** (règle de Noë) : un agent qui a déjà donné des nouvelles et
  n'a pas été coupé. Un agent muet quelques secondes ne fait pas disparaître le site ; son état le dit.
- Le hub est toujours là, en premier (`id` 0).
- `etat` : `maintenance` si une maintenance est en cours, `panne` si la surveillance le voit en panne, sinon `ok`.
- `nouvelle_version` : la version que l'agent a trouvée et pas encore installée (vide sinon).
- `couleur` : une des couleurs des icônes (jamais de vert), la même que dans l'appli « Mes sites ».
- Même source que l'appli « Mes sites » (`telephone._sites(v, details=True)`) : jamais deux listes. Les sites
  qu'une personne ne peut pas ouvrir n'y sont pas (mêmes règles que l'accueil).
- Le choix « quels sites et dans quel ordre » est rangé dans les Paramètres du **logiciel**, pas ici.

## Connexion expirée

Au bout d'un mois, Authentik répond par une redirection vers sa page de connexion. L'aiguillage
(`aiguillage/passerelle.conf.template`, bloc `/api/lanceur/`) la remplace par **401 en JSON**
(`{"ok": false, "connexion": true, …}`) : le logiciel affiche « Se reconnecter » au lieu d'une erreur. Le hub
répond déjà 401 en JSON à un appel sans personne.
