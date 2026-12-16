package main

// Kit du site mis à jour par l'agent (Noë, 16/12/2026) : le kit (passerelle_kit.py, passerelle_auth.py,
// passerelle-kit.ts, passerelle-auth.ts) est copié dans le code de chaque site. Pour qu'un changement du hub
// arrive partout sans prompt, l'agent remplace ces fichiers par ceux du hub à chaque mise à jour du site
// (après le nouveau code, avant l'installation) : sauvegarde avant, retour automatique si le site ne redémarre pas.
//
//   - les fichiers sont TROUVÉS dans le dossier du site par leur nom (rien à déclarer) ; seuls ceux qui
//     existent déjà sont remplacés ;
//   - chaque fichier est vérifié contre l'empreinte SHA-256 du manifeste du hub (/kit/node/manifeste.json) ;
//   - les sources du kit (dépôt du hub : passerelle/kits/, passerelle/hub/) ne sont jamais touchées ;
//   - avant de prendre le nouveau code, les fichiers du kit sont remis comme dans git (sinon la fusion refuse).

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

// nomsKit : nom du fichier dans un site → clé dans le manifeste du hub.
var nomsKit = map[string]string{
	"passerelle_kit.py":  "python/passerelle_kit.py",
	"passerelle_auth.py": "python/passerelle_auth.py",
	"passerelle-kit.ts":  "node/passerelle-kit.ts",
	"passerelle-auth.ts": "node/passerelle-auth.ts",
}

var (
	reVersionKit   = regexp.MustCompile(`^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$`)
	dossiersSautes = map[string]bool{".git": true, "node_modules": true, ".venv": true, "venv": true,
		"__pycache__": true, "dist": true, "build": true, "data": true, "donnees": true, "sauvegardes": true}
)

const kitMaxFichier = 2 << 20 // 2 Mo

type ManifesteKit struct {
	Format   int               `json:"format"`
	Version  string            `json:"version"`
	Fichiers map[string]string `json:"fichiers"` // "node/passerelle-kit.ts" → sha256
}

func (m *ManifesteKit) valider() error {
	if m.Format != 1 || !reVersionKit.MatchString(m.Version) || len(m.Fichiers) == 0 {
		return errors.New("manifeste du kit invalide")
	}
	connus := map[string]bool{}
	for _, c := range nomsKit {
		connus[c] = true
	}
	for c, s := range m.Fichiers {
		if !connus[c] || !reSha.MatchString(s) {
			return fmt.Errorf("manifeste du kit : « %s » refusé", c)
		}
	}
	return nil
}

// sourceDuKit : les fichiers du dépôt du hub lui-même (là où le kit est écrit) ne sont jamais remplacés.
func sourceDuKit(rel string) bool {
	r := "/" + filepath.ToSlash(rel)
	return strings.Contains(r, "/passerelle/kits/") || strings.Contains(r, "/passerelle/hub/")
}

// trouverKit : les fichiers du kit dans le dossier du site (chemins relatifs, triés).
func trouverKit(dossier string) []string {
	var l []string
	base := filepath.Clean(dossier)
	_ = filepath.WalkDir(base, func(chemin string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(base, chemin)
		if d.IsDir() {
			if rel != "." && (dossiersSautes[d.Name()] || strings.Count(filepath.ToSlash(rel), "/") >= 5) {
				return filepath.SkipDir
			}
			return nil
		}
		if _, ok := nomsKit[d.Name()]; ok && d.Type().IsRegular() && !sourceDuKit(rel) {
			l = append(l, rel)
		}
		return nil
	})
	sort.Strings(l)
	return l
}

type ChangementKit struct {
	Chemin  string `json:"chemin"`
	contenu []byte
}

type ResultatKit struct {
	Version  string          `json:"version"`
	Changes  []ChangementKit `json:"changes"`
	Fichiers []string        `json:"fichiers"`
}

func sha(b []byte) string { s := sha256.Sum256(b); return hex.EncodeToString(s[:]) }

// kitAJour : ce qui change si on prend le kit du hub (rien n'est écrit).
func (a *Agent) kitAJour(ctx context.Context, dossier string) (*ResultatKit, error) {
	r := &ResultatKit{Fichiers: trouverKit(dossier)}
	if len(r.Fichiers) == 0 {
		return r, nil
	}
	brut, err := a.telecharger(ctx, "/kit/node/manifeste.json", 1<<16)
	if err != nil {
		return r, err
	}
	var m ManifesteKit
	if err := json.Unmarshal(brut, &m); err != nil {
		return r, errors.New("manifeste du kit illisible")
	}
	if err := m.valider(); err != nil {
		return r, err
	}
	r.Version = m.Version
	vus := map[string][]byte{}
	for _, rel := range r.Fichiers {
		cle := nomsKit[filepath.Base(rel)]
		voulu, ok := m.Fichiers[cle]
		if !ok {
			continue
		}
		actuel, err := os.ReadFile(filepath.Join(dossier, rel))
		if err != nil || sha(actuel) == voulu {
			continue
		}
		neuf, ok := vus[cle]
		if !ok {
			if neuf, err = a.telecharger(ctx, "/kit/"+cle, kitMaxFichier); err != nil {
				return r, err
			}
			if sha(neuf) != voulu {
				return r, fmt.Errorf("kit : %s ne correspond pas à son empreinte", cle)
			}
			vus[cle] = neuf
		}
		if !bytes.Equal(actuel, neuf) {
			r.Changes = append(r.Changes, ChangementKit{Chemin: rel, contenu: neuf})
		}
	}
	return r, nil
}

// appliquerKit : écrit les nouveaux fichiers à leur place (même propriétaire, mêmes droits).
func appliquerKit(j Journal, dossier string, r *ResultatKit) error {
	for _, c := range r.Changes {
		f, err := os.OpenFile(filepath.Join(dossier, c.Chemin), os.O_WRONLY|os.O_TRUNC, 0)
		if err != nil {
			return fmt.Errorf("kit : %w", err)
		}
		_, err = f.Write(c.contenu)
		if e := f.Close(); err == nil {
			err = e
		}
		if err != nil {
			return fmt.Errorf("kit : %w", err)
		}
		if j != nil {
			j.Ecrire("Kit %s : %s", r.Version, c.Chemin)
		}
	}
	return nil
}

// remettreKit : les fichiers du kit redeviennent ceux du dépôt git du site (avant de prendre le nouveau code).
func remettreKit(ctx context.Context, dossier, utilisateur string) {
	if l := trouverKit(dossier); len(l) > 0 {
		_, _ = git(ctx, nil, dossier, utilisateur, append([]string{"checkout", "--"}, l...)...)
	}
}
