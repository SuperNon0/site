# Module « comptes » (modules qui se parlent, brique 1)

La liste des personnes qui peuvent ouvrir chaque site, pour que le code d'un site puisse **choisir une
personne** (à qui est une donnée, à qui on confie quelque chose). Elle ne sert jamais à entrer : un site ne
croit toujours que l'en-tête vérifié par sa clé.

- Source : Authentik (mêmes règles que la page Accès : les admins, plus les groupes du site, ou tout le monde).
- Copie de travail dans `site_comptes`, refaite toutes les 5 minutes (tâche `comptes`) et après chaque
  changement dans Accès (accès d'un site, membre d'un groupe).
- Envoyée dans `site.json` sous `comptes` : `[{id, nom, email, groupes, admin}]`, `id` = e-mail en minuscules
  (comme `kit.proprietaire`). Pas de mot de passe ni de jeton.
- Côté site : `kit.comptes(groupe=None)`, `kit.compte(id)`, `GET /api/commun/comptes` (personne connectée),
  action `comptes` de l'outil Claude `site`. En « Moi seul », une seule entrée : `moi`.
