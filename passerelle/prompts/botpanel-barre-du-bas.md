# BotPanel : ne plus redéfinir l'interface commune (barre du bas, flou)

À coller dans le projet BotPanel (dépôt SuperNon0/botpanel). Petite correction : travaille sur une branche
`barre-du-bas` partie de `main`, ouvre une pull request en brouillon, ne fusionne pas toi-même.

## La règle (Noë y tient : c'est la dernière fois qu'on corrige ça site par site)

**Une modification faite sur le hub doit changer tous les sites, sans prompt par site.** Le style commun (thème
Encre, servi par `/commun/v1/commun.css`) est la base de chaque page. Un site **ne redéfinit jamais** un élément
commun :
- ni ses classes : `.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`, `.feuille`, `.voile`, `.toasts`,
  `.toast`, `.q` (et les autres briques d'Encre : `.btn`, `.carte`, `.liste-r`…) ;
- ni ses jetons : `--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`, `--danger`,
  `--warn`, `--glass`, `--tab-h`, `--tt`, les polices… ;
- ni le flou : le seul flou de toute la charte est celui de la barre du bas, réglé par Encre. Aucun
  `backdrop-filter` dans BotPanel.

Ce que BotPanel ajoute se fait **par-dessus** : ses propres composants avec ses propres classes (préfixe `bp-`,
`gf-`… comme aujourd'hui), écrits avec les jetons d'Encre. S'il faut une variante d'un élément commun, on pose
une classe à soi sur l'élément (`.feuille.bp-aide`), jamais une règle sur la classe commune seule. Si une chose
manque dans Encre, on le dit à Noë : elle sera ajoutée au hub, pour tous les sites.

La Passerelle le vérifie maintenant toute seule : Sites → Vérification, point **B17 « Éléments communs pas
redéfinis »**. Aujourd'hui, il trouve dans BotPanel : `.tabbar`, `.tab`, `.pages` et un flou maison.

## À faire

1. Dans `app/web/static/css/botpanel.css`, **retire tout le bloc** `@media (max-width: 999px) { … }` de la barre
   d'onglets (commentaire « Barre d'onglets (téléphone, tablette) : collée au bas de l'écran… Surcharge du kit
   encre ») : les règles `.tabbar`, `.tabbar .tab`, `body.overlay-ouvert .tabbar, body.mode-sel .tabbar` **et**
   `.pages`. Encre place déjà la barre et laisse déjà la place en bas des pages.
2. `.savebar` : retire son `backdrop-filter` (et `-webkit-backdrop-filter`) ; garde un fond plein (`var(--pop)`).
3. Cherche dans tout `botpanel.css`, les `<style>` des gabarits et les `style="…"` : aucune règle sur une classe
   commune seule, aucun jeton d'Encre redéfini, aucun `backdrop-filter`. Retire ce qui reste. Les alias de
   `:root` (`--accent2`, `--border`…) peuvent rester : ce sont des noms à BotPanel qui renvoient vers Encre.
4. Ajoute la règle ci-dessus dans le `CLAUDE.md` de BotPanel (section style), pour qu'elle ne soit plus oubliée.
5. Monte la version : `nouveautes.json` en 2.0.2 (« La barre du bas et le style viennent entièrement de la
   Passerelle : une modification sur le hub change aussi BotPanel »), `VERSION` si le dépôt en a un, et le `?v=`
   de `botpanel.css` dans `_tete.html` pour que le téléphone prenne le nouveau fichier.
6. Vérifie sur un écran de téléphone (390 px de large), en sombre et en clair : la barre flotte au-dessus du bas,
   le contenu passe derrière en flou, la dernière ligne d'une page reste visible. Mets une capture dans la pull
   request.

## Pour Noë, après

1. Mettre le hub à jour (version 1.8.5 ou plus).
2. Regarder la capture de la pull request. Si elle te plaît, dire « fusionne » dans le projet BotPanel.
3. Dans la Passerelle, Sites → BotPanel → « Mettre à jour », puis recharger la page sur le téléphone.
4. Sites → Vérification → BotPanel : le point B17 doit être coché.
