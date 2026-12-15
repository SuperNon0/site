# Module « Notifications »

Toutes les notifications passent par BotPanel (`../../botpanel.py`, `POST {BOTPANEL_URL}/api/notify`),
jamais par Discord en direct, et sont pour Noë seul (pas de choix par personne).

Section Paramètres « Notifications » (Administration) : état de BotPanel, notifications utilisées
(`hub_demande`, `site_en_panne`, `site_retabli`), bouton « Envoyer un essai »
(`POST /api/notifications/essai {slug}`, variables `site` et `qui`). Commun : oui.
