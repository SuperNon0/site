package main

// La boucle de l'agent : toutes les 5 s, « battement » vers le hub (sortant, HTTPS, jeton).
// Le hub répond avec les ordres à faire ; l'agent renvoie avancement et résultats.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type Agent struct {
	cfg    *Config
	client *http.Client

	mu         sync.Mutex
	execs      map[int64]*Execution // en cours ou finies pas encore confirmées par le hub
	lourde     bool                 // une action lourde tourne
	vus        map[int64]bool       // ordres déjà reçus (jamais deux fois)
	config     string               // empreinte de site.json appliquée
	communOcc  atomic.Bool          // une copie de l'interface commune tourne
	communErr  atomic.Bool          // la dernière copie a échoué : on réessaie
	communLe   time.Time            // dernière tentative
	dernierEt  time.Time
	majTentee  time.Time
	brancheHub atomic.Value // string : branche du dépôt du hub, où est publiée l'empreinte de l'agent
	// Logiciel (genre « logiciel ») : empreinte des nouveautés déjà envoyées, et quand.
	nouvEnvoyees string
	nouvLe       time.Time
}

func nouvelAgent(cfg *Config) *Agent {
	hubURL = cfg.Hub
	return &Agent{cfg: cfg, client: nouveauClient(20 * time.Second),
		execs: map[int64]*Execution{}, vus: map[int64]bool{}}
}

func (a *Agent) requete(ctx context.Context, methode, chemin string, corps any) (*http.Response, error) {
	var r io.Reader
	if corps != nil {
		b, err := json.Marshal(corps)
		if err != nil {
			return nil, err
		}
		r = bytes.NewReader(b)
	}
	req, err := http.NewRequestWithContext(ctx, methode, a.cfg.Hub+chemin, r)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Authorization", "Bearer "+a.cfg.Jeton)
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "passerelle-agent/"+Version)
	return a.client.Do(req)
}

type ReponseBattement struct {
	Ordres     []Ordre `json:"ordres"`
	Config     string  `json:"config"`
	AgentVoulu string  `json:"agent_voulu"`
	Branche    string  `json:"branche"`
	BrancheHub string  `json:"branche_hub"`
	Garder     int     `json:"garder"`
}

// battement : un aller-retour avec le hub.
func (a *Agent) battement(ctx context.Context) error {
	a.mu.Lock()
	var envoi []map[string]any
	avant := map[*Execution]int{} // pour renvoyer le même journal si le hub ne l'a pas reçu
	finis := []int64{}
	for id, e := range a.execs {
		e.mu.Lock()
		avant[e] = e.envoye
		nouv := e.lignes[e.envoye:]
		envoi = append(envoi, map[string]any{"ordre": id, "etat": e.Etat, "journal": strings.Join(nouv, "\n"),
			"resultat": e.Resultat, "message": e.Message})
		e.envoye = len(e.lignes)
		if e.Etat != "en_cours" {
			finis = append(finis, id)
		}
		e.mu.Unlock()
	}
	a.mu.Unlock()
	remettre := func() {
		for e, n := range avant {
			e.mu.Lock()
			e.envoye = n
			e.mu.Unlock()
		}
	}
	corps := map[string]any{"agent": Version, "resultats": envoi}
	if time.Since(a.dernierEt) > time.Minute {
		corps["etat"] = a.etat(ctx)
		a.dernierEt = time.Now()
	}
	// Un logiciel : le hub ne peut pas l'appeler, ses nouveautés et ses erreurs partent avec le battement.
	recu := func() {}
	if p, err := lireProjet(a.cfg.Dossier); err == nil && p.logiciel() {
		recu = a.envoisLogiciel(p, corps)
	}
	resp, err := a.requete(ctx, http.MethodPost, "/api/agent/v1/battement", corps)
	if err != nil {
		remettre()
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusUnauthorized || resp.StatusCode == http.StatusForbidden {
		remettre()
		return errRefuse
	}
	if resp.StatusCode != 200 {
		remettre()
		return fmt.Errorf("le hub a répondu %d", resp.StatusCode)
	}
	var rep ReponseBattement
	if err := json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&rep); err != nil {
		remettre()
		return err
	}
	recu()
	a.mu.Lock()
	for _, id := range finis {
		delete(a.execs, id)
	}
	a.mu.Unlock()
	if rep.Branche != "" && rep.Branche != a.cfg.Branche && reBranche(rep.Branche) {
		a.cfg.Branche = rep.Branche // « Branche suivie » réglée dans le hub
	}
	if rep.BrancheHub != "" && reBranche(rep.BrancheHub) {
		a.brancheHub.Store(rep.BrancheHub)
	}
	if rep.Config != "" && rep.Config != a.config {
		if err := a.appliquerConfig(ctx); err != nil {
			log.Printf("site.json : %v", err)
		}
	} else if a.communErr.Load() && time.Since(a.communLe) > 30*time.Second {
		a.lancerCopieCommun(ctx)
	}
	for _, o := range rep.Ordres {
		a.recevoir(ctx, o, rep.Garder)
	}
	if rep.AgentVoulu != "" && rep.AgentVoulu != Version && time.Since(a.majTentee) > 10*time.Minute {
		a.majTentee = time.Now()
		a.recevoir(ctx, Ordre{ID: -time.Now().Unix(), Action: "maj_agent"}, 0)
	}
	return nil
}

var errRefuse = errors.New("le hub refuse le jeton (agent révoqué ou clé régénérée)")

func reBranche(b string) bool {
	if len(b) == 0 || len(b) > 100 || strings.Contains(b, "..") || strings.HasPrefix(b, "-") {
		return false
	}
	for _, c := range b {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.ContainsRune("/._-", c)) {
			return false
		}
	}
	return true
}

func (a *Agent) recevoir(ctx context.Context, o Ordre, garder int) {
	a.mu.Lock()
	if a.vus[o.ID] {
		a.mu.Unlock()
		return
	}
	a.vus[o.ID] = true
	e := &Execution{Ordre: o.ID, Etat: "en_cours"}
	a.execs[o.ID] = e
	act, connue := actions[o.Action]
	if connue && act.Lourde && a.lourde {
		e.finir("echec", "Une autre action est déjà en cours sur ce site : réessaie quand elle sera finie.", nil)
		a.mu.Unlock()
		return
	}
	if connue && act.Lourde {
		a.lourde = true
	}
	a.mu.Unlock()
	if garder > 0 && len(o.Params) > 0 {
		// Le hub envoie le nombre de sauvegardes à garder (réglage du hub).
		var m map[string]any
		if json.Unmarshal(o.Params, &m) == nil && m["garder"] == nil {
			m["garder"] = garder
			o.Params, _ = json.Marshal(m)
		}
	} else if garder > 0 {
		o.Params, _ = json.Marshal(map[string]int{"garder": garder})
	}
	go func() {
		defer func() {
			if r := recover(); r != nil {
				e.finir("echec", fmt.Sprintf("erreur interne de l'agent : %v", r), nil)
			}
			if connue && act.Lourde {
				a.mu.Lock()
				a.lourde = false
				a.mu.Unlock()
			}
		}()
		executer(ctx, a, o, e)
	}()
}

// etat : ce que le tableau de bord affiche.
func (a *Agent) etat(ctx context.Context) map[string]any {
	m := map[string]any{"agent": Version, "arch": runtime.GOARCH, "branche": a.cfg.Branche,
		"disque_libre_pct": disqueLibrePct(a.cfg.Dossier)}
	p, err := lireProjet(a.cfg.Dossier)
	if err != nil {
		m["probleme"] = err.Error()
		return m
	}
	m["nom"] = p.Nom
	m["modules"] = p.Modules
	if p.logiciel() {
		return a.etatLogiciel(m, p)
	}
	// Le code qui tourne pour ce site (pas forcément le HEAD d'un dépôt partagé).
	if c, err := enPlace(ctx, a.cfg.Dossier, p.Utilisateur); err == nil {
		m["commit"] = c
		if d, err := git(ctx, nil, a.cfg.Dossier, p.Utilisateur, "log", "-1", "--format=%cI", c); err == nil {
			m["commit_date"] = strings.TrimSpace(d)
		}
		m["version"] = versionSite(ctx, a.cfg.Dossier, p, c)
	}
	m["service"] = serviceActif(ctx, p)
	m["precedente"] = lireMemoire().Precedente != ""
	l := listerSauvegardes()
	m["sauvegardes"] = len(l)
	if len(l) > 0 {
		m["derniere_sauvegarde"] = l[0]
	}
	return m
}

// appliquerConfig : site.json demandé au hub, écrit pour le kit du site (0640, groupe du site).
func (a *Agent) appliquerConfig(ctx context.Context) error {
	resp, err := a.requete(ctx, http.MethodGet, "/api/agent/v1/config", nil)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("le hub a répondu %d", resp.StatusCode)
	}
	b, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return err
	}
	var verif struct {
		Format    int    `json:"format"`
		Empreinte string `json:"empreinte"`
	}
	if json.Unmarshal(b, &verif) != nil || verif.Format != 1 {
		return errors.New("site.json reçu invalide")
	}
	chemin := filepath.Join(dossierEtat, "site.json")
	if err := ecrireAtomique(chemin, b, 0o640); err != nil {
		return err
	}
	if p, err := lireProjet(a.cfg.Dossier); err == nil && p.Utilisateur != "" && os.Geteuid() == 0 {
		groupeDuSite(chemin, p.Utilisateur)
	}
	a.config = verif.Empreinte
	a.lancerCopieCommun(ctx)
	return nil
}

// lancerCopieCommun : copie l'interface commune à côté de la boucle (le battement continue).
func (a *Agent) lancerCopieCommun(ctx context.Context) {
	b, err := os.ReadFile(filepath.Join(dossierEtat, "site.json"))
	if err != nil || len(aCopier(versionsVoulues(b))) == 0 {
		a.communErr.Store(false)
		return
	}
	if !a.communOcc.CompareAndSwap(false, true) {
		return
	}
	a.communLe = time.Now()
	go func() {
		defer a.communOcc.Store(false)
		if err := a.synchroniserCommun(ctx, b); err != nil {
			log.Print(err)
			a.communErr.Store(true)
			return
		}
		a.communErr.Store(false)
	}()
}

// tourner : la boucle principale. Un jeton refusé : on ralentit (le hub peut l'avoir révoqué).
func (a *Agent) tourner(ctx context.Context) {
	attente := 5 * time.Second
	for {
		err := a.battement(ctx)
		switch {
		case err == nil:
			attente = 5 * time.Second
		case errors.Is(err, errRefuse):
			log.Print(err)
			attente = time.Minute
		default:
			log.Printf("hub injoignable : %v", err)
			if attente < 15*time.Second { // au plus 15 s : le hub voit « Déconnecté » après 20 s sans nouvelles
				attente += 5 * time.Second
			}
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(attente):
		}
	}
}
