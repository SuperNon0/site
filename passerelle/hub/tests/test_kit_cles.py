"""Panel 1.6 : le kit lit la clé du site dans site.json (Python et Node, même règle)."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parent.parent / "hub" / "static" / "kit"
CLE_SITE, ANCIENNE, COMMUNE, AUTRE = "s" * 43, "a" * 43, "c" * 48, "x" * 43
PASSE, FUTUR = "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z"


@pytest.fixture()
def kit(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(KIT))
    import passerelle_auth
    k = importlib.reload(passerelle_auth)
    monkeypatch.setenv("PASSERELLE_SITE_JSON", str(tmp_path / "site.json"))
    monkeypatch.setenv("PASSERELLE_CLE", COMMUNE)
    monkeypatch.delenv("PASSERELLE_DEV_EMAIL", raising=False)
    return k


def ecrire(tmp_path, cles):
    f = tmp_path / "site.json"
    f.write_text(json.dumps({"format": 1, "site": "essai", "cles": cles}))
    return f


def qui(k, cle):
    h = {"X-Authentik-Email": "noe@exemple.fr", "X-Authentik-Username": "noe"}
    if cle is not None:
        h["X-Passerelle-Cle"] = cle
    k._SITE["lu"] = 0       # pas d'attente d'une seconde dans les tests
    u = k.lire_utilisateur(h)
    return u.email if u else None


def test_sans_site_json_cle_commune(kit):
    assert qui(kit, COMMUNE) == "noe@exemple.fr"
    assert qui(kit, None) is None and qui(kit, AUTRE) is None


def test_cle_du_site(kit, tmp_path):
    ecrire(tmp_path, [{"valeur": CLE_SITE}, {"valeur": ANCIENNE, "jusqua": FUTUR}, {"valeur": COMMUNE, "jusqua": PASSE}])
    assert qui(kit, CLE_SITE) == "noe@exemple.fr"
    assert qui(kit, ANCIENNE) == "noe@exemple.fr"        # régénérée, encore dans le délai
    assert qui(kit, COMMUNE) is None                      # délai passé
    assert qui(kit, AUTRE) is None                        # clé d'un autre site
    assert qui(kit, None) is None                         # faux en-têtes sans clé


def test_agent_coupe_cle_commune(kit, tmp_path, monkeypatch):
    """Agent coupé (site.json sans clé) : le site reste ouvert avec la clé commune (Noë, 16/12/2026)."""
    ecrire(tmp_path, [])
    monkeypatch.setenv("PASSERELLE_DEV_EMAIL", "dev@exemple.fr")
    assert qui(kit, COMMUNE) == "noe@exemple.fr"
    assert qui(kit, CLE_SITE) is None and qui(kit, None) is None      # ni autre clé, ni mode dev


def test_fichier_abime_cle_commune(kit, tmp_path):
    (tmp_path / "site.json").write_text("{pas du json")
    assert qui(kit, COMMUNE) == "noe@exemple.fr" and qui(kit, AUTRE) is None


def test_fichier_interdit_cle_commune(kit, tmp_path):
    """site.json que le compte du site ne peut pas lire (droits) : même chose, la clé commune."""
    import os
    if os.geteuid() == 0:
        pytest.skip("root lit tout")
    f = ecrire(tmp_path, [{"valeur": CLE_SITE}])
    f.chmod(0)
    try:
        assert qui(kit, COMMUNE) == "noe@exemple.fr" and qui(kit, CLE_SITE) is None
    finally:
        f.chmod(0o644)


def test_sans_cle_du_tout_ferme(kit, tmp_path, monkeypatch):
    ecrire(tmp_path, [])
    monkeypatch.delenv("PASSERELLE_CLE")
    assert qui(kit, COMMUNE) is None and qui(kit, None) is None


def test_relu_quand_il_change(kit, tmp_path):
    f = ecrire(tmp_path, [{"valeur": CLE_SITE}])
    assert qui(kit, CLE_SITE) == "noe@exemple.fr"
    time.sleep(0.01)
    ecrire(tmp_path, [{"valeur": AUTRE}])
    import os
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 10_000_000))
    assert qui(kit, CLE_SITE) is None and qui(kit, AUTRE) == "noe@exemple.fr"


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
@pytest.mark.parametrize("cles, voulu", [
    ([{"valeur": CLE_SITE}, {"valeur": ANCIENNE, "jusqua": FUTUR}, {"valeur": COMMUNE, "jusqua": PASSE}],
     ["noe@exemple.fr", "noe@exemple.fr", None, None]),
    ([], [None, None, "noe@exemple.fr", None]),                    # agent coupé : clé commune
])
def test_meme_regle_en_node(tmp_path, cles, voulu):
    ecrire(tmp_path, cles)
    shutil.copy(KIT / "passerelle-auth.ts", tmp_path / "passerelle-auth.ts")
    script = tmp_path / "essai.ts"
    script.write_text(
        'import { lireUtilisateur } from "./passerelle-auth.ts";\n'
        'const h = (c: string) => ({ "x-authentik-email": "noe@exemple.fr", "x-passerelle-cle": c });\n'
        f'console.log(JSON.stringify(["{CLE_SITE}", "{ANCIENNE}", "{COMMUNE}", "{AUTRE}"].map((c) => lireUtilisateur(h(c))?.email ?? null)));\n')
    r = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(script)], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin:" + str(Path(shutil.which("node")).parent),
                            "PASSERELLE_SITE_JSON": str(tmp_path / "site.json"), "PASSERELLE_CLE": COMMUNE})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == voulu
