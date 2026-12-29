"""Logo et icônes du hub : le logo choisi dans Paramètres → Logo du hub (logos.py) et le nom (Paramètres → Connexions → Nom affiché).

Pastille violette avec la première lettre, puis le nom : premier mot en clair, la suite en
italique couleur accent (comme la marque du menu, _base.html). Les images sont gardées dans
DATA_DIR/marque/<empreinte du nom>/ et refaites seulement quand le nom change.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import logos

POLICES = Path(__file__).parent / "static" / "encre" / "polices"
ACCENT = (169, 155, 255, 255)   # --acc-d « violet »
ENCRE = (18, 13, 46, 255)       # --ink-d
TEXTE = (231, 235, 243, 255)    # --text (thème sombre)
FICHIERS = ("logo-texte", "icone-192", "icone-512", "icone-maskable", "icone-180")


def _police(italique: bool, taille: int) -> ImageFont.FreeTypeFont:
    nom = "dm-serif-display-italic-latin.woff2" if italique else "dm-serif-display-latin.woff2"
    return ImageFont.truetype(str(POLICES / nom), taille)


def _logo_et_accent() -> tuple[dict, str]:
    """Le logo du hub (module logos) et l'accent de Noë. Hors d'une requête (configurer.py) : le logo par défaut."""
    try:
        from .modules.logos import accent, logo_hub
        return logo_hub(), accent()
    except Exception:  # noqa: BLE001
        from .modules.logos import LOGO_HUB_DEFAUT
        return logos.normaliser(LOGO_HUB_DEFAUT), "lavande"


def _masque() -> bytes | None:
    """La silhouette du logo du hub, si c'est une icône de Multi-outils."""
    try:
        from .modules.logos import _perso, logo_hub
        p = _perso(logo_hub())
        return bytes(p["png"]) if p else None
    except Exception:  # noqa: BLE001
        return None


def empreinte(nom: str) -> str:
    logo, accent = _logo_et_accent()
    m = _masque()
    e = logos.empreinte(logo, accent, hashlib.sha1(m).hexdigest()[:10] if m else "")
    return hashlib.sha1(f"v6|{nom}|{e}".encode()).hexdigest()[:10]


def lettre(nom: str) -> str:
    """La lettre de la pastille : la première du nom, en majuscule."""
    return ((nom or "").strip()[:1] or "P").upper()


def mots(nom: str) -> tuple[str, str]:
    """Le nom en deux morceaux : le premier en clair, le second en italique couleur accent.
    « Super Nono » → (« Super », « Nono ») ; un seul mot est coupé en deux : « Passe » + « relle »."""
    n = (nom or "").strip() or "Passerelle"
    if " " in n:
        a, b = n.split(" ", 1)
        return a, b.strip()
    if len(n) <= 4:
        return n, ""
    k = (len(n) + 1) // 2
    return n[:k], n[k:]


def _icone(nom: str, taille: int, plein: bool) -> Image.Image:
    """Le logo du hub, dessiné comme ceux des sites (logos.py, 18/12/2026).
    plein = carré sans coins arrondis (icône « maskable » : le téléphone découpe lui-même)."""
    logo, accent = _logo_et_accent()
    return logos.png(logo, accent, taille, plein, _masque()).convert("RGBA")


def _icone_lettre(nom: str, taille: int, plein: bool) -> Image.Image:
    """L'ancienne pastille (lettre sur fond lavande), gardée pour mémoire."""
    k = 4  # dessin en grand puis réduit : bords nets
    t = taille * k
    im = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if plein:
        d.rectangle((0, 0, t, t), fill=ACCENT)
    else:
        d.rounded_rectangle((0, 0, t - 1, t - 1), radius=int(t * 0.22), fill=ACCENT)
    f = _police(True, int(t * (0.46 if plein else 0.62)))
    d.text((t / 2, t / 2), lettre(nom), font=f, fill=ENCRE, anchor="mm")
    return im.resize((taille, taille), Image.LANCZOS)


def _logo_texte(nom: str) -> Image.Image:
    k = 2
    h = 112 * k
    m1, m2 = mots(nom)
    f_droit, f_ital = _police(False, int(h * 0.72)), _police(True, int(h * 0.72))
    pastille = _icone(nom, h, False)
    ecart = int(h * 0.22)
    l1 = int(f_droit.getlength(m1))
    l2 = int(f_ital.getlength(m2)) if m2 else 0
    largeur = h + ecart + l1 + l2 + int(h * 0.12)
    im = Image.new("RGBA", (largeur, h), (0, 0, 0, 0))
    im.alpha_composite(pastille)
    d = ImageDraw.Draw(im)
    y = int(h * 0.56)
    d.text((h + ecart, y), m1, font=f_droit, fill=TEXTE, anchor="ls")
    if m2:
        fond = logos.ACCENTS[_logo_et_accent()[1]][0].lstrip("#")
        d.text((h + ecart + l1, y), m2, font=f_ital, anchor="ls",
               fill=(int(fond[0:2], 16), int(fond[2:4], 16), int(fond[4:6], 16), 255))
    return im.resize((largeur // k, h // k), Image.LANCZOS)


def chemin(cfg, nom_fichier: str) -> Path:
    """Renvoie le fichier PNG demandé pour le nom actuel, en le dessinant s'il manque."""
    if nom_fichier not in FICHIERS:
        raise KeyError(nom_fichier)
    nom = cfg.NOM_SITE or "Passerelle"
    dossier = Path(cfg.DATA_DIR) / "marque" / empreinte(nom)
    p = dossier / f"{nom_fichier}.png"
    if p.exists():
        return p
    dossier.mkdir(parents=True, exist_ok=True)
    if nom_fichier == "logo-texte":
        im = _logo_texte(nom)
    else:
        taille = int(nom_fichier.rsplit("-", 1)[1]) if nom_fichier[-1].isdigit() else 512
        # maskable et apple-touch-icon (180) : carré plein, sans transparence (l'iPhone
        # remplit sinon les coins en noir) ; le téléphone arrondit lui-même.
        plein = nom_fichier in ("icone-maskable", "icone-180")
        im = _icone(nom, taille, plein)
        if plein:
            im = im.convert("RGB")   # vraiment sans transparence (règle PWA)
    tmp = p.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    im.save(tmp, "PNG", optimize=True)
    os.replace(tmp, p)  # plusieurs processus gunicorn : écriture atomique
    return p
