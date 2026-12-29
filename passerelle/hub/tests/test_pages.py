"""« Changer de page sans attendre » (choix de Noë, 28/12/2026) : le réglage par site, le code publié, et l'essai dans un
vrai navigateur (sauté là où Playwright n'est pas installé)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from hub.modules.commun import manifeste

NAVIGATEUR = Path(__file__).with_name("navigateur") / "pages.cjs"


def _playwright() -> bool:
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, cwd=NAVIGATEUR.parent).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="Playwright pas installé")
def test_dans_un_navigateur(app, tmp_path):
    with app.test_request_context("/"):
        _m, contenus = manifeste("v1")
    for chemin, octets in contenus.items():
        f = tmp_path / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(octets)
    r = subprocess.run(["node", str(NAVIGATEUR), str(tmp_path)], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, r.stdout + r.stderr


def test_les_vraies_minuteries_restent_a_l_interface_commune(client):
    """commun.js est mis dans une fonction : ce que pages.js arrête en partant est au SITE, jamais à la barre commune."""
    js = client.get("/commun/v1/commun.js").text
    assert js.startswith("((setTimeout, setInterval, requestAnimationFrame, fetch, ")
    assert js.rstrip().endswith("window.BroadcastChannel);")
    # Un appel par « window. » échapperait à cette protection.
    dedans = js.split("Interface commune v1 : changer de page sans attendre, sur les SITES")
    for nom in ("setTimeout(", "setInterval(", "requestAnimationFrame(", "fetch(", "new window."):
        assert f"window.{nom}" not in dedans[0], nom


def test_le_hub_et_les_sites_ont_le_meme_moteur(client, adm):
    page = client.get("/", headers=adm).text
    assert page.index("/commun/v1/naviguer.js") < page.index("/static/naviguer.js")
    js = client.get("/commun/v1/commun.js").text
    assert client.get("/commun/v1/naviguer.js").text in js
    assert js.count("C.navigation = function") == 1
