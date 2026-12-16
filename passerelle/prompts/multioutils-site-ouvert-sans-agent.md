# MultiOutils : le site reste ouvert, même sans agent (une seule fois)

À coller dans le projet **MultiOutils** (dépôt SuperNon0/MultiOutils, branche `panel-passerelle`), après la mise à
jour du hub en **1.18.2** ou plus.

---

Le hub de la Passerelle a changé une règle le 16/12/2026 (décision de Noë) : **un site reste toujours ouvert**, même
quand son agent n'est pas branché, qu'il est révoqué, ou que `site.json` est illisible. Le kit 1.1.1 repasse alors
sur `PASSERELLE_CLE` au lieu de refuser tout le monde. Fais ces trois choses, rien d'autre :

1. **Kit 1.1.1.** Dans `server/`, remplace `passerelle-kit.ts` et `passerelle-auth.ts` par ceux du hub (même dossier
   qu'aujourd'hui) :
   ```bash
   for f in passerelle-kit.ts passerelle-auth.ts; do curl -fsSLO https://super-nono.cc/kit/node/$f; done
   grep -n "VERSION_KIT" passerelle-kit.ts    # doit dire 1.1.1 ou plus
   ```
   Sinon : dépôt SuperNon0/site, `main`, `passerelle/kits/node/passerelle-kit.ts` et
   `passerelle/hub/hub/static/kit/passerelle-auth.ts`. Ne modifie jamais les fichiers du kit.

2. **Script `server/scripts/passer-au-panel.sh`.** Retire la phrase « En attendant l'agent, les pages du site peuvent
   refuser l'entrée : c'est normal… » : ce n'est plus vrai, et ce n'était pas normal. Ajoute une vérification :
   si le `.env` n'a pas de ligne `PASSERELLE_CLE=` non vide, le script s'arrête avant de toucher à quoi que ce soit
   et dit en une phrase qu'il faut la clé commune (page `https://super-nono.cc/admin/brancher` du hub, « La clé de la passerelle » → Copier).

3. **Version** : `nouveautes.json`, nouvelle entrée en tête (+0.0.1, « Le site reste ouvert, même sans agent »),
   `package.json` et la `VERSION` du service worker suivent. Lance la compilation et les tests habituels, pousse sur
   `panel-passerelle`.
