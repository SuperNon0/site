# Consoles

Entrer dans un conteneur en un appui, sans mot de passe et sans passer par Proxmox (comme `pct enter`) : `https://consoles.<domaine>`, depuis le hub
(Outils → Consoles, ou la fiche d'un site → Proxmox), l'appli « Mes sites » et Multi-outils.

## Installer

1. Dans le hub : Outils → Consoles → « Préparer la commande » (valable une heure, une seule fois).
2. La coller dans Proxmox → le nœud → Shell. Elle crée un conteneur « consoles » (1 cœur, 512 Mo, 4 Go) et ajoute au
   nœud une clé SSH qui peut seulement voir les conteneurs et entrer dedans. L'installeur l'essaie avant de continuer.
3. Ouvrir la page et ajouter une clé d'accès avec le code affiché. Noter les 8 codes de secours **hors de Vaultwarden**.
4. Ajouter une clé sur chaque appareil (Face ID sur le téléphone, Windows Hello sur le PC) : Paramètres → Ajouter.
   Ces clés sont à part de celles du hub : une clé ajoutée pour se connecter n'ouvre pas de console.
5. Dans BotPanel, créer la notification `console_ouverte` (exemple dans Paramètres → Notifications du hub).

- **Mettre à jour** (dans le conteneur consoles) : `systemctl start passerelle-consoles-maj`. Jamais depuis le hub.
- **Plus de clé ni de code** : sur le nœud, `pct exec <CT> -- /usr/local/bin/consoles-code` donne un nouveau code (le chemin
  complet : `pct exec` ne cherche pas dans `/usr/local/bin`).
- **La page renvoie à la bibliothèque d'Authentik** : il n'a pas encore pris la nouvelle adresse. S'il ne le fait pas en
  quelques minutes, le redémarrer depuis le nœud, détaché, car le Shell ouvert par `proxmox.<domaine>` passe par lui :
  `nohup pct exec <CT de la Passerelle> -- docker restart passerelle-server-1 >/root/authentik.log 2>&1 &`
- **Réinstaller** : `/panel/consoles?installer`, même chemin ; les clés d'accès sont gardées. Se déconnecter puis se
  reconnecter au hub ensuite (Authentik garde l'ancienne clé d'en-tête le temps d'une connexion).
- **Tout retirer** : supprimer le site dans le hub et le conteneur, puis, sur le nœud, la ligne
  `consoles-passerelle` de `/root/.ssh/authorized_keys` et `/usr/local/sbin/consoles-acces`.

## Ce qui protège

1. Seule l'IP de la Passerelle peut joindre le service.
2. Authentik connecte la personne ; le service vérifie `X-Passerelle-Cle` (une clé à lui seul) et l'e-mail.
3. La clé d'accès est redemandée à **chaque** ouverture et vérifiée **ici**, pas par le hub ni Authentik. Elle n'est
   valable que pour `consoles.<domaine>`, et la vérification de la personne (visage, doigt, code) est exigée.
4. La réponse donne un ticket à usage unique (60 s) pour **une** machine.
5. La page n'accepte aucun script venu d'ailleurs, n'est affichable que dans le hub, et n'a **ni agent ni interface
   commune** : le hub ne peut pas y faire tourner de code.
6. La clé SSH n'est acceptée que depuis ce conteneur, et ne lance que `acces-proxmox.sh` : « liste » et « entrer
   <numéro> ». Pas de commande libre, pas de tunnel, pas de Shell de Proxmox. Elle est créée dans le conteneur, n'en
   sort pas, et change à chaque installation. La clé du nœud est vérifiée à chaque connexion.
7. Coupure après 10 minutes sans rien taper ; 6 machines au plus ; alerte et journal à chaque ouverture (et dans le
   journal de Proxmox : `journalctl -t consoles`).

### Une coupure n'arrête pas la commande en cours

Autre appli, téléphone verrouillé, réseau perdu : la machine reste ouverte, et la reprendre (avec la clé d'accès)
réaffiche l'écran. Elle est quittée après 10 minutes sans rien afficher, ou une heure au plus sans personne devant.
« Fermer » (ou `exit`) déconnecte tout de suite. Redémarrer le service des consoles ferme tout.

### Les limites, à connaître

- **La Passerelle fait passer tout le trafic.** Quelqu'un qui la contrôlerait complètement (root, ou Authentik) ne
  pourrait pas ouvrir de console seul, mais pourrait piéger Noë à sa prochaine ouverture. Une faille du hub se
  corrige donc avant d'installer les consoles.
- **Aucun mot de passe après la clé d'accès** : qui prendrait la main sur le conteneur « consoles » entrerait dans tous
  les autres conteneurs. D'où un service à part, minuscule, que seule la Passerelle peut joindre.
- **Une clé d'accès rangée dans Vaultwarden** vaut ce que vaut Vaultwarden. Celle de l'appareil lui-même est plus sûre.
- Entre la Passerelle et ce conteneur, le trafic passe en HTTP sur le réseau local, comme pour les autres sites.
- Passerelle en panne = pas de consoles : Proxmox reste le secours.
- Seulement les conteneurs (LXC) du nœud où la commande est lancée, pas les machines virtuelles.

## Le code

`acces-proxmox.sh` (sur le nœud : les deux seules demandes possibles). `service/` : `app.py` (page, API, tuyau), `cles.py`
(WebAuthn, tickets, codes), `proxmox.py` (SSH, asyncssh), `sessions.py` (machines ouvertes, reprise), `reglages.py`
(config et état), `web/` (la page ; `xterm/` = xterm.js 6.0.0 et addon-fit 0.11.0, MIT, non modifiés à part la ligne
`sourceMappingURL`). Encre est lu dans `../hub/hub/static/encre/`, du même dépôt.

Tests (vrai service, faux nœud en SSH, vraies signatures) :
`pip install -r service/requirements.txt pytest pytest-asyncio && pytest tests`.
