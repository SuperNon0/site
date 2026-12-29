package main

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Un site qui écrit sans arrêt : la sauvegarde doit toujours rendre une base saine, où chaque écriture est entière.
const ecrivain = `
import os, sqlite3, sys
d = sqlite3.connect(sys.argv[1], isolation_level=None)
d.execute("PRAGMA journal_mode=WAL"); d.execute("PRAGMA synchronous=OFF"); d.execute("PRAGMA wal_autocheckpoint=40")
d.execute("CREATE TABLE IF NOT EXISTS c (id INTEGER PRIMARY KEY, n INTEGER, t TEXT)")
if not d.execute("SELECT 1 FROM c").fetchone():
    d.executemany("INSERT INTO c (n, t) VALUES (0, ?)", [("x" * 900,)] * 6000)
print("pret", flush=True)
i = 0
while not os.path.exists(sys.argv[2]):
    i += 1
    d.execute("BEGIN")
    for r in range(i % 60, 6000, 60):
        d.execute("UPDATE c SET n = n + 1, t = ? WHERE id = ?", (str(i) * 100, r + 1))
    d.execute("UPDATE c SET n = n - 100 WHERE id = 1")
    d.execute("COMMIT")
`

const verificateur = `
import sqlite3, sys
d = sqlite3.connect(sys.argv[1])
print(d.execute("PRAGMA integrity_check").fetchone()[0], d.execute("SELECT SUM(n) FROM c").fetchone()[0], d.execute("SELECT MIN(n) FROM c").fetchone()[0] < 0)
`

func TestSauvegardeBaseEnMarche(t *testing.T) {
	if _, err := exec.LookPath("python3"); err != nil {
		t.Skip("python3 absent")
	}
	dossierEtat = t.TempDir()
	d := t.TempDir()
	base := filepath.Join(d, "donnees", "site.db")
	os.MkdirAll(filepath.Dir(base), 0o755)
	os.WriteFile(filepath.Join(d, "donnees", "notes.txt"), []byte("bonjour"), 0o644)
	stop := filepath.Join(t.TempDir(), "stop")
	cmd := exec.Command("python3", "-c", ecrivain, base, stop)
	sortie, _ := cmd.StdoutPipe()
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer cmd.Wait()
	defer os.WriteFile(stop, nil, 0o644)
	sortie.Read(make([]byte, 5))
	p := &Projet{Format: 1}
	p.Sauvegarde.Chemins = []string{"donnees/"}
	for i := range 12 {
		time.Sleep(time.Duration(i*7) * time.Millisecond)
		id, err := sauvegarder(context.Background(), journalMuet{}, d, p, "essai", 20)
		if err != nil {
			t.Fatal(err)
		}
		ailleurs := t.TempDir()
		if err := restaurerFichiers(journalMuet{}, ailleurs, p, id); err != nil {
			t.Fatal(err)
		}
		if _, err := os.Stat(filepath.Join(ailleurs, "donnees", "site.db-shm")); err == nil {
			t.Error("le fichier de travail -shm ne doit pas être gardé")
		}
		if b, _ := os.ReadFile(filepath.Join(ailleurs, "donnees", "notes.txt")); string(b) != "bonjour" {
			t.Error("les autres fichiers doivent être gardés tels quels")
		}
		out, err := exec.Command("python3", "-c", verificateur, filepath.Join(ailleurs, "donnees", "site.db")).CombinedOutput()
		if s := strings.TrimSpace(string(out)); err != nil || s != "ok 0 True" {
			t.Fatalf("sauvegarde %d : base abîmée ou écriture coupée : %s", i+1, s)
		}
	}
	if restes, _ := filepath.Glob(filepath.Join(dossierSauvegardes(), ".bases-*")); len(restes) > 0 {
		t.Error("il reste des copies de travail")
	}
}
