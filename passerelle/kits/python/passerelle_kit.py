"""passerelle_kit.py : le kit Python d'un site de la Passerelle (Flask). Étape 3 du panel.

Il donne à un site, en quelques lignes, tout ce que la Passerelle attend de lui :
les adresses standard (ARCHITECTURE.md §7), l'interface commune servie depuis la copie de l'agent,
la page Paramètres commune avec les sections du site, la vérification de la personne connectée
(clé du site, module Identité), la maintenance, les erreurs, l'export et l'import.

    from passerelle_kit import Kit, Reglage

    kit = Kit(app, id="essai", nom="Essai", identite="plusieurs")
    kit.section("essai", "Essai", icone="sparkle", reglages=[
        Reglage("essai_titre", "texte", "Bonjour", "Le titre de la page", aide="Affiché en haut de l'accueil."),
        Reglage("essai_actif", "interrupteur", True, "Montrer la carte d'essai"),
        Reglage("essai_couleur", "liste", "lavande", "Couleur de la carte", choix=[("lavande", "Lavande"), ("rose", "Rose")]),
    ])
    kit.reglage("essai_titre")      # la valeur enregistrée, sinon ESSAI_TITRE du .env, sinon le défaut

Chaque page du site met deux lignes dans son <head> :
    <link rel="stylesheet" href="/commun/v1/commun.css">
    <script src="/commun/v1/commun.js"></script>
et la page Paramètres un seul élément : <div data-commun-parametres></div>.

Besoin de passerelle_auth.py (le kit d'identification, hub/hub/static/kit/) à côté, ou dans le chemin Python.

Variables d'environnement (en plus de celles de passerelle_auth.py) :
  PASSERELLE_SITE_JSON   site.json écrit par l'agent (défaut /var/lib/passerelle-agent/site.json) ;
                         la copie de l'interface commune est à côté (dossier commun/)
  PASSERELLE_DONNEES     dossier des données du kit (réglages, erreurs) ; défaut : celui passé à Kit()
"""

from __future__ import annotations

import collections
import hmac
import json
import os
import re
import threading
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import wraps
from html import escape
from pathlib import Path
from typing import Any, Callable

from flask import Response, abort, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import passerelle_auth as pa

VERSION_KIT = "0.1.0"
VERSIONS_COMMUNES = ("v1",)
TYPES = ("texte", "nombre", "interrupteur", "liste")

# Modules communs qu'un site peut avoir (mêmes noms que le catalogue du hub, modules/panel).
MODULES_COMMUNS = ("parametres", "apparence", "identite", "ecran_accueil", "donnees", "maj", "version",
                   "journal", "statut", "aide", "maintenance")


@dataclass
class Reglage:
    """Un réglage déclaré en une ligne : il s'affiche comme les réglages communs (bulle « ? » comprise)."""
    cle: str
    type: str
    defaut: Any
    phrase: str
    aide: str = ""
    choix: list = field(default_factory=list)   # liste : [(valeur, libellé), …]
    min: float | None = None
    max: float | None = None
    sous: str = ""

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", self.cle):
            raise ValueError(f"Réglage « {self.cle} » : nom en minuscules, chiffres et _ seulement")
        if self.type not in TYPES:
            raise ValueError(f"Réglage « {self.cle} » : type « {self.type} » inconnu ({', '.join(TYPES)})")
        if self.type == "liste" and not self.choix:
            raise ValueError(f"Réglage « {self.cle} » : une liste a besoin de choix")
        self.choix = [list(c) if isinstance(c, (list, tuple)) else [c, c] for c in self.choix]

    def lire_texte(self, brut: str) -> Any:
        """Une valeur venue du .env (texte) dans le bon type ; ValueError sinon."""
        if self.type == "interrupteur":
            return brut.strip().lower() in ("1", "oui", "true", "vrai", "on")
        return self.verifier(brut)

    def verifier(self, v: Any) -> Any:
        """La valeur dans le bon type, ou ValueError avec une phrase lisible."""
        if self.type == "interrupteur":
            if not isinstance(v, bool):
                raise ValueError("oui ou non attendu")
            return v
        if self.type == "nombre":
            if isinstance(v, bool):
                raise ValueError("un nombre attendu")
            try:
                n = float(v)
            except (TypeError, ValueError):
                raise ValueError("un nombre attendu") from None
            if n != n or n in (float("inf"), float("-inf")):
                raise ValueError("un nombre attendu")
            if (self.min is not None and n < self.min) or (self.max is not None and n > self.max):
                raise ValueError(f"entre {self.min} et {self.max}")
            return int(n) if n.is_integer() else n
        if self.type == "liste":
            if str(v) not in [str(c[0]) for c in self.choix]:
                raise ValueError("un des choix proposés")
            return next(c[0] for c in self.choix if str(c[0]) == str(v))
        if not isinstance(v, str) or len(v) > 2000:
            raise ValueError("un texte de 2000 signes au plus")
        return v.strip()


@dataclass
class Section:
    id: str
    titre: str
    icone: str = "gear"
    groupe: str = "site"
    sous: str = ""
    intro: str = ""
    reglages: list[Reglage] = field(default_factory=list)
    libre: bool = False     # dessinée par le site lui-même (Commun.section(id, fonction) dans sa page)
    admin: bool = True      # réglages du site : admins (et hub) seulement, par défaut


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ecrire_atomique(chemin: Path, contenu: str) -> None:
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(contenu, encoding="utf-8")
    os.replace(tmp, chemin)


class Kit:
    def __init__(self, app, *, id: str, nom: str, donnees: str | os.PathLike = "donnees",  # noqa: A002
                 identite: str = "plusieurs", nouveautes: str = "nouveautes.json", icones: str = "",
                 couleur_fond: str = "#0b0f17", modules: dict | None = None, publics: tuple = ()):
        if identite not in ("seul", "plusieurs"):
            raise ValueError("identite : « seul » (Moi seul) ou « plusieurs » (Plusieurs personnes)")
        self.app, self.id, self.nom = app, id, nom
        self.identite_defaut = identite
        self.dossier = Path(os.environ.get("PASSERELLE_DONNEES") or donnees).resolve()
        self.dossier.mkdir(parents=True, exist_ok=True)
        racine = Path(app.root_path)
        self.fichier_nouveautes = (racine / nouveautes) if not os.path.isabs(nouveautes) else Path(nouveautes)
        self.dossier_icones = (racine / icones) if icones else racine / "static" / "icones"
        self.couleur_fond = couleur_fond
        self.publics = tuple(publics)
        self.sections: list[Section] = []
        # Modules que le site SAIT faire, avec leurs options par défaut. Le hub les allume ou les coupe
        # (site.json) ; une option du hub passe avant celle d'ici. Aucune valeur bloquée.
        self.modules: dict[str, dict] = {m: {} for m in MODULES_COMMUNS if m != "donnees"}
        for m, opts in (modules or {}).items():
            if opts is False:
                self.modules.pop(m, None)
            else:
                self.modules[m] = dict(opts or {})
        self._exporter: Callable | None = None
        self._importer: Callable | None = None
        self._verrou = threading.Lock()
        self._erreurs = collections.deque(maxlen=200)
        self._charger_erreurs()
        self._brancher()

    # ------------------------------------------------------------ déclarations du site
    def section(self, id: str, titre: str, **kw) -> Section:  # noqa: A002
        s = Section(id, titre, **kw)
        if any(x.id == id for x in self.sections):
            raise ValueError(f"Section « {id} » déjà déclarée")
        self.sections.append(s)
        return s

    def donnees(self, exporter: Callable[[], Any], importer: Callable[[Any, bool], str] | None = None,
                **options) -> None:
        """Module « Mes données » : exporter() rend les données ; importer(donnees, confirmer) rend
        l'aperçu (confirmer=False) puis fait l'import (confirmer=True) et rend un message."""
        self._exporter, self._importer = exporter, importer
        self.modules["donnees"] = {"import": importer is not None, **options}

    # ------------------------------------------------------------ site.json et modules
    def site_json(self) -> dict | None:
        return pa.site_json()

    def module(self, m: str) -> dict | None:
        """{"actif": bool, "options": {...}} pour un module que le site sait faire, sinon None.
        Sans site.json (site pas encore branché) : tout ce que le site sait faire est allumé."""
        if m not in self.modules:
            return None
        sj = self.site_json() or {}
        venu = (sj.get("modules") or {}).get(m) if isinstance(sj.get("modules"), dict) else None
        options = dict(self.modules[m])
        actif = True
        if isinstance(venu, dict):
            actif = bool(venu.get("actif", True))
            if isinstance(venu.get("options"), dict):
                options.update(venu["options"])
        return {"actif": actif, "options": options}

    def actif(self, m: str) -> bool:
        x = self.module(m)
        return bool(x and x["actif"])

    def mode_identite(self) -> str:
        x = self.module("identite")
        mode = (x or {}).get("options", {}).get("mode", self.identite_defaut) if x and x["actif"] else "seul"
        return mode if mode in ("seul", "plusieurs") else self.identite_defaut

    def groupe_admins(self) -> str:
        sj = self.site_json() or {}
        g_ = (sj.get("groupes") or {}).get("admins") if isinstance(sj.get("groupes"), dict) else None
        return g_ or os.environ.get("PASSERELLE_GROUPE_ADMINS", "authentik Admins")

    def maintenance(self) -> dict:
        sj = self.site_json() or {}
        m = sj.get("maintenance") if isinstance(sj.get("maintenance"), dict) else {}
        return {"actif": bool(m.get("actif")), "message": str(m.get("message") or ""), "fin": m.get("fin")}

    def version(self) -> str:
        try:
            l = json.loads(self.fichier_nouveautes.read_text(encoding="utf-8"))
            return str(l[0].get("version") or "") if isinstance(l, list) and l else ""
        except (OSError, ValueError, AttributeError):
            return ""

    # ------------------------------------------------------------ qui appelle
    def _hub(self) -> bool:
        """Le hub, avec le jeton du site (Authorization: Bearer), comparé à temps constant."""
        if "_pk_hub" not in g:
            auth = request.headers.get("Authorization", "")
            jeton = str((self.site_json() or {}).get("jeton") or "")
            g._pk_hub = bool(len(jeton) >= 20 and auth.startswith("Bearer ")
                             and hmac.compare_digest(auth[7:].strip().encode(), jeton.encode()))
        return g._pk_hub

    def utilisateur(self) -> pa.Utilisateur | None:
        """La personne connectée (clé du site vérifiée), ou None."""
        if "_pk_u" not in g:
            g._pk_u = pa.lire_utilisateur(request.headers)
        return g._pk_u

    def est_admin(self) -> bool:
        u = self.utilisateur()
        return bool(u and self.groupe_admins() in u.groupes)

    def proprietaire(self) -> str:
        """À qui sont les données : « moi » en mode Moi seul, l'adresse de la personne sinon."""
        u = self.utilisateur()
        if self.mode_identite() == "seul" or u is None:
            return "moi"
        return u.email.lower()

    def moi(self) -> dict | None:
        u = self.utilisateur()
        if u is None:
            return None
        if self.mode_identite() == "seul":
            # Moi seul : le site ne se sert pas de qui est connecté (ni Mon compte, ni données par personne).
            return {"email": "", "nom": "", "admin": self.est_admin(), "seul": True}
        return {"email": u.email, "nom": u.nom, "admin": self.est_admin(), "seul": False}

    # ------------------------------------------------------------ réglages
    def _fichier_reglages(self) -> Path:
        return self.dossier / "reglages.json"

    def _reglages_enregistres(self) -> dict:
        try:
            d = json.loads(self._fichier_reglages().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _tous_reglages(self) -> dict[str, Reglage]:
        return {r.cle: r for s in self.sections for r in s.reglages}

    def reglage(self, cle: str) -> Any:
        """Enregistré (Paramètres, depuis le site ou le hub) > .env (CLE en majuscules) > défaut."""
        r = self._tous_reglages().get(cle)
        if r is None:
            raise KeyError(cle)
        enr = self._reglages_enregistres()
        if cle in enr:
            return enr[cle]
        env = os.environ.get(cle.upper())
        if env is not None:
            try:
                return r.lire_texte(env)
            except ValueError:
                pass
        return r.defaut

    def valeurs(self, admin: bool = True) -> dict:
        return {r.cle: self.reglage(r.cle) for s in self.sections if admin or not s.admin for r in s.reglages}

    def enregistrer(self, changes: dict) -> dict:
        """Vérifie puis enregistre ; ValueError (message lisible) si un réglage est refusé."""
        tous = self._tous_reglages()
        propres = {}
        for cle, v in changes.items():
            r = tous.get(cle)
            if r is None:
                raise ValueError(f"Réglage inconnu : {cle}")
            try:
                propres[cle] = r.verifier(v)
            except ValueError as e:
                raise ValueError(f"{r.phrase} : {e}") from None
        with self._verrou:
            enr = self._reglages_enregistres()
            enr.update(propres)
            _ecrire_atomique(self._fichier_reglages(), json.dumps(enr, ensure_ascii=False, indent=1))
        return propres

    # ------------------------------------------------------------ erreurs (Journal et erreurs, /statut)
    def _fichier_erreurs(self) -> Path:
        return self.dossier / "erreurs.jsonl"

    def _charger_erreurs(self) -> None:
        try:
            for ligne in self._fichier_erreurs().read_text(encoding="utf-8").splitlines()[-200:]:
                try:
                    self._erreurs.append(json.loads(ligne))
                except ValueError:
                    pass
        except OSError:
            pass

    def noter_erreur(self, message: str, detail: str = "", chemin: str = "") -> None:
        e = {"quand": _maintenant_iso(), "t": time.time(), "message": message[:500], "detail": detail[-4000:],
             "chemin": chemin[:200], "version": self.version()}
        with self._verrou:
            self._erreurs.append(e)
            try:
                _ecrire_atomique(self._fichier_erreurs(),
                                 "\n".join(json.dumps(x, ensure_ascii=False) for x in self._erreurs) + "\n")
            except OSError:
                pass

    def erreurs(self) -> list[dict]:
        return list(reversed(self._erreurs))[:50]

    # ------------------------------------------------------------ relais vers le hub
    def _relayer(self, methode: str, chemin: str, corps: dict | None = None) -> tuple[int, dict]:
        sj = self.site_json() or {}
        hub, jeton, u = str(sj.get("hub") or ""), str(sj.get("jeton") or ""), self.utilisateur()
        if not hub.startswith(("https://", "http://127.0.0.1", "http://localhost")) or not jeton or u is None:
            return 503, {"ok": False, "erreur": "La Passerelle n'est pas branchée à ce site."}
        req = urllib.request.Request(hub.rstrip("/") + chemin, method=methode,
                                     data=json.dumps(corps).encode() if corps is not None else None,
                                     headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json",
                                              "Accept": "application/json", "User-Agent": f"passerelle-kit/{VERSION_KIT}",
                                              "X-Passerelle-Pour": u.email,
                                              "X-Passerelle-Groupes": "|".join(u.groupes)})
        try:
            with urllib.request.urlopen(req, timeout=4) as r:   # noqa: S310 (adresse du hub, de site.json)
                return r.status, json.loads(r.read(1 << 20) or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read(1 << 16) or b"{}")
            except ValueError:
                return e.code, {"ok": False, "erreur": f"La Passerelle a répondu {e.code}."}
        except (OSError, ValueError):
            return 502, {"ok": False, "erreur": "La Passerelle ne répond pas."}

    # ------------------------------------------------------------ contrat
    def contrat(self) -> dict:
        hub = self._hub()
        admin = hub or self.est_admin()
        sj = self.site_json() or {}
        sections = []
        for s in self.sections:
            if s.admin and not admin:
                continue
            d = asdict(s)
            d["reglages"] = [{k: v for k, v in asdict(r).items() if v not in (None, "", [])} | {"defaut": r.defaut}
                             for r in s.reglages]
            sections.append(d)
        return {
            "ok": True, "format": 1, "kit": VERSION_KIT,
            "site": {"id": str(sj.get("site") or self.id), "nom": self.nom, "version": self.version(),
                     "hub": str(sj.get("hub") or "")},
            "moi": None if hub else self.moi(),
            "identite": {"mode": self.mode_identite()},
            "modules": {m: self.module(m) for m in self.modules},
            "sections": sections,
            "valeurs": self.valeurs(admin=admin),
            "maintenance": self.maintenance(),
        }

    # ------------------------------------------------------------ pages d'attente
    def _page(self, titre: str, texte: str, statut: int) -> Response:
        html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{escape(titre)} · {escape(self.nom)}</title>
<link rel="stylesheet" href="/commun/v1/commun.css"><script src="/commun/v1/commun.js"></script></head>
<body><main class="cm-attente"><div class="carte"><svg class="i s22 acc" aria-hidden="true"><use href="/commun/v1/icones.svg#i-wrench"/></svg>
<h1>{escape(titre)}</h1><p>{escape(texte)}</p></div></main></body></html>"""
        return Response(html, status=statut, mimetype="text/html", headers={"Retry-After": "120", "Cache-Control": "no-store"})

    # ------------------------------------------------------------ branchement Flask
    def _public(self, chemin: str) -> bool:
        if chemin in ("/sante", "/statut", "/manifest.webmanifest", "/sw.js", "/favicon.ico", "/apple-touch-icon.png"):
            return True
        if chemin.startswith("/commun/") or re.fullmatch(r"/icone-(192|512|maskable)\.png", chemin):
            return True
        return any(chemin == p or chemin.startswith(p.rstrip("/") + "/") for p in self.publics)

    def _brancher(self) -> None:
        app, kit = self.app, self

        def refus(code: int, texte: str):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "erreur": texte}), code
            return kit._page("Accès refusé" if code != 401 else "Connexion requise", texte, code)

        @app.before_request
        def _garde():
            chemin = request.path
            if kit._public(chemin):
                return None
            hub = chemin.startswith("/api/commun/") and kit._hub()
            if not hub and kit.utilisateur() is None:
                return refus(401, "Passe par la Passerelle pour ouvrir ce site.")
            if request.method not in ("GET", "HEAD", "OPTIONS") and chemin.startswith("/api/commun/") \
                    and not hub and request.headers.get("X-Site") != "1":
                return refus(403, "Appel refusé (en-tête X-Site manquant).")
            mt = kit.maintenance()
            if mt["actif"] and kit.actif("maintenance") and not hub and not kit.est_admin():
                if chemin.startswith("/api/"):
                    return jsonify({"ok": False, "erreur": "Maintenance en cours.", "maintenance": mt}), 503
                return kit._page("Maintenance en cours", mt["message"] or "Le site revient très vite.", 503)
            return None

        @app.errorhandler(Exception)
        def _erreur(e):
            if isinstance(e, HTTPException):
                return e
            kit.noter_erreur(f"{type(e).__name__} : {e}", traceback.format_exc(), request.path)
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "erreur": "Erreur du site : elle est notée dans le journal."}), 500
            return kit._page("Oups", "Une erreur est arrivée. Elle est notée dans le journal du site.", 500)

        def hub_ou_admin(f):
            @wraps(f)
            def emballe(*a, **kw):
                if not (kit._hub() or kit.est_admin()):
                    return refus(403, "Réservé aux administrateurs.")
                return f(*a, **kw)
            return emballe

        def regle(chemin, nom, f, methodes=("GET",)):
            app.add_url_rule(chemin, f"passerelle_{nom}", f, methods=list(methodes))

        # --- santé et statut (le hub, par l'adresse locale)
        regle("/sante", "sante", lambda: Response("ok", mimetype="text/plain"))

        def statut():
            limite = time.time() - 3600
            problemes = []
            if (kit.site_json() == {}):
                problemes.append("site.json illisible : le site refuse tout le monde")
            if not (kit._dossier_commun() / "v1" / "manifeste.json").exists():
                problemes.append("Interface commune pas encore copiée par l'agent")
            return jsonify({"ok": not problemes, "version": kit.version(), "maintenance": kit.maintenance()["actif"],
                            "problemes": problemes, "erreurs_1h": sum(1 for e in kit._erreurs if e.get("t", 0) > limite)})
        regle("/statut", "statut", statut)

        # --- contrat, version, réglages
        regle("/api/commun/contrat", "contrat", lambda: jsonify(kit.contrat()))
        regle("/api/commun/version", "version", lambda: jsonify({"ok": True, "version": kit.version()}))

        @hub_ou_admin
        def reglages():
            if request.method == "GET":
                return jsonify({"ok": True, "valeurs": kit.valeurs()})
            corps = request.get_json(silent=True) or {}
            changes = corps.get("valeurs") if isinstance(corps.get("valeurs"), dict) else None
            if not changes:
                return jsonify({"ok": False, "erreur": "Aucun réglage reçu."}), 422
            try:
                kit.enregistrer(changes)
            except ValueError as e:
                return jsonify({"ok": False, "erreur": str(e)}), 422
            return jsonify({"ok": True, "valeurs": kit.valeurs()})
        regle("/api/commun/reglages", "reglages", reglages, ("GET", "PUT"))

        # --- relais vers la Passerelle (compte de la personne)
        def apparence():
            if kit.utilisateur() is None or not kit.actif("apparence"):
                return jsonify({"ok": False, "erreur": "Personne connectée requise."}), 403
            if request.method == "GET":
                code, d = kit._relayer("GET", "/api/site/v1/apparence")
            else:
                code, d = kit._relayer("PUT", "/api/site/v1/apparence", request.get_json(silent=True) or {})
            return jsonify(d), code
        regle("/api/commun/apparence", "apparence", apparence, ("GET", "PUT"))

        def mes_sites():
            if kit.utilisateur() is None:
                return jsonify({"ok": False, "erreur": "Personne connectée requise."}), 403
            code, d = kit._relayer("GET", "/api/site/v1/mes-sites")
            return jsonify(d), code
        regle("/api/commun/mes-sites", "mes_sites", mes_sites)

        # --- erreurs et nouveautés
        regle("/api/commun/erreurs", "erreurs", hub_ou_admin(lambda: jsonify({"ok": True, "erreurs": kit.erreurs()})))

        def nouveautes():
            try:
                l = json.loads(kit.fichier_nouveautes.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                l = []
            return jsonify({"ok": True, "nouveautes": l if isinstance(l, list) else []})
        regle("/api/commun/nouveautes", "nouveautes", nouveautes)

        # --- Mes données (format commun <site>-export/1)
        @hub_ou_admin
        def exporter():
            if not kit.actif("donnees") or kit._exporter is None:
                return refus(404, "Mes données est coupé pour ce site.")
            corps = {"format": f"{kit.id}-export/1", "site": kit.id, "version": kit.version(),
                     "date": _maintenant_iso(), "donnees": kit._exporter()}
            nom = f"{kit.id}-export-{datetime.now().strftime('%Y-%m-%d')}.json"
            return Response(json.dumps(corps, ensure_ascii=False, indent=1), mimetype="application/json",
                            headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"})
        regle("/api/commun/donnees/export", "exporter", exporter)

        @hub_ou_admin
        def importer():
            m = kit.module("donnees")
            if not m or not m["actif"] or kit._importer is None or m["options"].get("import") is False:
                return jsonify({"ok": False, "erreur": "L'import est coupé pour ce site."}), 403
            corps = request.get_json(silent=True) or {}
            d = corps.get("donnees")
            if not isinstance(d, dict) or d.get("format") != f"{kit.id}-export/1":
                return jsonify({"ok": False, "erreur": f"Ce fichier n'est pas un export de {kit.nom}."}), 422
            try:
                if corps.get("confirmer") is True:
                    return jsonify({"ok": True, "message": kit._importer(d["donnees"], True) or "Import fait."})
                return jsonify({"ok": True, "apercu": kit._importer(d["donnees"], False) or "Importer ce fichier ?"})
            except ValueError as e:
                return jsonify({"ok": False, "erreur": str(e)}), 422
        regle("/api/commun/donnees/import", "importer", importer, ("POST",))

        # --- interface commune, depuis la copie de l'agent
        def commun(version, chemin):
            if version not in VERSIONS_COMMUNES or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*", chemin):
                abort(404)
            dossier = kit._dossier_commun() / version
            if not (dossier / "manifeste.json").exists():
                return Response("Interface commune pas encore copiée par l'agent.", status=503, mimetype="text/plain")
            r = send_from_directory(dossier, chemin, max_age=0)
            r.headers["Cache-Control"] = "no-cache"
            return r
        regle("/commun/<version>/<path:chemin>", "commun", commun)

        # --- appli sur l'écran d'accueil (règle PWA de la charte)
        def manifeste():
            m = {"name": kit.nom, "short_name": kit.nom[:12], "start_url": "/", "scope": "/", "display": "standalone",
                 "lang": "fr", "theme_color": kit.couleur_fond, "background_color": kit.couleur_fond,
                 "icons": [{"src": "/icone-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                           {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                           {"src": "/icone-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
            return Response(json.dumps(m, ensure_ascii=False), mimetype="application/manifest+json")
        regle("/manifest.webmanifest", "manifeste", manifeste)

        def icone(nom):
            r = send_from_directory(kit.dossier_icones, nom, max_age=86400)
            return r
        for nom in ("icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png"):
            app.add_url_rule(f"/{nom}", f"passerelle_icone_{nom}", lambda nom=nom: icone(nom))
        app.add_url_rule("/favicon.ico", "passerelle_favicon", lambda: icone("icone-192.png"))

        def sw():
            r = commun("v1", "sw.js")
            r.headers["Service-Worker-Allowed"] = "/"
            return r
        regle("/sw.js", "sw", sw)

    def _dossier_commun(self) -> Path:
        return Path(os.environ.get("PASSERELLE_SITE_JSON", "/var/lib/passerelle-agent/site.json")).parent / "commun"
