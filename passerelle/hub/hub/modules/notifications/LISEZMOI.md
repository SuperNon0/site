# Module « Notifications »

Toutes les notifications passent par BotPanel (`../../botpanel.py`, `POST {BOTPANEL_URL}/api/notify`),
jamais par Discord en direct, et sont pour Noë seul (pas de choix par personne).

Section Paramètres « Notifications » (Administration) : état de BotPanel, notifications utilisées
(`fiches()` ; `passerelle_en_panne` et `passerelle_retablie` sont envoyées par BotPanel lui-même), bouton « Envoyer un essai »
« Copier pour BotPanel » (JSON complet ; le forum, le post et la couleur viennent de `RANGEMENT`)
(`POST /api/notifications/essai {slug}`, variables `site` et `qui`). Commun : oui.
