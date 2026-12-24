# Module « barre » (choix de Noë du 24/12/2026)

« Ma barre du bas » : chaque personne choisit et range les 4 pages de la barre du téléphone. Le reste va dans « Plus ».
Sur le hub ET sur chaque site, sans rien changer dans les sites.

- **Dessin** : un seul, `Commun.choixBarre` (`commun/v1/rendu.js`). Toucher une page l'ajoute à la suite, la toucher
  encore l'enlève ; « Remettre la barre d'origine » envoie une liste vide.
- **Hub** (site 0) : `onglets(nav, v)` donne la barre à `templates/_base.html` (rien à redessiner dans le navigateur).
  Une page disparue ou devenue interdite est sautée ; rien de valable = la barre d'origine. `PUT /api/barre {pages, t}`.
- **Sites** : la section « Ma barre du bas » apparaît dans leurs Paramètres dès qu'ils ont plus de 4 pages
  (`kit.menu`). Le choix est gardé sur l'appareil (`cm-barre-choix`, affiché sans attendre) et sur le compte, par le
  relais d'apparence qui existe déjà : `GET /api/site/v1/apparence` rend aussi `barre`, `PUT` accepte `{barre: {pages, t}}`.
  Le hub sait quel site parle par son jeton. Le plus récent (`t`) gagne.
- Une page est reconnue par sa `page` (sinon son adresse) : ne pas renommer la `page` d'un menu sans raison.
- Dans l'appli « Mes sites », la barre garde « Mes sites » en premier : les 3 premières pages choisies suivent.

Tests : `tests/test_choix_du_24.py`.
