# Module « socle » (hub seulement)

Ce que toutes les pages du hub partagent :

- le contexte des gabarits (`v` le visiteur, `cfg`, la marque, le menu `nav` et les scripts des modules) ;
- la garde des API : un appel qui modifie (`POST`, `PUT`, `DELETE` sur `/api/…`) doit porter `X-Hub: 1`
  (sauf le webhook signé de BotPanel) ;
- les pages d'erreur 401, 403, 404 (JSON sur `/api/…`) ;
- `/deconnexion` (sortie d'Authentik) et `/admin` (renvoie vers les sites).

Dans un site, ce rôle est tenu par son kit (Python ou Node).
