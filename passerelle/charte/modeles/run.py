"""Lancer en développement : python run.py (http://127.0.0.1:8000).
En production : gunicorn -w 2 -b 0.0.0.0:8000 "appli:create_app()"."""
from appli import create_app

if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=8000, debug=True)
