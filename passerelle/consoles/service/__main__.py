"""python -m service           lance le service
python -m service code      crée un code d'inscription (1 h, une fois) pour ajouter une clé d'accès"""

import logging
import os
import sys

from aiohttp import web

from .app import creer
from .reglages import Etat, lire

if sys.argv[1:] == ["code"]:
    e = Etat()
    code = e.code_inscription()
    if os.geteuid() == 0:                      # le fichier reste au compte du service
        parent = e.chemin.parent.stat()
        os.chown(e.chemin, parent.st_uid, parent.st_gid)
    print(code)
elif len(sys.argv) == 1:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    r = lire()
    web.run_app(creer(r), host="0.0.0.0", port=r.port, access_log=None, print=None)
else:
    sys.exit(__doc__)
