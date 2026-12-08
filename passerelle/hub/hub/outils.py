"""Petits outils partagés par tous les modules du hub."""

from __future__ import annotations

from flask import current_app, jsonify, request

from .authentik import Authentik
from .identite import visiteur


def cfg():
    return current_app.config["HUB"]


def ak() -> Authentik:
    return Authentik(cfg().AUTHENTIK_URL_INTERNE, cfg().AUTHENTIK_TOKEN)


def json_err(message: str, statut: int = 400, **extra):
    return jsonify({"ok": False, "message": message, **extra}), statut


def qui() -> str:
    v = visiteur()
    return v.email if v else "?"


def ip_client() -> str:
    for h in ("Cf-Connecting-Ip", "X-Real-Ip"):
        if request.headers.get(h):
            return request.headers[h].strip()[:64]
    xff = request.headers.get("X-Forwarded-For", "")
    return (xff.split(",")[0].strip() or request.remote_addr or "")[:64]
