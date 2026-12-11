# Module « Accès » (panel 2.7)

Page `/panel/acces` : sur une seule page, qui peut ouvrir chaque site et qui est dans chaque groupe.
Tout est écrit dans Authentik ; le hub ne garde aucune liste de personnes.

- **Les sites** : pour chaque site protégé, « Tout le monde » (toute personne connectée), « Certains
  groupes » (ces groupes et les admins) ou « Admins seulement ». Sous la carte : les personnes qui peuvent
  l'ouvrir. Écrit par `sites.Synchro._regles` (règles de groupe de l'application Authentik).
  API : `PUT /api/panel/acces/sites/<id>` `{mode: tous|groupes|admins, groupes: [...]}`.
- **Les groupes** : membres, « Ajouter » (liste des comptes), « Retirer », « Nouveau groupe ».
  API : `POST /api/panel/acces/groupes` `{nom}`, `POST /api/panel/acces/groupes/<uuid>/membres`
  `{personne, dans}`. Lecture de tout : `GET /api/panel/acces`.
- Le groupe des admins (et tout groupe « superuser ») ne se change pas d'ici : il se gère dans Authentik.
- Droits Authentik du compte « hub » ajoutés pour ce module (`configurer.py`) : `add_group`,
  `add_user_to_group`, `remove_user_from_group`. Relancer `hub.configurer` après la mise à jour.

Commun : non (panel). Dans un site, « Qui utilise ce site » (module identite) renvoie ici.

Menu : une seule entrée « Personnes » (`/panel/acces`), avec deux onglets (Accès aux sites `/panel/acces`, Comptes `/admin/membres`) dessinés par la macro `soeurs` de `_macros.html`.
