"""Créer et modifier un site depuis Claude (outil « sites » : reglages, creer, modifier). Noë, 24/12/2026.

Même code que les pages du hub (modules sites, nouveau, acces) : rien n'est réécrit ici. Toujours en deux temps :
1. sans confirm : rien ne change ; Claude reçoit ce qui va changer, les avertissements et un numéro d'aperçu ;
2. avec ce numéro et confirm="OUI", après l'accord de Noë : c'est fait. Si la demande ou le site a changé entre
   les deux, le numéro ne vaut plus rien et il faut remontrer.

Pas de suppression, et pas de passage d'un site protégé à un simple lien : ça se fait dans le hub.
La commande de l'agent contient un jeton : elle ne passe jamais par la conversation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os

import requests

from ...authentik import AuthentikErreur
from ...db import get_db
from ...logos import SYMBOLES, est_perso
from ...outils import cfg
from ...sites import CHEMINS_PUBLICS_DEFAUT, Site, est_ip_privee, normaliser_cible

TYPES = {"protege": "avec agent", "seul": "protégé, sans agent", "lien": "simple lien"}
TEXTES = ("nom", "sous_domaine", "cible", "lien", "description", "categorie")
COMMUNS = {"type", "nom", "description", "categorie", "ordre", "logo"}
PROTEGES = COMMUNS | {"sous_domaine", "cible", "personnes", "chemins_ouverts"}
LIENS = COMMUNS | {"lien"}
CODE = {"langage", "code", "depot", "dossier", "utilisateur", "service", "branche", "instance"}
MOTS = {"nom": "Nom", "sous_domaine": "Adresse", "cible": "IP et port", "lien": "Lien", "description": "Description",
        "categorie": "Rubrique", "ordre": "Ordre", "logo": "Logo", "type": "Type", "personnes": "Qui peut l'ouvrir",
        "chemins_ouverts": "Adresses ouvertes sans connexion"}


class Refus(Exception):
    pass


# ------------------------------------------------------------------ lire
def ligne_site(texte: str):
    """Un site du hub, simples liens compris (nom, sous-domaine ou numéro). Ni la Passerelle, ni le logiciel PC."""
    t = str(texte or "").strip().lower()
    if not t:
        raise Refus("Dis quel site (nom ou numéro).")
    if t in ("0", "passerelle", "hub", "panel", cfg().NOM_SITE.lower()):
        raise Refus("Le hub lui-même ne se modifie pas ici : Noë le fait dans Paramètres.")
    lignes = get_db().execute("SELECT * FROM sites WHERE type != 'logiciel'").fetchall()
    for s in lignes:
        if t == str(s["id"]) or t in (s["nom"].lower(), s["sous_domaine"].lower()):
            return s
    raise Refus(f"Site « {texte} » inconnu (action reglages sans site pour les voir).")


def _type(s) -> str:
    return "lien" if s["type"] == "lien" else ("seul" if s["sans_agent"] else "protege")


def _logo(s) -> dict:
    try:
        l = json.loads(s["logo"] or "{}")
    except ValueError:
        l = {}
    return l if isinstance(l, dict) else {}


def _valeurs(s) -> dict:
    """Les réglages d'un site, avec les mêmes noms que ce que Claude envoie (sans les personnes : Authentik)."""
    v = {"type": _type(s), **{k: s[k] for k in ("nom", "description", "categorie", "ordre")},
         "logo": _logo(s).get("symbole") or "lettre"}
    if v["type"] == "lien":
        return {**v, "lien": s["lien"]}
    return {**v, "sous_domaine": s["sous_domaine"], "cible": s["cible"],
            "chemins_ouverts": Site.depuis_ligne(s).ouverts.splitlines()}


def _invites(s) -> tuple[list[dict], bool]:
    """Les personnes (hors admins) qui ouvrent ce site, et si c'est tout le monde."""
    from ..acces import _lire
    lu = _lire()
    site = next(x for x in lu["sites"] if x["id"] == s["id"])
    return [p for p in lu["personnes"] if p["pk"] in site["invites"]], site["tout_le_monde"]


def _phrase_personnes(gens: list[dict], tous: bool = False) -> str:
    if tous:
        return "tous les comptes"
    return "moi seul" if not gens else "moi et " + ", ".join(p["nom"] for p in gens)


def reglages(site: str) -> dict:
    if not str(site or "").strip():
        return {"sites": [{"numero": s["id"], "nom": s["nom"], "type": TYPES[_type(s)], "lien": s["lien"],
                           "cible": s["cible"], "rubrique": s["categorie"]}
                          for s in get_db().execute("SELECT * FROM sites WHERE type != 'logiciel' ORDER BY ordre, nom")]}
    s = ligne_site(site)
    sortie = {"numero": s["id"], **_valeurs(s), "lien": s["lien"]}
    if s["type"] != "lien":
        if fermes := Site.depuis_ligne(s).proteges:
            sortie["attention"] = "Tout ce site est ouvert sans connexion, sauf : " + ", ".join(fermes.splitlines())
        try:
            sortie["qui_peut_l_ouvrir"] = _phrase_personnes(*_invites(s))
        except AuthentikErreur as e:
            sortie["qui_peut_l_ouvrir"] = f"pas pu lire Authentik ({e})"
    return sortie


# ------------------------------------------------------------------ vérifier la demande
def _propre(champs, permis: set) -> dict:
    """Seulement des champs connus, du bon genre : une faute de frappe est dite, jamais ignorée."""
    if not isinstance(champs, dict) or not champs:
        raise Refus("Donne les réglages dans « champs » (ex. : {\"nom\": \"PDF\", \"cible\": \"192.168.0.20:8080\"}).")
    if inconnus := sorted(set(champs) - permis):
        raise Refus(f"Réglage pas possible ici : {', '.join(inconnus)}. Possibles : {', '.join(sorted(permis))}.")
    d = {}
    for k, v in champs.items():
        if k in ("personnes", "chemins_ouverts"):
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise Refus(f"« {k} » est une liste de textes.")
            d[k] = [x.strip() for x in v if x.strip()]
        elif k == "ordre":
            try:
                d[k] = int(v)
            except (TypeError, ValueError):
                raise Refus("« ordre » est un nombre.") from None
        elif isinstance(v, str):
            d[k] = v.strip()
        else:
            raise Refus(f"« {k} » est un texte.")
    if "logo" in d and d["logo"] not in SYMBOLES and not est_perso(d["logo"]):
        raise Refus(f"Logo inconnu. Possibles : {', '.join(SYMBOLES)}.")
    if "cible" in d:
        d["cible"] = normaliser_cible(d["cible"]) or d["cible"]     # comparée à celle en place, écrite pareil
    if "sous_domaine" in d:
        d["sous_domaine"] = d["sous_domaine"].lower().removesuffix("." + cfg().DOMAINE)
    return d


def _trouver_personnes(noms: list[str]) -> list[dict]:
    from ..acces import MAX_PERSONNES, _lire
    connues = [p for p in _lire()["personnes"] if p["actif"] and not p["admin"]]
    trouvees = []
    for n in noms:
        ici = [p for p in connues if n.lower() in (p["email"].lower(), p["nom"].lower())]
        if len(ici) != 1:
            raise Refus((f"Plusieurs personnes s'appellent « {n} » : donne l'e-mail." if ici else
                         f"« {n} » n'a pas de compte (ou est admin, et ouvre déjà tout). Comptes : "
                         + (", ".join(f"{p['nom']} ({p['email']})" for p in connues) or "aucun") + "."))
        if ici[0] not in trouvees:
            trouvees.append(ici[0])
    if len(trouvees) > MAX_PERSONNES:
        raise Refus(f"{MAX_PERSONNES} personnes au plus par site.")
    return trouvees


def _formulaire(d: dict, s=None) -> dict:
    """Ce que la page « Nouveau site » / « Modifier » enverrait : les valeurs en place, puis ce qui est demandé."""
    if s is None:
        f = {"type": "seul", "acces": "admins", "groupes": "", "chemins_publics": CHEMINS_PUBLICS_DEFAUT}
    else:
        site = Site.depuis_ligne(s)
        f = {k: s[k] for k in (*TEXTES, "icone", "ordre", "acces", "groupes")}
        f |= {"type": _type(s), "chemins_publics": site.ouverts, "seulement_proteges": bool(site.proteges),
              "chemins_proteges": site.proteges}
    f |= {k: v for k, v in d.items() if k not in ("personnes", "chemins_ouverts", "logo")}
    if "chemins_ouverts" in d:
        f["chemins_publics"] = "\n".join(d["chemins_ouverts"])
    if "logo" in d:
        f["logo"] = {**(_logo(s) if s is not None else {}), "symbole": d["logo"]}
    return f


def _lancer(f: dict, site_id: int | None, essai: bool) -> dict:
    """Le code des pages du hub. essai : tout est vérifié, rien n'est écrit."""
    if site_id is None and f["type"] == "protege":
        from ..nouveau import creer
        corps, code = creer(f, essai=essai)
    else:
        from ..sites import enregistrer
        corps, code = enregistrer(f, site_id, essai=essai)
    if code != 200:
        details = " ".join(f"{k} : {v}" for k, v in (corps.get("erreurs") or {}).items())
        raise Refus(details or corps["message"])
    return corps


def _joignable(cible: str) -> str:
    cible = normaliser_cible(cible) or ""
    try:
        requests.get(cible, timeout=4, allow_redirects=False, verify=False)
        return "" if est_ip_privee(cible) else f"{cible} n'est pas une adresse du réseau local."
    except requests.RequestException:
        return f"La Passerelle n'arrive pas à joindre {cible} pour l'instant (site éteint, port ou pare-feu ?)."


# ------------------------------------------------------------------ créer, modifier
def _numero(action: str, d: dict, s, gens) -> str:
    """Le numéro d'aperçu : il ne vaut que pour cette demande exacte, sur ces réglages exacts."""
    avant = dict(s) if s is not None else [tuple(x) for x in get_db().execute("SELECT id FROM sites ORDER BY id")]
    brut = json.dumps([action, d, avant, gens], sort_keys=True, ensure_ascii=False, default=str)
    return hmac.new(os.environ["PASSERELLE_MCP_SECRET"].encode(), brut.encode(), hashlib.sha256).hexdigest()[:12]


def _avertir(d: dict, avant: dict, f: dict, gens) -> list[str]:
    """Ce que Noë doit savoir avant de dire oui, le plus risqué d'abord."""
    a = []
    lien = f["type"] == "lien"
    if "chemins_ouverts" in d:
        deja = avant.get("chemins_ouverts", CHEMINS_PUBLICS_DEFAUT.splitlines())
        if plus := [x for x in d["chemins_ouverts"] if x not in deja]:
            a.append("RISQUE : ces adresses seront ouvertes à tout Internet, SANS connexion : " + ", ".join(plus))
        if moins := [x for x in deja if x not in d["chemins_ouverts"]]:
            a.append("Ces adresses demanderont la connexion ; ce qui s'en sert (Claude, notifications) peut s'arrêter : "
                     + ", ".join(moins))
    if gens:
        a.append(f"{', '.join(p['nom'] for p in gens)} : pourra ouvrir ce site.")
    if avant and "sous_domaine" in d and d["sous_domaine"] != avant["sous_domaine"]:
        a.append("L'adresse change : l'ancienne ne marchera plus (favoris, appli installée, connecteur Claude du site).")
    if avant and avant["type"] == "protege" and f["type"] == "seul":
        a.append("Le site passe sans agent : s'il en a un, il est débranché (plus de mise à jour depuis le hub).")
    if not avant and lien:
        a.append("Simple lien : juste un bouton, la Passerelle ne protège pas cette adresse.")
    if not lien and (not avant or f["cible"] != avant["cible"]) and (souci := _joignable(f["cible"])):
        a.append(souci)
    return a


def agir(action: str, site: str, champs, apercu: str, confirm: str) -> dict:
    s = ligne_site(site) if action == "modifier" else None
    avant = _valeurs(s) if s is not None else {}
    demande = champs.get("type") if isinstance(champs, dict) else None
    type_ = demande or avant.get("type") or ("protege" if isinstance(champs, dict) and champs.get("langage") else "seul")
    if type_ not in TYPES:
        raise Refus("type : seul (protégé, sans agent), protege (avec agent) ou lien.")
    if avant and "lien" in (type_, avant["type"]) and type_ != avant["type"]:
        raise Refus("Passer d'un site protégé à un simple lien (ou l'inverse) se fait dans le hub : Sites → Modifier.")
    permis = LIENS if type_ == "lien" else PROTEGES
    d = _propre(champs, permis | CODE if s is None and type_ == "protege" else permis)
    if "chemins_ouverts" in d and s is not None and Site.depuis_ligne(s).proteges:
        raise Refus("Ce site est réglé sur « tout ouvert sauf… » : ses adresses ouvertes se changent dans le hub (Modifier).")
    f = _formulaire({**d, "type": type_}, s)
    _lancer(f, s["id"] if s is not None else None, essai=True)
    gens = _trouver_personnes(d["personnes"]) if d.get("personnes") else []
    numero = _numero(action, d, s, [p["pk"] for p in gens])

    if confirm != "OUI" or not hmac.compare_digest(str(apercu or "").encode(), numero.encode()):
        nouveau = {**d, "type": type_}
        if "personnes" in d:
            nouveau["personnes"] = _phrase_personnes(gens)
        if s is None:
            if type_ != "lien":
                nouveau.setdefault("personnes", "moi seul")
            changements = {MOTS.get(k, k): TYPES[v] if k == "type" else v for k, v in nouveau.items()}
            if type_ != "lien":
                changements["Adresse"] = f"https://{f['sous_domaine']}.{cfg().DOMAINE}"
        else:
            changements = {}
            for k, v in nouveau.items():
                if k == "personnes":
                    changements[MOTS[k]] = {"avant": _phrase_personnes(*_invites(s)), "après": v}
                elif v != avant[k]:
                    changements[MOTS[k]] = {"avant": avant[k], "après": v}
            if not changements:
                raise Refus("Rien à changer : le site est déjà réglé comme ça.")
        sortie = {"rien_n_est_fait": "Montre ceci à Noë. S'il dit oui, relance la même demande avec ce numéro "
                                     "d'apercu et confirm=\"OUI\".",
                  "site": s["nom"] if s is not None else f["nom"], "changements": changements,
                  "a_savoir": _avertir(d, avant, f, gens), "apercu": numero}
        if confirm == "OUI":
            sortie["attention"] = "Numéro d'aperçu absent ou périmé : rien n'a été fait."
        return sortie

    if s is None or set(d) - {"personnes"}:
        corps = _lancer(f, s["id"] if s is not None else None, essai=False)
    else:
        corps = {"id": s["id"], "message": f"« {s['nom']} » est enregistré.", "lien": s["lien"]}
    sortie = {"fait": corps["message"], "numero": corps["id"], "lien": corps["lien"]}
    if type_ != "lien" and "personnes" in d and (s is not None or gens):
        sortie["acces"] = _poser_personnes(corps["id"], gens)
    if s is None and type_ == "protege":
        sortie["fait"] = f"« {f['nom']} » est créé."
        sortie["commande_de_l_agent"] = (f"Noë la prend dans {cfg().HUB_URL}/panel/sites/{corps['id']}#cle → Régénérer, puis "
                                         "la colle dans le LXC du site (elle contient un jeton : jamais dans une conversation).")
        sortie["prompt_pour_le_projet_du_site"] = corps["prompt"]
    return sortie


def _poser_personnes(site_id: int, gens: list[dict]) -> str:
    """Après le reste : si ça rate, le site est déjà enregistré, et Claude le dit."""
    from ..acces import appliquer
    from ..comptes import rafraichir_sans_erreur
    try:
        texte = appliquer(site_id, [p["pk"] for p in gens])
    except (AuthentikErreur, LookupError, ValueError) as e:
        return f"PAS FAIT : {e} Le reste est enregistré ; qui peut ouvrir le site se règle dans Personnes."
    rafraichir_sans_erreur()
    return texte
