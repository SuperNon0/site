# Consoles

Ouvrir la console d'un conteneur sans passer par Proxmox : `https://consoles.<domaine>`, depuis le hub
(Outils → Consoles, ou la fiche d'un site → Proxmox), l'appli « Mes sites » et Multi-outils.

## Installer

1. Dans le hub : Outils → Consoles → « Préparer la commande » (valable une heure, une seule fois).
2. La coller dans Proxmox → le nœud → Shell. Elle crée un conteneur « consoles » (1 cœur, 512 Mo, 4 Go) et un compte
   Proxmox `consoles@pve` qui peut seulement voir les conteneurs et ouvrir leur console.
3. Ouvrir la page et ajouter une clé d'accès avec le code affiché. Noter les 8 codes de secours **hors de Vaultwarden**.
4. Ajouter une clé sur chaque appareil (Face ID sur le téléphone, Windows Hello sur le PC) : Paramètres → Ajouter.
   Ces clés sont à part de celles du hub : une clé ajoutée pour se connecter n'ouvre pas de console.
5. Dans BotPanel, créer la notification `console_ouverte` (exemple dans Paramètres → Notifications du hub).

- **Mettre à jour** (dans le conteneur consoles) : `systemctl start passerelle-consoles-maj`. Jamais depuis le hub.
- **Plus de clé ni de code** : `consoles-code` dans le conteneur (`pct enter <CT>` sur Proxmox) donne un nouveau code.
- **Réinstaller** : `/panel/consoles?installer`, même chemin ; les clés d'accès sont gardées. Se déconnecter puis se
  reconnecter au hub ensuite (Authentik garde l'ancienne clé d'en-tête le temps d'une connexion).
- **Tout retirer** : supprimer le site dans le hub et le conteneur, puis `pveum user delete consoles@pve`.

## Ce qui protège

1. Seule l'IP de la Passerelle peut joindre le service.
2. Authentik connecte la personne ; le service vérifie `X-Passerelle-Cle` (une clé à lui seul) et l'e-mail.
3. La clé d'accès est redemandée à **chaque** ouverture et vérifiée **ici**, pas par le hub ni Authentik. Elle n'est
   valable que pour `consoles.<domaine>`, et la vérification de la personne (visage, doigt, code) est exigée.
4. La réponse donne un ticket à usage unique (60 s) pour **une** machine.
5. La page n'accepte aucun script venu d'ailleurs, n'est affichable que dans le hub, et n'a **ni agent ni interface
   commune** : le hub ne peut pas y faire tourner de code.
6. Fermeture après 10 minutes sans rien taper ; 6 consoles au plus ; alerte et journal à chaque ouverture.

### Les limites, à connaître

- **La Passerelle fait passer tout le trafic.** Quelqu'un qui la contrôlerait complètement (root, ou Authentik) ne
  pourrait pas ouvrir de console seul, mais pourrait piéger Noë à sa prochaine ouverture. Une faille du hub se
  corrige donc avant d'installer les consoles.
- **Le mot de passe de la machine** n'est demandé que si elle le demande dans Proxmox. Certains conteneurs (scripts
  communautaires) ouvrent leur console directement en root.
- **Fermer n'est pas se déconnecter** : Proxmox garde la session ouverte. Taper `exit` avant de fermer.
- Entre la Passerelle et ce conteneur, le trafic passe en HTTP sur le réseau local, comme pour les autres sites.
- Passerelle en panne = pas de consoles : Proxmox reste le secours.
- Seulement les conteneurs (LXC), pas les machines virtuelles.

## Le code

`service/` : `app.py` (page, API, tuyau), `cles.py` (WebAuthn, tickets, codes), `proxmox.py` (compte limité,
« termproxy »), `reglages.py` (config et état), `web/` (la page ; `xterm/` = xterm.js 6.0.0 et addon-fit 0.11.0, MIT, non modifiés
à part la ligne `sourceMappingURL`). Encre est lu dans `../hub/hub/static/encre/`, du même dépôt.

Un compte avec mot de passe et pas un jeton d'API : Proxmox refusait les jetons pour les consoles
([bug 6079](https://bugzilla.proxmox.com/show_bug.cgi?id=6079)).

Tests (vrai service, faux Proxmox, vraies signatures) :
`pip install -r service/requirements.txt pytest pytest-asyncio && pytest tests`.
