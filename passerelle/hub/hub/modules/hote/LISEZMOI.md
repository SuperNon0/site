# Module « Hôte d'essai »

`https://<domaine>/hote-essai` (admins seulement, hors des menus ; Ctrl K → « Hôte d'essai »).

Une page qui **joue l'hôte** du mode intégré, comme le fera le logiciel MultiOutils : elle ouvre un site dans un
cadre avec `?passerelle_integre=essai`, le site cache sa barre et envoie ses menus, que la page dessine dans **sa**
barre à gauche. À droite, tous les messages échangés (← du site, → vers le site), avec l'heure de Paris.

Ce qu'on peut y essayer : les menus et le lien allumé (`menus`), le titre (`titre`), un clic sur un menu (`aller`),
Page précédente (`retour`), Ctrl K dans le site (`touche` → la recherche de l'hôte, qui propose « Chercher « … » »
dans le site → `chercher`), Ctrl , (Paramètres du site).

`?site=<adresse>` ouvre directement un site. « Autre adresse… » ouvre n'importe quelle adresse du domaine (un site
ailleurs refuse le cadre). Le contrat lui-même est dans `modules/commun/LISEZMOI.md` (« Mode intégré »).

Fichiers : `__init__.py` (la page), `gabarits/hote/page.html`, `static/hote.js`, `static/hote.css`.
