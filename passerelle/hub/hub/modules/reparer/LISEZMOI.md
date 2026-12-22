# Module « Réparer »

Paramètres → Réparer : la place sur le disque de la Passerelle, ce qui la prend, et le ménage sans console. Né de la
panne du 21/12/2026 (disque plein, erreur 502). Condition de Noë : **il fait les bonnes choses et ne casse rien**.

- `GET /api/reparer` (état), `POST /api/reparer/regarder` (mesure seulement), `POST /api/reparer/lancer`
  `{"apercu": id, "actions": [...]}` (admins). Le hub refuse sans mesure récente (15 min), pour une ligne que la mesure
  n'a pas trouvée, ou pendant une mise à jour ; une mise à jour est refusée pendant le ménage.
- Claude aussi (connecteur du hub, outil `sites`, actions `disque` puis `reparer`) : même fonction `lancer()`, mêmes refus.
- Le hub n'a aucun droit sur Docker : il dépose `data/hub/reparer/demande` ; systemd (`passerelle-reparer.path`, posé par
  `maj/installer-menage.sh`) lance `maj/reparer.py` en root, qui répond dans `apercu.json` et `etat.json`.

## Les quatre actions (liste fermée)

| id | Ce qui part | Ce qui protège |
|---|---|---|
| `images` | images Docker sans conteneur | refusé si un service n'a pas son conteneur |
| `cache` | cache de construction de plus de 72 h | le récent reste |
| `systeme` | paquets apt déjà installés, journal du système au-delà de 100 Mo | commandes d'apt et de journalctl |
| `base` | tâches finies > 3 j, événements > 30 j d'Authentik, puis la place est rendue | sauvegarde vérifiée avant ; place libre vérifiée ; tout ou rien |

Après chaque action, le script regarde que les conteneurs tournent encore ; un nouveau problème arrête la suite.

**Jamais ici** : volumes Docker, sauvegardes, données du hub, redémarrage. Ni les journaux des conteneurs : vidé à la
main, un journal sans limite bloque ensuite `docker logs --tail` (essayé). Une nouvelle action = l'ajouter dans
`maj/reparer.py` (mesurer + faire) **et** dans `ACTIONS` ici, avec son explication, après l'avoir essayée en vrai.

Commun : non (la Passerelle seulement). Tests : `tests/test_reparer.py`.
