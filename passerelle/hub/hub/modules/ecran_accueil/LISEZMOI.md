# Module « Écran d'accueil »

Installer le site comme une appli (règle PWA du projet).

- `GET /manifest.webmanifest` : manifeste complet (name, short_name, start_url, scope, display standalone,
  couleurs, icônes 192, 512 et 512 « maskable »).
- `GET /marque/<fichier>.png` : logo et icônes dessinés depuis le nom du hub (`marque.py`).
- `GET /apple-touch-icon.png`, `/favicon.ico` : icône 180×180 sans transparence, à la racine.
- `GET /sw.js` : service worker minimal.
- Section Paramètres « Ajouter à l'écran d'accueil » (groupe Mon compte) : bouton Installer
  (`Encre.parametres.installation`) et pas à pas iPhone, Android, ordinateur.

Toutes ces adresses sont ouvertes sans connexion (chemins publics d'Authentik), sinon l'icône
personnalisée n'apparaît pas à l'installation. Commun : oui.
