# Module « Journal »

Qui a changé quoi, et quand. Chaque module écrit avec `db.journaliser(qui, quoi)` (500 lignes gardées).
Section Paramètres « Journal » (Administration, les 8 dernières lignes) et page `/admin/journal`
(les 200 dernières). Table `journal`. Commun : oui (même section dans chaque site, charte).

Menu : une seule entrée « Journal », avec trois onglets (Actions `/admin/journal`, Alertes `/panel/alertes`, Erreurs `/panel/erreurs`) dessinés par la macro `soeurs` de `_macros.html`.

Affichage (1/1/2027) : par jour, `presenter()` enlève le « a » du début, remplace l'adresse par « Toi », « Claude » ou « Le hub », et
range la phrase dans un genre (`GENRES`, lu dans ses mots) qui donne l'icône et le filtre `?genre=`. Les modules écrivent toujours
des phrases entières avec `journaliser`.
