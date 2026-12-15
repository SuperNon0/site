# Module « Membres »

`/admin/membres` : les comptes lus dans Authentik (nom, e-mail, admin, dernière connexion), filtre,
« Bloquer » / « Débloquer » (`POST /api/membres/<pk>/actif`). Les admins ne se bloquent pas d'ici.
Le lien « Utilisateurs et groupes » ouvre l'administration d'Authentik : c'est là que se gèrent les
groupes (principe : Authentik gère les personnes, aucune liste dans le hub ni dans les sites). Propre au hub.

Menu : une seule entrée « Personnes » (`/panel/acces`), avec deux onglets (Accès aux sites `/panel/acces`, Comptes `/admin/membres`) dessinés par la macro `soeurs` de `_macros.html`.
