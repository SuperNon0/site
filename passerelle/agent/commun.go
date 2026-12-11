package main

// Interface commune (1.2) : l'agent garde une copie de /commun/<version>/ du hub dans
// /var/lib/passerelle-agent/commun/<version>, que le kit du site sert depuis sa propre adresse.
// Le site marche donc aussi quand le hub est en panne, et dans l'appli iPhone.
//
// Copie sûre :
//   - chaque fichier est vérifié contre l'empreinte SHA-256 du manifeste avant d'être gardé ;
//   - les chemins du manifeste sont contrôlés (pas de « .. », lettres simples), tailles bornées ;
//   - la nouvelle copie est écrite à côté, puis le lien <version> bascule d'un coup (rename) :
//     le site ne voit jamais une copie à moitié faite. La copie d'avant est gardée.

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"sync"
	"time"
)

var (
	reVersionCommune = regexp.MustCompile(`^v[0-9]{1,3}$`)
	reCheminCommun   = regexp.MustCompile(`^[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*$`)
	reEmpreinte      = regexp.MustCompile(`^[0-9a-f]{16}$`)
	reSha            = regexp.MustCompile(`^[0-9a-f]{64}$`)
	verrouCommun     sync.Mutex
)

const (
	communMaxFichiers = 500
	communMaxFichier  = 8 << 20  // 8 Mo
	communMaxTotal    = 40 << 20 // 40 Mo
)

func dossierCommun() string { return filepath.Join(dossierEtat, "commun") }

type ManifesteCommun struct {
	Format    int    `json:"format"`
	Version   string `json:"version"`
	Empreinte string `json:"empreinte"`
	Fichiers  map[string]struct {
		Sha256 string `json:"sha256"`
		Taille int64  `json:"taille"`
	} `json:"fichiers"`
}

func (m *ManifesteCommun) valider(version string) error {
	if m.Format != 1 || m.Version != version || !reEmpreinte.MatchString(m.Empreinte) {
		return errors.New("manifeste de l'interface commune invalide")
	}
	if len(m.Fichiers) == 0 || len(m.Fichiers) > communMaxFichiers {
		return errors.New("manifeste : nombre de fichiers hors limites")
	}
	var total int64
	for c, f := range m.Fichiers {
		if !reCheminCommun.MatchString(c) || strings.Contains(c, "..") || c == "manifeste.json" {
			return fmt.Errorf("manifeste : chemin refusé « %s »", c)
		}
		if !reSha.MatchString(f.Sha256) || f.Taille < 0 || f.Taille > communMaxFichier {
			return fmt.Errorf("manifeste : fichier « %s » invalide", c)
		}
		total += f.Taille
	}
	if total > communMaxTotal {
		return errors.New("manifeste : interface trop lourde")
	}
	return nil
}

// empreinteCopie : l'empreinte de la copie servie pour cette version ("" s'il n'y en a pas).
func empreinteCopie(version string) string {
	b, err := os.ReadFile(filepath.Join(dossierCommun(), version, "manifeste.json"))
	if err != nil {
		return ""
	}
	var m ManifesteCommun
	if json.Unmarshal(b, &m) != nil {
		return ""
	}
	return m.Empreinte
}

// versionsVoulues : ce que site.json demande ({"v1": empreinte, …}).
func versionsVoulues(siteJSON []byte) map[string]string {
	var s struct {
		Commun struct {
			Version   string            `json:"version"`
			Empreinte string            `json:"empreinte"`
			Versions  map[string]string `json:"versions"`
		} `json:"commun"`
	}
	out := map[string]string{}
	if json.Unmarshal(siteJSON, &s) != nil {
		return out
	}
	for v, e := range s.Commun.Versions {
		if reVersionCommune.MatchString(v) && reEmpreinte.MatchString(e) {
			out[v] = e
		}
	}
	if len(out) == 0 && reVersionCommune.MatchString(s.Commun.Version) && reEmpreinte.MatchString(s.Commun.Empreinte) {
		out[s.Commun.Version] = s.Commun.Empreinte
	}
	return out
}

// aCopier : les versions dont la copie n'a pas la bonne empreinte.
func aCopier(voulues map[string]string) []string {
	var l []string
	for v, e := range voulues {
		if empreinteCopie(v) != e {
			l = append(l, v)
		}
	}
	sort.Strings(l)
	return l
}

type ResultatCommun struct {
	Version     string `json:"version"`
	Empreinte   string `json:"empreinte"`
	Fichiers    int    `json:"fichiers"`
	Telecharges int    `json:"telecharges"`
}

func (a *Agent) telecharger(ctx context.Context, chemin string, max int64) ([]byte, error) {
	resp, err := a.requete(ctx, http.MethodGet, chemin, nil)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("%s : le hub a répondu %d", chemin, resp.StatusCode)
	}
	b, err := io.ReadAll(io.LimitReader(resp.Body, max+1))
	if err != nil {
		return nil, err
	}
	if int64(len(b)) > max {
		return nil, fmt.Errorf("%s : trop gros", chemin)
	}
	return b, nil
}

// copierCommun : met la copie de cette version à jour. Les fichiers déjà là (même empreinte)
// sont repris de la copie actuelle ; seuls ceux qui ont changé sont téléchargés.
func (a *Agent) copierCommun(ctx context.Context, j Journal, version string) (*ResultatCommun, error) {
	if !reVersionCommune.MatchString(version) {
		return nil, errors.New("version de l'interface commune invalide")
	}
	verrouCommun.Lock()
	defer verrouCommun.Unlock()
	ctx, annuler := context.WithTimeout(ctx, 2*time.Minute)
	defer annuler()

	brut, err := a.telecharger(ctx, "/commun/"+version+"/manifeste.json", 1<<20)
	if err != nil {
		return nil, err
	}
	var m ManifesteCommun
	if err := json.Unmarshal(brut, &m); err != nil {
		return nil, errors.New("manifeste de l'interface commune illisible")
	}
	if err := m.valider(version); err != nil {
		return nil, err
	}
	res := &ResultatCommun{Version: version, Empreinte: m.Empreinte, Fichiers: len(m.Fichiers)}
	if empreinteCopie(version) == m.Empreinte {
		return res, nil
	}
	racine := dossierCommun()
	if err := os.MkdirAll(racine, 0o755); err != nil {
		return nil, err
	}
	final := filepath.Join(racine, version+"-"+m.Empreinte)
	tmp, err := os.MkdirTemp(racine, "."+version+"-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(tmp)
	actuelle := filepath.Join(racine, version)
	for c, f := range m.Fichiers {
		var b []byte
		if vieux, err := os.ReadFile(filepath.Join(actuelle, filepath.FromSlash(c))); err == nil && shaHex(vieux) == f.Sha256 {
			b = vieux
		} else {
			b, err = a.telecharger(ctx, "/commun/"+version+"/"+c, communMaxFichier)
			if err != nil {
				return nil, err
			}
			if shaHex(b) != f.Sha256 || int64(len(b)) != f.Taille {
				return nil, fmt.Errorf("« %s » ne correspond pas au manifeste : copie refusée", c)
			}
			res.Telecharges++
		}
		dest := filepath.Join(tmp, filepath.FromSlash(c))
		if err := os.MkdirAll(filepath.Dir(dest), 0o755); err != nil {
			return nil, err
		}
		if err := os.WriteFile(dest, b, 0o644); err != nil {
			return nil, err
		}
	}
	if err := os.WriteFile(filepath.Join(tmp, "manifeste.json"), brut, 0o644); err != nil {
		return nil, err
	}
	if err := os.Chmod(tmp, 0o755); err != nil {
		return nil, err
	}
	os.RemoveAll(final)
	if err := os.Rename(tmp, final); err != nil {
		return nil, err
	}
	// Bascule d'un coup : un lien temporaire, renommé par-dessus l'ancien.
	lien := filepath.Join(racine, "."+version+".lien")
	os.Remove(lien)
	if err := os.Symlink(filepath.Base(final), lien); err != nil {
		return nil, err
	}
	if fi, err := os.Lstat(actuelle); err == nil && fi.Mode()&os.ModeSymlink == 0 {
		os.RemoveAll(actuelle) // une ancienne copie en dossier simple
	}
	if err := os.Rename(lien, actuelle); err != nil {
		return nil, err
	}
	nettoyerCommun(version, filepath.Base(final))
	if j != nil {
		j.Ecrire("Interface commune %s copiée (%d fichiers, %d téléchargés)", version, res.Fichiers, res.Telecharges)
	}
	return res, nil
}

// nettoyerCommun : garde la copie servie et la précédente, efface les autres.
func nettoyerCommun(version, garde string) {
	l, _ := filepath.Glob(filepath.Join(dossierCommun(), version+"-*"))
	type copie struct {
		nom string
		t   time.Time
	}
	var copies []copie
	for _, c := range l {
		if fi, err := os.Stat(c); err == nil && filepath.Base(c) != garde {
			copies = append(copies, copie{filepath.Base(c), fi.ModTime()})
		}
	}
	sort.Slice(copies, func(i, k int) bool { return copies[i].t.After(copies[k].t) })
	for i, c := range copies {
		if i >= 1 {
			os.RemoveAll(filepath.Join(dossierCommun(), c.nom))
		}
	}
}

func shaHex(b []byte) string {
	s := sha256.Sum256(b)
	return hex.EncodeToString(s[:])
}

// synchroniserCommun : copie les versions demandées par site.json qui ne sont pas à jour.
// Appelée après chaque site.json reçu et, en cas d'échec, réessayée au battement suivant (30 s).
func (a *Agent) synchroniserCommun(ctx context.Context, siteJSON []byte) error {
	var derniere error
	for _, v := range aCopier(versionsVoulues(siteJSON)) {
		if _, err := a.copierCommun(ctx, nil, v); err != nil {
			derniere = fmt.Errorf("interface commune %s : %w", v, err)
		}
	}
	return derniere
}
