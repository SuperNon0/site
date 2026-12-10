# BotPanel : s'afficher avec le style, même sans agent

À coller dans le projet BotPanel (dépôt SuperNon0/botpanel), **sur la branche `panel-passerelle`**
(celle de « BotPanel rejoint le panel »). Pousse sur cette branche, pas sur `main`.

## Le problème

Depuis le passage au panel, BotPanel prend son style (thème Encre, Paramètres, fenêtres, icônes) dans
l'**interface commune** servie par le kit sous `/commun/v1/…`. Jusqu'ici, cette interface ne venait que de la
copie faite par l'**agent du panel**. Si l'agent n'est pas encore installé dans le LXC, `/commun/v1/commun.css`
et `commun.js` répondent 503, et la page s'affiche toute blanche.

## Ce qui change (déjà fait dans le kit, tu n'as qu'à le recopier)

Le kit Python sait maintenant se débrouiller sans agent :

1. il sert d'abord la copie de l'agent quand elle existe ;
2. sinon, il prend **lui-même** l'interface commune sur le hub (`https://super-nono.cc/commun/v1/`, ouverte
   sans connexion). Il vérifie chaque fichier avec le manifeste (SHA-256), puis garde la copie dans
   `PASSERELLE_DONNEES/commun-secours/v1/`. Il revérifie toutes les 6 h, ou toutes les minutes tant qu'il n'a
   aucune copie ;
3. dès que l'agent est installé, c'est la copie de l'agent qui prend le relais.

L'adresse du hub est lue dans `PASSERELLE_HUB_URL`, sinon déduite de `PASSERELLE_URL_SITE`
(`https://botpanel.super-nono.cc` → `https://super-nono.cc`). Elle n'est jamais lue dans l'en-tête `Host`.

## À faire

1. **Recopie le kit**, tel quel, sans rien modifier :

   ```bash
   cd app/passerelle_kit
   for f in passerelle_kit.py passerelle_auth.py LISEZMOI.md cas.json; do curl -fsSLO https://super-nono.cc/kit/python/$f; done
   ```

   Si l'adresse ne répond pas, demande les fichiers à Noë. Ils sont dans le dépôt SuperNon0/site, branche
   `claude/project-thread-8luml2`, dossier `passerelle/kits/` (`python/passerelle_kit.py`,
   `python/LISEZMOI.md`, `cas.json`) et `passerelle/hub/hub/static/kit/passerelle_auth.py`.

   **Vérifie que c'est la bonne version** : `grep -c "commun-secours" app/passerelle_kit/passerelle_kit.py`
   doit donner au moins 1.

2. **`.env.example`** : garde `PASSERELLE_URL_SITE=https://botpanel.super-nono.cc` (il y est déjà), et ajoute
   juste en dessous, en commentaire :

   ```
   # Adresse du hub, pour prendre le style quand l'agent du panel n'est pas installé.
   # Vide = déduite de PASSERELLE_URL_SITE (https://super-nono.cc).
   # PASSERELLE_HUB_URL=
   ```

3. **Le dossier des données** : la copie de secours va dans `PASSERELLE_DONNEES` (ou le dossier de données du
   kit, `./data`). Vérifie que le service `botpanel` peut y écrire. Ajoute `data/commun-secours/` au
   `.gitignore` s'il n'est pas déjà couvert par `data/`.

4. **Ne garde aucune copie maison** du style : pas de `encre.css` ni de `design-encre/` remis dans le dépôt. Le
   style vient toujours de `/commun/v1/`, par l'agent ou par le hub.

5. **Teste** :
   - les tests de BotPanel passent (`pytest`) ;
   - en local, sans `site.json` ni agent, avec `PASSERELLE_HUB_URL=https://super-nono.cc` : `GET /commun/v1/commun.css`
     répond 200 et `data/commun-secours/v1/manifeste.json` existe. Si ta machine ne joint pas super-nono.cc,
     dis-le simplement à Noë, sans contourner.

6. **`nouveautes.json`** : ajoute une ligne simple, du genre « BotPanel s'affiche avec son style même avant
   l'installation de l'agent du panel ».

7. Pousse sur `panel-passerelle`, et dis à Noë en deux phrases ce qui a changé.

## Pour Noë, après

1. Mets à jour BotPanel sur la branche `panel-passerelle`, comme d'habitude.
2. Vérifie que le `.env` du LXC contient bien `PASSERELLE_URL_SITE=https://botpanel.super-nono.cc`.
3. Recharge la page : le style revient. Au tout premier affichage, ça peut prendre quelques secondes, le temps
   de prendre le style sur le hub.
4. Plus tard, quand tu installes l'agent (Sites → BotPanel → « Brancher l'agent »), il prend le relais tout seul.
