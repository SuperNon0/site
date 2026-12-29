"""Les modules du hub (cahier des charges du panel, point 1.1).

Un module = un dossier `modules/<id>/` avec :
  __init__.py   le code : un Blueprint `bp` (facultatif) et un `CONTRAT` (obligatoire)
  gabarits/<id>/ ses écrans (Jinja)
  static/       son JavaScript (<id>.js part dans /static/modules.js avec les autres ; le reste sous /static/m/<id>/)
  LISEZMOI.md   son mode d'emploi

Le CONTRAT décrit le module en une fois :
  id, titre, commun        commun=True : les sites prennent aussi ce module (charte)
  description              une phrase
  sections                 ses sections dans la page Paramètres (voir Section)
  raccourcis(v)            ce qu'il ajoute à la recherche rapide (Ctrl K)
  nav                      ses entrées dans le menu (voir Nav)
  statut()                 ce qu'il ajoute à /statut : liste de problèmes (phrases)
  schema                   ses tables SQLite (créées au démarrage)
  demarrer(app)            une tâche de fond, lancée une seule fois
  site_json(site_id)       ce qu'il ajoute au site.json d'un site (panel, ARCHITECTURE §6)

Le registre ci-dessous les charge dans l'ordre de MODULES. Ajouter un module = créer son
dossier et ajouter son id à la liste : rien d'autre à toucher.
"""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, field, replace
from typing import Callable

from flask import Blueprint, Flask, current_app

# L'ordre compte : il donne l'ordre des menus et des sections à égalité.
MODULES = [
    "socle", "statut", "ecran_accueil", "apparence", "barre", "compte", "accueil", "sites", "logos", "demandes", "membres",
    "journal", "connexions", "notifications", "maj", "version", "aide", "parametres",
    # Étape 2 : le panel
    "alertes", "agents", "maintenance", "disponibilite", "panel", "proxmox", "machines",
    # Le bouton Réparer (place sur le disque de la Passerelle)
    "reparer",
    # Les demandes à jeton vont droit au site, sans Authentik (nginx, ../../aiguillage/)
    "aiguillage",
    # Étape 3 : l'interface servie par le hub
    "commun",
    # Étape 4 : le reste
    "erreurs", "nouveautes", "idees", "acces", "verification", "mcp", "nouveau",
    # Modules qui se parlent
    "comptes",
    "botpanel",
    # Les petites demandes d'IA de tous les sites (une clé, un plafond)
    "ia",
    # Appli téléphone (/telephone/) : écran d'accueil façon iPhone
    "telephone",
    # Lanceur MultiOutils : l'hôte d'essai du mode intégré
    "hote", "lanceur",
    # Consoles des machines (service à part, ../../consoles/) : installation, lien et alerte
    "consoles",
]

# Groupes de la page Paramètres, dans l'ordre de la charte (CHARTE.md §3).
GROUPES = [
    ("compte", "Mon compte"),
    ("site", "Ce site"),
    ("administration", "Administration"),
    ("version", ""),
    ("aide", ""),
]


@dataclass
class Section:
    """Une section de la page Paramètres."""
    id: str
    titre: str
    icone: str
    groupe: str                       # un des GROUPES
    gabarit: str                      # écran du panneau, ex. "apparence/section.html"
    sous: str | Callable = ""         # petite ligne sous le titre (texte, ou fonction(v) -> texte)
    aide: str | Callable = ""         # explication de la section : dans le « ? » à côté du titre (jamais en texte affiché)
    ordre: int = 50
    admin: bool = False               # visible seulement par les admins
    contexte: Callable | None = None  # fonction() -> dict passé au gabarit
    badge: Callable | None = None     # fonction() -> texte d'une pastille (ou "")


@dataclass
class Nav:
    """Une entrée du menu (ordinateur) et de « Plus » (téléphone)."""
    titre: str
    href: str | Callable              # adresse, ou fonction() -> adresse (ex. lien vers Authentik)
    icone: str
    page: str
    admin: bool = False
    ordre: int = 50
    onglet: bool = False              # aussi dans la barre d'onglets du téléphone
    zone: str = "principal"           # principal | outils
    externe: bool = False             # lien vers un autre site (nouvel onglet)
    pastille: str = ""                # clé d'un petit nombre (voir socle._pastilles)
    sous: str = ""                    # petite ligne dans la feuille « Plus »


@dataclass
class Contrat:
    id: str
    titre: str
    description: str = ""
    commun: bool = False
    sections: list[Section] = field(default_factory=list)
    nav: list[Nav] = field(default_factory=list)
    raccourcis: Callable | None = None
    statut: Callable | None = None
    schema: str = ""
    migrer: Callable | None = None    # fonction(db) : met à jour une base créée par une version d'avant
    demarrer: Callable | None = None
    js: bool = False                  # a un static/<id>.js à charger dans les pages
    site_json: Callable | None = None  # fonction(site_id) -> dict ajouté au site.json de ce site (panel)


def blueprint(mid: str, import_name: str) -> Blueprint:
    """Le Blueprint d'un module : ses gabarits (gabarits/<id>/…) et son JS (/static/m/<id>/…)."""
    dossier = os.path.join(os.path.dirname(__file__), mid)
    statique = os.path.isdir(os.path.join(dossier, "static"))
    return Blueprint(mid, import_name, template_folder="gabarits",
                     static_folder="static" if statique else None,
                     static_url_path=f"/static/m/{mid}" if statique else None)


def charger(app: Flask) -> None:
    """Importe chaque module, branche son Blueprint et garde son contrat."""
    contrats: dict[str, Contrat] = {}
    for mid in MODULES:
        mod = importlib.import_module(f"{__name__}.{mid}")
        c: Contrat = mod.CONTRAT
        assert c.id == mid, f"le module {mid} annonce l'id {c.id}"
        bp = getattr(mod, "bp", None)
        if bp is None and os.path.isdir(os.path.join(os.path.dirname(mod.__file__), "gabarits")):
            bp = blueprint(mid, mod.__name__)   # module sans adresse, mais avec des écrans
        if bp is not None:
            app.register_blueprint(bp)
        contrats[mid] = c
    app.extensions["modules"] = contrats


def creer_tables(db) -> None:
    """Crée les tables de chaque module, puis met à jour les bases d'avant."""
    for c in tous():
        if c.schema:
            db.executescript(c.schema)
    for c in tous():
        if c.migrer:
            c.migrer(db)
    db.commit()


def tous() -> list[Contrat]:
    return list(current_app.extensions["modules"].values())


def contrat(mid: str) -> Contrat | None:
    return current_app.extensions["modules"].get(mid)


def demarrer_taches(app: Flask) -> None:
    for c in app.extensions["modules"].values():
        if c.demarrer:
            c.demarrer(app)


def sections(v) -> list[tuple[str, str, list[Section]]]:
    """Les sections visibles par ce visiteur, rangées par groupe : [(groupe, titre, [sections])]."""
    toutes = [s for c in tous() for s in c.sections if v and (v.admin or not s.admin)]
    rang = {mid: i for i, mid in enumerate(MODULES)}
    proprio = {s.id: c.id for c in tous() for s in c.sections}
    sortie = []
    for gid, gtitre in GROUPES:
        dans = sorted((s for s in toutes if s.groupe == gid), key=lambda s: (s.ordre, rang[proprio[s.id]]))
        if dans:
            sortie.append((gid, gtitre, dans))
    return sortie


def navigation(v) -> list[Nav]:
    rang = {mid: i for i, mid in enumerate(MODULES)}
    items = [(n, c.id) for c in tous() for n in c.nav if v and (v.admin or not n.admin)]
    return [replace(n, href=n.href()) if callable(n.href) else n
            for n, _ in sorted(items, key=lambda x: (x[0].ordre, rang[x[1]]))]


def raccourcis(v) -> list[dict]:
    r: list[dict] = []
    for c in tous():
        if c.raccourcis:
            try:
                r += c.raccourcis(v) or []
            except Exception:  # noqa: BLE001 — un raccourci ne doit jamais casser une page
                current_app.logger.exception("Raccourcis du module %s", c.id)
    return r


def script() -> str:
    """Le JS de tous les modules, dans l'ordre, en un seul fichier (/static/modules.js, chargé après hub.js) : une
    demande par page au lieu d'une vingtaine. Une erreur au démarrage d'un module n'arrête pas les suivants."""
    base = os.path.dirname(__file__)
    morceaux = []
    for c in tous():
        if c.js:
            with open(os.path.join(base, c.id, "static", f"{c.id}.js"), encoding="utf-8") as f:
                morceaux.append(f"/* === {c.id} === */\ntry {{\n{f.read()}\n}} catch (e) {{ console.error(e); }}\n")
    return "".join(morceaux)


def dossiers_statiques() -> list[str]:
    base = os.path.dirname(__file__)
    return [os.path.join(base, mid, "static") for mid in MODULES if os.path.isdir(os.path.join(base, mid, "static"))]


def problemes() -> list[str]:
    """Ce que chaque module signale pour /statut (phrases courtes). Vide = tout va bien."""
    sortie: list[str] = []
    for c in tous():
        if c.statut:
            try:
                sortie += c.statut() or []
            except Exception as exc:  # noqa: BLE001
                sortie.append(f"Module {c.titre} : vérification impossible ({exc.__class__.__name__}).")
    return sortie
