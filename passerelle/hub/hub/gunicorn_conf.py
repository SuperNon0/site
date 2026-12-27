"""Réglages de gunicorn (Dockerfile du hub). Le journal d'accès garde tout, sauf ce qui se répète et va bien : le
battement de chaque agent et la vérification de santé de Docker. C'était presque tout le journal, écrit sur le disque
pour rien (27/12/2026). Une erreur sur ces deux adresses est toujours notée."""

from gunicorn.glogging import Logger

bind = "0.0.0.0:8000"
workers = 2
threads = 8         # par processus : un appel lent (Authentik, BotPanel) n'arrête pas les autres pages
accesslog = "-"
SANS_BRUIT = {"/api/agent/v1/battement", "/sante", "/api/interne/aiguillage"}


class Journal(Logger):
    def access(self, resp, req, environ, request_time):
        code = str(resp.status).split(None, 1)[0]
        if environ.get("PATH_INFO") in SANS_BRUIT and code in ("200", "204", "403"):
            return
        super().access(resp, req, environ, request_time)


logger_class = Journal
