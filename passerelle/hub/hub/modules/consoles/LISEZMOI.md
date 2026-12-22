# Module « consoles »

Le hub **n'ouvre aucune console**. Le service est à part : [`passerelle/consoles/`](../../../../consoles/LISEZMOI.md).

- `/panel/consoles` (Outils → Consoles) : renvoie à `https://consoles.<domaine>/` ; pas encore installé (ou
  `?installer`) : la page qui prépare la commande.
- `POST /api/consoles/preparer` (admin) : la commande, avec un code à usage unique (1 h). Seule la personne qui la
  prépare pourra ouvrir des consoles.
- `POST /api/consoles/installer` (ouvert, le code fait foi) : crée ou reprend le site « Consoles » dans Authentik
  (admins seulement, sans agent, sa propre clé d'en-tête) et rend la clé et le jeton au service.
- `POST /api/consoles/evenement` (ouvert, jeton) : alerte BotPanel `console_ouverte` et journal du hub.
- `adresse()`, `site()` : pour le bouton « Ouvrir la console » (fiche → Proxmox) et le lanceur Multi-outils.

Tests : `tests/test_consoles.py`.
