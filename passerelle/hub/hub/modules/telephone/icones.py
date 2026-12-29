"""L'icône de l'appli « Mes sites » : neuf petites tuiles sur fond d'encre, comme un écran d'accueil.

Différente de celle du hub, pour ne pas confondre les deux applis sur l'iPhone. Dessinée une fois
(Pillow), puis gardée dans DATA_DIR/marque/telephone/."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from PIL import Image, ImageDraw

FICHIERS = ("192", "512", "maskable", "180")
DESSIN = "2"   # à monter quand le dessin change (le téléphone reprend alors l'icône)

FOND = (11, 15, 23)
# Lavande, rose, ambre, corail, or, bleu ciel : les couleurs d'Encre (aucun vert).
TUILES = [(169, 155, 255), (242, 141, 187), (240, 166, 74), (255, 122, 89), (232, 197, 71),
          (99, 179, 237), (143, 156, 240), (169, 155, 255), (242, 141, 187)]


def empreinte() -> str:
    return DESSIN


def _dessiner(taille: int, plein: bool) -> Image.Image:
    k = 4
    t = taille * k
    im = Image.new("RGB", (t, t), FOND)
    d = ImageDraw.Draw(im)
    # Lueur lavande en haut, comme le fond par défaut de l'appli.
    for i in range(40):
        r = int(t * (0.9 - i * 0.018))
        a = 3 + i // 2
        c = tuple(min(255, int(FOND[j] + (169, 155, 255)[j] * a / 255)) for j in range(3))
        d.ellipse((t / 2 - r, -r * 0.7, t / 2 + r, r * 0.9), fill=c)
    marge = t * (0.24 if plein else 0.17)   # maskable : marge de sécurité, le téléphone découpe
    zone = t - 2 * marge
    ecart = zone * 0.09
    cote = (zone - 2 * ecart) / 3
    for n, couleur in enumerate(TUILES):
        x = marge + (n % 3) * (cote + ecart)
        y = marge + (n // 3) * (cote + ecart)
        d.rounded_rectangle((x, y, x + cote, y + cote), radius=cote * 0.28, fill=couleur)
    return im.resize((taille, taille), Image.LANCZOS)


def chemin(cfg, nom: str) -> Path:
    if nom not in FICHIERS:
        raise KeyError(nom)
    dossier = Path(cfg.DATA_DIR) / "marque" / f"telephone-{DESSIN}"
    p = dossier / f"icone-{nom}.png"
    if p.exists():
        return p
    dossier.mkdir(parents=True, exist_ok=True)
    taille = {"192": 192, "512": 512, "maskable": 512, "180": 180}[nom]
    im = _dessiner(taille, plein=(nom == "maskable"))   # toujours sans transparence (iPhone)
    tmp = p.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    im.save(tmp, "PNG")
    os.replace(tmp, p)
    return p
