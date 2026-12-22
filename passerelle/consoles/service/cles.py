"""Les clés d'accès (Face ID, Windows Hello…) : vérifiées ICI, jamais par le hub ni par Authentik.

Chaque ouverture de console demande une nouvelle vérification :
  1. defi(action)      un défi tiré au hasard, valable 2 minutes, lié à UNE action (« console:115 » ou « cles ») ;
  2. verifier(...)     la réponse de l'appareil, avec vérification de la personne exigée (visage, doigt, code) ;
  3. laisser_passer()  un ticket à usage unique, valable 60 secondes (5 minutes pour les clés), pour cette action seulement."""

from __future__ import annotations

import base64
import json
import secrets
import time

import webauthn
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from .reglages import Etat, Reglages

DUREE_DEFI_S = 120
DUREE_PASSER_S = 60
DUREE_PASSER_CLES_S = 300      # le temps de nommer la nouvelle clé
MAX_EN_ATTENTE = 200
ESSAIS, FENETRE_S = 5, 900


class Refus(Exception):
    """Message montré tel quel."""


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def deb64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


class Gardien:
    def __init__(self, r: Reglages, etat: Etat):
        self.r, self.etat = r, etat
        self._defis: dict[str, tuple[str, bytes, str, float]] = {}
        self._passes: dict[str, tuple[str, str, float]] = {}
        self._rates: list[float] = []

    # ------------------------------------------------------------- défis
    def _garder(self, action: str, defi: bytes, genre: str) -> str:
        n = time.monotonic()
        self._defis = {k: v for k, v in self._defis.items() if v[3] > n}
        if len(self._defis) >= MAX_EN_ATTENTE:
            raise Refus("Trop de demandes en même temps : réessaie dans deux minutes.")
        ident = secrets.token_urlsafe(24)
        self._defis[ident] = (action, defi, genre, n + DUREE_DEFI_S)
        return ident

    def _reprendre(self, ident: str, genre: str) -> tuple[str, bytes]:
        d = self._defis.pop(str(ident), None)     # un défi ne sert qu'une fois, réussi ou non
        if not d or d[2] != genre or d[3] < time.monotonic():
            raise Refus("La demande a expiré : recommence.")
        return d[0], d[1]

    def options(self, action: str) -> dict:
        cles = self.etat.lire()["cles"]
        if not cles:
            raise Refus("Aucune clé d'accès n'est encore enregistrée.")
        o = webauthn.generate_authentication_options(
            rp_id=self.r.hote, user_verification=UserVerificationRequirement.REQUIRED,
            allow_credentials=[PublicKeyCredentialDescriptor(id=deb64(c["id"])) for c in cles])
        return {"defi": self._garder(action, o.challenge, "ouvrir"), "options": json.loads(webauthn.options_to_json(o))}

    def verifier(self, ident: str, reponse: dict) -> tuple[str, str]:
        """(laissez-passer, nom de la clé)."""
        action, defi = self._reprendre(ident, "ouvrir")
        d = self.etat.lire()
        cle = next((c for c in d["cles"] if c["id"] == (reponse or {}).get("id")), None)
        if cle is None:
            raise Refus("Cette clé d'accès n'est pas enregistrée ici.")
        try:
            v = webauthn.verify_authentication_response(
                credential=reponse, expected_challenge=defi, expected_rp_id=self.r.hote,
                expected_origin=self.r.origines, credential_public_key=deb64(cle["publique"]),
                credential_current_sign_count=cle["compteur"], require_user_verification=True)
        except (WebAuthnException, ValueError, TypeError, KeyError):
            raise Refus("La clé d'accès n'a pas été acceptée.") from None
        cle["compteur"], cle["derniere"] = v.new_sign_count, int(time.time())
        self.etat.ecrire(d)
        return self.laisser_passer(action, cle["nom"]), cle["nom"]

    # ------------------------------------------------------------- codes
    def avec_code(self, action: str, code: str) -> tuple[str, str]:
        n = time.monotonic()
        self._rates = [t for t in self._rates if t > n - FENETRE_S]
        if len(self._rates) >= ESSAIS:
            raise Refus("Trop de codes faux : réessaie dans un quart d'heure.")
        genre = self.etat.consommer(code)
        # Le code d'inscription (donné par l'installeur) n'ouvre aucune console : il sert à ajouter une clé.
        if not genre or (genre == "inscription" and action != "cles"):
            self._rates.append(n)
            raise Refus("Ce code est faux, déjà utilisé ou expiré.")
        nom = "code de secours" if genre == "secours" else "code d'inscription"
        return self.laisser_passer(action, nom), nom

    # ------------------------------------------------------------- laissez-passer
    def laisser_passer(self, action: str, avec: str) -> str:
        n = time.monotonic()
        self._passes = {k: v for k, v in self._passes.items() if v[2] > n}
        t = secrets.token_urlsafe(32)
        self._passes[t] = (action, avec, n + (DUREE_PASSER_CLES_S if action == "cles" else DUREE_PASSER_S))
        return t

    def passer(self, ticket: str, prefixe: str) -> tuple[str, str]:
        """(action, avec quoi). Le ticket est brûlé dans tous les cas."""
        p = self._passes.pop(str(ticket), None)
        if not p or p[2] < time.monotonic() or not p[0].startswith(prefixe):
            raise Refus("L'autorisation a expiré : recommence.")
        return p[0], p[1]

    # ------------------------------------------------------------- inscrire une clé
    def options_inscription(self, ticket: str, email: str) -> dict:
        self.passer(ticket, "cles")
        d = self.etat.lire()
        if not d["personne"]:
            d["personne"] = b64(secrets.token_bytes(32))
            self.etat.ecrire(d)
        o = webauthn.generate_registration_options(
            rp_id=self.r.hote, rp_name="Consoles", user_name=email, user_display_name="Consoles",
            user_id=deb64(d["personne"]),
            exclude_credentials=[PublicKeyCredentialDescriptor(id=deb64(c["id"])) for c in d["cles"]],
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED))
        return {"defi": self._garder("cles", o.challenge, "inscrire"), "options": json.loads(webauthn.options_to_json(o))}

    def inscrire(self, ident: str, reponse: dict, nom: str) -> list[str]:
        """Enregistre la clé. Rend les codes de secours, seulement pour la première clé."""
        _, defi = self._reprendre(ident, "inscrire")
        try:
            v = webauthn.verify_registration_response(
                credential=reponse, expected_challenge=defi, expected_rp_id=self.r.hote,
                expected_origin=self.r.origines, require_user_verification=True)
        except (WebAuthnException, ValueError, TypeError, KeyError):
            raise Refus("La clé d'accès n'a pas été acceptée.") from None
        d = self.etat.lire()
        premiere = not d["cles"]
        d["cles"].append({"id": b64(v.credential_id), "publique": b64(v.credential_public_key),
                          "compteur": v.sign_count, "nom": (nom or "").strip()[:40] or "Clé d'accès",
                          "cree": int(time.time()), "derniere": 0})
        self.etat.ecrire(d)
        return self.etat.nouveaux_secours() if premiere else []

    def retirer(self, ticket: str, ident: str) -> str:
        self.passer(ticket, "cles")
        d = self.etat.lire()
        cle = next((c for c in d["cles"] if c["id"] == ident), None)
        if cle is None:
            raise Refus("Cette clé n'existe plus.")
        if len(d["cles"]) == 1:
            raise Refus("C'est ta dernière clé : ajoute-en une autre avant de la retirer.")
        d["cles"].remove(cle)
        self.etat.ecrire(d)
        return cle["nom"]
