# Module « Paramètres »

La page `/parametres`, commune à tous les sites (charte, point 3). Elle n'a rien d'écrit en dur :
chaque module déclare ses sections dans son `CONTRAT` (`Section(id, titre, icone, groupe, gabarit, …)`)
et la page les range par groupe, dans l'ordre de la charte :

1. **Mon compte** : Apparence, Mon compte, Ajouter à l'écran d'accueil
2. **Ce site** : les réglages propres au site (au hub : Connexions, Avancé)
3. **Administration** (admins) : Notifications, Claude, Mes données, Mise à jour, Journal, Maintenance
4. **Version et nouveautés**, **Aide et à propos**, puis « Se déconnecter »

Le comportement (un panneau à la fois, `#section` dans l'adresse, retour, recherche, bouton
Installer) vient d'Encre (`Encre.parametres`, `data-encre-parametres`). L'ancienne adresse `/reglages`
redirige ici (le `#section` est gardé). Commun : oui.
