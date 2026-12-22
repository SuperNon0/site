package main

// La liste FERMÉE des actions que le hub peut demander (ARCHITECTURE.md §4).
// Toute autre action est refusée. Les paramètres sont vérifiés ici, jamais exécutés tels quels.

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"
)

type Ordre struct {
	ID     int64           `json:"id"`
	Action string          `json:"action"`
	Params json.RawMessage `json:"params"`
}

type Action struct {
	Lourde bool // une seule action lourde à la fois par site
	Faire  func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error)
}

var actions = map[string]Action{
	"etat": {false, func(ctx context.Context, a *Agent, _ Journal, _ json.RawMessage) (any, error) {
		return a.etat(ctx), nil
	}},
	"chercher_maj": {false, func(ctx context.Context, a *Agent, j Journal, _ json.RawMessage) (any, error) {
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		if p.logiciel() {
			return chercherMajLogiciel(a.cfg, p), nil
		}
		kitHub = a.kitAJour
		return chercherMaj(ctx, j, a.cfg, p)
	}},
	"mettre_a_jour": {true, func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			Garder int `json:"garder"`
		}
		_ = json.Unmarshal(params, &q)
		if p, err := lireProjet(a.cfg.Dossier); err == nil && p.logiciel() {
			return demanderMajLogiciel(j, numeroOrdre(j))
		}
		kitHub = a.kitAJour
		return mettreAJour(ctx, j, a.cfg, borne(q.Garder, 1, 100, 10))
	}},
	"revenir": {true, func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			Garder int `json:"garder"`
		}
		_ = json.Unmarshal(params, &q)
		return revenir(ctx, j, a.cfg, borne(q.Garder, 1, 100, 10))
	}},
	"redemarrer": {true, func(ctx context.Context, a *Agent, j Journal, _ json.RawMessage) (any, error) {
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		if err := redemarrer(ctx, j, a.cfg.Dossier, p); err != nil {
			return nil, err
		}
		return map[string]bool{"ok": true}, attendreSante(ctx, j, p.Sante, dureeSante)
	}},
	"sauvegarder": {true, func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			Raison string `json:"raison"`
			Garder int    `json:"garder"`
		}
		_ = json.Unmarshal(params, &q)
		if q.Raison == "" {
			q.Raison = "manuelle"
		}
		if !reRaison.MatchString(q.Raison) {
			return nil, errors.New("raison invalide")
		}
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		id, err := sauvegarder(ctx, j, a.cfg.Dossier, p, q.Raison, borne(q.Garder, 1, 100, 10))
		return map[string]any{"id": id, "sauvegardes": listerSauvegardes()}, err
	}},
	"lister_sauvegardes": {false, func(context.Context, *Agent, Journal, json.RawMessage) (any, error) {
		return listerSauvegardes(), nil
	}},
	// Pas « lourde » (plusieurs suppressions d'affilée passent), mais refusée pendant une sauvegarde ou une restauration.
	"supprimer_sauvegarde": {false, func(_ context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			ID string `json:"id"`
		}
		if json.Unmarshal(params, &q) != nil {
			return nil, errors.New("sauvegarde inconnue")
		}
		a.mu.Lock()
		occupe := a.lourde
		a.mu.Unlock()
		if occupe {
			return nil, errors.New("une autre action est en cours sur ce site : réessaie quand elle sera finie")
		}
		if err := supprimerSauvegarde(q.ID); err != nil {
			return nil, err
		}
		j.Ecrire("Sauvegarde %s supprimée.", q.ID)
		return map[string]any{"supprimee": q.ID, "sauvegardes": listerSauvegardes()}, nil
	}},
	"restaurer": {true, func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			ID     string `json:"id"`
			Garder int    `json:"garder"`
		}
		if json.Unmarshal(params, &q) != nil || !reIDSauvegarde.MatchString(q.ID) {
			return nil, errors.New("sauvegarde inconnue")
		}
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		if err := verifierArchive(q.ID, p.Sauvegarde.Chemins); err != nil {
			return nil, fmt.Errorf("%w : rien n'a été touché", err)
		}
		j.Ecrire("1. Sauvegarde de l'état actuel d'abord")
		avant, err := sauvegarder(ctx, j, a.cfg.Dossier, p, "avant-restauration", borne(q.Garder, 1, 100, 10)+1)
		if err != nil {
			return nil, fmt.Errorf("sauvegarde de l'état actuel impossible, rien n'a été touché : %w", err)
		}
		j.Ecrire("2. Remise des données de %s", q.ID)
		if err := remettreDonnees(ctx, j, a.cfg.Dossier, p, q.ID); err != nil {
			_ = redemarrer(ctx, j, a.cfg.Dossier, p)
			return nil, err
		}
		j.Ecrire("3. Redémarrage et vérification")
		if err := redemarrer(ctx, j, a.cfg.Dossier, p); err != nil {
			return nil, err
		}
		if err := attendreSante(ctx, j, p.Sante, dureeSante); err != nil {
			j.Ecrire("Le site ne répond pas : on remet l'état d'avant (%s).", avant)
			e := remettreDonnees(ctx, j, a.cfg.Dossier, p, avant)
			_ = redemarrer(ctx, j, a.cfg.Dossier, p)
			if e != nil {
				return nil, fmt.Errorf("après restauration %v ; l'état d'avant n'a pas pu être remis : %w", err, e)
			}
			return nil, fmt.Errorf("après restauration %v ; l'état d'avant est remis", err)
		}
		return map[string]string{"restauree": q.ID, "avant": avant}, nil
	}},
	"journal_service": {false, func(ctx context.Context, a *Agent, _ Journal, params json.RawMessage) (any, error) {
		var q struct {
			Lignes int `json:"lignes"`
		}
		_ = json.Unmarshal(params, &q)
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		texte, err := journalService(ctx, a.cfg.Dossier, p, borne(q.Lignes, 1, 500, 100))
		return map[string]string{"journal": texte}, err
	}},
	"lire_idees": {false, func(_ context.Context, a *Agent, _ Journal, _ json.RawMessage) (any, error) {
		p, err := lireProjet(a.cfg.Dossier)
		if err != nil {
			return nil, err
		}
		if p.Idees == "" || !cheminSur(p.Idees) {
			return map[string]string{"idees": ""}, nil
		}
		b, err := os.ReadFile(filepath.Join(a.cfg.Dossier, filepath.Clean(p.Idees)))
		if err != nil {
			return map[string]string{"idees": ""}, nil
		}
		if len(b) > 200_000 {
			b = b[:200_000]
		}
		return map[string]string{"idees": string(b)}, nil
	}},
	"appliquer_config": {false, func(ctx context.Context, a *Agent, _ Journal, _ json.RawMessage) (any, error) {
		return map[string]bool{"ok": true}, a.appliquerConfig(ctx)
	}},
	"copier_commun": {false, func(ctx context.Context, a *Agent, j Journal, params json.RawMessage) (any, error) {
		var q struct {
			Version string `json:"version"`
		}
		_ = json.Unmarshal(params, &q)
		versions := []string{}
		if q.Version != "" {
			versions = append(versions, q.Version)
		} else {
			b, err := os.ReadFile(filepath.Join(dossierEtat, "site.json"))
			if err != nil {
				return nil, errors.New("pas encore de site.json : rien à copier")
			}
			for v := range versionsVoulues(b) {
				versions = append(versions, v)
			}
		}
		var res []*ResultatCommun
		for _, v := range versions {
			r, err := a.copierCommun(ctx, j, v)
			if err != nil {
				return res, err
			}
			res = append(res, r)
		}
		return res, nil
	}},
	"maj_agent": {true, func(ctx context.Context, a *Agent, j Journal, _ json.RawMessage) (any, error) {
		return a.majAgent(ctx, j)
	}},
}

func borne(v, mini, maxi, defaut int) int {
	if v == 0 {
		return defaut
	}
	if v < mini {
		return mini
	}
	if v > maxi {
		return maxi
	}
	return v
}

// --------------------------------------------------------------- exécution

// Execution : une action en cours ou finie, et son journal (envoyé au hub au fil de l'eau).
type Execution struct {
	Ordre    int64  `json:"ordre"`
	Etat     string `json:"etat"` // en_cours | fini | echec
	Journal  string `json:"journal,omitempty"`
	Resultat any    `json:"resultat,omitempty"`
	Message  string `json:"message,omitempty"`

	mu     sync.Mutex
	envoye int // lignes du journal déjà envoyées
	lignes []string
}

func (e *Execution) Ecrire(format string, args ...any) {
	ligne := fmt.Sprintf(format, args...)
	e.mu.Lock()
	e.lignes = append(e.lignes, time.Now().Format("15:04:05")+" "+ligne)
	e.mu.Unlock()
}

func (e *Execution) finir(etat, message string, resultat any) {
	e.mu.Lock()
	e.Etat, e.Message, e.Resultat = etat, message, resultat
	e.mu.Unlock()
}

// executer lance une action de la liste fermée ; refuse tout le reste.
func executer(ctx context.Context, a *Agent, o Ordre, e *Execution) {
	act, ok := actions[o.Action]
	if !ok {
		e.finir("echec", fmt.Sprintf("Action « %s » refusée : elle n'est pas dans la liste de l'agent.", o.Action), nil)
		return
	}
	if refus := refuserPourLogiciel(ctx, a, o.Action); refus != "" {
		e.finir("echec", refus, nil)
		return
	}
	r, err := act.Faire(ctx, a, e, o.Params)
	if err != nil {
		e.Ecrire("Échec : %v", err)
		e.finir("echec", err.Error(), r)
		return
	}
	e.finir("fini", "", r)
}

// numeroOrdre : le numéro de l'ordre en cours (0 si le journal n'est pas celui d'un ordre).
func numeroOrdre(j Journal) int64 {
	if e, ok := j.(*Execution); ok {
		return e.Ordre
	}
	return 0
}
