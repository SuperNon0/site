"""B17 : un site ne redéfinit pas les éléments communs d'Encre (sinon un changement du hub ne s'y voit pas)."""
from hub.modules.verification import surcharges


def test_barre_redefinie_reperee():
    css = "@media (max-width: 999px) { .tabbar { left: 0; border-radius: 0 } .tabbar .tab { max-width: 120px } }"
    assert surcharges(css) == [".tabbar", ".tab"]


def test_jetons_et_flou_maison_reperes():
    assert surcharges(":root { --accent: #f00; --accent2: var(--ok) } .savebar { backdrop-filter: blur(4px) }") == \
        ["--accent", "flou maison (backdrop-filter)"]


def test_classe_a_soi_permise():
    css = "/* .tabbar { } */ .feuille.bp-aide .feuille-c { min-width: 0 } .tab-x { } .bp-carte .titre { }"
    assert surcharges(css) == []


def test_etat_d_encre_reste_une_redefinition():
    assert surcharges(".tab.on .ti { background: red }") == [".tab"]
