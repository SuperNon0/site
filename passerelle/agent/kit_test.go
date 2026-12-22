package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func ecrireF(t *testing.T, chemin, contenu string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(chemin, []byte(contenu), 0o640); err != nil {
		t.Fatal(err)
	}
}

func TestKitDuHub(t *testing.T) {
	neuf := map[string]string{
		"node/passerelle-kit.ts": "// kit 1.1.1", "node/passerelle-auth.ts": "// auth neuf",
		"python/passerelle_kit.py": "# kit", "python/passerelle_auth.py": "# auth",
	}
	triche := false
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/kit/node/manifeste.json" {
			m := ManifesteKit{Format: 1, Version: "1.1.1", Fichiers: map[string]string{}}
			for k, v := range neuf {
				m.Fichiers[k] = sha([]byte(v))
			}
			_ = json.NewEncoder(w).Encode(m)
			return
		}
		if c, ok := neuf[strings.TrimPrefix(r.URL.Path, "/kit/")]; ok {
			if triche {
				c += " modifié en route"
			}
			_, _ = w.Write([]byte(c))
			return
		}
		w.WriteHeader(404)
	}))
	defer srv.Close()
	site := t.TempDir()
	ecrireF(t, filepath.Join(site, "server/src/passerelle-kit.ts"), "// kit 1.1.0")
	ecrireF(t, filepath.Join(site, "server/src/passerelle-auth.ts"), "// auth neuf")            // déjà à jour
	ecrireF(t, filepath.Join(site, "server/node_modules/x/passerelle-kit.ts"), "// pas touché") // dossier sauté
	ecrireF(t, filepath.Join(site, "passerelle/kits/node/passerelle-kit.ts"), "// source du hub")
	if l := trouverKit(site); strings.Join(l, ",") != "server/src/passerelle-auth.ts,server/src/passerelle-kit.ts" {
		t.Fatalf("trouvés : %v", l)
	}
	dossierEtat = t.TempDir()
	a := nouvelAgent(&Config{Hub: srv.URL, Jeton: strings.Repeat("j", 43), Dossier: site, Branche: "main"})
	r, err := a.kitAJour(context.Background(), site)
	if err != nil || r.Version != "1.1.1" || len(r.Changes) != 1 || r.Changes[0].Chemin != "server/src/passerelle-kit.ts" {
		t.Fatalf("kitAJour : %+v %v", r, err)
	}
	if err := appliquerKit(journalMuet{}, site, r); err != nil {
		t.Fatal(err)
	}
	if lire(t, filepath.Join(site, "server/src/passerelle-kit.ts")) != "// kit 1.1.1" {
		t.Fatal("kit pas posé")
	}
	if lire(t, filepath.Join(site, "passerelle/kits/node/passerelle-kit.ts")) != "// source du hub" {
		t.Fatal("source du kit touchée")
	}
	if r, _ := a.kitAJour(context.Background(), site); len(r.Changes) != 0 {
		t.Fatal("deuxième passage : rien ne doit changer")
	}
	// Un fichier qui ne correspond pas à son empreinte est refusé.
	ecrireF(t, filepath.Join(site, "server/src/passerelle-kit.ts"), "// vieux")
	triche = true
	if _, err := a.kitAJour(context.Background(), site); err == nil {
		t.Fatal("empreinte fausse acceptée")
	}
}

// Le code du site n'a pas bougé mais le kit du hub a changé : la mise à jour pose le kit, réinstalle et redémarre ;
// si le site ne redémarre plus, retour au kit d'avant. Avant de prendre du nouveau code, le kit est remis comme
// dans git (sinon la fusion refuse).
func TestMiseAJourDuKitSeul(t *testing.T) {
	sain := true
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		if !sain {
			w.WriteHeader(500)
			return
		}
		w.Write([]byte("ok"))
	}))
	defer srv.Close()
	_, travail, site := depot(t, srv.URL)
	ecrire(t, filepath.Join(travail, "src", "passerelle-kit.ts"), "// kit 1.1.0")
	gitT(t, travail, "add", "-A")
	gitT(t, travail, "commit", "-qm", "kit")
	gitT(t, travail, "push", "-q", "origin", "main")
	cfg := &Config{Dossier: site, Branche: "main"}
	defer func() { kitHub = nil }()
	kitHub = nil
	if _, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil {
		t.Fatal(err)
	}
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || !r.DejaAJour {
		t.Fatalf("à jour : %+v %v", r, err)
	}
	voulu := "// kit 1.1.1"
	kitHub = func(_ context.Context, dossier string) (*ResultatKit, error) {
		r := &ResultatKit{Version: "1.1.1", Fichiers: trouverKit(dossier)}
		for _, f := range r.Fichiers {
			if lire(t, filepath.Join(dossier, f)) != voulu {
				r.Changes = append(r.Changes, ChangementKit{Chemin: f, contenu: []byte(voulu)})
			}
		}
		return r, nil
	}
	p := mustProjet(t, site)
	if n, err := chercherMaj(context.Background(), journalMuet{}, cfg, p); err != nil || n.Nombre != 1 {
		t.Fatalf("le kit doit être proposé : %+v %v", n, err)
	}
	r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10)
	if err != nil || r.DejaAJour || r.Kit != "1.1.1" || lire(t, filepath.Join(site, "src", "passerelle-kit.ts")) != voulu {
		t.Fatalf("kit seul : %+v %v", r, err)
	}
	if n, _ := chercherMaj(context.Background(), journalMuet{}, cfg, p); n.Nombre != 0 {
		t.Fatalf("plus rien à proposer : %+v", n)
	}
	// « Revenir » garde la vraie version d'avant : un kit remplacé seul n'est pas une nouvelle version du site.
	if m := lireMemoire(); m.Precedente == r.Apres || m.EnPlace != r.Apres {
		t.Fatalf("mémoire après le kit seul : %+v (en place %s)", m, r.Apres)
	}
	// Nouveau code qui touche aussi le kit du dépôt : la fusion passe (le kit est remis avant), puis le kit revient.
	ecrire(t, filepath.Join(travail, "src", "passerelle-kit.ts"), "// kit 1.1.0 bis")
	publier(t, travail, "1.2", "true")
	if r, err := mettreAJour(context.Background(), journalMuet{}, cfg, 10); err != nil || r.Version != "1.2" {
		t.Fatalf("nouveau code : %+v %v", r, err)
	}
	if lire(t, filepath.Join(site, "src", "passerelle-kit.ts")) != voulu {
		t.Fatal("le kit du hub doit être reposé sur le nouveau code")
	}
	// Un kit qui casse le site : retour automatique au kit d'avant.
	voulu = "// kit 1.2.0 cassé"
	sain = false
	dureeAvant := dureeSante
	dureeSante = 300 * time.Millisecond
	defer func() { dureeSante = dureeAvant }()
	r, err = mettreAJour(context.Background(), journalMuet{}, cfg, 10)
	sain = true
	if err == nil || !r.Revenu {
		t.Fatalf("doit revenir : %+v %v", r, err)
	}
	if lire(t, filepath.Join(site, "src", "passerelle-kit.ts")) == "// kit 1.2.0 cassé" {
		t.Fatal("le kit cassé est resté")
	}
}
