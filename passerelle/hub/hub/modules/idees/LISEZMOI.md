# Module « Idées » (panel 3.7)

Page `/panel/idees` : le fichier d'idées de chaque site et du hub, rangé par site, avec « Copier pour
Claude ». Lecture seule : pour ajouter une idée, Noë la dit à Claude dans le projet du site.

- Le fichier est nommé dans le `passerelle.json` du site (champ `idees`, par défaut `docs/IDEES.md`).
- L'agent le lit (action `lire_idees`, sans danger) : toutes les 6 heures, et sur « Actualiser ». Le résultat
  arrive par le module `agents` (`_apres`) qui appelle `idees.garder()`.
- Le hub a le sien (`passerelle/docs/IDEES.md`, site 0, lu par l'agent de la passerelle).

Commun : non (panel).
