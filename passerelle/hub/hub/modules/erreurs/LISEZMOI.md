# Module « Erreurs » (panel 2.4)

Page `/panel/erreurs` : les dernières erreurs de tous les sites et du hub, regroupées (même message, même
adresse : une seule ligne avec le nombre, la première et la dernière fois). Filtre par site, « Marquer comme vu »,
« Tout marquer comme vu ».

**« Corriger avec Claude »** (24/12/2026) copie un message tout écrit, à coller dans le projet du site (`_texte_claude`) :
site, version, erreur, détail, et ce que le hub a noté dans la demi-heure d'avant (`_juste_avant` : ordres du panel, pannes,
autres erreurs, Journal). `SECRET` cache ce qui ressemble à un mot de passe, un jeton ou une clé.

- Relevé toutes les minutes : `GET /api/commun/erreurs` de chaque site branché (adresse locale + jeton du site),
  seulement les erreurs plus récentes que la dernière reçue (`erreurs_curseur`, envoyé en `?depuis=` : le kit 1.5.0 ne renvoie
  que celles-là).
- Une erreur déjà vue et plus revenue depuis 90 jours s'efface (`GARDEES_JOURS`).
- Plus de 20 erreurs en 10 minutes sur un site : alerte BotPanel `site_erreurs_en_boucle` (une par heure au plus).
- Les erreurs du hub lui-même (exceptions Flask) sont notées ici (site 0).
- Le journal du service d'un site se lit depuis sa fiche (onglet Journal, action de l'agent).

Commun : non (panel).

Menu : une seule entrée « Journal », avec trois onglets (Actions `/admin/journal`, Alertes `/panel/alertes`, Erreurs `/panel/erreurs`) dessinés par la macro `soeurs` de `_macros.html`.

`PHRASES` (1/1/2027) : les erreurs courantes dites en français simple dans la liste ; le message d'origine reste dans le détail et dans
« Corriger avec Claude ». Une erreur inconnue garde son message.
