package main

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

type journalTest struct {
	mu     sync.Mutex
	lignes []string
}

func (j *journalTest) Ecrire(f string, a ...any) {
	j.mu.Lock()
	j.lignes = append(j.lignes, fmt.Sprintf(f, a...))
	j.mu.Unlock()
}

// site de test : un dossier avec passerelle.json et des données.
func preparer(t *testing.T, sante string) (string, *Projet) {
	t.Helper()
	dossierEtat = t.TempDir()
	d := t.TempDir()
	pj := fmt.Sprintf(`{"format": 1, "nom": "Essai", "service": {"type": "aucun"}, "installer": ["true"],
		"sante": %q, "sauvegarde": {"chemins": ["data/"], "exclure": ["data/cache/"]}}`, sante)
	ecrire(t, filepath.Join(d, "passerelle.json"), pj)
	ecrire(t, filepath.Join(d, "data", "base.txt"), "version 1")
	ecrire(t, filepath.Join(d, "data", "cache", "gros.bin"), "à ne pas garder")
	p, err := lireProjet(d)
	if err != nil {
		t.Fatal(err)
	}
	return d, p
}

func ecrire(t *testing.T, chemin, contenu string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin, []byte(contenu), 0o644); err != nil {
		t.Fatal(err)
	}
}

func lire(t *testing.T, chemin string) string {
	t.Helper()
	b, err := os.ReadFile(chemin)
	if err != nil {
		return ""
	}
	return string(b)
}

func TestActionInconnueRefusee(t *testing.T) {
	d, _ := preparer(t, "")
	a := nouvelAgent(&Config{Dossier: d, Branche: "main"})
	for _, nom := range []string{"rm", "shell", "executer", "etat; rm -rf /", ""} {
		e := &Execution{}
		executer(context.Background(), a, Ordre{ID: 1, Action: nom}, e)
		if e.Etat != "echec" || !strings.Contains(e.Message, "refusée") {
			t.Fatalf("%q acceptée : %+v", nom, e)
		}
	}
}

func TestParametresVerifies(t *testing.T) {
	d, _ := preparer(t, "")
	a := nouvelAgent(&Config{Dossier: d, Branche: "main"})
	for _, id := range []string{"../../etc/passwd", "20261208-101010-x; rm", "", "20261208-101010-"} {
		e := &Execution{}
		executer(context.Background(), a, Ordre{ID: 1, Action: "restaurer", Params: json.RawMessage(fmt.Sprintf(`{"id": %q}`, id))}, e)
		if e.Etat != "echec" {
			t.Fatalf("id %q accepté", id)
		}
	}
	if borne(100000, 1, 500, 100) != 500 || borne(0, 1, 500, 100) != 100 || borne(-3, 1, 500, 100) != 1 {
		t.Fatal("borne")
	}
	if cheminSur("../x") || cheminSur("/etc") || !cheminSur("data/") || cheminSur("..") {
		t.Fatal("cheminSur")
	}
}

func TestSauvegarderModifierRestaurer(t *testing.T) {
	d, p := preparer(t, "")
	j := &journalTest{}
	id, err := sauvegarder(context.Background(), j, d, p, "manuelle", 10)
	if err != nil {
		t.Fatal(err)
	}
	ecrire(t, filepath.Join(d, "data", "base.txt"), "version 2 (abîmée)")
	ecrire(t, filepath.Join(d, "data", "nouveau.txt"), "ajouté après")
	dossierAvant, _ := os.Stat(filepath.Join(d, "data"))
	if err := restaurerFichiers(j, d, p, id); err != nil {
		t.Fatal(err)
	}
	if apres, _ := os.Stat(filepath.Join(d, "data")); !os.SameFile(dossierAvant, apres) {
		t.Fatal("le dossier a été remplacé : un conteneur Docker en marche ne verrait plus ses données")
	}
	if got := lire(t, filepath.Join(d, "data", "base.txt")); got != "version 1" {
		t.Fatalf("données d'avant attendues, lu %q", got)
	}
	if _, err := os.Stat(filepath.Join(d, "data", "nouveau.txt")); err == nil {
		t.Fatal("un fichier ajouté après la sauvegarde est resté")
	}
	if _, err := os.Stat(filepath.Join(d, "data", "cache", "gros.bin")); err == nil {
		t.Fatal("le dossier exclu a été sauvegardé")
	}
	if l := listerSauvegardes(); len(l) != 1 || l[0].Raison != "manuelle" {
		t.Fatalf("liste : %+v", l)
	}
}

func TestSupprimerSauvegarde(t *testing.T) {
	d, p := preparer(t, "")
	id, err := sauvegarder(context.Background(), journalMuet{}, d, p, "manuelle", 10)
	if err != nil {
		t.Fatal(err)
	}
	a := nouvelAgent(&Config{Dossier: d, Branche: "main"})
	for _, mauvais := range []string{"../../etc/passwd", "", id + "/../x"} {
		e := &Execution{}
		executer(context.Background(), a, Ordre{ID: 1, Action: "supprimer_sauvegarde", Params: json.RawMessage(fmt.Sprintf(`{"id": %q}`, mauvais))}, e)
		if e.Etat != "echec" {
			t.Fatalf("id %q accepté", mauvais)
		}
	}
	e := &Execution{}
	executer(context.Background(), a, Ordre{ID: 2, Action: "supprimer_sauvegarde", Params: json.RawMessage(fmt.Sprintf(`{"id": %q}`, id))}, e)
	if e.Etat != "fini" {
		t.Fatalf("suppression refusée : %+v", e)
	}
	if len(listerSauvegardes()) != 0 {
		t.Fatal("la sauvegarde est encore là")
	}
	if _, err := os.Stat(cheminArchive(id) + ".sha256"); err == nil {
		t.Fatal("l'empreinte est restée")
	}
	e = &Execution{}
	executer(context.Background(), a, Ordre{ID: 3, Action: "supprimer_sauvegarde", Params: json.RawMessage(fmt.Sprintf(`{"id": %q}`, id))}, e)
	if e.Etat != "echec" {
		t.Fatal("une sauvegarde déjà supprimée : échec attendu")
	}
}

func TestSauvegardesGardees(t *testing.T) {
	d, p := preparer(t, "")
	for i := 0; i < 4; i++ {
		id, err := sauvegarder(context.Background(), journalMuet{}, d, p, fmt.Sprintf("essai-%c", 'a'+i), 2)
		if err != nil {
			t.Fatal(err)
		}
		_ = id
		time.Sleep(1100 * time.Millisecond) // un id par seconde
	}
	if n := len(listerSauvegardes()); n != 2 {
		t.Fatalf("%d sauvegardes gardées au lieu de 2", n)
	}
}

func TestSauvegardeAbimeeRefusee(t *testing.T) {
	d, p := preparer(t, "")
	id, err := sauvegarder(context.Background(), journalMuet{}, d, p, "manuelle", 10)
	if err != nil {
		t.Fatal(err)
	}
	f, _ := os.OpenFile(cheminArchive(id), os.O_WRONLY, 0)
	f.WriteAt([]byte("XXXX"), 30)
	f.Close()
	ecrire(t, filepath.Join(d, "data", "base.txt"), "version 2")
	if err := restaurerFichiers(journalMuet{}, d, p, id); err == nil {
		t.Fatal("sauvegarde abîmée acceptée")
	}
	if lire(t, filepath.Join(d, "data", "base.txt")) != "version 2" {
		t.Fatal("le site a été touché")
	}
}

func TestArchivePiegeeRefusee(t *testing.T) {
	d, p := preparer(t, "")
	for _, nom := range []string{"../evade.txt", "data/../../evade.txt", "/etc/cron.d/x", "autre/x.txt"} {
		id := "20261208-101010-piege"
		os.MkdirAll(dossierSauvegardes(), 0o700)
		f, _ := os.Create(cheminArchive(id))
		h := sha256.New()
		gz := gzip.NewWriter(io2(f, h))
		tw := tar.NewWriter(gz)
		tw.WriteHeader(&tar.Header{Name: nom, Mode: 0o644, Size: 3, Typeflag: tar.TypeReg})
		tw.Write([]byte("abc"))
		tw.Close()
		gz.Close()
		f.Close()
		os.WriteFile(cheminArchive(id)+".sha256", []byte(hex.EncodeToString(h.Sum(nil))), 0o600)
		if err := restaurerFichiers(journalMuet{}, d, p, id); err == nil || !strings.Contains(err.Error(), "interdit") {
			t.Fatalf("%s : %v", nom, err)
		}
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(d), "evade.txt")); err == nil {
		t.Fatal("fichier écrit hors du site")
	}
}

// ---------------------------------------------------------------- mises à jour (git)

func gitT(t *testing.T, dossier string, args ...string) string {
	t.Helper()
	cmd := exec.Command("git", args...)
	cmd.Dir = dossier
	cmd.Env = append(os.Environ(), "GIT_AUTHOR_NAME=t", "GIT_AUTHOR_EMAIL=t@t", "GIT_COMMITTER_NAME=t", "GIT_COMMITTER_EMAIL=t@t")
	out, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("git %v : %v\n%s", args, err, out)
	}
	return strings.TrimSpace(string(out))
}

// depot : un « GitHub » local (dépôt nu) et le site cloné depuis.
func depot(t *testing.T, sante string) (origine, travail, site string) {
	dossierEtat = t.TempDir()
	racine := t.TempDir()
	origine = filepath.Join(racine, "origine.git")
	travail = filepath.Join(racine, "travail")
	site = filepath.Join(racine, "site")
	gitT(t, racine, "init", "-q", "--bare", "-b", "main", origine)
	gitT(t, racine, "clone", "-q", origine, travail)
	pj := fmt.Sprintf(`{"format": 1, "nom": "Essai", "service": {"type": "aucun"}, "installer": ["true"],
		"sante": %q, "sauvegarde": {"chemins": ["data/"]}}`, sante)
	ecrire(t, filepath.Join(travail, "passerelle.json"), pj)
	ecrire(t, filepath.Join(travail, "nouveautes.json"), `[{"version": "1.0"}]`)
	ecrire(t, filepath.Join(travail, ".gitignore"), "data/\n.env\n")
	gitT(t, travail, "add", "-A")
	gitT(t, travail, "commit", "-qm", "v1")
	gitT(t, travail, "push", "-q", "origin", "main")
	gitT(t, racine, "clone", "-q", origine, site)
	ecrire(t, filepath.Join(site, "data", "base.txt"), "données v1")
	ecrire(t, filepath.Join(site, ".env"), "SECRET=garde-moi")
	return
}

func publier(t *testing.T, travail, version, installer string) {
	pj := lire(t, filepath.Join(travail, "passerelle.json"))
	pj = strings.Replace(pj, pj[strings.Index(pj, `"installer"`):strings.Index(pj, `"sante"`)],
		fmt.Sprintf(`"installer": [%q], `, installer), 1)
	ecrire(t, filepath.Join(travail, "passerelle.json"), pj)
	ecrire(t, filepath.Join(travail, "nouveautes.json"), fmt.Sprintf(`[{"version": %q}]`, version))
	gitT(t, travail, "commit", "-qam", "version "+version)
	gitT(t, travail, "push", "-q", "origin", "main")
}

func TestMiseAJourReussie(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	publier(t, travail, "1.1", "echo installé > data/installe.txt")
	cfg := &Config{Dossier: site, Branche: "main"}
	n, err := chercherMaj(context.Background(), journalMuet{}, cfg, mustProjet(t, site))
	if err != nil || n.Nombre != 1 || n.Version != "1.1" {
		t.Fatalf("chercher : %+v %v", n, err)
	}
	r, err := mettreAJour(context.Background(), &journalTest{}, cfg, 10)
	if err != nil {
		t.Fatalf("échec : %v", err)
	}
	if r.Version != "1.1" || r.DejaAJour || r.Revenu {
		t.Fatalf("résultat : %+v", r)
	}
	if lire(t, filepath.Join(site, ".env")) != "SECRET=garde-moi" {
		t.Fatal(".env touché")
	}
	if lireMemoire().Precedente != r.Avant {
		t.Fatal("version précédente pas notée")
	}
	r2, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10)
	if err != nil || !r2.DejaAJour {
		t.Fatalf("deuxième fois : %+v %v", r2, err)
	}
	// Revenir à la version précédente.
	if r3, err := revenir(context.Background(), journalMuet{}, cfg, 10); err != nil || r3.Version != "1.0" {
		t.Fatalf("revenir : %+v %v", r3, err)
	}
}

// La pull request du site a été fusionnée en un seul commit : le code installé n'est pas dans l'histoire de main.
func TestMiseAJourApresUneFusionEnUnCommit(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	ecrire(t, filepath.Join(site, "nouveautes.json"), `[{"version": "1.0.5"}]`)
	gitT(t, site, "commit", "-qam", "installé à la main")
	ancien := gitT(t, site, "rev-parse", "HEAD")
	publier(t, travail, "1.1", "true")
	cfg := &Config{Dossier: site, Branche: "main"}
	r, err := mettreAJour(context.Background(), &journalTest{}, cfg, 10)
	if err != nil || r.Version != "1.1" || r.Revenu {
		t.Fatalf("%+v %v", r, err)
	}
	if gitT(t, site, "rev-parse", brancheGardee) != ancien || lire(t, filepath.Join(site, ".env")) != "SECRET=garde-moi" {
		t.Fatal("l'ancien code ou le .env est perdu")
	}
	if r, err := revenir(context.Background(), journalMuet{}, cfg, 10); err != nil || r.Version != "1.0.5" {
		t.Fatalf("revenir : %+v %v", r, err)
	}
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || r.Version != "1.1" {
		t.Fatalf("et de nouveau : %+v %v", r, err)
	}
}

// Site cloné avec une seule branche (git clone --depth 1 --branch …), puis passé sur main dans le hub, comme FuelLog.
func TestDepotCloneAvecUneSeuleBranche(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	for _, option := range [][]string{{"--single-branch"}, {"--depth", "1"}} {
		origine, travail, site := depot(t, srv.URL)
		gitT(t, travail, "push", "-q", "origin", "main:panel")
		site += "-seul"
		gitT(t, travail, append(append([]string{"clone", "-q", "--branch", "panel"}, option...), "file://"+origine, site)...)
		ecrire(t, filepath.Join(site, "data", "base.txt"), "données v1")
		cfg := &Config{Dossier: site, Branche: "main"}
		for _, v := range []string{"1.1", "1.2"} { // la 2e : la branche est déjà connue, elle doit encore avancer
			publier(t, travail, v, "true")
			if n, err := chercherMaj(context.Background(), journalMuet{}, cfg, mustProjet(t, site)); err != nil || n.Nombre != 1 || n.Version != v {
				t.Fatalf("%v, chercher %s : %+v %v", option, v, n, err)
			}
			if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || r.Version != v || r.Revenu {
				t.Fatalf("%v, mettre à jour %s : %+v %v", option, v, r, err)
			}
		}
		if b := gitT(t, site, "rev-parse", "--abbrev-ref", "HEAD"); b != "main" {
			t.Fatalf("branche : %s", b)
		}
	}
}

// Deux sites dans le même dépôt, mis à jour en même temps : le second attend que git soit libre au lieu de rater.
func TestMiseAJourAttendLeVerrouDeGit(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	publier(t, travail, "1.1", "true")
	cfg := &Config{Dossier: site, Branche: "main"}
	verrou := filepath.Join(site, ".git", "index.lock")
	ecrire(t, verrou, "")
	attenteVerrou = 1500 * time.Millisecond
	defer func() { attenteVerrou = time.Minute }()
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err == nil {
		t.Fatalf("un verrou qui ne part jamais doit finir par se dire : %+v", r)
	}
	attenteVerrou = 20 * time.Second
	go func() { time.Sleep(1200 * time.Millisecond); os.Remove(verrou) }()
	j := &journalTest{}
	if r, err := mettreAJour(context.Background(), j, cfg, 10); err != nil || r.Version != "1.1" {
		t.Fatalf("%+v %v", r, err)
	}
}

func TestMiseAJourQuiNeDemarrePasRevientEnArriere(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	avant := gitT(t, site, "rev-parse", "HEAD")
	// La nouvelle version abîme les données puis échoue à l'installation.
	publier(t, travail, "2.0", "echo abîmé > data/base.txt && exit 1")
	cfg := &Config{Dossier: site, Branche: "main"}
	r, err := mettreAJour(context.Background(), &journalTest{}, cfg, 10)
	if err == nil || !r.Revenu {
		t.Fatalf("aurait dû échouer et revenir : %+v %v", r, err)
	}
	if got := gitT(t, site, "rev-parse", "HEAD"); got != avant {
		t.Fatal("le code n'est pas revenu à la version d'avant")
	}
	if got := lire(t, filepath.Join(site, "data", "base.txt")); got != "données v1" {
		t.Fatalf("données d'avant attendues, lu %q", got)
	}
	if lire(t, filepath.Join(site, ".env")) != "SECRET=garde-moi" {
		t.Fatal(".env touché")
	}
}

func TestMiseAJourSiteMuetRevient(t *testing.T) {
	dureeSante = 3 * time.Second
	defer func() { dureeSante = 120 * time.Second }()
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(503) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	avant := gitT(t, site, "rev-parse", "HEAD")
	publier(t, travail, "2.0", "true")
	r, err := mettreAJour(context.Background(), journalMuet{}, &Config{Dossier: site, Branche: "main"}, 10)
	if err == nil || !r.Revenu || gitT(t, site, "rev-parse", "HEAD") != avant {
		t.Fatalf("un site qui ne répond pas doit revenir en arrière : %+v %v", r, err)
	}
}

func mustProjet(t *testing.T, d string) *Projet {
	p, err := lireProjet(d)
	if err != nil {
		t.Fatal(err)
	}
	return p
}

// ---------------------------------------------------------------- mise à jour de l'agent

func TestMajAgentVerifieeParGitHub(t *testing.T) {
	bon := []byte("nouveau binaire")
	somme := sha256.Sum256(bon)
	servi := bon
	hub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+strings.Repeat("j", 43) {
			w.WriteHeader(401)
			return
		}
		w.Write(servi)
	}))
	defer hub.Close()
	github := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// l'empreinte n'existe que sur la branche du hub, pas sur « main » (branche du site)
		if r.URL.Path != "/claude/branche-du-hub/passerelle/agent/SHA256SUMS" {
			w.WriteHeader(404)
			return
		}
		fmt.Fprintf(w, "%s  %s\n", hex.EncodeToString(somme[:]), nomBinaire())
	}))
	defer github.Close()
	depotBrut = github.URL
	dossierEtat = t.TempDir()
	cheminSoi = filepath.Join(t.TempDir(), "passerelle-agent")
	os.WriteFile(cheminSoi, []byte("ancien"), 0o755)
	a := nouvelAgent(&Config{Hub: hub.URL, Jeton: strings.Repeat("j", 43), Dossier: t.TempDir(), Branche: "main"})
	if _, err := a.majAgent(context.Background(), journalMuet{}); err == nil {
		t.Fatal("sans branche du hub, l'empreinte devait être cherchée sur main (absente)")
	}
	a.brancheHub.Store("claude/branche-du-hub")

	servi = []byte("binaire piégé")
	if _, err := a.majAgent(context.Background(), journalMuet{}); err == nil {
		t.Fatal("faux binaire accepté")
	}
	if lire(t, cheminSoi) != "ancien" {
		t.Fatal("faux binaire installé")
	}
	servi = bon
	if _, err := a.majAgent(context.Background(), journalMuet{}); err != nil {
		t.Fatal(err)
	}
	if lire(t, cheminSoi) != string(bon) {
		t.Fatal("nouveau binaire pas installé")
	}
	<-quitter
}

// ---------------------------------------------------------------- battement

func TestBattement(t *testing.T) {
	d, _ := preparer(t, "")
	var mu sync.Mutex
	var recus []map[string]any
	donne := false
	revoque := false
	hub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if revoque || r.Header.Get("Authorization") != "Bearer "+strings.Repeat("k", 43) {
			w.WriteHeader(401)
			return
		}
		switch r.URL.Path {
		case "/api/agent/v1/battement":
			var c map[string]any
			json.NewDecoder(r.Body).Decode(&c)
			mu.Lock()
			if l, ok := c["resultats"].([]any); ok {
				for _, x := range l {
					recus = append(recus, x.(map[string]any))
				}
			}
			mu.Unlock()
			rep := ReponseBattement{Config: "abc"}
			if !donne {
				donne = true
				rep.Ordres = []Ordre{{ID: 7, Action: "lister_sauvegardes"}, {ID: 8, Action: "supprimer_tout"}}
			}
			json.NewEncoder(w).Encode(rep)
		case "/api/agent/v1/config":
			w.Write([]byte(`{"format": 1, "site": "essai", "empreinte": "abc", "cles": []}`))
		}
	}))
	defer hub.Close()
	a := nouvelAgent(&Config{Hub: hub.URL, Jeton: strings.Repeat("k", 43), Dossier: d, Branche: "main"})
	ctx := context.Background()
	for i := 0; i < 4; i++ {
		if err := a.battement(ctx); err != nil {
			t.Fatal(err)
		}
		time.Sleep(200 * time.Millisecond)
	}
	mu.Lock()
	etats := map[float64]string{}
	for _, r := range recus {
		etats[r["ordre"].(float64)] = r["etat"].(string)
	}
	mu.Unlock()
	if etats[7] != "fini" || etats[8] != "echec" {
		t.Fatalf("résultats : %v", etats)
	}
	if !strings.Contains(lire(t, filepath.Join(dossierEtat, "site.json")), `"essai"`) {
		t.Fatal("site.json pas écrit")
	}
	revoque = true
	if err := a.battement(ctx); err != errRefuse {
		t.Fatalf("jeton révoqué : %v", err)
	}
}

// Deux sites dans un même dépôt : un changement ailleurs n'est pas une mise à jour, et un site dont
// le code a été avancé par l'autre se met quand même à jour (il n'est pas « déjà à jour »).
func TestDepotPartage(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	cfg := &Config{Dossier: site, Branche: "main"}
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || r.DejaAJour {
		t.Fatalf("première fois (réinstallation) : %+v %v", r, err)
	}
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || !r.DejaAJour {
		t.Fatalf("deuxième fois : %+v %v", r, err)
	}
	// Un changement hors du site (ici un dossier « autre/ » non suivi) : rien à proposer.
	ecrire(t, filepath.Join(travail, "autre", "x.txt"), "x")
	gitT(t, travail, "add", "-A")
	gitT(t, travail, "commit", "-qm", "ailleurs")
	gitT(t, travail, "push", "-q", "origin", "main")
	p := mustProjet(t, site)
	n, err := chercherMaj(context.Background(), journalMuet{}, cfg, p)
	if err != nil || n.Nombre != 1 {
		t.Fatalf("chercher : %+v %v", n, err)
	}
	// L'autre site du dépôt avance le code (git pull) sans redémarrer celui-ci.
	gitT(t, site, "pull", "-q", "origin", "main")
	n, err = chercherMaj(context.Background(), journalMuet{}, cfg, p)
	if err != nil || n.Nombre != 1 {
		t.Fatalf("après le pull de l'autre site, la mise à jour doit rester proposée : %+v %v", n, err)
	}
	r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10)
	if err != nil || r.DejaAJour {
		t.Fatalf("doit réinstaller et redémarrer : %+v %v", r, err)
	}
	if n, _ := chercherMaj(context.Background(), journalMuet{}, cfg, p); n.Nombre != 0 {
		t.Fatalf("plus rien à proposer : %+v", n)
	}
}

// Mise à jour faite à la main (sans l'agent) : la version affichée et les nouveautés suivent le commit noté par
// l'installation du site, pas celui que l'agent avait gardé.
func TestMiseAJourALaMain(t *testing.T) {
	_, travail, site := depot(t, "")
	cfg := &Config{Dossier: site, Branche: "main"}
	ctx := context.Background()
	ancien, err := commitActuel(ctx, site, "")
	if err != nil {
		t.Fatal(err)
	}
	noterEnPlace(ancien)
	ecrire(t, filepath.Join(travail, "x.txt"), "x")
	gitT(t, travail, "add", "-A")
	gitT(t, travail, "commit", "-qm", "suite")
	gitT(t, travail, "push", "-q", "origin", "main")
	gitT(t, site, "pull", "-q", "origin", "main")
	nouveau, _ := commitActuel(ctx, site, "")

	p := mustProjet(t, site)
	p.CommitEnPlace = "data/commit-en-place"
	note := filepath.Join(site, "data", "commit-en-place")
	for _, contenu := range []string{"", "--output=x\n", "main\n", strings.Repeat("0", 40) + "\n"} {
		if contenu != "" {
			ecrire(t, note, contenu)
		}
		if c, _ := enPlace(ctx, site, p); c != ancien {
			t.Fatalf("note %q : %s au lieu du commit gardé par l'agent", contenu, c)
		}
	}
	ecrire(t, note, nouveau+"\n")
	if c, _ := enPlace(ctx, site, p); c != nouveau {
		t.Fatalf("la note de l'installation n'est pas suivie : %s", c)
	}
	if n, err := chercherMaj(ctx, journalMuet{}, cfg, p); err != nil || n.Nombre != 0 {
		t.Fatalf("plus rien à proposer : %+v %v", n, err)
	}
}

func TestSuivreSeulementLeSite(t *testing.T) {
	_, travail, site := depot(t, "")
	cfg := &Config{Dossier: site, Branche: "main"}
	ecrire(t, filepath.Join(travail, "autre", "x.txt"), "x")
	gitT(t, travail, "add", "-A")
	gitT(t, travail, "commit", "-qm", "ailleurs")
	gitT(t, travail, "push", "-q", "origin", "main")
	// Vu depuis un sous-dossier « app/ » : le changement de « autre/ » ne compte pas, sauf s'il est suivi.
	gitT(t, site, "pull", "-q", "origin", "main")
	gitT(t, site, "reset", "-q", "--hard", "HEAD~1")
	app := filepath.Join(site, "app")
	ecrire(t, filepath.Join(app, "passerelle.json"), `{"format": 1, "nom": "App", "service": {"type": "aucun"}}`)
	sub := &Config{Dossier: app, Branche: "main"}
	p := mustProjet(t, app)
	if n, err := chercherMaj(context.Background(), journalMuet{}, sub, p); err != nil || n.Nombre != 0 {
		t.Fatalf("changement ailleurs compté : %+v %v", n, err)
	}
	p.Suivre = []string{"../autre"}
	if n, err := chercherMaj(context.Background(), journalMuet{}, sub, p); err != nil || n.Nombre != 1 {
		t.Fatalf("dossier suivi pas compté : %+v %v", n, err)
	}
	_ = cfg
}

// Un fichier qui change ou disparaît pendant la sauvegarde (base SQLite en marche) ne casse pas l'archive.
func TestCopierFige(t *testing.T) {
	d := t.TempDir()
	f := filepath.Join(d, "base")
	os.WriteFile(f, []byte("abcdef"), 0o600)
	var b bytes.Buffer
	if err := copierFige(&b, f, 4); err != nil || b.String() != "abcd" {
		t.Fatalf("grandi : %q %v", b.String(), err)
	}
	b.Reset()
	if err := copierFige(&b, f, 8); err != nil || b.String() != "abcdef\x00\x00" {
		t.Fatalf("rapetissé : %q %v", b.String(), err)
	}
	b.Reset()
	if err := copierFige(&b, filepath.Join(d, "parti"), 3); err != nil || b.String() != "\x00\x00\x00" {
		t.Fatalf("parti : %q %v", b.String(), err)
	}
}

// Une erreur au milieu de la remise des données : tout revient comme avant.
func TestDefaireEchange(t *testing.T) {
	d := t.TempDir()
	ecrire(t, filepath.Join(d, "place", "a.txt"), "actuel")
	ecrire(t, filepath.Join(d, "nouveau", "a.txt"), "restauré")
	ecrire(t, filepath.Join(d, "nouveau", "b.txt"), "restauré")
	var faits []echange
	if err := echanger(&faits, filepath.Join(d, "place"), filepath.Join(d, "nouveau"), filepath.Join(d, "ancien")); err != nil {
		t.Fatal(err)
	}
	if got := lire(t, filepath.Join(d, "place", "a.txt")); got != "restauré" {
		t.Fatalf("lu %q", got)
	}
	defaire(faits)
	if got := lire(t, filepath.Join(d, "place", "a.txt")); got != "actuel" {
		t.Fatalf("lu %q", got)
	}
	if _, err := os.Stat(filepath.Join(d, "place", "b.txt")); err == nil {
		t.Fatal("un fichier restauré est resté")
	}
}

// Trop long : la commande et ce qu'elle a lancé s'arrêtent vraiment, et tout de suite.
func TestTropLongArreteTout(t *testing.T) {
	d := t.TempDir()
	debut := time.Now()
	_, err := lancer(context.Background(), nil, d, "", 300*time.Millisecond, "sh", "-c", "(sleep 2; echo encore > reste.txt) & wait")
	if err == nil || !strings.Contains(err.Error(), "trop long") {
		t.Fatalf("erreur attendue, reçu %v", err)
	}
	if time.Since(debut) > 1500*time.Millisecond {
		t.Fatal("on a attendu la fin de la commande au lieu de l'arrêter")
	}
	time.Sleep(2 * time.Second)
	if _, err := os.Stat(filepath.Join(d, "reste.txt")); err == nil {
		t.Fatal("un programme lancé par la commande a continué")
	}
}

// « Quoi de neuf » avant d'installer : seulement les versions plus récentes que celle en place, avec leur texte.
func TestNotesAVenir(t *testing.T) {
	_, travail, site := depot(t, "")
	cfg := &Config{Dossier: site, Branche: "main"}
	pousser := func(contenu string) {
		ecrire(t, filepath.Join(travail, "nouveautes.json"), contenu)
		gitT(t, travail, "commit", "-qam", "suite")
		gitT(t, travail, "push", "-q", "origin", "main")
	}
	pousser(`[{"version": "1.2.0", "titre": "Une carte", "points": ["Voir la carte"], "corrections": ["Le titre"]},
		{"version": "1.1.0", "titre": "Un filtre"}, {"version": "1.0"}, {"version": "0.9"}]`)
	n, err := chercherMaj(context.Background(), journalMuet{}, cfg, mustProjet(t, site))
	if err != nil || len(n.Notes) != 2 || n.Notes[0].Titre != "Une carte" || n.Notes[0].Corrections[0] != "Le titre" || n.Notes[1].Version != "1.1.0" {
		t.Fatalf("notes : %+v %v", n, err)
	}
	pousser(`[{"version": "3.0.0", "titre": "Courte"}, {"version": "2.0.0", "points": ["` + strings.Repeat("é", 40_000) + `"]}, {"version": "1.0"}]`)
	if n, err = chercherMaj(context.Background(), journalMuet{}, cfg, mustProjet(t, site)); err != nil || len(n.Notes) != 1 {
		t.Fatalf("notes trop longues : %d %v", len(n.Notes), err)
	}
	pousser(`pas du JSON`) // illisible : la mise à jour se propose quand même, avec les titres des changements
	if n, err = chercherMaj(context.Background(), journalMuet{}, cfg, mustProjet(t, site)); err != nil || n.Nombre != 3 || len(n.Notes) != 0 {
		t.Fatalf("notes illisibles : %+v %v", n, err)
	}
}

func TestAttenteDemandeeParLeHub(t *testing.T) {
	for s, veut := range map[int]time.Duration{0: 5 * time.Second, -3: 5 * time.Second, 1: 2 * time.Second,
		5: 5 * time.Second, 15: 15 * time.Second, 3600: 30 * time.Second} {
		if d := attenteVoulue(s); d != veut {
			t.Errorf("attente %d : %v, attendu %v", s, d, veut)
		}
	}
	a := &Agent{execs: map[int64]*Execution{}}
	if a.prochain() != 5*time.Second {
		t.Error("avant la première réponse du hub : 5 s")
	}
	a.attente = 15 * time.Second
	if a.prochain() != 15*time.Second {
		t.Error("temps calme : ce que dit le hub")
	}
	a.execs[1] = &Execution{}
	if a.prochain() != 2*time.Second {
		t.Error("pendant une action, l'avancement part vite")
	}
}

func TestOublierVieux(t *testing.T) {
	vus := map[int64]bool{}
	for i := range int64(5000) {
		vus[i] = true
		oublierVieux(vus)
	}
	if len(vus) > 2*vusGardes || !vus[4999] || !vus[4999-vusGardes+1] || vus[0] {
		t.Errorf("%d numéros gardés", len(vus))
	}
}

// Le même commit : git n'est lancé qu'une fois pour sa date et sa version.
func TestEtatSansRelancerGit(t *testing.T) {
	ctx := context.Background()
	dossierEtat = t.TempDir()
	_, _, d := depot(t, "")
	a := nouvelAgent(&Config{Dossier: d, Branche: "main"})
	premier := a.etat(ctx)
	if premier["version"] != "1.0" || premier["commit_date"] == nil {
		t.Fatalf("état incomplet : %v", premier)
	}
	a.git.version, a.git.date = "gardée", "gardée"
	if e := a.etat(ctx); e["version"] != "gardée" || e["commit_date"] != "gardée" {
		t.Error("le même commit ne doit pas relancer git")
	}
	a.git.commit = "un autre"
	if e := a.etat(ctx); e["version"] != "1.0" {
		t.Error("un autre commit : git relu")
	}
}
