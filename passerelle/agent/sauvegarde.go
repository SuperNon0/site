package main

// Sauvegardes du site, faites dans le LXC (2.3) : une archive .tar.gz des chemins de passerelle.json,
// avec son empreinte SHA-256 à côté. 10 gardées par défaut.

import (
	"archive/tar"
	"compress/gzip"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

var (
	reIDSauvegarde = regexp.MustCompile(`^\d{8}-\d{6}-[a-z][a-z-]{0,19}$`)
	reRaison       = regexp.MustCompile(`^[a-z][a-z-]{0,19}$`)
)

type Sauvegarde struct {
	ID     string `json:"id"`
	Date   string `json:"date"`
	Taille int64  `json:"taille"`
	Raison string `json:"raison"`
}

func dossierSauvegardes() string { return filepath.Join(dossierEtat, "sauvegardes") }

func cheminArchive(id string) string { return filepath.Join(dossierSauvegardes(), id+".tar.gz") }

// sauvegarder crée une archive et renvoie son id. garder = nombre d'archives gardées.
func sauvegarder(ctx context.Context, j Journal, dossier string, p *Projet, raison string, garder int) (string, error) {
	if !reRaison.MatchString(raison) {
		return "", fmt.Errorf("raison de sauvegarde invalide")
	}
	if len(p.Sauvegarde.Chemins) == 0 {
		return "", errors.New("passerelle.json ne dit pas quoi sauvegarder (sauvegarde.chemins)")
	}
	for _, c := range p.Sauvegarde.Avant {
		if err := shell(ctx, j, dossier, p.Utilisateur, c); err != nil {
			return "", fmt.Errorf("commande d'avant la sauvegarde : %w", err)
		}
	}
	if err := os.MkdirAll(dossierSauvegardes(), 0o700); err != nil {
		return "", err
	}
	id := time.Now().UTC().Format("20060102-150405") + "-" + raison
	final := cheminArchive(id)
	tmp := final + ".tmp"
	f, err := os.OpenFile(tmp, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600)
	if err != nil {
		return "", err
	}
	defer os.Remove(tmp)
	h := sha256.New()
	gz := gzip.NewWriter(io.MultiWriter(f, h))
	tw := tar.NewWriter(gz)
	bases, err := nouvellesBases()
	if err != nil {
		f.Close()
		return "", err
	}
	defer bases.fermer()
	n := 0
	for _, chemin := range p.Sauvegarde.Chemins {
		racine := filepath.Join(dossier, filepath.Clean(chemin))
		if _, err := os.Lstat(racine); errors.Is(err, fs.ErrNotExist) {
			j.Ecrire("(%s n'existe pas encore : rien à sauvegarder)", chemin)
			continue
		}
		err := filepath.WalkDir(racine, func(abs string, d fs.DirEntry, err error) error {
			if err != nil {
				if errors.Is(err, fs.ErrNotExist) {
					return nil // fichier parti entre la liste et la lecture (ex. hub.db-shm de SQLite) : rien à garder
				}
				return err
			}
			rel, _ := filepath.Rel(dossier, abs)
			rel = filepath.ToSlash(rel)
			if exclu(rel, p.Sauvegarde.Exclure) {
				if d.IsDir() {
					return filepath.SkipDir
				}
				return nil
			}
			info, err := d.Info()
			if err != nil {
				if errors.Is(err, fs.ErrNotExist) {
					return nil // parti entre-temps
				}
				return err
			}
			if !(info.Mode().IsRegular() || info.IsDir() || info.Mode()&fs.ModeSymlink != 0) {
				return nil // sockets, tubes : rien à garder
			}
			source := abs
			if info.Mode().IsRegular() {
				copie, garder, err := bases.source(j, abs)
				if err != nil {
					return err
				}
				if !garder {
					return nil // fichier de travail de SQLite (-shm), refait tout seul à l'ouverture
				}
				if copie != "" { // une base SQLite : sa copie propre, avec les droits du vrai fichier
					ic, err := os.Stat(copie)
					if err != nil {
						return err
					}
					source, info = copie, tailleDe{info, ic.Size()}
				}
			}
			lien := ""
			if info.Mode()&fs.ModeSymlink != 0 {
				lien, _ = os.Readlink(abs)
			}
			hd, err := tar.FileInfoHeader(info, lien)
			if err != nil {
				return err
			}
			hd.Name = rel
			if info.IsDir() {
				hd.Name += "/"
			}
			proprietaire(hd, info)
			if err := tw.WriteHeader(hd); err != nil {
				return err
			}
			if info.Mode().IsRegular() {
				if err := copierFige(tw, source, hd.Size); err != nil {
					return err
				}
				n++
			}
			return nil
		})
		if err != nil {
			f.Close()
			return "", fmt.Errorf("archive : %w", err)
		}
	}
	if err := tw.Close(); err != nil {
		f.Close()
		return "", err
	}
	if err := gz.Close(); err != nil {
		f.Close()
		return "", err
	}
	if err := f.Close(); err != nil {
		return "", err
	}
	if err := os.WriteFile(final+".sha256", []byte(hex.EncodeToString(h.Sum(nil))+"\n"), 0o600); err != nil {
		return "", err
	}
	if err := os.Rename(tmp, final); err != nil {
		return "", err
	}
	j.Ecrire("Sauvegarde %s : %d fichier(s).", id, n)
	nettoyer(garder)
	return id, nil
}

func exclu(rel string, motifs []string) bool {
	for _, m := range motifs {
		m = strings.TrimSuffix(filepath.ToSlash(filepath.Clean(m)), "/")
		if rel == m || strings.HasPrefix(rel, m+"/") {
			return true
		}
	}
	return false
}

func listerSauvegardes() []Sauvegarde {
	entrees, _ := os.ReadDir(dossierSauvegardes())
	var l []Sauvegarde
	for _, e := range entrees {
		id, ok := strings.CutSuffix(e.Name(), ".tar.gz")
		if !ok || !reIDSauvegarde.MatchString(id) {
			continue
		}
		info, err := e.Info()
		if err != nil {
			continue
		}
		d, _ := time.Parse("20060102-150405", id[:15])
		l = append(l, Sauvegarde{ID: id, Date: d.Format(time.RFC3339), Taille: info.Size(), Raison: id[16:]})
	}
	sort.Slice(l, func(a, b int) bool { return l[a].ID > l[b].ID })
	return l
}

// supprimerSauvegarde efface une archive (et son empreinte) demandée depuis le panel.
func supprimerSauvegarde(id string) error {
	if !reIDSauvegarde.MatchString(id) {
		return errors.New("sauvegarde inconnue")
	}
	if _, err := os.Stat(cheminArchive(id)); err != nil {
		return errors.New("sauvegarde introuvable (déjà supprimée ?)")
	}
	if err := os.Remove(cheminArchive(id)); err != nil {
		return fmt.Errorf("suppression impossible : %w", err)
	}
	os.Remove(cheminArchive(id) + ".sha256")
	return nil
}

func nettoyer(garder int) {
	if garder < 1 {
		garder = 10
	}
	l := listerSauvegardes()
	for i := garder; i < len(l); i++ {
		os.Remove(cheminArchive(l[i].ID))
		os.Remove(cheminArchive(l[i].ID) + ".sha256")
	}
}

// verifierArchive : l'empreinte correspond et l'archive se lit jusqu'au bout, sans chemin dangereux.
func verifierArchive(id string, chemins []string) error {
	if !reIDSauvegarde.MatchString(id) {
		return errors.New("sauvegarde inconnue")
	}
	attendu, err := os.ReadFile(cheminArchive(id) + ".sha256")
	if err != nil {
		return errors.New("empreinte de la sauvegarde introuvable")
	}
	f, err := os.Open(cheminArchive(id))
	if err != nil {
		return errors.New("sauvegarde introuvable")
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return err
	}
	if hex.EncodeToString(h.Sum(nil)) != strings.TrimSpace(string(attendu)) {
		return errors.New("sauvegarde abîmée (empreinte différente)")
	}
	if _, err := f.Seek(0, 0); err != nil {
		return err
	}
	return parcourirArchive(f, chemins, nil)
}

// parcourirArchive lit l'archive en entier ; chaque entrée doit être sous un des chemins.
func parcourirArchive(r io.Reader, chemins []string, chaque func(*tar.Header, io.Reader) error) error {
	gz, err := gzip.NewReader(r)
	if err != nil {
		return errors.New("sauvegarde abîmée (pas une archive)")
	}
	tr := tar.NewReader(gz)
	for {
		hd, err := tr.Next()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return errors.New("sauvegarde abîmée (archive coupée)")
		}
		nom := strings.TrimSuffix(hd.Name, "/")
		if !cheminSur(nom) || !sousUnDe(nom, chemins) {
			return fmt.Errorf("sauvegarde refusée : chemin interdit « %s »", hd.Name)
		}
		if hd.Typeflag == tar.TypeLink {
			return errors.New("sauvegarde refusée : lien dur")
		}
		if chaque != nil {
			if err := chaque(hd, tr); err != nil {
				return err
			}
		} else if _, err := io.Copy(io.Discard, tr); err != nil {
			return errors.New("sauvegarde abîmée (archive coupée)")
		}
	}
}

func sousUnDe(nom string, chemins []string) bool {
	for _, c := range chemins {
		c = filepath.ToSlash(filepath.Clean(c))
		if nom == c || strings.HasPrefix(nom, c+"/") {
			return true
		}
	}
	return false
}

// remettreDonnees : le site arrêté, puis ses données remises. À l'appelant de le redémarrer.
func remettreDonnees(ctx context.Context, j Journal, dossier string, p *Projet, id string) error {
	if err := arreter(ctx, j, dossier, p); err != nil {
		return fmt.Errorf("le site ne s'arrête pas, ses données n'ont pas été touchées : %w", err)
	}
	return restaurerFichiers(j, dossier, p, id)
}

// restaurerFichiers remet les chemins de la sauvegarde à la place des actuels.
// Extraction à côté d'abord ; l'ancien contenu n'est effacé qu'une fois tout en place.
func restaurerFichiers(j Journal, dossier string, p *Projet, id string) error {
	if err := verifierArchive(id, p.Sauvegarde.Chemins); err != nil {
		return err
	}
	tmp, err := os.MkdirTemp(dossier, ".restauration-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(tmp)
	f, err := os.Open(cheminArchive(id))
	if err != nil {
		return err
	}
	defer f.Close()
	err = parcourirArchive(f, p.Sauvegarde.Chemins, func(hd *tar.Header, r io.Reader) error {
		cible := filepath.Join(tmp, filepath.FromSlash(strings.TrimSuffix(hd.Name, "/")))
		mode := fs.FileMode(hd.Mode) & fs.ModePerm
		switch hd.Typeflag {
		case tar.TypeDir:
			if err := os.MkdirAll(cible, mode|0o700); err != nil {
				return err
			}
		case tar.TypeReg:
			if err := os.MkdirAll(filepath.Dir(cible), 0o755); err != nil {
				return err
			}
			out, err := os.OpenFile(cible, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, mode)
			if err != nil {
				return err
			}
			_, err = io.Copy(out, r)
			out.Close()
			if err != nil {
				return err
			}
		case tar.TypeSymlink:
			if filepath.IsAbs(hd.Linkname) || strings.Contains(hd.Linkname, "..") {
				return fmt.Errorf("sauvegarde refusée : lien vers l'extérieur « %s »", hd.Name)
			}
			if err := os.MkdirAll(filepath.Dir(cible), 0o755); err != nil {
				return err
			}
			if err := os.Symlink(hd.Linkname, cible); err != nil {
				return err
			}
		default:
			return nil
		}
		if os.Geteuid() == 0 {
			_ = os.Lchown(cible, hd.Uid, hd.Gid)
		}
		return nil
	})
	if err != nil {
		return err
	}
	// Échange : actuel → ancien, restauré → place ; en cas d'erreur, on remet tout l'actuel.
	var faits []echange
	for i, c := range p.Sauvegarde.Chemins {
		place := filepath.Join(dossier, filepath.Clean(c))
		nouveau := filepath.Join(tmp, filepath.Clean(c))
		if _, err := os.Lstat(nouveau); err != nil {
			continue // pas dans cette sauvegarde : on laisse tel quel
		}
		ancien := filepath.Join(tmp, fmt.Sprintf(".ancien-%d", i))
		if err := os.MkdirAll(filepath.Dir(place), 0o755); err != nil {
			defaire(faits)
			return err
		}
		if err := echanger(&faits, place, nouveau, ancien); err != nil {
			defaire(faits)
			return err
		}
	}
	j.Ecrire("Données de la sauvegarde %s remises en place.", id)
	return nil
}

// echange : ce qui a été mis à sa place, et où est rangé ce qui y était (« » : rien).
type echange struct{ place, ancien string }

func defaire(faits []echange) {
	for i := len(faits) - 1; i >= 0; i-- {
		os.RemoveAll(faits[i].place)
		if faits[i].ancien != "" {
			os.Rename(faits[i].ancien, faits[i].place)
		}
	}
}

func echanger(faits *[]echange, place, nouveau, ancien string) error {
	a, errA := os.Lstat(place)
	n, err := os.Lstat(nouveau)
	if err != nil {
		return err
	}
	// Un dossier garde son identité, seul son contenu change : un conteneur Docker en marche est attaché à ce
	// dossier précis. Remplacé, il ne verrait plus aucune donnée (hub en erreur le 22/12/2026).
	if errA == nil && a.IsDir() && n.IsDir() {
		if err := os.MkdirAll(ancien, 0o700); err != nil {
			return err
		}
		actuels, err := os.ReadDir(place)
		if err != nil {
			return err
		}
		for _, e := range actuels {
			de, vers := filepath.Join(place, e.Name()), filepath.Join(ancien, e.Name())
			if err := os.Rename(de, vers); err != nil {
				return err
			}
			*faits = append(*faits, echange{de, vers})
		}
		remis, err := os.ReadDir(nouveau)
		if err != nil {
			return err
		}
		for _, e := range remis {
			vers := filepath.Join(place, e.Name())
			if err := os.Rename(filepath.Join(nouveau, e.Name()), vers); err != nil {
				return err
			}
			*faits = append(*faits, echange{vers, ""})
		}
		return nil
	}
	if errA == nil {
		if err := os.Rename(place, ancien); err != nil {
			return err
		}
		*faits = append(*faits, echange{place, ancien})
	}
	if err := os.Rename(nouveau, place); err != nil {
		return err
	}
	if errA != nil {
		*faits = append(*faits, echange{place, ""})
	}
	return nil
}

// copierFige écrit exactement taille octets du fichier (la taille notée dans l'en-tête) : un fichier qui grandit
// ou rapetisse pendant la sauvegarde (base SQLite en marche) ne casse plus l'archive. Parti entre-temps : des zéros.
func copierFige(tw io.Writer, abs string, taille int64) error {
	src, err := os.Open(abs)
	if err != nil && !errors.Is(err, fs.ErrNotExist) {
		return err
	}
	ecrit := int64(0)
	if src != nil {
		ecrit, err = io.Copy(tw, io.LimitReader(src, taille))
		src.Close()
		if err != nil {
			return err
		}
	}
	if ecrit < taille {
		_, err = io.CopyN(tw, zeros{}, taille-ecrit)
	}
	return err
}

type zeros struct{}

func (zeros) Read(b []byte) (int, error) {
	for i := range b {
		b[i] = 0
	}
	return len(b), nil
}
