"""Site de base de la passerelle super-nono.cc.

Un site vide qui applique tout ce qui est commun à tous les sites de Noë :
connexion par Authentik (passerelle_auth), charte « Encre », page Paramètres
commune, appli sur l'écran d'accueil, mises à jour jamais bloquées en cache.
À copier pour démarrer un nouveau site : voir LISEZMOI.md.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from flask import Flask

from . import reglages as R
from .config import Config

VERSION_SITE = "0.1.0"


def empreinte_statiques(dossier: Path) -> str:
    """?v= de chaque CSS et JS : calculée sur le contenu des fichiers (pas sur git),
    pour qu'une mise à jour soit vue tout de suite et jamais bloquée en cache."""
    h = hashlib.sha1()
    for p in sorted(dossier.rglob("*")):
        if p.is_file() and p.suffix in {".css", ".js", ".svg", ".woff2"}:
            h.update(p.relative_to(dossier).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


def create_app(config: Config | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SITE"] = config or Config()
    app.config["VERSION"] = empreinte_statiques(Path(app.static_folder))
    app.config["VERSION_SITE"] = VERSION_SITE
    app.teardown_appcontext(R.fermer)
    with app.app_context():
        R.init()
        R.appliquer(app.config["SITE"])

    from .routes import bp
    app.register_blueprint(bp)
    from . import mcp
    mcp.brancher(app)          # MCP Claude : /api/mcp + guichet OAuth

    @app.after_request
    def cache(resp):
        # Fichiers du site : cache long seulement avec ?v=<empreinte>, sinon toujours revérifiés.
        from flask import request
        if request.path.startswith("/static/"):
            resp.headers["Cache-Control"] = ("public, max-age=31536000, immutable"
                                             if request.args.get("v") else "no-cache")
        return resp

    return app
