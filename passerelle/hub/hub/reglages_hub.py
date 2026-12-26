"""Réglages que l'admin change depuis le hub (Paramètres → Connexions), sans toucher au .env.

Ils sont gardés dans la base du hub (table « reglages ») et passent AVANT les valeurs du .env :
  - le hub les relit à chaque requête (plusieurs processus gunicorn) ;
  - configurer.py les relit aussi, donc « mettre-a-jour.sh » ne les écrase pas ;
  - ce qui concerne Authentik (nom, Google, e-mails) lui est renvoyé tout de suite par l'API.

Ce qui reste dans le .env (lu au démarrage des conteneurs) : domaine, jeton du tunnel Cloudflare,
compte administrateur, mots de passe internes.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import re
import sqlite3
import threading
from email.utils import parseaddr
from pathlib import Path

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS reglages (
    cle        TEXT PRIMARY KEY,
    valeur     TEXT NOT NULL,
    modifie_le TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# clé, libellé, secret ?, aide, groupe. Le groupe « botpanel » se règle dans Paramètres → Notifications
# (tout BotPanel au même endroit), le groupe « ia » dans Paramètres → Intelligence artificielle, les autres dans Paramètres → Connexions.
CHAMPS = [
    ("NOM_SITE", "Nom affiché", False, "Le titre du hub et de la page de connexion.", "hub"),
    ("GOOGLE_CLIENT_ID", "ID client Google", False, "Finit par .apps.googleusercontent.com. Vide = pas de bouton Google.", "google"),
    ("GOOGLE_CLIENT_SECRET", "Code secret du client Google", True, "", "google"),
    ("SMTP_USER", "Identifiant SMTP Brevo", False, "Souvent xxx@smtp-brevo.com (Brevo → SMTP et API).", "emails"),
    ("SMTP_PASSWORD", "Clé SMTP Brevo", True, "", "emails"),
    ("SMTP_FROM", "Expéditeur des e-mails", False, "Nom et adresse, ex. Passerelle <noreply@super-nono.cc>.", "emails"),
    ("BOTPANEL_URL", "Adresse de BotPanel", False,
     "L'adresse de BotPanel chez toi : http://192.168.0.170:8080. Le hub est le seul à parler à BotPanel : "
     "les sites lui passent leurs notifications.", "botpanel"),
    ("BOTPANEL_JETON", "Clé de l'appareil", True,
     "Dans BotPanel : Paramètres → Intégrations → Appareils connectés → Ajouter un appareil. Nom « Passerelle », "
     "droit « Notifications ». Copie la clé bp_… (elle n'est montrée qu'une fois) et colle-la ici. Une seule clé "
     "pour tous les sites.", "botpanel"),
    ("BOTPANEL_WEBHOOK_SECRET", "Secret des webhooks", True,
     "Dans BotPanel : Paramètres → Intégrations → Secret des webhooks → copier. Quand tu touches un bouton dans "
     "Discord, BotPanel signe le clic avec ce secret ; le hub vérifie que le clic vient bien de BotPanel avant de "
     "le passer au bon site.", "botpanel"),
    ("ANTHROPIC_CLE", "Clé Anthropic", True,
     "Sur platform.claude.com : ajoute du crédit, puis Settings → API keys → Create key. Copie la clé (elle commence par "
     "sk-ant- et n'est montrée qu'une fois) et colle-la ici. Pour l'effacer, tape « - ».", "ia"),
]
CLES = [c[0] for c in CHAMPS]
SECRETS = {c[0] for c in CHAMPS if c[2]}
POUR_AUTHENTIK = {"NOM_SITE", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"}


def _connexion(chemin: Path) -> sqlite3.Connection:
    c = sqlite3.connect(chemin, timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def lire(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["cle"]: r["valeur"] for r in conn.execute("SELECT cle, valeur FROM reglages") if r["cle"] in CLES}


def appliquer(cfg, valeurs: dict[str, str]) -> None:
    """Pose les valeurs du hub par-dessus celles du .env (en gardant celles du .env de côté)."""
    if not hasattr(cfg, "_env_reglages"):
        cfg._env_reglages = {k: getattr(cfg, k, "") for k in CLES}
    for k in CLES:
        v = valeurs.get(k, cfg._env_reglages[k])
        if k == "BOTPANEL_URL":
            v = (v or "").rstrip("/")
        setattr(cfg, k, v)


def charger(cfg, chemin_db: Path) -> None:
    """Pour configurer.py (hors Flask) : relit la base du hub si elle existe."""
    if not Path(chemin_db).exists():
        return
    try:
        with _connexion(Path(chemin_db)) as c:
            appliquer(cfg, lire(c))
    except sqlite3.Error as exc:
        log.warning("Réglages du hub illisibles : %s", exc)


def valider(form: dict, cfg) -> tuple[dict[str, str], dict[str, str]]:
    """Renvoie (valeurs à enregistrer, erreurs). Un secret laissé vide garde l'ancienne valeur."""
    valeurs, erreurs = {}, {}
    for cle in CLES:
        if cle not in form:
            continue
        v = str(form.get(cle) or "").strip().replace("\r", "").replace("\n", "")
        if cle in SECRETS and not v:
            continue  # vide = on ne change pas
        if cle in SECRETS and v == "-":
            v = ""    # « - » efface un secret
        valeurs[cle] = v[:500]
    if "NOM_SITE" in valeurs and not valeurs["NOM_SITE"]:
        erreurs["NOM_SITE"] = "Donne un nom au hub."
    gid = valeurs.get("GOOGLE_CLIENT_ID")
    if gid and not gid.endswith(".apps.googleusercontent.com"):
        erreurs["GOOGLE_CLIENT_ID"] = "Un ID client Google finit par .apps.googleusercontent.com."
    exp = valeurs.get("SMTP_FROM")
    if exp:
        _, adresse = parseaddr(exp)
        if not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", adresse or ""):
            erreurs["SMTP_FROM"] = "Il faut une adresse, ex. Passerelle <noreply@super-nono.cc>."
    ia = valeurs.get("ANTHROPIC_CLE")
    if ia and not re.fullmatch(r"sk-ant-[A-Za-z0-9_-]{20,}", ia):
        erreurs["ANTHROPIC_CLE"] = "Une clé Anthropic commence par sk-ant-. Copie-la en entier."
    url = valeurs.get("BOTPANEL_URL")
    if url and not re.match(r"^https?://[^\s/]+", url):
        erreurs["BOTPANEL_URL"] = "Commence par http:// (ex. http://192.168.0.170:8080)."
    return valeurs, erreurs


def enregistrer(conn: sqlite3.Connection, valeurs: dict[str, str]) -> list[str]:
    """Écrit les valeurs qui changent ; renvoie la liste des clés modifiées."""
    actuel = lire(conn)
    changees = []
    for k, v in valeurs.items():
        if actuel.get(k) != v:
            conn.execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) "
                         "ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur, modifie_le=datetime('now')",
                         (k, v))
            changees.append(k)
    conn.commit()
    return changees


def etat(cfg, groupes: tuple[str, ...] | None = None) -> list[dict]:
    """Pour la page : chaque champ, sa valeur (jamais celle d'un secret) et s'il est rempli."""
    return [{"cle": k, "libelle": lib, "secret": sec, "aide": aide, "groupe": g,
             "valeur": "" if sec else (getattr(cfg, k, "") or ""),
             "rempli": bool(getattr(cfg, k, ""))} for k, lib, sec, aide, g in CHAMPS if groupes is None or g in groupes]


def reconfigurer_authentik(app, qui: str, tout: bool = False) -> None:
    """Renvoie nom, Google et e-mails à Authentik, en arrière-plan (quelques secondes).
    tout=True : toute la configuration (page de connexion, clé d'accès, sites…), comme hub.configurer,
    sauf le compte administrateur (déjà là). Les « ! » (ce qui n'a pas marché) vont dans le journal."""
    def travail():
        from .authentik import Authentik, AuthentikErreur
        from .configurer import Configurateur
        from .db import journaliser
        with app.app_context():
            cfg = app.config["HUB"]
            jeton = os.environ.get("AUTHENTIK_BOOTSTRAP_TOKEN", "").strip()
            if not jeton:
                journaliser(qui, "Réglages : pas de jeton administrateur, lance mettre-a-jour.sh pour les appliquer")
                return
            try:
                ak = Authentik(cfg.AUTHENTIK_URL_INTERNE, jeton, timeout=60, patience=60)
                sortie = io.StringIO()
                with contextlib.redirect_stdout(sortie):
                    c = Configurateur(ak, cfg)
                    c.connexion_et_emails()
                    if tout:
                        c.compte_service()
                        c.entete_secret()
                        c.application_hub()
                        c.chemins_sites()
                soucis = [ligne.strip(" !") for ligne in sortie.getvalue().splitlines() if ligne.lstrip().startswith("!")]
                if tout:
                    journaliser(qui, "Authentik reconfiguré en entier" + (f" ; à revoir : {' / '.join(soucis)}" if soucis else ""))
                else:
                    journaliser(qui, "Réglages appliqués à Authentik (nom, Google, e-mails)"
                                + (f" ; à revoir : {' / '.join(soucis)}" if soucis else ""))
            except (AuthentikErreur, Exception) as exc:  # noqa: BLE001 — on note, sans casser le hub
                log.warning("Réglages pas appliqués à Authentik : %s", exc)
                journaliser(qui, f"Réglages PAS appliqués à Authentik : {exc}")
    threading.Thread(target=travail, daemon=True).start()
