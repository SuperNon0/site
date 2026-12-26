# Prompt pour le projet Multi-outils : l'IA passe par le hub

À coller dans le projet Claude de Multi-outils (dépôt `SuperNon0/MultiOutils`, partie logiciel PC `desktop-app/`).
Le hub doit être en 1.39.0 ou plus, avec sa clé réglée (Paramètres → Intelligence artificielle → « Essayer »).

---

Noë a décidé le 26/12/2026 que le hub de la Passerelle reçoit les demandes d'IA de tous ses outils : une seule clé
Anthropic, un seul plafond, la dépense visible au même endroit. Le logiciel doit donc pouvoir demander au hub au lieu
d'utiliser sa propre clé. Modèle utilisé par le hub : Claude Haiku 5.5, choisi par le hub.

## Ce qu'il faut faire (logiciel PC, `desktop-app/`)

1. **Un choix de plus, « Par le hub »**, à côté d'Anthropic, OpenAI et Gemini (`main/modules/ai/providers.ts`,
   `AiProviderId`). Pas de clé ni de modèle à choisir dans ce cas. Il devient le choix de départ quand `site.json` donne
   `hub` et `jeton` (réutilise `lireAccesHub` de `main/passerelle/logos.ts`) **et** qu'aucune clé n'est déjà enregistrée.
   Si Noë a déjà une clé, ne change pas son choix tout seul : il le fera dans les Paramètres.
2. **La demande** (dans le main, jamais dans la fenêtre) :

   ```
   POST {hub}/api/site/v1/ia
   Authorization: Bearer {jeton}
   Content-Type: application/json

   {"consigne": "…", "texte": "…",
    "images": [{"type": "image/png", "donnees": "<base64, sans « data:… »>"}],
    "schema": {…}, "usage": "traduire une capture"}
   ```

   - `consigne` : ce qu'on demande à Claude (l'ancien `system`). `texte` et/ou `images` : au moins l'un des deux.
   - `schema` (facultatif) : un schéma JSON ; la réponse arrive alors rangée dans `donnees`. Pour la traduction, reprends
     `TRANSLATION_SCHEMA` de `provider.ts`.
   - `usage` : deux ou trois mots, sans rien de privé (gardé par le hub pour le suivi).
   - Limites : 5 images, 3,7 Mo chacune (la limite actuelle de `prepareImage` convient), 100 000 caractères,
     20 demandes par minute. Attente maximale : 100 secondes.
3. **La réponse** : `{"ok": true, "texte": "…", "donnees": {…} ou null}` ; sinon `{"ok": false, "raison": "…", "message": "…"}`.
   `message` est en français simple : montre-le tel quel. Raisons : `non_reglee`, `plafond`, `credit`, `cle`,
   `occupee` (réessayer plus tard), `demande`, `refus`, `incomplete`, `erreur`. Un `401` veut dire jeton refusé. Hub
   injoignable : « Le hub ne répond pas. »
4. **Jamais de bascule cachée** : si le hub refuse, ne passe pas tout seul sur la clé du logiciel (le plafond ne
   servirait plus à rien). Montre le message ; Noë peut choisir un autre fournisseur dans les Paramètres.
5. **Où** : la traduction de captures (`ai:translate`) et le texte des autres modules (`ai:text`, `textCall`), donc aussi
   le rangement du Bureau. Vérifie s'il y a d'autres appels directs à un fournisseur (création de sons) et fais pareil si
   c'est du texte ou de la lecture d'image. Le hub ne sait pas créer d'image ni de son : laisse ces cas comme ils sont.
6. **La dépense** : pour « Par le hub », n'affiche pas de prix dans le logiciel ; mets un lien vers
   `{hub}/parametres#ia`. Garde le suivi des autres fournisseurs.
7. **Écran** : toute explication dans une bulle « ? ». Texte proposé : « Le hub pose la question à Claude avec sa clé.
   La dépense et le plafond sont dans les Paramètres du hub. »
8. Tests (vitest) : le corps envoyé (avec et sans image), chaque refus montré avec son message, hub injoignable, jamais de
   jeton dans les journaux ni dans la fenêtre, le choix de départ avec et sans clé existante.
9. Version : nouvelle fonction → +0.1.0 dans `src/common/changelog.json` (entrée en tête, en français simple).

Ouvre une pull request, ne fusionne pas.
