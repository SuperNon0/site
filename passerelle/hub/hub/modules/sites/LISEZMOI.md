# Module « Sites »

Ajouter, modifier, supprimer un site ; le hub crée ce qu'il faut dans Authentik (application +
fournisseur proxy + en-tête secret `X-Passerelle-Cle`) avec `../../sites.py` (classe `Synchro`).

- Pages (admins) : `/admin/sites`, `/admin/sites/nouveau`, `/admin/sites/<id>`.
- API (admins, en-tête `X-Hub: 1`) : `POST /api/sites`, `PUT /api/sites/<id>`, `DELETE /api/sites/<id>`,
  `POST /api/sites/<id>/reparer` (remet le site dans Authentik), `POST /api/sites/tester` (le LXC répond ?).
- Table `sites`. JS `static/sites.js`. Raccourcis : chaque site visible dans la recherche rapide.

Propre au hub. Deviendra la fiche de site du panel (étape 2).
