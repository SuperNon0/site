# Vérification d'un site : la liste point par point

Quand Noë demande « vérifie le site X » (ou « vérifie le développement de X »),
Claude relit le code et le site en marche, point par point, et rend un tableau :

| N° | Point | Résultat | Où / ce qui manque |
|---|---|---|---|
| C1 | … | Conforme / À corriger / Sans objet | fichier:ligne, ce qu'il faut faire |

Puis la liste de ce qui est **à corriger**, du plus important au moins important.
Rien ne bloque sur GitHub : c'est une vérification, pas une barrière. Si Noë a
demandé lui-même un écart, il le dit, et le point passe en « Sans objet (choix de Noë) ».

**Faire évoluer la liste.** Noë ajoute ou retire souvent des points : modifier ce
fichier dans le dépôt SuperNon0/site (branche de travail, puis pull request).
Claude peut aussi proposer un point de lui-même quand il voit quelque chose à
surveiller pour l'avenir : il l'ajoute dans « Points ajoutés par Claude » avec la
date et la raison, et le signale à Noë. Un numéro n'est jamais réutilisé ; un
point retiré passe dans « Points retirés » avec la date.

Version de la liste : 1 (6 décembre 2026).

---

## A. Connexion et sécurité

- **A1** Aucune page de connexion ni mot de passe dans le site : Authentik connecte avant.
- **A2** Identité lue seulement par `passerelle_auth` (`utilisateur()`, `lireUtilisateur()`), jamais en lisant `X-Authentik-*` à la main.
- **A3** De faux en-têtes `X-Authentik-*` sans la bonne `X-Passerelle-Cle` sont refusés (tester : 401).
- **A4** Aucune liste d'admins dans le site : les rôles viennent des groupes Authentik.
- **A5** Aucune trace de Cloudflare Access ni de JWT Cloudflare.
- **A6** Les appels de machines passent par `SERVICE_JETONS` (Bearer) ; les webhooks vérifient leur signature.
- **A7** Les pages ouvertes à tous (chemins publics) ne lisent aucune identité et n'offrent aucune action d'admin.
- **A8** Les appels qui modifient (`POST`, `PUT`, `DELETE` sur `/api/…`) exigent l'en-tête `X-Site: 1` (sauf `/api/mcp` et les webhooks signés).

## B. Charte graphique (Encre)

- **B1** Le dossier `static/encre/` est identique à celui de `passerelle/hub/hub/static/encre/` (même version, jamais modifié dans le site).
- **B2** Ordre du `<head>` : script d'apparence, `polices.css`, `encre.css`, `site.css`, `encre.js` puis `commun.js` puis `site.js` (en `defer`).
- **B3** `<html lang="fr" data-accent-defaut="lavande" data-encre-partage="super-nono.cc">`.
- **B4** Aucune couleur écrite en dur hors des jetons d'`encre.css` (chercher `#`, `rgb(`, `hsl(` dans `site.css` et les gabarits).
- **B5** Aucun vert : ni accent menthe, ni thème vert, ni vert par défaut.
- **B6** Aucun effet verre : ni `backdrop-filter`, ni fond transparent sur barres, feuilles et messages, ni `verre.css`, ni `data-style`.
- **B7** Barre d'onglets flottante sur téléphone (3 ou 4 onglets + « Plus »), menu à gauche sur ordinateur, recherche Ctrl K.
- **B8** Aucun `alert(`, `confirm(` ni `prompt(` dans le code.
- **B9** Icônes au trait du sprite, aucun emoji dans l'interface.
- **B10** Zoom autorisé (pas de `maximum-scale` ni `user-scalable=no`), champs en 16 px.
- **B11** Rien ne défile sur le côté à 360 px de large ; lisible en clair et en sombre.
- **B12** Les mêmes noms de classes que le kit (`btn pri`, `carte`, `liste-r`, `reg-panneau`…), aucune brique refaite autrement.

## C. Page Paramètres

- **C1** Adresse `/parametres` (et `/reglages` redirige dessus).
- **C2** Mêmes groupes, dans cet ordre : Mon compte (Apparence, Mon compte, Ajouter à l'écran d'accueil), Ce site, Administration (Notifications, Claude (MCP), Mise à jour, Journal), Aide et à propos, Se déconnecter.
- **C3** Apparence : 5 couleurs (or, ambre, corail, rose, lavande) et 3 thèmes ; le choix est partagé avec le hub et les autres sites.
- **C4** Mon compte : nom, e-mail, groupes venus d'Authentik, lien « Mot de passe et Google », bouton « Se déconnecter » vers `/outpost.goauthentik.io/sign_out`.
- **C5** Ajouter à l'écran d'accueil : pas à pas iPhone/iPad Safari, Android Chrome (avec bouton « Installer »), ordinateur Chrome/Edge.
- **C6** Tout ce qui n'est pas un secret, un port ou un dossier se change dans Paramètres (jamais en ligne de commande) ; un réglage enregistré passe avant le `.env`.
- **C7** La zone sensible est en rouge, en bas, et demande une confirmation.
- **C8** Les sections Administration ne sont visibles et utilisables que par les admins (groupe Authentik).

## D. Appli sur l'écran d'accueil

- **D1** `/manifest.webmanifest` complet : name, short_name, start_url, scope, display standalone, theme_color, background_color.
- **D2** Icônes PNG 192 et 512, plus une 512 « maskable » avec marge, dans `/icones/`.
- **D3** `/apple-touch-icon.png` 180 × 180, sans transparence, lié dans le `<head>` ; un favicon.
- **D4** Un service worker minimal, réseau d'abord ; son numéro de version suit celle du site.
- **D5** Manifeste et icônes répondent sans connexion (tester sans cookie : 200, pas une page Authentik).

## E. Fonctions communes

- **E1** `/sante` répond « ok » sans connexion.
- **E2** `/statut` répond `{"ok": …, "problemes": […]}` (base, disque, erreurs) : le hub le relève et prévient par BotPanel.
- **E3** Notifications seulement par BotPanel (`notifier()`), jamais Discord en direct ; un essai marche depuis Paramètres.
- **E4** MCP sur `/api/mcp` avec le guichet OAuth du kit (un seul lien à coller dans Claude, « Se connecter » suffit) ; bouton « Déconnecter Claude ».
- **E5** Outils MCP : un seul outil commun `site` (etat, journal, verifier, mettre_a_jour) + les outils propres au site, descriptions courtes ; toute suppression ou mise à jour demande `confirm="OUI"`.
- **E6** Mise à jour : même système partout (`mettre-a-jour.sh`, `maj/agent.sh`, page Paramètres → Mise à jour), sauvegarde de la base avant, `.env` jamais touché.
- **E7** « Nouvelle version disponible » pour les admins, et « Recharger » pour une page ouverte pendant une mise à jour.
- **E8** Chaque CSS et JS porte `?v=<empreinte du contenu>` ; sans `?v=`, `Cache-Control: no-cache`.
- **E9** Logo et icônes dessinés à partir du nom du site (pastille avec la première lettre).

## F. Projet

- **F1** `.env.example` à jour ; seuls secrets, adresses, ports et dossiers y sont.
- **F2** `CLAUDE.md` du site reprend `CLAUDE-site-base.md`.
- **F3** Tout le texte visible en français simple.
- **F4** Données dans `data/`, sauvegardées ; aucune migration qui efface sans accord de Noë.
- **F5** `verifier-site.sh` passe sur la passerelle.

---

## Points ajoutés par Claude

*(date, numéro, raison)*

## Points retirés

*(date, numéro, raison)*
