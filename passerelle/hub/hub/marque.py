"""Logo et icônes du hub, dessinés à partir du nom (Réglages → Connexions → Nom affiché).

Pastille violette avec la première lettre, puis le nom : premier mot en clair, la suite en
italique couleur accent (comme la marque du menu, _base.html). Les images sont gardées dans
DATA_DIR/marque/<empreinte du nom>/ et refaites seulement quand le nom change.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

POLICES = Path(__file__).parent / "static" / "encre" / "polices"
ACCENT = (169, 155, 255, 255)   # --acc-d « violet »
ENCRE = (18, 13, 46, 255)       # --ink-d
TEXTE = (231, 235, 243, 255)    # --text (thème sombre)
FICHIERS = ("logo-texte", "icone-192", "icone-512", "icone-maskable", "icone-180")


def _police(italique: bool, taille: int) -> ImageFont.FreeTypeFont:
    nom = "dm-serif-display-italic-latin.woff2" if italique else "dm-serif-display-latin.woff2"
    return ImageFont.truetype(str(POLICES / nom), taille)


def empreinte(nom: str) -> str:
    return hashlib.sha1(f"v2|{nom}".encode()).hexdigest()[:10]


def _lettre(nom: str) -> str:
    return (nom.strip()[:1] or "p").lower()


def _icone(nom: str, taille: int, plein: bool) -> Image.Image:
    """plein = carré sans coins arrondis (icône « maskable » : le téléphone découpe lui-même)."""
    k = 4  # dessin en grand puis réduit : bords nets
    t = taille * k
    im = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if plein:
        d.rectangle((0, 0, t, t), fill=ACCENT)
    else:
        d.rounded_rectangle((0, 0, t - 1, t - 1), radius=int(t * 0.22), fill=ACCENT)
    f = _police(True, int(t * (0.46 if plein else 0.62)))
    d.text((t / 2, t / 2), _lettre(nom), font=f, fill=ENCRE, anchor="mm")
    return im.resize((taille, taille), Image.LANCZOS)


def _logo_texte(nom: str) -> Image.Image:
    k = 2
    h = 112 * k
    mots = nom.strip().lower().split(" ", 1) or ["passerelle"]
    f_droit, f_ital = _police(False, int(h * 0.72)), _police(True, int(h * 0.72))
    pastille = _icone(nom, h, False)
    ecart = int(h * 0.22)
    l1 = int(f_droit.getlength(mots[0]))
    l2 = int(f_ital.getlength(mots[1])) if len(mots) > 1 else 0
    largeur = h + ecart + l1 + l2 + int(h * 0.12)
    im = Image.new("RGBA", (largeur, h), (0, 0, 0, 0))
    im.alpha_composite(pastille)
    d = ImageDraw.Draw(im)
    y = int(h * 0.56)
    d.text((h + ecart, y), mots[0], font=f_droit, fill=TEXTE, anchor="ls")
    if len(mots) > 1:
        d.text((h + ecart + l1, y), mots[1], font=f_ital, fill=ACCENT, anchor="ls")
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
        im = _icone(nom, taille, nom_fichier == "icone-maskable")
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    im.save(tmp, "PNG", optimize=True)
    os.replace(tmp, p)  # plusieurs processus gunicorn : écriture atomique
    return p
