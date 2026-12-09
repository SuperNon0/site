package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

// fauxHubCommun : sert /commun/v1/manifeste.json et ses fichiers, en comptant les téléchargements.
type fauxHubCommun struct {
	mu       sync.Mutex
	fichiers map[string]string
	triche   map[string]string // contenu servi à la place du vrai (fichier piégé)
	extra    map[string]string // chemins en plus dans le manifeste
	appels   map[string]int
}

func (f *fauxHubCommun) manifeste() ([]byte, string) {
	m := map[string]any{}
	lignes := []string{}
	for c, v := range f.fichiers {
		m[c] = map[string]any{"sha256": shaHex([]byte(v)), "taille": len(v)}
		lignes = append(lignes, c+shaHex([]byte(v)))
	}
	for c, v := range f.extra {
		m[c] = map[string]any{"sha256": shaHex([]byte(v)), "taille": len(v)}
	}
	e := shaHex([]byte(strings.Join(lignes, ",") + strings.Repeat("x", len(lignes))))[:16]
	b, _ := json.Marshal(map[string]any{"format": 1, "version": "v1", "empreinte": e, "fichiers": m})
	return b, e
}

func (f *fauxHubCommun) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.appels[r.URL.Path]++
	if r.URL.Path == "/commun/v1/manifeste.json" {
		b, _ := f.manifeste()
		w.Write(b)
		return
	}
	c := strings.TrimPrefix(r.URL.Path, "/commun/v1/")
	if v, ok := f.triche[c]; ok {
		w.Write([]byte(v))
		return
	}
	if v, ok := f.fichiers[c]; ok {
		w.Write([]byte(v))
		return
	}
	w.WriteHeader(404)
}

func nouveauFauxHub(t *testing.T) (*fauxHubCommun, *Agent) {
	f := &fauxHubCommun{fichiers: map[string]string{
		"commun.css": ":root{--acc:#b8a6ff}", "commun.js": "/* js */", "polices/a.woff2": "police",
	}, triche: map[string]string{}, extra: map[string]string{}, appels: map[string]int{}}
	srv := httptest.NewServer(f)
	t.Cleanup(srv.Close)
	dossierEtat = t.TempDir()
	return f, nouvelAgent(&Config{Hub: srv.URL, Jeton: strings.Repeat("j", 43), Dossier: t.TempDir(), Branche: "main"})
}

func TestCopieInterfaceCommune(t *testing.T) {
	f, a := nouveauFauxHub(t)
	ctx := context.Background()
	r, err := a.copierCommun(ctx, journalMuet{}, "v1")
	if err != nil {
		t.Fatal(err)
	}
	if r.Fichiers != 3 || r.Telecharges != 3 {
		t.Fatalf("copie : %+v", r)
	}
	servi := filepath.Join(dossierEtat, "commun", "v1")
	if lire(t, filepath.Join(servi, "commun.css")) != ":root{--acc:#b8a6ff}" || lire(t, filepath.Join(servi, "polices", "a.woff2")) != "police" {
		t.Fatal("copie incomplète")
	}
	premiere, _ := os.Readlink(servi)

	// Une couleur change sur le hub : seul ce fichier est retéléchargé, le lien bascule.
	f.mu.Lock()
	f.fichiers["commun.css"] = ":root{--acc:#f28dbb}"
	f.mu.Unlock()
	r, err = a.copierCommun(ctx, journalMuet{}, "v1")
	if err != nil {
		t.Fatal(err)
	}
	if r.Telecharges != 1 {
		t.Fatalf("seul le fichier changé devait être téléchargé : %+v", r)
	}
	if lire(t, filepath.Join(servi, "commun.css")) != ":root{--acc:#f28dbb}" {
		t.Fatal("nouvelle couleur absente")
	}
	if l, _ := os.Readlink(servi); l == premiere {
		t.Fatal("le lien n'a pas basculé")
	}
	// Rien n'a changé : rien n'est téléchargé.
	avant := f.appels["/commun/v1/commun.js"]
	if _, err := a.copierCommun(ctx, journalMuet{}, "v1"); err != nil || f.appels["/commun/v1/commun.js"] != avant {
		t.Fatal("copie refaite pour rien")
	}
}

func TestCopieCommunePiegeeRefusee(t *testing.T) {
	f, a := nouveauFauxHub(t)
	ctx := context.Background()
	if _, err := a.copierCommun(ctx, journalMuet{}, "v1"); err != nil {
		t.Fatal(err)
	}
	servi := filepath.Join(dossierEtat, "commun", "v1", "commun.js")

	// Un fichier qui ne correspond pas au manifeste : refusé, l'ancienne copie reste servie.
	f.mu.Lock()
	f.fichiers["commun.js"] = "/* v2 */"
	f.triche["commun.js"] = "alert('piège')"
	f.mu.Unlock()
	if _, err := a.copierCommun(ctx, journalMuet{}, "v1"); err == nil {
		t.Fatal("fichier piégé accepté")
	}
	if lire(t, servi) != "/* js */" {
		t.Fatal("la copie servie a été touchée")
	}
	// Un chemin qui sort du dossier : refusé.
	f.mu.Lock()
	delete(f.triche, "commun.js")
	f.extra["../../etc/passwd"] = "x"
	f.mu.Unlock()
	if _, err := a.copierCommun(ctx, journalMuet{}, "v1"); err == nil || !strings.Contains(err.Error(), "chemin refusé") {
		t.Fatalf("chemin piégé accepté : %v", err)
	}
	// Une version au nom bizarre : refusée sans rien demander au hub.
	if _, err := a.copierCommun(ctx, journalMuet{}, "../v1"); err == nil {
		t.Fatal("version piégée acceptée")
	}
}

func TestVersionsVoulues(t *testing.T) {
	dossierEtat = t.TempDir()
	v := versionsVoulues([]byte(`{"commun":{"version":"v2","empreinte":"0123456789abcdef","versions":{"v1":"aaaaaaaaaaaaaaaa","v2":"0123456789abcdef","../x":"aaaaaaaaaaaaaaaa"}}}`))
	if len(v) != 2 || v["v1"] != "aaaaaaaaaaaaaaaa" {
		t.Fatalf("versions : %v", v)
	}
	// Ancien format (une seule version).
	v = versionsVoulues([]byte(`{"commun":{"version":"v1","empreinte":"0123456789abcdef"}}`))
	if v["v1"] != "0123456789abcdef" {
		t.Fatalf("ancien format : %v", v)
	}
	if l := aCopier(v); len(l) != 1 || l[0] != "v1" {
		t.Fatalf("à copier : %v", l)
	}
}
