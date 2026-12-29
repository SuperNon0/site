"""Logos des sites, tous dessinés pareil (Noë, 17/12/2026) : un carré de la couleur d'accent, un petit
symbole foncé posé dessus, et une seule « touche » claire. Le hub dessine lui-même toutes les images
(téléphone, Android, onglet) : on ne demande jamais de logo.

Un symbole = une liste de formes simples sur une grille de 100 × 100. Les mêmes formes donnent :
  - un SVG (pages du hub ; couleurs en variables CSS, donc le logo suit l'accent de celui qui regarde) ;
  - des PNG (Pillow) pour les applis installées, à la couleur d'accent de Noë.
static/logos.js dessine les mêmes formes dans le navigateur (aperçu du choix) : à garder ensemble.

Formes : trait (x1 y1 x2 y2, épaisseur « l », bouts ronds), rond (cx cy r, « bord » = anneau couleur du
fond autour), carre (x y l h, coins « r »), poly (x y x y …), arc (cx cy r début fin en degrés, sens
des aiguilles, 0 = à droite, épaisseur « l »). Couleur « c » : e = encre, t = touche claire, f = fond.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import re
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

POLICE = Path(__file__).parent / "static" / "encre" / "polices" / "dm-serif-display-italic-latin.woff2"

# Les accents d'Encre (paire sombre : --acc-d / --ink-d). Mêmes valeurs que encre.css.
ACCENTS = {
    "lavande": ("#a99bff", "#120d2e"),
    "rose": ("#f28dbb", "#2a0a1c"),
    "ambre": ("#f0a64a", "#1a1206"),
    "corail": ("#ff7a59", "#2a0d05"),
    "or": ("#e8c547", "#1b1504"),
}
TOUCHE = "#fbf7ef"   # la touche claire (crème d'Encre)
DESSIN = "1"         # à monter quand un symbole change (les applis reprennent alors l'icône)
FICHIERS = {"192": 192, "512": 512, "maskable": 512, "180": 180}


def _tourner(points: list[float], angle: float, cx: float, cy: float) -> list[float]:
    a = math.radians(angle)
    out = []
    for i in range(0, len(points), 2):
        x, y = points[i] - cx, points[i + 1] - cy
        out += [round(cx + x * math.cos(a) - y * math.sin(a), 2), round(cy + x * math.sin(a) + y * math.cos(a), 2)]
    return out


def _goutte() -> list[float]:
    """Pointe de la goutte : du sommet aux deux points où elle touche le rond (50, 60, r 22)."""
    cx, cy, r, sy = 50, 60, 22, 20
    d = cy - sy
    a = math.asin(r / d)
    tx = r * math.cos(a)
    ty = cy - r * math.sin(a)
    return [cx, sy, round(cx - tx, 2), round(ty, 2), round(cx + tx, 2), round(ty, 2)]


def _etoile() -> list[float]:
    pts = []
    for i in range(10):
        r = 28 if i % 2 == 0 else 12.5
        a = math.radians(-90 + i * 36)
        pts += [round(50 + r * math.cos(a), 2), round(53 + r * math.sin(a), 2)]
    return pts


_CLAP = _tourner([24, 30, 76, 30, 76, 41, 24, 41], -14, 24, 41)
_RAYURES = [{"f": "poly", "p": _tourner([x, 30, x + 7, 30, x + 2, 41, x - 5, 41], -14, 24, 41), "c": "f"}
            for x in (34, 48, 62)]

# id → (nom affiché, icône du menu la plus proche, formes)
SYMBOLES: dict[str, tuple[str, str, list[dict]]] = {
    "reglages": ("Réglages", "gear", [
        *[{"f": "trait", "p": [24, y, 76, y], "l": 6, "c": "e"} for y in (32, 50, 68)],
        {"f": "rond", "p": [60, 32, 8.5], "bord": 3.5, "c": "e"},
        {"f": "rond", "p": [38, 50, 8.5], "bord": 3.5, "c": "t"},
        {"f": "rond", "p": [55, 68, 8.5], "bord": 3.5, "c": "e"},
    ]),
    "carres": ("Quatre carrés", "grid", [
        {"f": "carre", "p": [25, 25, 21, 21], "r": 6, "c": "e"},
        {"f": "carre", "p": [54, 25, 21, 21], "r": 6, "c": "t"},
        {"f": "carre", "p": [25, 54, 21, 21], "r": 6, "c": "e"},
        {"f": "carre", "p": [54, 54, 21, 21], "r": 6, "c": "e"},
    ]),
    "cine": ("Cinéma", "film", [
        {"f": "carre", "p": [24, 44, 52, 32], "r": 6, "c": "e"},
        {"f": "poly", "p": _CLAP, "c": "e"},
        *_RAYURES,
        {"f": "poly", "p": [45, 52, 45, 68, 59, 60], "c": "t"},
    ]),
    "bulle": ("Message", "chat", [
        {"f": "carre", "p": [22, 28, 56, 38], "r": 9, "c": "e"},
        {"f": "poly", "p": [32, 60, 32, 77, 48, 64], "c": "e"},
        {"f": "rond", "p": [38, 47, 4.5], "c": "f"},
        {"f": "rond", "p": [50, 47, 4.5], "c": "f"},
        {"f": "rond", "p": [62, 47, 4.5], "c": "t"},
    ]),
    "de": ("Dé", "dice", [
        {"f": "carre", "p": [26, 26, 48, 48], "r": 11, "c": "e"},
        *[{"f": "rond", "p": [x, y, 5], "c": "f"} for x, y in ((38, 38), (62, 62), (62, 38), (38, 62))],
        {"f": "rond", "p": [50, 50, 5], "c": "t"},
    ]),
    "toque": ("Toque", "heart", [
        {"f": "rond", "p": [36, 42, 11], "c": "e"},
        {"f": "rond", "p": [64, 42, 11], "c": "e"},
        {"f": "rond", "p": [50, 35, 13], "c": "e"},
        {"f": "carre", "p": [33, 40, 34, 22], "r": 0, "c": "e"},
        {"f": "carre", "p": [33, 66, 34, 9], "r": 3, "c": "t"},
    ]),
    "goutte": ("Goutte", "zap", [
        {"f": "rond", "p": [50, 60, 22], "c": "e"},
        {"f": "poly", "p": _goutte(), "c": "e"},
        {"f": "arc", "p": [50, 60, 12, 100, 165], "l": 5, "c": "t"},
    ]),
    "graphique": ("Graphique", "chart", [
        {"f": "carre", "p": [25, 48, 14, 28], "r": 4, "c": "e"},
        {"f": "carre", "p": [43, 30, 14, 46], "r": 4, "c": "e"},
        {"f": "carre", "p": [61, 40, 14, 36], "r": 4, "c": "t"},
    ]),
    "maison": ("Maison", "home", [
        {"f": "poly", "p": [50, 21, 20, 47, 80, 47], "c": "e"},
        {"f": "carre", "p": [29, 44, 42, 33], "r": 4, "c": "e"},
        {"f": "carre", "p": [44, 57, 12, 20], "r": 3, "c": "t"},
    ]),
    "calendrier": ("Calendrier", "cal", [
        {"f": "carre", "p": [23, 30, 54, 46], "r": 8, "c": "e"},
        {"f": "trait", "p": [37, 24, 37, 33], "l": 6, "c": "e"},
        {"f": "trait", "p": [63, 24, 63, 33], "l": 6, "c": "e"},
        *[{"f": "carre", "p": [x, y, 9, 8], "r": 2, "c": "f"}
          for x, y in ((31, 45), (45.5, 45), (60, 45), (31, 59), (45.5, 59))],
        {"f": "carre", "p": [60, 59, 9, 8], "r": 2, "c": "t"},
    ]),
    "cadenas": ("Cadenas", "lock", [
        {"f": "arc", "p": [50, 44, 13, 180, 360], "l": 7, "c": "e"},
        {"f": "trait", "p": [37, 44, 37, 50], "l": 7, "c": "e"},
        {"f": "trait", "p": [63, 44, 63, 50], "l": 7, "c": "e"},
        {"f": "carre", "p": [27, 48, 46, 31], "r": 7, "c": "e"},
        {"f": "rond", "p": [50, 63, 5], "c": "t"},
    ]),
    "coeur": ("Cœur", "heart", [
        {"f": "rond", "p": [38, 42, 14], "c": "e"},
        {"f": "rond", "p": [62, 42, 14], "c": "e"},
        {"f": "poly", "p": [25.4, 48, 50, 76, 74.6, 48, 50, 38], "c": "e"},
        {"f": "rond", "p": [37, 39, 4.5], "c": "t"},
    ]),
    "etoile": ("Étoile", "star", [
        {"f": "poly", "p": _etoile(), "c": "e"},
        {"f": "rond", "p": [50, 55, 5], "c": "t"},
    ]),
    "eclair": ("Éclair", "zap", [
        {"f": "poly", "p": [57, 18, 29, 55, 47, 55, 42, 82, 71, 43, 53, 43], "c": "e"},
    ]),
    "musique": ("Musique", "play", [
        {"f": "rond", "p": [37, 68, 9], "c": "e"},
        {"f": "trait", "p": [43.5, 68, 43.5, 32], "l": 6, "c": "e"},
        {"f": "trait", "p": [70.5, 62, 70.5, 26], "l": 6, "c": "e"},
        {"f": "poly", "p": [40.5, 29, 73.5, 22, 73.5, 32, 40.5, 39], "c": "e"},
        {"f": "rond", "p": [64, 62, 9], "c": "t"},
    ]),
    "livre": ("Livre", "lib", [
        {"f": "poly", "p": [21, 30, 48, 35, 48, 77, 21, 71], "c": "e"},
        {"f": "poly", "p": [52, 35, 79, 30, 79, 71, 52, 77], "c": "e"},
        {"f": "poly", "p": [60, 33.5, 69, 31.8, 69, 48, 64.5, 44, 60, 48], "c": "t"},
    ]),
    "console": ("Console", "hash", [
        {"f": "carre", "p": [21, 27, 58, 46], "r": 8, "c": "e"},
        {"f": "trait", "p": [33, 41, 43, 50], "l": 5.5, "c": "t"},
        {"f": "trait", "p": [43, 50, 33, 59], "l": 5.5, "c": "t"},
        {"f": "trait", "p": [51, 60, 65, 60], "l": 5.5, "c": "f"},
    ]),
    "lettre": ("Une lettre", "hash", []),
}
ORDRE = list(SYMBOLES)
DEFAUT = {"symbole": "lettre", "touche": True, "lettre": ""}

# Icônes faites dans l'atelier de Multi-outils (« perso:<id> ») : le logiciel envoie au hub la silhouette de chaque
# icône (PNG blanc sur transparent), que le hub pose en encre sur le fond de l'accent, comme les autres symboles.
RE_PERSO = re.compile(r"perso:[a-z0-9_-]{1,40}")
CADRE_PERSO = (20, 20, 60)   # x, y, côté de la silhouette sur la grille de 100


def est_perso(symbole: str | None) -> bool:
    return bool(symbole and RE_PERSO.fullmatch(symbole))


# ------------------------------------------------------------------ le choix d'un site
def lettre_de(nom: str) -> str:
    return ((nom or "").strip()[:1] or "P").upper()


def normaliser(d: dict | None, nom: str = "") -> dict:
    """Le logo d'un site, propre : symbole connu, touche oui/non, une lettre (la première du nom par défaut)."""
    d = d if isinstance(d, dict) else {}
    symbole = d.get("symbole") if d.get("symbole") in SYMBOLES or est_perso(d.get("symbole")) else DEFAUT["symbole"]
    lettre = str(d.get("lettre") or "").strip()[:2] or lettre_de(nom)
    touche = d.get("touche")
    touche = True if touche is None else touche not in (False, 0, "0", "non", "false", "")
    return {"symbole": symbole, "touche": touche, "lettre": lettre}


def icone_menu(logo: dict) -> str:
    """L'icône du menu (sprite d'Encre) la plus proche du symbole choisi."""
    if est_perso(logo.get("symbole")):
        return "sparkle"
    return SYMBOLES.get(logo.get("symbole"), SYMBOLES["lettre"])[1]


def empreinte(logo: dict, accent: str, masque: str = "") -> str:
    """masque : l'empreinte de la silhouette d'une icône perso (elle peut changer dans Multi-outils)."""
    l = normaliser(logo)
    brut = f"{DESSIN}|{l['symbole']}|{int(l['touche'])}|{l['lettre']}|{accent}|{masque}"
    return hashlib.sha1(brut.encode()).hexdigest()[:10]


def accent_ok(accent: str | None) -> str:
    return accent if accent in ACCENTS else "lavande"


# ------------------------------------------------------------------ SVG
def _esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _arc_svg(cx, cy, r, a1, a2) -> str:
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
    x2, y2 = cx + r * math.cos(math.radians(a2)), cy + r * math.sin(math.radians(a2))
    grand = 1 if (a2 - a1) % 360 > 180 else 0
    return f"M{x1:.2f} {y1:.2f}A{r} {r} 0 {grand} 1 {x2:.2f} {y2:.2f}"


def formes_svg(logo: dict, fond: str, encre: str, masque_url: str = "") -> str:
    l = normaliser(logo)
    coul = {"e": encre, "t": TOUCHE if l["touche"] else encre, "f": fond}
    if est_perso(l["symbole"]) and masque_url:
        x, y, c = CADRE_PERSO
        mid = "m-" + hashlib.sha1(masque_url.encode()).hexdigest()[:10]
        return (f'<mask id="{mid}" mask-type="alpha" style="mask-type:alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">'
                f'<image href="{_esc(masque_url)}" x="{x}" y="{y}" width="{c}" height="{c}" preserveAspectRatio="xMidYMid meet"/>'
                f'</mask><rect x="{x}" y="{y}" width="{c}" height="{c}" fill="{encre}" mask="url(#{mid})"/>')
    if l["symbole"] == "lettre" or est_perso(l["symbole"]):   # icône perso disparue : la lettre
        taille = 58 if len(l["lettre"]) == 1 else 42
        return (f'<text x="50" y="51" font-family="DM Serif Display, Georgia, serif" font-style="italic" '
                f'font-size="{taille}" fill="{encre}" text-anchor="middle" dominant-baseline="central">'
                f'{_esc(l["lettre"])}</text>')
    out = []
    for f in SYMBOLES.get(l["symbole"], SYMBOLES["lettre"])[2]:
        c, p = coul[f["c"]], f["p"]
        if f["f"] == "trait":
            out.append(f'<line x1="{p[0]}" y1="{p[1]}" x2="{p[2]}" y2="{p[3]}" stroke="{c}" '
                       f'stroke-width="{f["l"]}" stroke-linecap="round"/>')
        elif f["f"] == "rond":
            if f.get("bord"):
                out.append(f'<circle cx="{p[0]}" cy="{p[1]}" r="{p[2] + f["bord"]}" fill="{fond}"/>')
            out.append(f'<circle cx="{p[0]}" cy="{p[1]}" r="{p[2]}" fill="{c}"/>')
        elif f["f"] == "carre":
            out.append(f'<rect x="{p[0]}" y="{p[1]}" width="{p[2]}" height="{p[3]}" rx="{f.get("r", 0)}" fill="{c}"/>')
        elif f["f"] == "poly":
            pts = " ".join(f"{p[i]},{p[i + 1]}" for i in range(0, len(p), 2))
            out.append(f'<polygon points="{pts}" fill="{c}"/>')
        elif f["f"] == "arc":
            out.append(f'<path d="{_arc_svg(*p)}" stroke="{c}" stroke-width="{f["l"]}" fill="none" stroke-linecap="round"/>')
    return "".join(out)


def svg(logo: dict, taille: int | None = None, accent: str | None = None, classe: str = "logo",
        masque_url: str = "") -> str:
    """Le logo en SVG. Sans accent : couleurs d'Encre en variables CSS (suit l'accent de la page).
    masque_url : adresse de la silhouette d'une icône perso (Multi-outils)."""
    if accent:
        fond, encre = ACCENTS[accent_ok(accent)]
    else:
        fond, encre = "var(--acc-d, #a99bff)", "var(--ink-d, #120d2e)"
    dim = f' width="{taille}" height="{taille}"' if taille else ""
    return (f'<svg class="{classe}" viewBox="0 0 100 100"{dim} aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'
            f'<rect width="100" height="100" rx="23" fill="{fond}"/>{formes_svg(logo, fond, encre, masque_url)}</svg>')


# ------------------------------------------------------------------ PNG (Pillow)
def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def png(logo: dict, accent: str, taille: int, plein: bool, masque: bytes | None = None) -> Image.Image:
    """plein = carré sans coins arrondis ni transparence (maskable et iPhone : le téléphone découpe lui-même),
    avec le symbole un peu plus petit (marge de sécurité de l'icône « maskable »)."""
    l = normaliser(logo)
    fond_h, encre_h = ACCENTS[accent_ok(accent)]
    fond, encre = _rgb(fond_h), _rgb(encre_h)
    coul = {"e": encre, "t": _rgb(TOUCHE) if l["touche"] else encre, "f": fond}
    k = 4
    t = taille * k
    im = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if plein:
        d.rectangle((0, 0, t, t), fill=fond)
    else:
        d.rounded_rectangle((0, 0, t - 1, t - 1), radius=int(t * 0.23), fill=fond)
    ech = 0.8 if plein else 1.0
    u = t / 100 * ech
    o = t * (1 - ech) / 2

    def X(v: float) -> float:
        return o + v * u

    def rond(cx, cy, r, c):
        d.ellipse((X(cx) - r * u, X(cy) - r * u, X(cx) + r * u, X(cy) + r * u), fill=c)

    if est_perso(l["symbole"]) and masque:
        x, y, c = CADRE_PERSO
        m = Image.open(io.BytesIO(masque)).convert("RGBA").getchannel("A")
        cote = round(c * u)
        m.thumbnail((cote, cote), Image.LANCZOS)
        plaque = Image.new("RGBA", m.size, (*encre, 255))
        im.paste(plaque, (round(X(x) + (cote - m.width) / 2), round(X(y) + (cote - m.height) / 2)), m)
    elif l["symbole"] == "lettre" or est_perso(l["symbole"]):
        taille_l = 58 if len(l["lettre"]) == 1 else 42
        try:
            police = ImageFont.truetype(str(POLICE), int(taille_l * u))
        except OSError:
            police = ImageFont.load_default()
        d.text((X(50), X(51)), l["lettre"], font=police, fill=encre, anchor="mm")
    for f in SYMBOLES.get(l["symbole"], SYMBOLES["lettre"])[2]:
        c, p = coul[f["c"]], f["p"]
        if f["f"] == "trait":
            w = f["l"] * u
            d.line((X(p[0]), X(p[1]), X(p[2]), X(p[3])), fill=c, width=round(w))
            rond(p[0], p[1], f["l"] / 2, c)
            rond(p[2], p[3], f["l"] / 2, c)
        elif f["f"] == "rond":
            if f.get("bord"):
                rond(p[0], p[1], p[2] + f["bord"], fond)
            rond(p[0], p[1], p[2], c)
        elif f["f"] == "carre":
            box = (X(p[0]), X(p[1]), X(p[0] + p[2]), X(p[1] + p[3]))
            r = f.get("r", 0) * u
            if r:
                d.rounded_rectangle(box, radius=r, fill=c)
            else:
                d.rectangle(box, fill=c)
        elif f["f"] == "poly":
            d.polygon([(X(p[i]), X(p[i + 1])) for i in range(0, len(p), 2)], fill=c)
        elif f["f"] == "arc":
            cx, cy, r, a1, a2 = p
            demi = f["l"] / 2
            d.arc((X(cx) - (r + demi) * u, X(cy) - (r + demi) * u, X(cx) + (r + demi) * u, X(cy) + (r + demi) * u),
                  a1, a2, fill=c, width=round(f["l"] * u))
            for a in (a1, a2):
                rond(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), demi, c)
    im = im.resize((taille, taille), Image.LANCZOS)
    return im.convert("RGB") if plein else im


def fichier(dossier: Path, logo: dict, accent: str, nom: str, masque: bytes | None = None) -> Path:
    """Le PNG demandé (192, 512, maskable, 180), dessiné une fois puis gardé (DATA_DIR/marque/logos/…)."""
    if nom not in FICHIERS:
        raise KeyError(nom)
    accent = accent_ok(accent)
    p = Path(dossier) / empreinte(logo, accent, hashlib.sha1(masque).hexdigest()[:10] if masque else "") / f"{nom}.png"
    if p.exists():
        return p
    p.parent.mkdir(parents=True, exist_ok=True)
    # maskable et 180 (iPhone) : carré plein, sans transparence (règle PWA).
    im = png(logo, accent, FICHIERS[nom], plein=nom in ("maskable", "180"), masque=masque)
    tmp = p.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    im.save(tmp, "PNG")
    os.replace(tmp, p)   # plusieurs processus gunicorn : écriture atomique
    return p


def valider_silhouette(b: bytes) -> bytes:
    """Une silhouette envoyée par Multi-outils : un vrai PNG, pas trop grand. Rend le PNG remis à 256 px au plus."""
    if len(b) > 300_000 or not b.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("ce n'est pas une image PNG (300 Ko au plus)")
    im = Image.open(io.BytesIO(b))
    if im.width > 2048 or im.height > 2048:
        raise ValueError("image trop grande")
    im = im.convert("RGBA")
    im.thumbnail((256, 256), Image.LANCZOS)
    sortie = io.BytesIO()
    im.save(sortie, "PNG")
    return sortie.getvalue()
