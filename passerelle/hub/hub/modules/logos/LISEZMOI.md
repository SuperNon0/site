# Module « Logos »

Tous les logos sont dessinés pareil par le hub (Noë, 17/12/2026) : un carré de la **couleur d'accent**, un
**petit symbole foncé** posé dessus, et **une seule touche claire**. On ne demande jamais de logo : on choisit un
symbole (ou une lettre) et le hub fabrique toutes les images.

- Dessin : `hub/logos.py` (symboles en formes simples sur 100 × 100 → SVG et PNG). Le navigateur dessine
  l'aperçu avec les mêmes formes (`static/logos.js`) : à garder ensemble. Ajouter un symbole = une entrée dans
  `SYMBOLES` (et monter `DESSIN` si un symbole existant change).
- Choix : fiche du site (Sites → Modifier), assistant « Nouveau site », et Paramètres → **Logo du hub** (admin).
  Le gabarit commun est `templates/_logo.html` (`choix_logo`, à importer `with context`). Le symbole choisi règle
  aussi l'icône du menu du site (`icone`).
- Couleur : dans les pages, le logo est un SVG aux couleurs d'Encre (`--acc-d`, `--ink-d`) : il suit l'accent de
  celui qui regarde. Les PNG (applis installées) prennent l'accent de Noë : celui du dernier admin qui a réglé un
  logo ou son apparence sur le hub (`logo_hub.email`).
- Images, ouvertes sans connexion : `/marque/site-<id>-192|512|maskable|180.png` (passe par la route `/marque/`
  déjà ouverte dans Authentik). Le hub lui-même : `/marque/icone-*.png` (`marque.py`).
- Sites : `site.json` reçoit `icone` (`empreinte` + adresse de chaque fichier). Le kit (Python et Node) télécharge
  les images une fois, les garde dans son dossier de données et les sert à `/icone-192.png`, `/icone-512.png`,
  `/icone-maskable.png`, `/apple-touch-icon.png` et `/favicon.ico`. Sans agent ou hub injoignable : les icônes
  du site (`static/icones/`).
- La barre des sites montre le logo du hub (`marque.json` → `logo`, dans l'interface commune).

Limite : une fois un site ajouté à l'écran d'accueil d'un iPhone, Apple garde l'icône de ce moment-là. Pour la
nouvelle couleur, il faut l'enlever et le remettre.
