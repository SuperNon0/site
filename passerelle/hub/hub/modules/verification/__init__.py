"""Vérification en un clic (panel 2.8) : les points de la charte qu'une machine peut tester, sur un site
ou sur tous. Chaque point rend une coche, une croix ou « pas vérifiable », une phrase, et son numéro dans
charte/VERIFICATION.md. Le reste de la liste (style, textes, code) se vérifie avec Claude (« vérifie le
site X »).

Le hub parle au site par son adresse locale (comme Authentik), et teste l'adresse publique sans cookie
pour les fichiers qui doivent s'ouvrir sans connexion. Lecture seule : uniquement des GET.
"""

from __future__ import annotations

import json
import re
import struct
import zlib
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests
from flask import jsonify

from ...db import get_db, journaliser
from ...identite import admin, visiteur
from ...outils import cfg, json_err, qui, tache_unique
from .. import Contrat, blueprint

bp = blueprint("verification", __name__)
DELAI = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS verifications (
    site_id   INTEGER PRIMARY KEY,
    le        TEXT NOT NULL DEFAULT (datetime('now')),
    resultats TEXT NOT NULL DEFAULT '[]'
);
"""

# (id, numéro dans charte/VERIFICATION.md, titre). Seulement les points utiles à Noë (17/12/2026) : le site marche,
# il est bien protégé, il s'installe en appli, il suit le hub. Les points purement techniques (?v=, version X.Y.Z,
# page Paramètres, bas de barre) sont retirés : la charte les garde pour Claude (« vérifie le site X »).
POINTS = [
    ("agent", "Panel", "Agent connecté et à jour"),
    ("sante", "E1", "Le site répond"),
    ("statut", "E2", "Le site ne signale aucun problème"),
    ("entetes", "A3", "Personne ne peut se faire passer pour quelqu'un d'autre"),
    ("manifeste", "D1", "Installable en appli"),
    ("icones", "D2", "Icônes de l'appli"),
    ("apple", "D3", "Icône de l'iPhone"),
    ("sw", "D4", "Marche comme une appli"),
    ("publics", "D5", "Icône visible avant la connexion"),
    ("commun", "Panel", "Interface commune à jour"),
    ("mcp", "E4", "Claude peut se connecter"),
    ("surcharge", "B17", "Suit le style du hub"),
    ("barre", "G4", "Barre posée par le hub"),
]
TITRES = {p[0]: (p[1], p[2]) for p in POINTS}


# ------------------------------------------------------------------ outils
class _Tete(HTMLParser):
    """Les liens, scripts et blocs <style> d'une page (head et body)."""

    def __init__(self):
        super().__init__()
        self.liens: list[dict] = []
        self.scripts: list[str] = []
        self.styles: list[str] = []
        self._dans_style = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "link":
            self.liens.append(a)
        elif tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        elif tag == "style":
            self._dans_style = True
            self.styles.append("")

    def handle_endtag(self, tag):
        if tag == "style":
            self._dans_style = False

    def handle_data(self, data):
        if self._dans_style:
            self.styles[-1] += data


# B17 (Noë, 10/12/2026) : une modification sur le hub doit changer tous les sites. Un site ne redéfinit donc
# JAMAIS les éléments communs d'Encre : il ajoute ses propres composants (ses propres classes) par-dessus.
COMMUNS = ("tabbar", "tab", "side", "side-it", "top", "pages", "feuille", "voile", "toasts", "toast", "q")
JETONS = ("bg", "surface", "card", "pop", "creux", "line", "line2", "text", "soft", "muted", "accent", "acc-dim",
          "acc-line", "ok", "ok-ink", "ok-dim", "prog", "prog-ink", "danger", "warn", "glass", "scrim", "tab-h",
          "tt", "f-title", "f-body", "f-mono")
ETATS = ("on", "ouvert", "actif", "off")   # classes d'état d'Encre : « .tab.on » reste une redéfinition
_RE_COMMUN = re.compile(r"\.(" + "|".join(re.escape(c) for c in COMMUNS) + r")(?![\w-])")
_RE_JETON = re.compile(r"(?<![\w-])--(" + "|".join(re.escape(j) for j in JETONS) + r")\s*:")


def surcharges(css: str) -> list[str]:
    """Ce qu'une feuille de style d'un site redéfinit d'Encre : classes communes, jetons, flou maison."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    trouve: list[str] = []
    for sel in re.findall(r"([^{}@;]+)\{", css):
        for morceau in re.split(r"[\s>+~,]+", sel):
            communs = [m.group(1) for m in _RE_COMMUN.finditer(morceau)]
            if not communs:
                continue
            # Permis : une classe à soi posée sur l'élément commun (« .feuille.bp-aide »), c'est l'emplacement prévu.
            autres = [c for c in re.findall(r"\.([\w-]+)", morceau) if c not in COMMUNS and c not in ETATS]
            if autres:
                continue
            for c in communs:
                if "." + c not in trouve:
                    trouve.append("." + c)
    for m in _RE_JETON.finditer(css):
        if "--" + m.group(1) not in trouve:
            trouve.append("--" + m.group(1))
    if "backdrop-filter" in css:
        trouve.append("flou maison (backdrop-filter)")
    return trouve


def png_infos(b: bytes) -> tuple[int, int, bool] | None:
    """(largeur, hauteur, transparence) d'un PNG ; None si ce n'est pas un PNG lisible."""
    if len(b) < 33 or b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h, prof, type_ = struct.unpack(">IIBB", b[16:26])
    entrelace = b[28]
    pos, donnees, trns = 8, b"", False
    while pos + 8 <= len(b):
        n, nom = struct.unpack(">I4s", b[pos:pos + 8])
        if nom == b"IDAT":
            donnees += b[pos + 8:pos + 8 + n]
        elif nom == b"tRNS":
            trns = True
        pos += 12 + n
    if type_ in (0, 2):
        return w, h, trns
    if type_ == 3:
        return w, h, trns
    if type_ not in (4, 6) or prof != 8 or entrelace:
        return w, h, True                   # canal alpha qu'on ne sait pas lire : on le compte comme transparent
    # Canal alpha : transparent seulement si un pixel n'est pas plein (on dé-filtre les lignes).
    bpp = 4 if type_ == 6 else 2
    try:
        brut = zlib.decompress(donnees)
    except zlib.error:
        return None
    ligne = w * bpp
    avant = bytearray(ligne)
    for y in range(h):
        f = brut[y * (ligne + 1)]
        cur = bytearray(brut[y * (ligne + 1) + 1:(y + 1) * (ligne + 1)])
        for x in range(ligne):
            a = cur[x - bpp] if x >= bpp else 0
            up = avant[x]
            c = avant[x - bpp] if x >= bpp else 0
            if f == 1:
                cur[x] = (cur[x] + a) & 255
            elif f == 2:
                cur[x] = (cur[x] + up) & 255
            elif f == 3:
                cur[x] = (cur[x] + ((a + up) >> 1)) & 255
            elif f == 4:
                p = a + up - c
                pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                cur[x] = (cur[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        if any(v != 255 for v in cur[bpp - 1::bpp]):
            return w, h, True
        avant = cur
    return w, h, False


def _r(ok, phrase: str) -> dict:
    return {"ok": ok, "phrase": phrase}


class Verif:
    def __init__(self, site_id: int):
        from ..agents import agent, site_info
        self.site_id = site_id
        self.info = site_info(site_id) or {}
        self.agent = agent(site_id)
        self.base = (self.info.get("cible") or "").rstrip("/")
        self.public = (self.info.get("lien") or "").rstrip("/")
        self.s = requests.Session()
        self.joignable = False
        self._page = None
        self._manifeste = None

    # Appels -------------------------------------------------------
    def get(self, chemin, entetes=None, base=None):
        return self.s.get((base or self.base) + chemin, headers=entetes or {}, timeout=DELAI, allow_redirects=False)

    def entetes_admin(self) -> dict:
        c = cfg()
        try:
            email = visiteur().email or "verification@passerelle"
        except Exception:  # noqa: BLE001  (tâche de fond : pas de visiteur)
            email = "verification@passerelle"
        return {"X-Passerelle-Cle": self.agent["cle"] if self.agent else "", "X-Authentik-Email": email,
                "X-Authentik-Username": email, "X-Authentik-Name": "Vérification du hub",
                "X-Authentik-Groups": c.GROUPE_ADMINS}

    def page(self):
        if self._page is None:
            r = self.get("/", self.entetes_admin())
            t = _Tete()
            if r.status_code == 200 and "html" in r.headers.get("Content-Type", ""):
                t.feed(r.text)
            self._page = (r, t)
        return self._page

    def manifeste(self):
        if self._manifeste is None:
            r = self.get("/manifest.webmanifest")
            try:
                self._manifeste = r.json() if r.status_code == 200 else {}
            except ValueError:
                self._manifeste = {}
        return self._manifeste

    # Points -------------------------------------------------------
    def agent_(self):
        from ..agents import version_agent_servie
        a = self.agent
        if not a or a["revoque"]:
            return _r(False, "Aucun agent branché : onglet Clé de la fiche du site.")
        if not a["connecte"]:
            return _r(False, "L'agent ne donne plus de nouvelles (LXC éteint ou service arrêté).")
        voulue = version_agent_servie()
        if voulue and a["version"] != voulue:
            return _r(False, f"L'agent a la version {a['version'] or '?'}, la bonne est {voulue} (il se met à jour seul).")
        return _r(True, f"Connecté, version {a['version']}.")

    def sante(self):
        r = self.get("/sante")
        if r.status_code == 200 and r.text.strip().lower() == "ok":
            return _r(True, "Répond « ok » sans connexion.")
        return _r(False, f"/sante répond {r.status_code} au lieu de « ok ».")

    def statut(self):
        r = self.get("/statut")
        try:
            d = r.json()
        except ValueError:
            return _r(False, f"/statut ne répond pas en JSON ({r.status_code}).")
        if r.status_code != 200 or "ok" not in d or not isinstance(d.get("problemes"), list):
            return _r(False, "/statut ne suit pas le format commun ({ok, problemes}).")
        if d["problemes"]:
            return _r(False, "Le site signale : " + " ; ".join(map(str, d["problemes"]))[:300])
        return _r(True, f"Aucun problème (version {d.get('version') or '?'}).")

    def version(self):
        """Règle de Noë : X.Y.Z. Grosse mise à jour +0.1.0, petite correction +0.0.1, 1.0.0 quand le site est validé."""
        try:
            v = str(self.get("/statut").json().get("version") or "")
        except ValueError:
            return _r(False, "/statut ne répond pas en JSON.")
        if not v:
            return _r(False, "Pas de version : la première entrée de nouveautes.json doit en avoir une (0.1.0).")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v):
            return _r(False, f"Version « {v} » : il faut trois nombres, X.Y.Z (ex. {v.rstrip('.') + '.0' if v.count('.') == 1 else '0.1.0'}).")
        return _r(True, f"Version {v}.")

    def entetes(self):
        faux = {"X-Passerelle-Cle": "pas-la-bonne-cle", "X-Authentik-Email": "intrus@exemple.fr",
                "X-Authentik-Username": "intrus", "X-Authentik-Groups": cfg().GROUPE_ADMINS}
        for chemin in ("/", "/api/commun/contrat"):
            r = self.get(chemin, faux)
            if r.status_code not in (401, 403):
                return _r(False, f"De faux en-têtes ouvrent {chemin} ({r.status_code}) : le site croit n'importe qui.")
        return _r(True, "Sans la bonne clé, le site répond 401.")

    def manifeste_(self):
        m = self.manifeste()
        if not m:
            return _r(False, "/manifest.webmanifest manque ou n'est pas du JSON.")
        manque = [k for k in ("name", "short_name", "start_url", "scope", "display", "theme_color", "background_color")
                  if not m.get(k)]
        if manque:
            return _r(False, "Il manque : " + ", ".join(manque) + ".")
        if m.get("display") != "standalone":
            return _r(False, f"display vaut « {m.get('display')} » au lieu de « standalone ».")
        return _r(True, "Complet.")

    def _png(self, src):
        r = self.get(urljoin("/", src))
        return png_infos(r.content) if r.status_code == 200 else None

    def icones(self):
        icones = self.manifeste().get("icons") or []
        voulues = {"192x192 any": False, "512x512 any": False, "512x512 maskable": False}
        problemes = []
        for i in icones[:10]:
            taille, but = str(i.get("sizes", "")), str(i.get("purpose") or "any")
            infos = self._png(str(i.get("src", "")))
            if infos is None:
                problemes.append(f"{i.get('src')} illisible")
                continue
            w, h, _ = infos
            if f"{w}x{h}" != taille:
                problemes.append(f"{i.get('src')} fait {w}×{h} au lieu de {taille}")
                continue
            for b in but.split():
                if f"{taille} {b}" in voulues:
                    voulues[f"{taille} {b}"] = True
        manque = [k for k, v in voulues.items() if not v]
        if manque or problemes:
            return _r(False, "; ".join(problemes + [f"il manque l'icône {k}" for k in manque]) + ".")
        return _r(True, "192, 512 et maskable, aux bonnes tailles.")

    def apple(self):
        infos = self._png("/apple-touch-icon.png")
        if infos is None:
            return _r(False, "/apple-touch-icon.png manque ou n'est pas un PNG.")
        w, h, transp = infos
        if (w, h) != (180, 180):
            return _r(False, f"L'icône Apple fait {w}×{h} au lieu de 180×180.")
        if transp:
            return _r(False, "L'icône Apple a de la transparence : l'iPhone la montrera sur fond noir.")
        _, t = self.page()
        if any("apple-touch-icon" in l.get("rel", "") for l in t.liens):
            return _r(True, "180×180, sans transparence, liée dans la page.")
        if any(src.split("?")[0].endswith("/commun.js") for src in t.scripts):
            return _r(True, "180×180, sans transparence, liée par l'interface commune.")
        return _r(False, "L'icône Apple existe mais n'est pas liée dans le <head> de la page.")

    def favicon(self):
        _, t = self.page()
        lien = next((l.get("href") for l in t.liens if "icon" in l.get("rel", "").split()), None)
        r = self.get(urljoin("/", lien or "/favicon.ico"))
        if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/"):
            return _r(True, f"{lien or '/favicon.ico'} répond.")
        return _r(False, "Pas de favicon (ni <link rel=\"icon\"> ni /favicon.ico).")

    def sw(self):
        r = self.get("/sw.js")
        if r.status_code == 200 and "javascript" in r.headers.get("Content-Type", ""):
            return _r(True, "/sw.js répond.")
        return _r(False, f"/sw.js répond {r.status_code}.")

    def publics(self):
        if not self.public.startswith("https://"):
            return _r(None, "Pas d'adresse publique pour ce site.")
        try:
            for chemin, genre in (("/manifest.webmanifest", "json"), ("/apple-touch-icon.png", "image/")):
                r = self.get(chemin, base=self.public)
                if r.status_code != 200 or genre not in r.headers.get("Content-Type", ""):
                    return _r(False, f"{chemin} demande une connexion ({r.status_code}) : l'icône n'apparaîtra pas "
                                     "à l'installation. Ajoute-le aux chemins ouverts du site.")
        except requests.RequestException:
            return _r(None, "L'adresse publique ne répond pas depuis le hub (DNS ou tunnel).")
        return _r(True, "Ouverts sans connexion par l'adresse publique.")

    def commun(self):
        from ..commun import DERNIERE, appeler_site, empreintes
        voulue = empreintes().get(DERNIERE, "")
        try:
            code, d = appeler_site(self.site_id, "GET", "/api/commun/version", delai=DELAI)
        except RuntimeError as e:
            return _r(False, str(e))
        copie = (d.get("commun") or {}).get(DERNIERE) if code == 200 else None
        if copie is None:
            return _r(False, f"Le site n'a pas l'interface {DERNIERE} (kit trop ancien, ou copie pas encore faite).")
        if copie != voulue:
            return _r(False, "Le site a une ancienne copie de l'interface : l'agent la recopie dans la minute.")
        return _r(True, f"{DERNIERE}, à jour ({voulue[:8]}).")

    def cache(self):
        r, t = self.page()
        if r.status_code != 200:
            return _r(None, f"La page d'accueil répond {r.status_code} : rien à vérifier.")
        sans = []
        for src in [l.get("href", "") for l in t.liens if "stylesheet" in l.get("rel", "")] + t.scripts:
            u = urlparse(src)
            if u.netloc or not u.path.startswith("/") or "v=" in u.query:
                continue
            rr = self.s.head(self.base + u.path, headers=self.entetes_admin(), timeout=DELAI, allow_redirects=False)
            cc = rr.headers.get("Cache-Control", "")
            if "no-cache" not in cc and "no-store" not in cc:
                sans.append(u.path)
        if sans:
            return _r(False, "Sans ?v= ni « no-cache » : " + ", ".join(sans[:5]) + ".")
        return _r(True, "Chaque CSS et JS a ?v= ou se relit à chaque fois.")

    def pied(self):
        r, t = self.page()
        if r.status_code != 200:
            return _r(None, f"La page d'accueil répond {r.status_code} : rien à vérifier.")
        if not any(src.split("?")[0].endswith("/commun/v1/commun.js") for src in t.scripts):
            return _r(False, "La page ne charge pas /commun/v1/commun.js : le hub ne peut pas y poser le bas de barre.")
        return _r(True, "Posé par le hub : la personne, Paramètres, Aide, Se déconnecter.")

    def barre(self):
        """Charte 24 : le site déclare ses pages (kit.menu) et ne dessine plus sa barre."""
        try:
            menus = self.get("/api/commun/contrat", self.entetes_admin()).json().get("menus") or []
        except ValueError:
            return _r(False, "/api/commun/contrat ne répond pas en JSON.")
        if not menus:
            return _r(False, "Aucune page déclarée (kit.menu) : le site dessine encore sa barre lui-même.")
        r, _t = self.page()
        if r.status_code == 200 and re.search(r'class="[^"]*\b(side|tabbar)\b', r.text):
            return _r(False, f"{len(menus)} pages déclarées, mais la page a encore sa barre à elle (.side ou .tabbar) : à retirer.")
        return _r(True, f"{len(menus)} pages déclarées, la barre vient du hub.")

    def parametres(self):
        r = self.get("/parametres", self.entetes_admin())
        if r.status_code != 200:
            return _r(False, f"/parametres répond {r.status_code}.")
        rr = self.get("/reglages", self.entetes_admin())
        if rr.status_code not in (301, 302, 303, 307, 308) or not rr.headers.get("Location", "").endswith("/parametres"):
            return _r(False, "/parametres répond, mais /reglages ne renvoie pas dessus.")
        return _r(True, "/parametres répond, /reglages renvoie dessus.")

    def surcharge(self):
        entetes = self.entetes_admin()
        r = self.get("/", entetes)
        for _ in range(2):   # « / » renvoie souvent vers la vraie page d'accueil (ex. /dashboard)
            loc = r.headers.get("Location", "") if r.status_code in (301, 302, 303, 307, 308) else ""
            u = urlparse(loc)
            if not loc or (u.netloc and u.netloc != urlparse(self.base).netloc and u.netloc != urlparse(self.public).netloc):
                break
            r = self.get(u.path or "/", entetes)
        if r.status_code != 200 or "html" not in r.headers.get("Content-Type", ""):
            return _r(None, f"La page d'accueil répond {r.status_code} : rien à vérifier.")
        t = _Tete()
        t.feed(r.text)
        trouve: dict[str, list[str]] = {}
        if any(surcharges(s) for s in t.styles):
            trouve["la page"] = sorted({x for s in t.styles for x in surcharges(s)})
        for href in [l.get("href", "") for l in t.liens if "stylesheet" in l.get("rel", "")]:
            u = urlparse(href)
            if u.netloc or not u.path.startswith("/") or u.path.startswith("/commun/"):
                continue
            rr = self.get(u.path, entetes)
            if rr.status_code == 200 and surcharges(rr.text):
                trouve[u.path] = surcharges(rr.text)
        if trouve:
            return _r(False, "Le site redéfinit des éléments communs : " + " ; ".join(
                f"{f} : {', '.join(x[:6])}" for f, x in list(trouve.items())[:3])
                + ". Une modification sur le hub ne s'y verrait pas : à retirer.")
        return _r(True, "Aucun élément commun redéfini : les changements du hub s'appliquent tels quels.")

    def mcp(self):
        r = self.get("/api/mcp")
        if r.status_code == 404:
            return _r(None, "Ce site n'a pas de MCP.")
        if r.status_code != 401 or "resource_metadata" not in r.headers.get("WWW-Authenticate", ""):
            return _r(False, f"/api/mcp répond {r.status_code} sans « WWW-Authenticate » : Claude ne proposera pas « Se connecter ».")
        rr = self.get("/.well-known/oauth-protected-resource/api/mcp")
        if rr.status_code != 200:
            rr = self.get("/.well-known/oauth-protected-resource")
        try:
            ok = rr.status_code == 200 and rr.json().get("authorization_servers")
        except ValueError:
            ok = False
        if not ok:
            return _r(False, "Le guichet OAuth du site ne répond pas (/.well-known/oauth-protected-resource).")
        return _r(True, "401 + guichet OAuth : « Se connecter » marchera dans Claude.")

    # Tout --------------------------------------------------------
    def tout(self) -> list[dict]:
        out = []
        fonctions = {"agent": self.agent_, "manifeste": self.manifeste_}
        try:
            self.joignable = self.base and self.get("/sante").status_code < 500
        except requests.RequestException:
            self.joignable = False
        for pid, ref, titre in POINTS:
            f = fonctions.get(pid) or getattr(self, pid)
            if pid != "agent" and not self.joignable:
                res = _r(None, "Le site ne répond pas sur son adresse locale.") if self.base else \
                    _r(None, "Ce site n'a pas d'adresse locale.")
            else:
                try:
                    res = f()
                except requests.RequestException:
                    res = _r(False, "Le site n'a pas répondu à temps.")
                except Exception as e:  # noqa: BLE001
                    res = _r(False, f"Vérification impossible : {type(e).__name__}.")
            out.append({"id": pid, "ref": ref, "titre": titre, **res})
        return out


def verifier(site_id: int) -> list[dict]:
    res = Verif(site_id).tout()
    db = get_db()
    db.execute("INSERT INTO verifications (site_id, le, resultats) VALUES (?, datetime('now'), ?) "
               "ON CONFLICT(site_id) DO UPDATE SET le = excluded.le, resultats = excluded.resultats",
               (site_id, json.dumps(res, ensure_ascii=False)))
    db.commit()
    return res


def resume(res: list[dict]) -> dict:
    return {"ok": sum(1 for r in res if r["ok"] is True), "ko": sum(1 for r in res if r["ok"] is False),
            "nv": sum(1 for r in res if r["ok"] is None)}


def _texte_claude(nom: str, res: list[dict]) -> str:
    ko = [r for r in res if r["ok"] is False]
    lignes = [f"Vérification du site « {nom} » par le hub : {len(ko)} point(s) à corriger "
              "(numéros de passerelle/charte/VERIFICATION.md)."]
    lignes += [f"- {r['ref']} {r['titre']} : {r['phrase']}" for r in ko]
    return "\n".join(lignes) + "\n"


def sites_a_verifier() -> list:
    """Sauf les consoles : ni agent ni interface commune, exprès (../consoles/), elles ont leurs propres tests."""
    from ..consoles import SOUS_DOMAINE
    return get_db().execute("SELECT id, nom FROM sites WHERE type = 'protege' AND sous_domaine != ? "
                            "ORDER BY ordre, nom", (SOUS_DOMAINE,)).fetchall()


JOUR_S = 24 * 3600


def problemes_du_site(site_id: int) -> dict | None:
    """Ce qui ne va pas sur un site, d'après sa dernière vérification (None si jamais vérifié)."""
    g = get_db().execute("SELECT * FROM verifications WHERE site_id = ?", (site_id,)).fetchone()
    if not g:
        return None
    res = json.loads(g["resultats"] or "[]")
    garde = {p[0] for p in POINTS}
    return {"le": g["le"], "problemes": [r for r in res if r.get("ok") is False and r.get("id") in garde]}


def nombre_de_problemes() -> dict[int, int]:
    """{site_id: nombre de problèmes} pour les cartes du panel (seulement les sites qui en ont)."""
    garde = {p[0] for p in POINTS}
    out = {}
    for g in get_db().execute("SELECT site_id, resultats FROM verifications"):
        try:
            n = sum(1 for r in json.loads(g["resultats"] or "[]") if r.get("ok") is False and r.get("id") in garde)
        except ValueError:
            n = 0
        if n:
            out[g["site_id"]] = n
    return out


def verifier_en_retard(_app=None) -> None:
    """Tâche de fond : chaque site protégé est vérifié tout seul, une fois par jour. Rien à cliquer, rien à lire
    quand tout va bien (Noë, 17/12/2026). Un site à la fois, la base n'est jamais tenue pendant les appels."""
    db = get_db()
    vus = {g["site_id"]: g["le"] for g in db.execute("SELECT site_id, le FROM verifications")}
    limite = db.execute("SELECT datetime('now', '-1 day')").fetchone()[0]
    for s in sites_a_verifier():
        if vus.get(s["id"], "") < limite:
            try:
                verifier(s["id"])
            except Exception:  # noqa: BLE001 — un site injoignable ne bloque pas les autres
                pass


CONTRAT = Contrat(
    id="verification", titre="Vérification", js=True,
    description="Le hub vérifie chaque site une fois par jour ; seuls les problèmes s'affichent (carte et fiche).",
    schema=SCHEMA,
    demarrer=lambda app: tache_unique(app, "verification", 3600, verifier_en_retard),
)


@bp.post("/api/panel/verification/<int:site_id>")
@admin
def api_verifier(site_id):
    from ..agents import site_info
    if site_id == 0 or not site_info(site_id):
        return json_err("Ce site n'existe plus.", 404)
    res = verifier(site_id)
    ko = len((problemes_du_site(site_id) or {}).get("problemes") or [])
    journaliser(qui(), f"a vérifié {site_info(site_id)['nom']} ({ko} problème(s))")
    return jsonify({"ok": True, "resultats": res, "ko": ko,
                    "message": "Tout est bon." if not ko else f"{ko} problème{'s' if ko > 1 else ''} à corriger."})
