package main

// Copier une base SQLite pendant que le site s'en sert.
//
// Une base ouverte, c'est deux fichiers : « x.db » et son journal « x.db-wal ». Copiés l'un après l'autre pendant que
// le site écrit, ils peuvent ne plus aller ensemble : la sauvegarde existe, son empreinte est bonne, mais la base est
// abîmée le jour où l'on en a besoin (27/12/2026). Ici, on prend le verrou prévu par SQLite pour que personne ne
// recopie le journal dans la base pendant la copie (le site, lui, continue d'écrire), puis on vérifie que rien n'a
// bougé : même base, journal pas remis à zéro. Sinon, on recommence. Verrous : https://www.sqlite.org/walformat.html

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var enteteSQLite = []byte("SQLite format 3\x00")

const essaisBase = 12

type bases struct {
	dossier string
	copies  map[string]string // fichier du site → sa copie ; « » : à ne pas garder
}

func nouvellesBases() (*bases, error) {
	restes, _ := filepath.Glob(filepath.Join(dossierSauvegardes(), ".bases-*")) // d'une sauvegarde coupée net
	for _, r := range restes {
		os.RemoveAll(r)
	}
	d, err := os.MkdirTemp(dossierSauvegardes(), ".bases-")
	if err != nil {
		return nil, err
	}
	return &bases{dossier: d, copies: map[string]string{}}, nil
}

func (b *bases) fermer() { os.RemoveAll(b.dossier) }

// source : la copie à archiver à la place de ce fichier (« » : le fichier lui-même). garder = false : à laisser.
func (b *bases) source(j Journal, abs string) (copie string, garder bool, err error) {
	base := abs
	for _, s := range []string{"-wal", "-shm", "-journal"} {
		if r, ok := strings.CutSuffix(abs, s); ok {
			base = r
		}
	}
	if !estSQLite(base) {
		return "", true, nil
	}
	if _, fait := b.copies[base]; !fait {
		if err := b.copier(j, base); err != nil {
			return "", false, err
		}
	}
	c := b.copies[abs]
	return c, c != "", nil
}

func estSQLite(chemin string) bool {
	d, err := debut(chemin, len(enteteSQLite))
	return err == nil && bytes.Equal(d, enteteSQLite)
}

func debut(chemin string, n int) ([]byte, error) {
	f, err := os.Open(chemin)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	b := make([]byte, n)
	l, err := io.ReadFull(f, b)
	if err != nil && !errors.Is(err, io.ErrUnexpectedEOF) && !errors.Is(err, io.EOF) {
		return nil, err
	}
	return b[:l], nil
}

// etatBase : ce qui change quand SQLite écrit dans la base elle-même (taille, date) ou remet son journal à zéro
// (les 32 premiers octets du -wal). Des lignes ajoutées à la fin du journal ne gênent pas : SQLite s'arrête à la
// dernière écriture complète.
func etatBase(base string) (string, error) {
	i, err := os.Stat(base)
	if err != nil {
		return "", err
	}
	e := fmt.Sprintf("%d %d", i.Size(), i.ModTime().UnixNano())
	for _, s := range []string{"-wal", "-journal"} {
		d, err := debut(base+s, 32)
		if err != nil && !errors.Is(err, fs.ErrNotExist) {
			return "", err
		}
		e += fmt.Sprintf(" %x", d)
	}
	return e, nil
}

func (b *bases) copier(j Journal, base string) error {
	cible := filepath.Join(b.dossier, fmt.Sprintf("%d.db", len(b.copies)))
	for essai := 1; ; essai++ {
		relacher, tenu := verrouillerBase(base)
		avant, err := etatBase(base)
		if err != nil {
			relacher()
			return err
		}
		apres, err := b.copierUneFois(base, cible)
		relacher()
		if err != nil {
			return err
		}
		if tenu && avant == apres {
			return nil
		}
		if essai == essaisBase {
			j.Ecrire("Attention : %s change sans arrêt, sa copie peut être incomplète.", filepath.Base(base))
			return nil
		}
		time.Sleep(time.Duration(essai) * 100 * time.Millisecond)
	}
}

// copierUneFois : la base et son journal ; rend l'état de la base après la copie.
func (b *bases) copierUneFois(base, cible string) (string, error) {
	b.copies[base] = cible
	if err := copierFichier(base, cible); err != nil {
		return "", err
	}
	for _, s := range []string{"-wal", "-journal"} {
		b.copies[base+s] = cible + s
		if err := copierFichier(base+s, cible+s); errors.Is(err, fs.ErrNotExist) {
			b.copies[base+s] = "" // pas de journal : la base se suffit
		} else if err != nil {
			return "", err
		}
	}
	b.copies[base+"-shm"] = ""
	return etatBase(base)
}

func copierFichier(de, vers string) error {
	src, err := os.Open(de)
	if err != nil {
		return err
	}
	defer src.Close()
	dst, err := os.OpenFile(vers, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600)
	if err != nil {
		return err
	}
	if _, err := io.Copy(dst, src); err != nil {
		dst.Close()
		return err
	}
	return dst.Close()
}

// tailleDe : les droits et la date du vrai fichier, la taille de sa copie.
type tailleDe struct {
	fs.FileInfo
	taille int64
}

func (t tailleDe) Size() int64 { return t.taille }
