"""Assistant « Nouveau site » (panel 2.1) : en une page, tout ce qu'il faut pour qu'un site rejoigne le panel.

La page est la même que « Modifier » (sites/formulaire.html, 18/12/2026), avec tous les réglages du site.
1. Le site : nom, sous-domaine, IP:port, logo, rubrique, chemins ouverts, qui peut l'ouvrir (« Moi seul » ou « Moi et ces personnes ») → le site
   est créé dans Authentik (même code que « Ajouter un site », modules/sites).
2. Le code : langage (Python ou Node), site neuf ou existant, dossier dans le LXC, service, port.
Les modules (Claude, BotPanel, une personne ou plusieurs…) ne se choisissent plus ici (Noë, 17/12/2026) : le prompt
demande à Claude de poser ces questions à Noë avant de coder, avec le guide `docs/modules-nouveau-site.md`.
→ l'agent est branché (clé + commande à coller), et l'assistant rend le `passerelle.json` et un prompt prêt à
  coller dans le projet Claude du site. Rien n'est envoyé ailleurs : Noë colle lui-même.

Pour défaire : Sites → Supprimer retire le site d'Authentik, son agent et tout ce que les modules gardaient.
"""

from __future__ import annotations

import json
import re
import time

from flask import jsonify, redirect, render_template, request

from ...db import get_db, journaliser
from ...identite import admin, visiteur
from ...outils import cfg, json_err, qui
from ...sites import CHEMINS_PUBLICS_DEFAUT, ICONES, RE_SOUS_DOMAINE, normaliser_cible
from .. import Contrat, Section, blueprint
from ...logos import normaliser as normaliser_logo
from ..agents import (RE_BRANCHE, RE_DOSSIER, RE_DOSSIER_WINDOWS, RE_INSTANCE, branche_suivie, brancher, commande_installation,
                      commande_installation_windows)
from ..panel import A_LA_CARTE, BASE, MODULES_SITE

bp = blueprint("nouveau", __name__)

# La base (BASE) est toujours là, sur chaque site. Les modules à la carte (Claude, BotPanel) sont décidés avec Noë
# par Claude, dans le projet du site, au moment de l'écrire (questions du prompt) : plus d'interrupteur dans le hub.
LANGAGES = {
    "python": {"titre": "Python (Flask)", "installer": [".venv/bin/pip install --quiet -r requirements.txt"],
               "fichiers": ["passerelle_kit.py", "passerelle_auth.py", "LISEZMOI.md", "cas.json"],
               "exemple": "site-essai/python/app.py"},
    "node": {"titre": "Node (Express)", "installer": ["npm ci --omit=dev --no-audit --no-fund"],
             "fichiers": ["passerelle-kit.ts", "passerelle-auth.ts", "LISEZMOI.md", "cas.json"],
             "exemple": "site-essai/node/app.ts"},
}
RE_DEPOT = re.compile(r"^[A-Za-z0-9_.-]{1,40}/[A-Za-z0-9_.-]{1,100}$")
RE_UTILISATEUR = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
RE_SERVICE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,60}$")
RE_CHEMIN = re.compile(r"^(?!/)(?!.*\.\.)[A-Za-z0-9._/-]{1,120}$")

CONTRAT = Contrat(
    id="nouveau", titre="Nouveau site", js=True,
    description="L'assistant qui ajoute un site au panel : Authentik, agent, passerelle.json et prompt.",
    nav=[],
    sections=[Section("multioutils", "Multi-outils", "wrench", "administration", "nouveau/section.html",
                      aide="Le logiciel Multi-outils de ton PC, branché au panel : il prend le style et l'apparence du hub, "
                           "et ses mises à jour, erreurs et nouveautés se suivent ici comme pour un site.",
                      sous=lambda v: "Logiciel du PC", admin=True, ordre=60, contexte=lambda: _section_logiciel())],
    raccourcis=lambda v: [{"titre": "Nouveau site", "sous": "Assistant du panel", "icone": "plus",
                           "href": "/panel/nouveau", "mots": "ajouter creer assistant site panel"}] if v.admin else [],
)


# ------------------------------------------------------------------ lecture du formulaire
def lire(d: dict) -> tuple[dict, dict]:
    """La partie « code et modules » de l'assistant (le reste est lu par sites.lire_formulaire)."""
    e: dict = {}
    sous = str(d.get("sous_domaine") or "").strip().lower()
    langage = d.get("langage") if d.get("langage") in LANGAGES else ""
    if not langage:
        e["langage"] = "Choisis le langage du site."
    code = "existant" if d.get("code") == "existant" else "neuf"
    depot = str(d.get("depot") or "").strip().removeprefix("https://github.com/").removesuffix(".git").strip("/")
    if depot and not RE_DEPOT.match(depot):
        e["depot"] = "Écris le dépôt GitHub sous la forme propriétaire/nom (ex. : SuperNon0/Cine)."
    dossier = str(d.get("dossier") or "").strip().rstrip("/") or (f"/opt/{sous}" if sous else "")
    if not RE_DOSSIER.match(dossier):
        e["dossier"] = "Écris le dossier du site dans son LXC, par exemple /opt/recettes."
    utilisateur = str(d.get("utilisateur") or "").strip() or sous
    if not RE_UTILISATEUR.match(utilisateur):
        e["utilisateur"] = "Utilisateur Linux : lettres minuscules, chiffres, - et _ (ex. : recettes)."
    service = str(d.get("service") or "").strip() or sous
    if not RE_SERVICE.match(service):
        e["service"] = "Nom du service systemd : lettres, chiffres, - _ . (ex. : recettes)."
    branche = str(d.get("branche") or "").strip()
    if branche and not RE_BRANCHE.match(branche):
        e["branche"] = "Nom de branche invalide."
    instance = str(d.get("instance") or "").strip().lower()
    if instance and not RE_INSTANCE.match(instance):
        e["instance"] = "Lettres minuscules, chiffres et tirets (ex. : essai-node)."
    # Les données du site : copiées par l'agent juste avant chaque mise à jour, pour revenir tout seul si elle rate.
    sauvegarde = ["donnees/"]
    modules = [m for m in MODULES_SITE if m in BASE or m in A_LA_CARTE]
    personnes = []
    for x in d.get("personnes") or []:
        try:
            personnes.append(int(x))
        except (TypeError, ValueError):
            e["personnes"] = "Liste de personnes invalide."
    cible = normaliser_cible(str(d.get("cible") or ""))
    port = int(cible.rsplit(":", 1)[1]) if cible else 8000
    return {"sous_domaine": sous, "langage": langage or "python", "code": code, "depot": depot, "dossier": dossier,
            "utilisateur": utilisateur, "service": service, "branche": branche, "instance": instance,
            "sauvegarde": sauvegarde, "modules": modules, "personnes": personnes[:10], "port": port,
            "nom": str(d.get("nom") or "").strip()[:60]}, e


# ------------------------------------------------------------------ ce que l'assistant rend
def passerelle_json(p: dict) -> str:
    """Le fichier à mettre à la racine du dépôt du site (ARCHITECTURE.md §5)."""
    corps = {
        "format": 1,
        "nom": p["nom"],
        "langage": p["langage"],
        "utilisateur": p["utilisateur"],
        "service": {"type": "systemd", "nom": p["service"]},
        "installer": LANGAGES[p["langage"]]["installer"],
        "sante": f"http://127.0.0.1:{p['port']}/sante",
        "sauvegarde": {"chemins": p["sauvegarde"], "exclure": []},
        "modules": p["modules"],
        "nouveautes": "nouveautes.json",
        "idees": "docs/IDEES.md",
    }
    texte = json.dumps(corps, ensure_ascii=False, indent=2)
    # Les listes courtes sur une ligne, comme dans les exemples du dépôt.
    return re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r",\s+", ", ", m.group(1)) + "]", texte)


def _liste_modules(p: dict) -> str:
    return "\n".join(f"- `{m}` : {MODULES_SITE[m][0]}. {MODULES_SITE[m][1]}." for m in p["modules"])


def _deplier(texte: str) -> str:
    """Le texte du prompt est écrit sur des lignes courtes : on recolle les phrases coupées (pour qu'il se lise
    bien sur un téléphone), sans toucher aux titres, listes, commandes et blocs de code."""
    sortie: list[str] = []
    dans_code = False
    for ligne in texte.split("\n"):
        if ligne.lstrip().startswith("```"):
            dans_code = not dans_code
            sortie.append(ligne)
            continue
        prec = sortie[-1] if sortie else ""
        suite = (not dans_code and prec.strip() and not prec.startswith(("#", "   ")) and not prec.rstrip().endswith("```")
                 and ((ligne.startswith("  ") and not ligne.startswith("   ") and prec.startswith("- "))
                      or (ligne[:1] not in ("", " ", "-", "#", "|", "`", "{", "}", "[", "]", '"') and not prec.lstrip().startswith(("{", "}", '"')))))
        if suite:
            sortie[-1] = prec.rstrip() + " " + ligne.strip()
        else:
            sortie.append(ligne)
    return "\n".join(sortie)


def prompt(p: dict, lien: str, fichier_json: str) -> str:
    """Le prompt à coller dans le projet Claude du site. Il se suffit à lui-même."""
    return _deplier(_prompt(p, lien, fichier_json))


def _prompt(p: dict, lien: str, fichier_json: str) -> str:
    c = cfg()
    hub = c.HUB_URL
    lg = LANGAGES[p["langage"]]
    kit = "```bash\n" + "\n".join(f"curl -fsSLO {hub}/kit/{p['langage']}/{f}" for f in lg["fichiers"]) + "\n```"
    depot = f"le dépôt **{p['depot']}**" if p["depot"] else "le dépôt de ce site"
    qui_ouvre = ("Pour l'instant, seul Noë l'ouvre (« Moi seul »)." if not p.get("personnes") else
                 f"Noë le partage avec {len(p['personnes'])} personne{'s' if len(p['personnes']) > 1 else ''} "
                 "(réglé dans le hub, page Personnes).")
    if p["langage"] == "python":
        branchement = (
            "```python\n"
            "from passerelle_kit import Kit, Reglage\n"
            f"kit = Kit(app, id=\"{p['sous_domaine']}\", nom=\"{p['nom']}\", donnees=\"donnees\", identite=\"seul\")  # ou \"plusieurs\" : réponse de Noë\n"
            "kit.menu(\"Accueil\", \"/\", icone=\"home\")      # les pages de la barre, dans l'ordre (le hub dessine la barre)\n"
            "kit.section(\"general\", \"Général\", icone=\"gear\", reglages=[Reglage(...)])  # les réglages du site\n"
            "```\n"
            "Les fichiers `passerelle_kit.py` et `passerelle_auth.py` vont côte à côte (à la racine du dépôt, ou dans "
            "un dossier ajouté au `sys.path`).")
    else:
        branchement = (
            "```ts\n"
            "import { creerKit, reglage } from \"./passerelle-kit.ts\";\n"
            f"const kit = creerKit(app, {{ id: \"{p['sous_domaine']}\", nom: \"{p['nom']}\", racine: ICI, "
            f"donnees: \"donnees\", identite: \"seul\" }});  // ICI = dossier du site ; \"plusieurs\" selon Noë\n"
            "kit.menu({ nom: \"Accueil\", adresse: \"/\", icone: \"home\" });  // les pages de la barre, dans l'ordre\n"
            "kit.section({ id: \"general\", titre: \"Général\", icone: \"gear\", reglages: [reglage(...)] });\n"
            "// … les routes du site …\n"
            "kit.terminer();   // en dernier : pages d'erreur communes\n"
            "```\n"
            "Node 22.18 ou plus lance le TypeScript tel quel ; Express 5. `passerelle-kit.ts` et "
            "`passerelle-auth.ts` vont côte à côte.")
    debut = (
        f"Tu travailles sur {depot}. Ce site s'appelle **{p['nom']}** ; c'est un site **neuf** : crée-le "
        f"entièrement en {lg['titre']}, en partant du kit de la Passerelle." if p["code"] == "neuf" else
        f"Tu travailles sur {depot}, le site **{p['nom']}**, déjà écrit. Il rejoint le panel de la Passerelle : "
        "garde tout ce qu'il fait et ses données, et remplace ce qui fait doublon avec le kit (connexion, "
        "page Paramètres, thème, manifeste, MCP…) par le kit.")
    return f"""# {p['nom']} rejoint le panel de la Passerelle

{debut}

La Passerelle ({hub}) gère tous les sites de Noë : connexion (Authentik), mises à jour, retour en arrière,
maintenance, surveillance. Elle donne à chaque site la même interface (thème Encre, page Paramètres, modules
communs) grâce à un **kit** à ajouter au site. Suis ces étapes dans l'ordre.

## 0. Avant de coder : pose ces questions à Noë

Les modules ne se règlent plus dans le hub : **c'est toi qui demandes**, simplement, une question à la fois, puis
tu codes avec ses réponses. Le guide de chaque module (à quoi il sert, comment l'écrire en Python et en Node) est
dans `passerelle/docs/modules-nouveau-site.md` du dépôt SuperNon0/site : lis-le d'abord.

1. **Qui utilise ce site ?** « Toi seul » ou « plusieurs personnes, chacune avec ses données » → `identite`
   `"seul"` ou `"plusieurs"`. (Qui peut l'ouvrir se règle à part, dans le hub : {qui_ouvre})
2. **Claude (MCP) : veux-tu piloter ce site depuis Claude ?** Si oui : quels gestes (lire, créer, modifier,
   supprimer) ? → outils déclarés avec `kit.outil(...)`.
3. **Notifications : veux-tu être prévenu de quelque chose sur Discord ?** Si oui : quand, et avec quels boutons ?
   → `kit.notification(...)` et `kit.action(...)` (Noë crée lui-même la notification dans BotPanel à partir de
   l'« Exemple » que montre Paramètres → BotPanel).
4. **Quelles pages dans la barre, dans quel ordre ?** → `kit.menu(...)` (4 pages au plus sur le téléphone, le reste
   dans « Plus »).
5. **Des réglages que tu voudras changer toi-même ?** → `kit.section(...)` avec un `Reglage` par réglage.
6. **Des données à partager avec d'autres sites ou à faire remplir par Claude ?** → registre (`kit.type_donnees`) et
   événements (`kit.sur`, `kit.emettre`).
7. **L'IA doit-elle faire quelque chose dans ce site, comme lire une photo ou trier un texte ?** → `kit.ia(...)`, qui
   demande au hub (jamais de clé d'IA dans le site ; il faut l'agent). Sinon, rien.

Écris ses réponses en haut de `docs/IDEES.md` (section « Décidé avec Noë »), puis code.

## Le site en bref

- Adresse publique : {lien}
- Dans son LXC : dossier `{p['dossier']}`, utilisateur Linux `{p['utilisateur']}`, service systemd
  `{p['service']}`, écoute sur le port **{p['port']}** (toutes les interfaces : la passerelle l'appelle par le réseau).
- Langage : {lg['titre']}.
- {qui_ouvre}

## 1. Ajoute le kit

{kit}

Lis le `LISEZMOI.md` du kit en entier avant de coder. `cas.json` liste chaque adresse commune et ce
qu'elle doit répondre : c'est la référence du comportement attendu. Si tu ne peux pas joindre {hub},
les mêmes fichiers sont dans le dépôt SuperNon0/site, dossier `passerelle/kits/{p['langage']}/` (et `passerelle/hub/hub/static/kit/` pour `passerelle_auth`) ; l'exemple complet est `passerelle/{lg['exemple']}`.
Ne modifie pas les fichiers du kit : s'il manque quelque chose, dis-le à Noë.

## 2. Branche le kit

{branchement}

Le kit fournit tout seul : la vérification de la personne (en-têtes `X-Authentik-*` crus **seulement** si `X-Passerelle-Cle` est une clé acceptée de `site.json`, sinon `PASSERELLE_CLE` : ne jamais affaiblir ce
contrôle), la page `/parametres` commune (`/reglages` y renvoie), l'interface commune `/commun/v1/`, le
manifeste, les icônes, `/sw.js`, `/sante`, `/statut`, `/api/commun/…`, la maintenance, le journal des erreurs
et le MCP. Le site, lui, déclare ses sections et ses réglages (une ligne par réglage), et garde ses propres
pages. Chaque page HTML du site charge l'interface commune comme dans l'exemple (`/commun/v1/…` avec `?v=`).

**La barre (menu de gauche, onglets du téléphone, « Plus », bas de barre) est dessinée par le hub, jamais par
le site.** Le site déclare seulement ses pages, dans l'ordre, avec `kit.menu(...)` (nom, adresse, icône ;
options `groupe`, `onglet`, `page`, `admin`), sans Paramètres ni Se déconnecter (déjà en bas ; une page `/aide` à lui se déclare). Chaque page
garde seulement le squelette `<body data-page="…"><div class="app"><div class="main"><main class="pages">…` :
aucune `.side`, `.top`, `.tabbar` ni `.side-foot` à lui. Mode d'emploi : `passerelle/docs/barre-commune.md`
du dépôt SuperNon0/site.

## 3. Ajoute `{fichier_json}` à la racine du dépôt

```json
{passerelle_json(p)}
```

Adapte `installer` si le site s'installe autrement, et `sauvegarde.chemins` si ses données sont ailleurs
(chemins relatifs au dossier du site : l'agent les copie juste avant chaque mise à jour, pour revenir tout seul si
elle rate). Les modules annoncés (garde-les tous ; Claude et BotPanel ne servent que si tu les as codés) :
{_liste_modules(p)}

## 4. Ce que tout site doit avoir

- Pas de page de connexion ni de mot de passe : c'est Authentik qui connecte. Qui ouvre le site se règle dans
  le hub (Personnes) ; Noë est administrateur. Le site ne garde aucune liste de personnes à lui.
- Notifications : seulement par BotPanel, jamais par Discord en direct.
- Style : le thème Encre tel quel (aucun vert ; ni verre ni flou fait par le site : ceux d'Encre suffisent).
- Animations : toutes dans le hub (`Anim.…`, `data-anim`), la plupart se posent seules. Le site n'en écrit aucune ;
  s'il en manque une, demande-la au projet Hub, qui l'ajoute pour tous les sites
  (`passerelle/docs/animations.md` du dépôt SuperNon0/site).
- Application sur l'écran d'accueil : manifeste complet (name, short_name, start_url, scope,
  display standalone, theme_color, background_color, icônes PNG 192 et 512 dont une « maskable » avec
  marge), apple-touch-icon 180×180 sans transparence, favicon, service worker ; dans Paramètres, la section
  « Ajouter à l'écran d'accueil » (le kit la fournit). Les icônes et le manifeste restent ouverts sans
  connexion (le kit et le hub s'en chargent).
- `nouveautes.json` à la racine (ce qui a changé, version par version, en français simple), première version
  0.1.0, et `docs/IDEES.md` (idées pour plus tard, une par ligne « - … »).
- Versions (règle de Noë) : toujours trois nombres X.Y.Z, dans `nouveautes.json` (la première entrée donne la version du site). Chaque changement poussé fait monter la version et ajoute une entrée en tête : grosse mise à jour (nouvelles fonctions) +0.1.0, ou +0.2.0 si elle est très grosse ; petite correction +0.0.1 (la correction dans `corrections`). Tant que Noë n'a pas validé le site : 0.x.y ; quand il le valide : 1.0.0, puis 1.1.0, 1.1.1… Jamais deux changements poussés avec la même version ; la `VERSION` de `sw.js` suit.
- Les données dans `donnees/` (ou ce que dit `sauvegarde.chemins`), jamais dans le code.
- Textes en français simple.

## 5. Vérifie, puis livre

- Lance le site en local avec `PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1` et ouvre
  `/parametres`, `/sante`, `/statut`, `/api/commun/contrat`.
- Un appel avec de faux en-têtes `X-Authentik-Email` sans la bonne clé doit être refusé.
- Travaille sur une branche, ouvre une pull request et dis à Noë ce qui a changé. Ne fusionne pas toi-même.

Après la fusion, Noë colle dans le LXC la commande de l'agent que le panel lui a donnée : l'agent installe
le site depuis ce dépôt avec `{fichier_json}`. Le hub le vérifie ensuite tout seul chaque jour et montre une
pastille sur la carte du site s'il trouve un problème.
"""


# ------------------------------------------------------------------ logiciel PC (lanceur MultiOutils, H2)
# Un « logiciel » : un programme sur un PC Windows, avec l'agent du panel (genre « logiciel »). Pas d'adresse web,
# pas d'Authentik, pas de pare-feu, pas de sauvegarde. Un seul PC pour l'instant (choix de Noë, 15/12).
MODULES_LOGICIEL = ["erreurs", "nouveautes"]


def lire_logiciel(d: dict) -> tuple[dict, dict]:
    e: dict = {}
    nom = str(d.get("nom") or "").strip()[:60]
    if not nom:
        e["nom"] = "Donne un nom au logiciel (ex. : MultiOutils (logiciel))."
    dossier = str(d.get("dossier_pc") or "").strip() or r"%LOCALAPPDATA%\Programs\MultiOutils\resources"
    if not RE_DOSSIER_WINDOWS.match(dossier):
        e["dossier_pc"] = r"Écris le dossier du logiciel sur le PC, par exemple %LOCALAPPDATA%\Programs\MultiOutils\resources."
    nouveautes = str(d.get("nouveautes") or "").strip() or "src/common/changelog.json"
    if not RE_CHEMIN.match(nouveautes):
        e["nouveautes"] = "Le fichier des nouveautés, à partir du dossier du logiciel (ex. : src/common/changelog.json)."
    depot = str(d.get("depot") or "").strip().removeprefix("https://github.com/").removesuffix(".git").strip("/")
    if depot and not RE_DEPOT.match(depot):
        e["depot"] = "Écris le dépôt GitHub sous la forme propriétaire/nom (ex. : SuperNon0/MultiOutils)."
    icone = d.get("icone") if d.get("icone") in ICONES else "grid"
    return {"nom": nom, "dossier": dossier, "nouveautes": nouveautes, "depot": depot, "icone": icone}, e


def passerelle_json_logiciel(p: dict) -> str:
    corps = {"format": 1, "nom": p["nom"], "genre": "logiciel", "langage": "node",
             "nouveautes": p["nouveautes"], "modules": MODULES_LOGICIEL}
    texte = json.dumps(corps, ensure_ascii=False, indent=2)
    return re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r",\s+", ", ", m.group(1)) + "]", texte)


def prompt_logiciel(p: dict, fichier_json: str) -> str:
    depot = f" (dépôt `{p['depot']}`)" if p["depot"] else ""
    return f"""Le logiciel PC « {p['nom']} »{depot} rejoint le panel de la Passerelle ({cfg().HUB_URL}), avec son agent
Windows. Suis le cahier « Lanceur MultiOutils, partie 2 » (passerelle/futur/multioutils-lanceur/partie-multioutils.md
du dépôt SuperNon0/site), point M1 d'abord :

1. Ajoute à la racine du dossier du logiciel (celui qui part dans l'installeur) ce `{fichier_json}` :

```json
{passerelle_json_logiciel(p)}
```

2. L'agent et ses fichiers sont dans `%APPDATA%\\MultiOutils\\passerelle\\`. Le logiciel :
   - lance `passerelle-agent.exe` à son démarrage (sans fenêtre) et l'arrête en quittant ; le relance s'il s'arrête
     (après sa propre mise à jour, l'agent s'arrête exprès) ;
   - écrit ses erreurs (processus principal et fenêtres) dans `erreurs.jsonl`, une par ligne :
     `{{"t": <secondes>, "message": "...", "detail": "pile", "chemin": "ecran"}}` ;
   - écrit `maj-dispo.json` (`{{"version": "X.Y.Z"}}`) quand sa recherche GitHub trouve une nouvelle version ;
   - surveille `demande-maj.json` : quand il apparaît, il lance SA mise à jour (bouton GitHub existant) et l'efface ;
   - lit `site.json` (apparence de Noë : `apparence`) et la copie de l'interface commune `commun/v1/`.
3. Chaque changement fait monter la version dans `{p['nouveautes']}` (X.Y.Z).

Ouvre une pull request, ne fusionne pas. Ensuite Noë lance la commande PowerShell donnée par le hub sur le PC.
"""


def creer_logiciel(d: dict):
    p, erreurs = lire_logiciel(d)
    if erreurs:
        return json_err("Il manque quelque chose dans le formulaire.", 422, erreurs=erreurs)
    db = get_db()
    if db.execute("SELECT 1 FROM sites WHERE type = 'logiciel'").fetchone():
        return json_err("Il y a déjà un logiciel PC dans le panel (un seul PC pour l'instant). "
                        "Pour le rebrancher : sa fiche → Clé → Régénérer.", 409)
    cur = db.execute("INSERT INTO sites (nom, sous_domaine, cible, lien, icone, acces, type, description) "
                     "VALUES (?, ?, '', '', ?, 'admins', 'logiciel', 'Logiciel PC')",
                     (p["nom"], f"logiciel-{int(time.time() * 1000)}", p["icone"]))
    site_id = cur.lastrowid
    from ..logos import enregistrer_site
    enregistrer_site(site_id, d.get("logo"), p["nom"])
    db.commit()
    jeton = brancher(site_id, p["dossier"], pour=getattr(visiteur(), "email", ""))
    journaliser(qui(), f"{p['nom']} : logiciel PC ajouté avec l'assistant (agent branché)")
    return jsonify({
        "ok": True, "id": site_id, "lien": "", "genre": "logiciel",
        "message": f"« {p['nom']} » est créé. Il reste à coller le prompt et la commande.",
        "commande": commande_installation_windows(jeton, p["dossier"]),
        "passerelle_json": passerelle_json_logiciel(p),
        "prompt": prompt_logiciel(p, "passerelle.json"),
    })


# ------------------------------------------------------------------ pages et API
@bp.get("/panel/nouveau")
@admin
def page():
    """« Nouveau site » = la même page que « Modifier » (sites/formulaire.html), avec tous les réglages, plus le bloc
    « Le code » pour un site avec agent (Noë, 18/12/2026 : il préfère tout régler dès la création)."""
    from ...sites import Site
    from ..sites import _categories
    return render_template("sites/formulaire.html", site=Site(), site_id=None, icones=ICONES, sans_agent=False,
                           categories=_categories(), page="sites", rubrique="panel", langages=LANGAGES, branche=branche_suivie(),
                           logo=normaliser_logo(None, ""))


@bp.get("/panel/logiciel")
@admin
def page_logiciel():
    """« Connecter Multi-outils » (Paramètres → Multi-outils) : le même assistant, seulement pour le logiciel du PC,
    déjà rempli. Noë n'aura jamais qu'un logiciel : il n'est plus proposé dans « Nouveau site » (17/12/2026)."""
    deja = get_db().execute("SELECT id FROM sites WHERE type = 'logiciel'").fetchone()
    if deja:
        return redirect(f"/panel/sites/{deja['id']}")
    return render_template("nouveau/page.html", page="nouveau", rubrique="parametres", domaine=cfg().DOMAINE, icones=["wrench"] + [i for i in ICONES if i != "wrench"],
                           logo=normaliser_logo({"symbole": "carres"}, "M"))


def _section_logiciel() -> dict:
    ligne = get_db().execute("SELECT id, nom FROM sites WHERE type = 'logiciel'").fetchone()
    if not ligne:
        return {"logiciel": None}
    from ..agents import agent
    a = agent(ligne["id"])
    etat = "absent" if a is None or a["revoque"] else ("allume" if a["connecte"] else ("eteint" if a["vu_le"] else "attente"))
    return {"logiciel": {"id": ligne["id"], "nom": ligne["nom"], "etat": etat}}


@bp.post("/api/panel/nouveau")
@admin
def api_creer():
    d = request.get_json(silent=True) or {}
    if d.get("genre") == "logiciel":
        return creer_logiciel(d)
    corps, code = creer(d)
    return jsonify(corps), code


def creer(d: dict, essai: bool = False) -> tuple[dict, int]:
    """Un site avec agent, de bout en bout. Sert à la page et à Claude (mcp/gerer.py). essai : vérifie sans rien écrire."""
    p, erreurs = lire(d)
    if not RE_SOUS_DOMAINE.match(p["sous_domaine"]):
        # Remplis tout seuls à partir du sous-domaine : une erreur sur lui suffit.
        for k in ("dossier", "service", "utilisateur"):
            if not str(d.get(k) or "").strip():
                erreurs.pop(k, None)
    from ..sites import enregistrer
    # « Moi seul » d'abord (les admins) ; les personnes cochées sont ajoutées juste après (page Personnes, même code).
    site = {**{k: d.get(k) for k in ("nom", "description", "sous_domaine", "cible", "icone", "categorie", "ordre", "logo",
                                     "seulement_proteges", "chemins_proteges")},
            "acces": "admins", "groupes": "",
            "chemins_publics": d["chemins_publics"] if "chemins_publics" in d else CHEMINS_PUBLICS_DEFAUT,
            "type": "protege"}
    # Tout ce qui manque est signalé d'un coup : le site (nom, adresse…) et son code (1/1/2027).
    corps, code = enregistrer(site, essai=True)
    erreurs = {**(corps.get("erreurs") or {}), **erreurs}
    if erreurs:
        return {"ok": False, "message": "Il manque quelque chose dans le formulaire.", "erreurs": erreurs}, 422
    if code == 200 and not essai:
        corps, code = enregistrer(site)
    if code != 200 or essai:
        return corps, code
    site_id = corps["id"]
    if p["personnes"]:
        from ..acces import appliquer
        try:
            appliquer(site_id, p["personnes"])
        except Exception as exc:  # noqa: BLE001 — le site est créé ; l'accès se règle ensuite dans Personnes
            journaliser(qui(), f"{p['nom']} : personnes pas ajoutées ({exc})")
    jeton = brancher(site_id, p["dossier"], p["branche"], p["instance"])
    journaliser(qui(), f"{p['nom']} : créé avec l'assistant (agent branché, {p['langage']})")
    return {
        "ok": True, "id": site_id, "lien": corps["lien"],
        "message": f"« {p['nom']} » est créé. Il reste à coller la commande et le prompt.",
        "commande": commande_installation(jeton, p["dossier"], p["branche"], p["instance"]),
        "passerelle_json": passerelle_json(p),
        "prompt": prompt(p, corps["lien"], "passerelle.json"),
    }, 200
