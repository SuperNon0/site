# Module « Accueil »

`GET /` : les sites que la personne peut ouvrir (accès « membres », ou réservé à ses groupes ;
les admins voient tout), rangés par catégorie, avec un filtre. Propre au hub.

Pour Noë (admins), en haut, **une phrase** (`etat_general`, 24/12/2026) : « Tout va bien, 15 sites en ligne », ou ce qui ne
va pas, du plus grave au moins grave (panne, disque du serveur, site lent). La toucher ouvre la page qui l'explique. Si la
surveillance ne tourne plus depuis 10 minutes, la phrase le dit : jamais « tout va bien » sans preuve. Les sites en
maintenance ne comptent pas comme en panne. Dans le même bloc, une ligne chacun (1/1/2027) : demandes en attente, personnes dont les
sites sont à choisir, mises à jour prêtes.

**Préférés et derniers ouverts** (24/12/2026), pour chaque personne, table `accueil_sites` :
`PUT /api/accueil/preferes {ids}` (12 au plus, dans l'ordre) et `POST /api/accueil/ouvert {id}` (4 montrés, sans ceux qui sont
déjà préférés). Un site qu'on ne peut plus ouvrir disparaît tout seul des deux.
