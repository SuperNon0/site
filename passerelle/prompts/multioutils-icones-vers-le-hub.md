# Prompt pour le projet Multi-outils : envoyer les icônes de l'atelier au hub

À coller dans le projet Claude de Multi-outils (dépôt `SuperNon0/MultiOutils`, partie logiciel PC `desktop-app/`).
Le hub doit être en 1.24.0 ou plus (module `logos`).

---

Le hub de la Passerelle dessine maintenant lui-même les logos de tous les sites, au même style (fond de la couleur
d'accent, symbole foncé par-dessus). Noë veut pouvoir choisir comme logo **les icônes qu'il a faites dans l'atelier
d'icônes de Multi-outils**. Le logiciel doit donc envoyer ses icônes au hub. Le hub ne garde que la **forme** de chaque
icône (une silhouette) : il remet lui-même ses couleurs.

## Ce qu'il faut faire (logiciel PC, `desktop-app/`)

0. **Un dossier « Hub » dans l'atelier** (demande de Noë) : seules les icônes rangées dans ce dossier partent sur
   le hub. Le logiciel crée lui-même ce dossier s'il n'existe pas (dossier normal de l'atelier, `IconFolder`, nom
   « Hub », reconnu par un identifiant fixe `hub`, pas par son nom). Une petite bulle « ? » sur ce dossier : « Les
   icônes rangées ici sont envoyées au hub et proposées comme logo de site (seulement leur forme). » Sortir une
   icône du dossier la retire du hub au prochain envoi. Le dossier ne peut pas être supprimé (on peut le vider).
1. **Quand envoyer** : au démarrage (une fois le module Icônes chargé), puis après chaque changement de la
   bibliothèque (`icons:saveDesigns`, `icons:removeDesigns`), en attendant 5 secondes sans nouveau changement.
   Seulement si l'agent du panel a écrit `site.json` (`%APPDATA%\MultiOutils\passerelle\site.json`, voir
   `main/passerelle/chemins.ts`) avec `hub` et `jeton` non vides. Sinon, ne rien faire.
2. **La silhouette de chaque icône** (dans le renderer, qui sait dessiner : `modules/icons/art.ts`) : dessiner
   chaque icône du dossier « Hub » avec `designSvg` sur une copie du dessin où `shape: 'none'`, `fg: '#ffffff'`, `bg: 'transparent'`,
   `bg2: ''`, `shadow: 'none'`, `badge: null`, `off: null`, sans texte, en gardant le symbole ou l'image, la
   taille (`scale`), le décalage et la rotation. Puis `svgToPng(svg, 256)`. Résultat attendu : un PNG 256 × 256,
   **blanc sur fond transparent** (seule la transparence compte pour le hub). Une icône sans symbole ni image est
   sautée.
3. **L'envoi** (dans le main, avec `net.fetch` ou la session du logiciel) :

   ```
   PUT {hub}/api/site/v1/logos
   Authorization: Bearer {jeton}
   Content-Type: application/json

   {"icones": [{"id": "…", "nom": "…", "png": "<base64 du PNG, sans « data:image/png;base64, »>"}]}
   ```

   - **Toute la liste du dossier « Hub » à chaque fois** : elle remplace celle du hub (une icône supprimée ou sortie
     du dossier disparaît aussi du hub ; dossier vide = liste vide envoyée).
   - `id` : l'`id` de l'icône, en minuscules, seulement `a-z 0-9 - _`, 40 caractères au plus, sans doublon
     (remplace les autres caractères par `-`).
   - `nom` : le nom de l'icône (60 caractères au plus).
   - 500 icônes au plus ; chaque PNG fait moins de 300 Ko.
   - Réponses : `200 {"ok": true, "icones": n}` ; `401` jeton refusé ; `403` ce n'est pas le logiciel ; `422`
     avec `message` (en français) qui dit quelle icône est refusée. En cas d'échec : une ligne dans `erreurs.jsonl`
     (voir comment les autres erreurs y sont écrites), pas de fenêtre, nouvel essai au prochain changement ou
     démarrage.
4. **Logos du lanceur** : `/api/lanceur/sites` donne maintenant comme `logo` l'image dessinée par le hub
   (`…/marque/site-<id>-192.png?v=<empreinte>`). Dans `main/passerelle/sites.ts` (`lireLogos`), garder le logo en
   cache **avec son adresse** et le reprendre quand l'adresse change (aujourd'hui, un logo gardé n'est jamais
   repris, donc un nouveau logo ou une nouvelle couleur d'accent n'arriverait jamais).
5. Une ligne dans la page d'aide du module Icônes (bulle « ? ») : « Range une icône dans le dossier Hub pour la
   proposer comme logo de site sur le hub (seulement sa forme). »
6. Tests (vitest) : le dossier « Hub » créé une seule fois et jamais supprimé, seules ses icônes envoyées, le nettoyage des `id`, la liste envoyée (format), le cache des logos du lanceur repris quand
   l'adresse change.
7. Version : nouvelle fonction → +0.1.0 dans `src/common/changelog.json` (entrée en tête, en français simple).

Ouvre une pull request, ne fusionne pas.
