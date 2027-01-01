# Module « Demandes d'accès »

Inscription sur approbation (personne n'entre sans l'accord d'un admin) :

1. `GET/POST /demande` (public) : e-mail, prénom, nom, message. Anti-robots : champ piège, 2 s minimum,
   5 demandes par heure et par IP.
2. Le hub prévient les admins par BotPanel (notification `hub_demande`, boutons Accepter / Refuser).
3. `POST /api/botpanel/decision` (public, signé HMAC avec `BOTPANEL_WEBHOOK_SECRET`) : le clic dans Discord.
4. Accepter = invitation Authentik envoyée par e-mail (Brevo) ; la personne choisit son mot de passe.
5. `GET /demande/suivi/<jeton>` : la personne suit sa demande.

Une demande acceptée passe en « inscrite » quand le compte existe : vérifié chaque minute en arrière-plan, jamais en ouvrant la page.

Admins : page `/admin/demandes`, `POST /api/demandes/<id>/<accepter|refuser|renvoyer|oublier>`.
Table `demandes`. `en_attente()` donne la pastille du menu. Code métier : `logique.py`. Propre au hub.

## Les sites de la personne (1/1/2027)

Accepter ouvre la liste des sites à partager : `POST …/accepter {sites: [id]}`, gardés dans la colonne `sites`. `rafraichir_inscrites`
les ouvre (`acces.ajouter`) quand le compte existe, sans rien enlever. `sites` à NULL = pas encore choisis (acceptée depuis
Discord) : la page et l'accueil le demandent, `PUT /api/demandes/<id>/sites`. Régler ses sites dans Personnes ou dans la fiche
d'un site vaut choix (`deja_choisis`). Les sites ouverts à tous ne sont pas proposés.
