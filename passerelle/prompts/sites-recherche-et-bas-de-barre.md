# Prompt : recherche commune (Ctrl K) et bas de barre commun, pour chaque site du panel

À lancer **après** que Noë a dit « fusionne » pour la branche du lanceur MultiOutils (hub 1.15.0 et plus), dans le
projet Claude de chaque site déjà sur le panel : **BotPanel**, **Ciné**, puis les suivants (MultiOutils site,
RecipeLog, FuelLog, Jeux quand ils y passent ; ceux-là l'auront directement par leur prompt « rejoint le panel »).
Remplace la ligne entre crochets.

```text
Mets ce site à jour avec la charte commune du 15/12/2026 : recherche commune (Ctrl K) et bas de barre commun.
Site : [nom du site]. Langage : [Python ou Node].

RÉFÉRENCES, dans le dépôt GitHub SuperNon0/site, branche main (lis-les avant de coder) :
- passerelle/charte/CHARTE.md, parties 3, 22 et 23 ;
- passerelle/charte/VERIFICATION.md, points E15, E16, E17, G1, G2, G3 ;
- passerelle/site-essai/python/app.py et templates/_base.html (ou site-essai/node/app.ts) : l'exemple complet ;
- passerelle/kits/LISEZMOI.md, partie « Recherche commune ».

1. Recopie le kit du jour sans le modifier (mêmes fichiers et même dossier qu'avant), depuis
   https://super-nono.cc/kit/python/ (ou /kit/node/). Vérifie : le fichier du kit contient « def recherche » (Python)
   ou « recherche(f: » (Node).

2. Recherche commune. Dis au kit ce que le site sait chercher, en quelques lignes :
   Python : @kit.recherche puis def chercher(texte): return [{"titre": …, "sous_titre": …, "adresse": "/…"}]
   Node   : kit.recherche((texte, req) => [{ titre, sous_titre, adresse: "/…" }])
   Au plus 10 résultats ; adresse = une page du site qui montre la chose trouvée ; « image » facultative (adresse
   du site ou https://). La recherche voit seulement ce que la personne connectée peut voir (kit.utilisateur()).
   Pour ce site, cherche dans : [Ciné : les titres de la bibliothèque (films et séries) ; BotPanel : les
   notifications, commandes et surveillances par leur nom ; autre site : ses fiches principales].
   Rien d'autre à faire : Ctrl K, la boîte de recherche et le lanceur MultiOutils l'utilisent tout seuls.

3. Bas de barre commun. Dans le menu de gauche (.side), mets à la fin, après la liste des pages :
   <div class="side-foot" data-commun-pied></div>
   L'interface commune y dessine la personne, Paramètres, Aide, Se déconnecter. Retire alors « Paramètres » de la
   liste des pages du menu de gauche (il reste dans la barre du bas du téléphone) et retire tout ancien pied de menu
   fait par le site (compte, bouton de déconnexion…). Ne redéfinis aucune classe commune (règle B17).

4. Mots : passe le site au lexique de la charte 23 (Paramètres, jamais Réglages ; Se déconnecter ; Quoi de neuf ;
   Journal d'erreurs ; Aide…). Les réglages propres au site restent dans sa section, qui porte maintenant son nom.

5. Touches : ne prends aucune des touches communes (Ctrl K, Ctrl ,, Ctrl S, Échap) pour autre chose.

6. Version : +0.1.0 dans nouveautes.json (une entrée en tête, en français simple), la VERSION de sw.js suit.

7. Vérifie : Ctrl K trouve une vraie chose du site ; GET /api/commun/chercher?q=… répond {ok, resultats} ;
   Ctrl , ouvre les Paramètres ; le bas de barre montre la personne, Paramètres, Aide, Se déconnecter ; rien en
   double dans le menu. Puis, sur le hub : Sites → la fiche du site → Vérification : E15 et G2 doivent être verts.
   Pull request avec deux captures (menu de gauche, Ctrl K avec un résultat) ; ne fusionne pas toi-même.
```
