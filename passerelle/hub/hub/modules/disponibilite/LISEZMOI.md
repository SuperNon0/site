# Module « disponibilite » (panel 3.2)

- La surveillance (`statut/surveillance.py`, toutes les 60 s) note chaque relevé : `noter(site, ok, ms, maintenance)`,
  et chaque panne (`debut_panne`, `fin_panne`).
- `stats(site)` : % sur 24 h, 7 j et 30 j (les minutes en maintenance ne comptent pas), temps de réponse moyen sur 24 h,
  pannes des 30 derniers jours, une barre par jour.
- `svg(barres)` : le graphique de la fiche (lavande = en ligne, corail = panne, jamais de vert).
- `GET /api/panel/sites/<id>/reponse?p=24h|30j` : la courbe du temps de réponse de la fiche (`reponse`).
- `habituel(site)` : la médiane des heures des 7 derniers jours (au moins 24 heures de mesures). `lenteur(site, facteur)` :
  médiane des 10 dernières minutes, `facteur` fois plus lente ET 300 ms de plus (3 fois 8 ms, ça ne se voit pas). (24/12/2026)
- Une tâche par heure regroupe les mesures de plus de 2 jours par heure et efface ce qui a plus de 30 jours.

Tests : `tests/test_panel.py` (données aux pannes connues → chiffres justes).
