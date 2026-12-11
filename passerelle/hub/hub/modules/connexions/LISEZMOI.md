# Module « Connexions »

Réglages du hub modifiables dans Paramètres (groupe « Ce site ») au lieu du `.env` : nom affiché,
Google, e-mails Brevo, BotPanel. Gardés dans la table `reglages` et **prioritaires sur le .env**,
relus à chaque requête (2 processus gunicorn). Ce qui concerne Authentik lui est renvoyé tout de suite.
Restent dans le `.env` : domaine, jeton du tunnel, compte administrateur.

- `POST /api/reglages` (admins, `X-Hub: 1`) : valide, enregistre, journalise.
- Sections « Connexions » et « Avancé ». Code : `../../reglages_hub.py` (aussi lu par `configurer.py`).
