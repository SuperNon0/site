# Module « aiguillage »

Dit au petit nginx d'entrée (`passerelle/aiguillage/passerelle.conf.template`) où envoyer une demande qui porte un
jeton (`Authorization: Bearer …`).

## Pourquoi

Authentik (2026.8) cherche dans sa base **chaque** jeton « Bearer » qu'il voit passer, même sur une adresse ouverte où il
laissera tout passer, et il ne retient pas la réponse. Chaque battement d'agent, chaque question de Claude à un site
faisait donc travailler Authentik pour rien. Quand beaucoup de demandes arrivaient ensemble, **tous** les sites
attendaient (27/12/2026).

## Qui passe où

| Demande | Chemin |
|---|---|
| Une personne (navigateur, téléphone) | nginx → Authentik → site, comme avant |
| Un jeton vers le hub : agents, relais des sites, connecteur Claude | nginx → hub |
| Fichiers communs du hub (`/commun/`, `/static/`, `/kit/`, `/agent/`) | nginx → hub |
| Un jeton vers une **adresse ouverte** d'un site | nginx demande au hub, puis → site |
| Tout le reste, le moindre doute, ou le hub arrêté | nginx → Authentik, comme avant |

`/sante` reste derrière Authentik exprès : BotPanel s'en sert pour savoir si toute la Passerelle marche.

## Sécurité

- Une demande envoyée directement arrive toujours **sans identité** : nginx efface `X-Authentik-*` et `X-Passerelle-Cle`.
  Le site voit la même chose qu'avant sur une adresse ouverte, et vérifie son jeton lui-même.
- Seules les adresses ouvertes déjà réglées dans le hub (`chemins_publics`) comptent. Une adresse inhabituelle (`..`, `//`,
  `%`…) passe par Authentik.
- `GET /api/interne/aiguillage` (`Host` du site + `X-Adresse`) répond `204` et `X-Cible`, ou `403`. Elle n'est pas dans
  les adresses ouvertes du hub.
