# Module « Personnes » (panel 2.7)

Page `/panel/acces` : une carte par personne et les sites qu'elle peut ouvrir. Tout est écrit dans Authentik ; le hub ne
garde aucune liste de personnes. Ni groupes ni rôles à gérer (Noë, 17/12/2026) : un site est à « Moi seul » ou à « Moi et
ces personnes ».

- La page s'affiche sans attendre Authentik (24/12/2026) ; ses cartes viennent juste après de
  `GET /api/panel/acces/liste` (`{n, html}`).
- `GET /api/panel/acces` : les personnes et les sites, en données (création d'un site, onglet Accès d'une fiche ; lu
  seulement quand on en a besoin).
- `PUT /api/panel/acces/sites/<id>` `{personnes: [pk…]}` (vide = « Moi seul »), `PUT /api/panel/acces/personnes/<pk>`
  `{sites: [id…]}`. Le groupe Authentik de chaque site est créé et rempli par le hub.
- Les administrateurs se nomment dans Authentik. Droits du compte « hub » : `configurer.py`.

Commun : non (panel).
