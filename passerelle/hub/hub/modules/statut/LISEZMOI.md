# Module « Statut »

- `GET /sante` : `{"ok": true}` tant que le hub tourne (sonde Docker).
- `GET /statut` : état détaillé, même format que le `/statut` des sites (charte) :
  `ok`, `site`, `fichiers`, `depuis_s`, `disque_libre_pct`, `problemes`. Répond 503 s'il y a un problème.
  Chaque module peut ajouter ses problèmes avec `CONTRAT.statut` (une liste de phrases).
- `surveillance.py` : toutes les 60 s, relève le `/statut` de chaque site protégé et prévient les
  admins par BotPanel (`site_en_panne`, `site_retabli`). Une seule fois malgré les 2 processus
  gunicorn (verrou de fichier `surveillance.lock`). Coupée par `HUB_SURVEILLANCE=0`.
- Table `surveillance` (créée par le module).

Commun : oui (chaque site a son `/sante` et son `/statut`, voir `passerelle/charte/modeles/`).
