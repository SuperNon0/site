# Module « Statut »

- `GET /sante` : `{"ok": true}` tant que le hub tourne (sonde Docker).
- `GET /statut` : état détaillé, même format que le `/statut` des sites (charte) :
  `ok`, `site`, `fichiers`, `depuis_s`, `disque_libre_pct`, `problemes`. Répond 503 s'il y a un problème.
  Chaque module peut ajouter ses problèmes avec `CONTRAT.statut` (une liste de phrases).
- `surveillance.py` : toutes les 60 s, relève le `/statut` de chaque site protégé, note la mesure
  (module `disponibilite`) et prévient par BotPanel (`site_en_panne`, `site_retabli`, gardées dans le module
  `alertes`). Pas d'alerte pendant une maintenance (elle part si la panne dure après). Une seule fois malgré les 2 processus
  gunicorn (verrou de fichier `surveillance.lock`). Coupée par `HUB_SURVEILLANCE=0`.
- Tous les sites sont relevés **en même temps** (`outils.en_parallele`, 25 s au plus) : un site muet ne retarde pas les autres.
- `rafraichir(app)` : la page Sites est regardée → relevé rapide en arrière-plan (au plus toutes les 20 s, 4 s par site). Il ne
  remet à jour que les sites qui vont bien ; il ne décide jamais d'une panne et n'envoie aucune alerte.
- Une panne est annoncée après la durée choisie dans « Mes alertes » (2 minutes sans réglage). `_lenteurs` suit les sites lents :
  une alerte `site_lent` par épisode ; 3 sites lents ensemble = une seule alerte, « Le serveur ». (24/12/2026)
- Table `surveillance` (créée par le module).

Commun : oui (chaque site a son `/sante` et son `/statut`, voir `passerelle/charte/modeles/`).
