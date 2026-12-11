"""La liste de cas commune (kits/cas.json) : kit Python, et kit Node si Node et Express sont là."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

KITS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KITS))


def test_cas_kit_python():
    import tester
    assert tester.passer("python", bavard=False) == []


@pytest.mark.skipif(not shutil.which("node") or not (KITS.parent / "site-essai" / "node" / "node_modules").is_dir(),
                    reason="Node ou node_modules absent (npm install dans site-essai/node)")
def test_cas_kit_node():
    import tester
    assert tester.passer("node", bavard=False) == []
