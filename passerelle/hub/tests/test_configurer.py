"""Configuration d'Authentik (configurer.py) : la clé d'accès, avec un Authentik imité qui refuse comme le vrai."""

from __future__ import annotations

from hub.authentik import AuthentikErreur
from hub.config import SLUG_CLE_AJOUT, Config
from hub.configurer import Configurateur


class FauxAuthentik:
    """Garde les objets en mémoire. Comme Authentik 2026.8, refuse un changement de l'étape
    d'identification envoyé sans « user_fields » (ni « sources »)."""

    def __init__(self):
        self.objets: dict[str, list[dict]] = {
            "/stages/authenticator/webauthn/": [{"pk": "creation", "name": "default-authenticator-webauthn-setup"}],
            "/stages/identification/": [{"pk": "ident", "name": "default-authentication-identification"}],
            "/stages/authenticator/validate/": [{"pk": "mfa", "name": "default-authentication-mfa-validation",
                                                 "device_classes": ["static", "totp", "webauthn"]}],
        }

    def liste(self, chemin, **_):
        return self.objets.setdefault(chemin, [])

    def premier(self, chemin, **filtre):
        return next((o for o in self.liste(chemin) if all(o.get(k) == v for k, v in filtre.items())), None)

    def post(self, chemin, donnees):
        objet = {"pk": f"{chemin.strip("/").replace("/", "-")}-{len(self.liste(chemin))}", **donnees}
        self.objets[chemin].append(objet)
        return objet

    def patch(self, chemin, donnees):
        base, cle = chemin.rstrip("/").rsplit("/", 1)
        if base == "/stages/identification" and not (donnees.get("user_fields") or donnees.get("sources")):
            raise AuthentikErreur("When no user fields are selected, at least one source must be selected", 400)
        objet = next(o for o in self.liste(base + "/") if cle in (o["pk"], o.get("slug")))
        objet.update(donnees)
        return objet


def test_cle_d_acces_activee(capsys):
    ak, cfg = FauxAuthentik(), Config()
    for _ in range(2):          # relançable : la deuxième fois ne crée rien de plus
        Configurateur(ak, cfg).cle_d_acces("ident")
    assert "pas activée" not in capsys.readouterr().out

    ident = ak.premier("/stages/identification/", pk="ident")
    seule = ak.premier("/flows/instances/", slug="hub-face-id")
    assert ident["passwordless_flow"] == seule["pk"] and ident["webauthn_stage"]
    assert ident["user_fields"] == ["email", "username"]

    # La clé suffit pour entrer : visage, doigt ou code toujours exigé.
    for nom in ("hub-face-id", "hub-cle-d-acces"):
        assert ak.premier("/stages/authenticator/validate/", name=nom)["webauthn_user_verification"] == "required"
    # Et elle n'est plus demandée en plus du mot de passe.
    assert ak.premier("/stages/authenticator/validate/", pk="mfa")["device_classes"] == ["static", "totp"]

    ajout = ak.premier("/flows/instances/", slug=SLUG_CLE_AJOUT)
    assert ajout["authentication"] == "require_authenticated"
    etapes = [b["stage"] for b in ak.liste("/flows/bindings/") if b["target"] == ajout["pk"]]
    assert etapes == ["creation", ak.premier("/stages/redirect/", name="hub-vers-mon-compte")["pk"]]


def test_bouton_dans_mon_compte(client, adm):
    page = client.get("/parametres", headers=adm).get_data(as_text=True)
    assert f"/if/flow/{SLUG_CLE_AJOUT}/" in page
