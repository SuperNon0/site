# Module « maintenance » (panel 2.9)

- Interrupteur sur la carte et la fiche du site : `PUT /api/panel/sites/<id>/maintenance`
  `{"actif": true, "message": "…", "minutes": 60}` (0 = jusqu'à ce qu'on l'éteigne ; 7 jours au plus).
- Le site le reçoit dans son `site.json` (`maintenance`), et son kit affiche le bandeau à tout le monde
  (brique `bandeau` d'Encre ; kits à l'étape 3).
- Pendant la maintenance : la surveillance mesure toujours, mais n'envoie aucune alerte de panne ni
  « agent déconnecté » ; « Tout mettre à jour » saute le site.
- Fin automatique : `etat()` ne la compte plus dès l'heure passée, et une tâche (30 s) range la table.
