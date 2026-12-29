"""Site d'essai (Python) : un site vide exprès, banc d'essai des modules communs (panel, 3.8).

Il n'a aucun contenu à lui : les modules communs (via le kit), une section « Essai » avec trois réglages,
une section dessinée à la main, une note par personne (pour essayer le module Identité) et un bouton
« Provoquer une erreur ». Il existe aussi en Node (site-essai/node/), identique à l'écran.

Lancer en local :  PASSERELLE_DEV_EMAIL=moi@exemple.fr PASSERELLE_DEV_ADMIN=1 flask --app app run -p 8100
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

from flask import Flask, jsonify, render_template, request

ICI = Path(__file__).resolve().parent
# Le kit vit dans le même dépôt (passerelle/kits/python et le kit d'identification du hub).
for chemin in (ICI.parent.parent / "kits" / "python", ICI.parent.parent / "hub" / "hub" / "static" / "kit"):
    if chemin.is_dir() and str(chemin) not in sys.path:
        sys.path.insert(0, str(chemin))

from passerelle_kit import Champ, ErreurOutil, Kit, Reglage  # noqa: E402

app = Flask(__name__)
kit = Kit(app, id="essai", nom="Essai", donnees=os.environ.get("ESSAI_DONNEES", ICI / "donnees"),
          identite=os.environ.get("ESSAI_IDENTITE", "plusieurs"))

# La barre (menu de gauche, onglets du téléphone, « Plus », bas de barre) est dessinée par le hub : le site
# donne seulement ses pages, dans l'ordre (charte 24). Paramètres, Aide et Se déconnecter sont déjà en bas.
kit.menu("Accueil", "/", icone="home")
kit.menu("Exemple", "/exemple", icone="sparkle", pastille=lambda: 2)   # un nombre à côté du menu
kit.menu("Une page outil", "/outil", icone="wrench", groupe="Outils")
kit.menu("Ma note", "/#essai-note", icone="edit", groupe="Outils")    # un endroit de la page d'accueil

kit.section("essai", "Essai", icone="sparkle", sous="Des réglages pour essayer",
            intro="Les réglages propres à ce site. Ils s'enregistrent dès que tu les changes, ici ou depuis la Passerelle.",
            reglages=[
                Reglage("essai_titre", "texte", "Bonjour", "Titre de l'accueil",
                        aide="Le grand titre en haut de la page d'accueil du site d'essai."),
                Reglage("essai_carte", "interrupteur", True, "Montrer la carte d'essai",
                        aide="La carte colorée sous le titre. Coupe-la pour voir l'accueil sans elle."),
                Reglage("essai_couleur", "liste", "lavande", "Couleur de la carte",
                        aide="Juste pour l'essai : la couleur de la carte d'accueil.",
                        choix=[("lavande", "Lavande"), ("rose", "Rose"), ("or", "Or")]),
                Reglage("essai_cle", "secret", "", "Clé d'essai",
                        aide="Pour l'essai : une clé enregistrée ne s'affiche plus jamais, ni ici ni dans la Passerelle."),
            ])
kit.section("dessin", "Section libre", icone="edit", sous="Dessinée par le site",
            intro="Cette section est dessinée par le site lui-même (static/essai.js).", libre=True,
            reglages=[Reglage("essai_taille", "liste", "moyenne", "Taille de la carte",
                              choix=[("petite", "Petite"), ("moyenne", "Moyenne"), ("grande", "Grande")],
                              aide="La hauteur de la carte d'accueil.")])

# ------------------------------------------------------------------ une note par personne (module Identité)
_verrou = threading.Lock()


def _fichier_notes() -> Path:
    return kit.dossier / "notes.json"


def _notes() -> dict:
    try:
        d = json.loads(_fichier_notes().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire_notes(d: dict) -> None:
    tmp = _fichier_notes().with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _fichier_notes())


def _exporter() -> dict:
    return {"notes": _notes()}


def _importer(donnees: dict, confirmer: bool) -> str:
    notes = donnees.get("notes") if isinstance(donnees, dict) else None
    if not isinstance(notes, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in notes.items()):
        raise ValueError("Le fichier ne contient pas de notes lisibles.")
    if not confirmer:
        return f"Remplacer les {len(_notes())} notes actuelles par les {len(notes)} du fichier ?"
    with _verrou:
        _ecrire_notes(notes)
    return f"{len(notes)} notes importées."


kit.donnees(_exporter, _importer)


# Un outil MCP propre au site, en plus de l'outil commun « site » (exemple à recopier).
@kit.outil("essai_bonjour", "Dit bonjour (outil d'exemple du site d'essai).",
           {"nom": {"type": "string", "description": "À qui dire bonjour"}}, requis=["nom"],
           genre="lire", titre="Dire bonjour")
def essai_bonjour(nom):
    return {"message": f"Bonjour {nom} !"}


# ------------------------------------------------------------------ des tâches rangées par le kit (registre)
# Modules qui se parlent, brique 2 : déclarées en une ligne, elles passent seules dans Mes données, les
# sauvegardes et l'outil Claude « donnees ». Un champ « compte » = une personne du site (kit.comptes()).
taches = kit.type_donnees("tache", "Tâches", {
    "titre": Champ("titre", "texte", requis=True),
    "pour": "compte",
    "pour_le": Champ("pour_le", "date", titre="Pour le"),
    "priorite": Champ("priorite", "liste", titre="Priorité", choix=["basse", "normale", "haute"]),
    "faite": "oui_non",
}, besoin=["comptes", "mcp"])


@kit.outil("ajouter_tache", "Ajoute une tâche (titre, pour = id d'une personne du site, pour_le AAAA-MM-JJ).",
           {"titre": {"type": "string"}, "pour": {"type": "string"}, "pour_le": {"type": "string"},
            "priorite": {"type": "string", "enum": ["basse", "normale", "haute"]}}, requis=["titre"],
           titre="Ajouter une tâche")
def ajouter_tache(**valeurs):
    t = taches.ajouter(valeurs)
    return {"message": f"Tâche n° {t['id']} ajoutée.", "tache": t}


@kit.outil("finir_tache", "Marque une tâche faite (son id).", {"id": {"type": "integer"}}, requis=["id"],
           titre="Marquer une tâche faite")
def finir_tache(id):  # noqa: A002
    t = taches.changer(id, {"faite": True})
    return {"message": f"Tâche n° {t['id']} faite.", "tache": t}


@kit.outil("supprimer_tache", "Supprime une tâche (son id), confirm=\"OUI\".",
           {"id": {"type": "integer"}, "confirm": {"type": "string"}}, requis=["id"],
           genre="supprimer", titre="Supprimer une tâche, après ton accord")
def supprimer_tache(id, confirm=""):  # noqa: A002
    if confirm != "OUI":
        raise ErreurOutil("Demande d'abord l'accord de Noë, puis relance avec confirm=\"OUI\".")
    taches.supprimer(id)
    return {"message": f"Tâche n° {id} supprimée."}


# ------------------------------------------------------------------ BotPanel (modules qui se parlent, brique 3)
# Une notification qui part toute seule quand une tâche arrive (événement « tache.ajoute »), avec un bouton
# « Marquer faite » qui lance l'action « tache_faite » du site, par le hub (qui vérifie la signature de BotPanel).
kit.notification("tache_ajoutee", "Nouvelle tâche", sur="tache.ajoute",
                 variables={"titre": "Titre de la tâche", "pour": "Personne concernée", "id": "Numéro de la tâche"},
                 message="📝 **{var:titre}** pour {var:pour} (tâche n° {var:id})",
                 boutons=[("Marquer faite", "tache_faite")],
                 champs=[("Pour", "{var:pour}"), ("Numéro", "{var:id}")])


@kit.action("tache_faite", "Marquer la tâche faite", donnees={"id": "Numéro de la tâche"})
def action_tache_faite(d, qui):
    t = taches.changer(d["id"], {"faite": True})
    return f"✅ Tâche n° {t['id']} « {t['titre']} » faite (par {qui})."


# ------------------------------------------------------------------ pages
@app.get("/")
def accueil():
    return render_template("accueil.html", kit=kit, page="accueil",
                           titre=kit.reglage("essai_titre"), carte=kit.reglage("essai_carte"),
                           couleur=kit.reglage("essai_couleur"), taille=kit.reglage("essai_taille"),
                           note=_notes().get(kit.proprietaire(), ""), mode=kit.mode_identite(), moi=kit.moi())


@app.get("/exemple")
def exemple():
    return render_template("exemple.html", kit=kit, page="exemple", titre="Exemple")


@app.get("/outil")
def outil():
    return render_template("exemple.html", kit=kit, page="outil", titre="Une page outil")


@app.get("/parametres")
def parametres():
    return render_template("parametres.html", kit=kit, page="parametres")


@app.put("/api/essai/note")
def note():
    if request.headers.get("X-Site") != "1":
        return jsonify({"ok": False, "erreur": "Appel refusé."}), 403
    texte = str((request.get_json(silent=True) or {}).get("note") or "")[:2000]
    with _verrou:
        d = _notes()
        d[kit.proprietaire()] = texte
        _ecrire_notes(d)
    return jsonify({"ok": True})


@app.post("/api/essai/erreur")
def provoquer_erreur():
    """Pour l'essai seulement (2.4) : une vraie erreur, notée dans le journal du site."""
    if request.headers.get("X-Site") != "1":
        return jsonify({"ok": False, "erreur": "Appel refusé."}), 403
    raise RuntimeError("Erreur provoquée exprès depuis le site d'essai")
