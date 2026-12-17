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
	"time"
)

// Le changelog de MultiOutils (desktop-app/src/common/changelog.json) : version, date, titre, nouveautes.
const changelogMO = `[
  {"version": "0.8.0", "date": "2026-12-20", "titre": "Le lanceur", "nouveautes": ["Tous les sites dans la barre", {"texte": "Ctrl K partout"}]},
  {"version": "0.7.0", "date": "2026-12-01", "titre": "Captures", "nouveautes": ["Captures plus rapides"], "corrections": ["Presse-papiers"]}
]`

// logiciel de test : passerelle.json en genre logiciel, le changelog du logiciel à côté.
func preparerLogiciel(t *testing.T) (string, *Projet) {
	t.Helper()
	dossierEtat = t.TempDir()
	d := t.TempDir()
	ecrire(t, filepath.Join(d, "passerelle.json"), `{"format": 1, "nom": "MultiOutils (logiciel)", "genre": "logiciel",
		"langage": "node", "nouveautes": "src/common/changelog.json", "modules": ["erreurs", "nouveautes"]}`)
	ecrire(t, filepath.Join(d, "src", "common", "changelog.json"), changelogMO)
	p, err := lireProjet(d)
	if err != nil {
		t.Fatal(err)
	}
	return d, p
}

func TestProjetLogiciel(t *testing.T) {
	_, p := preparerLogiciel(t)
	if !p.logiciel() || p.Service.Type != "aucun" {
		t.Fatalf("genre logiciel mal lu : %+v", p)
	}
	d := t.TempDir()
	for _, pj := range []string{
		`{"format": 1, "genre": "logiciel", "service": {"type": "systemd", "nom": "x"}}`,
		`{"format": 1, "genre": "logiciel", "sauvegarde": {"chemins": ["data/"]}}`,
		`{"format": 1, "genre": "robot", "service": {"type": "aucun"}}`,
		`{"format": 1, "genre": "logiciel", "nouveautes": "..\\..\\Windows\\win.ini"}`,
		`{"format": 1, "genre": "logiciel", "nouveautes": "C:\\Windows\\win.ini"}`,
	} {
		ecrire(t, filepath.Join(d, "passerelle.json"), pj)
		if _, err := lireProjet(d); err == nil {
			t.Fatalf("accepté à tort : %s", pj)
		}
	}
	// Un site garde son genre par défaut.
	ecrire(t, filepath.Join(d, "passerelle.json"), `{"format": 1, "service": {"type": "aucun"}}`)
	if p, err := lireProjet(d); err != nil || p.Genre != "site" || p.logiciel() {
		t.Fatalf("site : %v %+v", err, p)
	}
}

func TestCheminsWindows(t *testing.T) {
	for _, c := range []string{`..\x`, `C:\x`, `c:x`, "../x", "/etc/x"} {
		if cheminSur(c) && (strings.HasPrefix(c, "..") || strings.Contains(c, ":") || strings.HasPrefix(c, "/")) {
			t.Fatalf("chemin dangereux accepté : %s", c)
		}
	}
	if !cheminSur("src/common/changelog.json") {
		t.Fatal("chemin normal refusé")
	}
}

func TestConversionChangelog(t *testing.T) {
	l := convertirNouveautes([]byte(changelogMO))
	if len(l) != 2 || l[0].Version != "0.8.0" || l[0].Titre != "Le lanceur" || l[0].Date != "2026-12-20" {
		t.Fatalf("conversion : %+v", l)
	}
	if strings.Join(l[0].Points, "|") != "Tous les sites dans la barre|Ctrl K partout" {
		t.Fatalf("points : %v", l[0].Points)
	}
	if len(l[1].Corrections) != 1 {
		t.Fatalf("corrections : %+v", l[1])
	}
	// Format de la charte (ajouts) et objet qui contient la liste.
	l = convertirNouveautes([]byte(`{"versions": [{"version": "1.0.0", "ajouts": ["a"]}]}`))
	if len(l) != 1 || l[0].Points[0] != "a" {
		t.Fatalf("objet : %+v", l)
	}
	if convertirNouveautes([]byte(`n'importe quoi`)) != nil {
		t.Fatal("fichier abîmé")
	}
}

func TestActionsRefuseesPourUnLogiciel(t *testing.T) {
	d, _ := preparerLogiciel(t)
	a := nouvelAgent(&Config{Hub: "https://exemple.fr", Jeton: strings.Repeat("k", 43), Dossier: d})
	for _, action := range []string{"redemarrer", "sauvegarder", "restaurer", "revenir", "journal_service", "lister_sauvegardes", "supprimer_sauvegarde"} {
		e := &Execution{Ordre: 1, Etat: "en_cours"}
		executer(context.Background(), a, Ordre{ID: 1, Action: action}, e)
		if e.Etat != "echec" || !strings.Contains(e.Message, "logiciel") {
			t.Fatalf("%s : %s %s", action, e.Etat, e.Message)
		}
	}
	e := &Execution{Ordre: 2, Etat: "en_cours"}
	executer(context.Background(), a, Ordre{ID: 2, Action: "etat"}, e)
	m := e.Resultat.(map[string]any)
	if e.Etat != "fini" || m["genre"] != "logiciel" || m["version"] != "0.8.0" {
		t.Fatalf("état : %v %v", e.Etat, m)
	}
	if _, ok := m["commit"]; ok {
		t.Fatal("pas de git pour un logiciel")
	}
}

func TestMiseAJourParLeLogiciel(t *testing.T) {
	d, p := preparerLogiciel(t)
	a := nouvelAgent(&Config{Hub: "https://exemple.fr", Jeton: strings.Repeat("k", 43), Dossier: d})
	if n := chercherMajLogiciel(a.cfg, p); n.Nombre != 0 {
		t.Fatalf("rien de trouvé : %+v", n)
	}
	ecrire(t, filepath.Join(dossierEtat, "maj-dispo.json"), `{"version": "0.8.0"}`)
	if n := chercherMajLogiciel(a.cfg, p); n.Nombre != 0 {
		t.Fatal("même version : pas de mise à jour")
	}
	ecrire(t, filepath.Join(dossierEtat, "maj-dispo.json"), `{"version": "0.10.0"}`)
	if n := chercherMajLogiciel(a.cfg, p); n.Nombre != 1 || n.Version != "0.10.0" {
		t.Fatalf("0.10.0 > 0.8.0 : %+v", n)
	}
	e := &Execution{Ordre: 42, Etat: "en_cours"}
	executer(context.Background(), a, Ordre{ID: 42, Action: "mettre_a_jour"}, e)
	if e.Etat != "fini" {
		t.Fatalf("demande : %s %s", e.Etat, e.Message)
	}
	var dem map[string]any
	if json.Unmarshal([]byte(lire(t, filepath.Join(dossierEtat, "demande-maj.json"))), &dem) != nil || dem["id"] != 42.0 {
		t.Fatalf("demande-maj.json : %v", dem)
	}
}

func TestErreursDuLogiciel(t *testing.T) {
	dossierEtat = t.TempDir()
	f := filepath.Join(dossierEtat, "erreurs.jsonl")
	ecrire(t, f, `{"t": 1765800000.5, "message": "Capture impossible", "chemin": "captures"}
{"quand": "2026-12-15T20:00:00Z", "message": "Fenêtre plantée", "detail": "pile"}
pas du json
{"message": "pas finie`)
	l, pos := erreursNouvelles(0, "0.8.0")
	if len(l) != 2 || l[0]["message"] != "Capture impossible" || l[1]["t"].(float64) != 1797364800 || l[0]["version"] != "0.8.0" {
		t.Fatalf("erreurs : %v", l)
	}
	// La ligne pas finie sera lue plus tard ; rien de neuf entre-temps.
	if l2, pos2 := erreursNouvelles(pos, "0.8.0"); len(l2) != 0 || pos2 != pos {
		t.Fatalf("relu : %v", l2)
	}
	b, _ := os.ReadFile(f)
	ecrire(t, f, string(b)+"\"}\n")
	if l2, _ := erreursNouvelles(pos, "0.8.0"); len(l2) != 1 {
		t.Fatalf("ligne finie : %v", l2)
	}
	// Le logiciel a vidé le fichier : on repart du début.
	ecrire(t, f, `{"message": "nouvelle"}`+"\n")
	if l2, _ := erreursNouvelles(pos, "0.8.0"); len(l2) != 1 || l2[0]["message"] != "nouvelle" {
		t.Fatalf("fichier vidé : %v", l2)
	}
}

// Le hub ne peut pas appeler le PC : nouveautés et erreurs partent avec le battement, une seule fois.
func TestBattementLogiciel(t *testing.T) {
	d, _ := preparerLogiciel(t)
	ecrire(t, filepath.Join(dossierEtat, "erreurs.jsonl"), `{"message": "boum"}`+"\n")
	var mu sync.Mutex
	var corps []map[string]any
	refuser := false
	hub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/agent/v1/battement" {
			return
		}
		var c map[string]any
		json.NewDecoder(r.Body).Decode(&c)
		mu.Lock()
		corps = append(corps, c)
		mu.Unlock()
		if refuser {
			w.WriteHeader(503)
			return
		}
		json.NewEncoder(w).Encode(ReponseBattement{})
	}))
	defer hub.Close()
	a := nouvelAgent(&Config{Hub: hub.URL, Jeton: strings.Repeat("k", 43), Dossier: d})
	ctx := context.Background()
	refuser = true
	_ = a.battement(ctx) // le hub ne reçoit pas : rien n'est perdu
	refuser = false
	for i := 0; i < 3; i++ {
		if err := a.battement(ctx); err != nil {
			t.Fatal(err)
		}
	}
	mu.Lock()
	defer mu.Unlock()
	if len(corps) != 4 {
		t.Fatalf("%d battements", len(corps))
	}
	for i, attendu := range []bool{true, true, false, false} {
		_, n := corps[i]["nouveautes"]
		_, e := corps[i]["erreurs"]
		if n != attendu || e != attendu {
			t.Fatalf("battement %d : nouveautés %v erreurs %v", i, n, e)
		}
	}
	et := corps[1]["etat"]
	_ = time.Second
	if et != nil {
		if m := et.(map[string]any); m["genre"] != "logiciel" {
			t.Fatalf("état : %v", m)
		}
	}
}
