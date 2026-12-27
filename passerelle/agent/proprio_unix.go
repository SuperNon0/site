//go:build !windows

package main

import (
	"archive/tar"
	"io/fs"
	"os"
	"syscall"
)

// proprietaire garde le propriétaire du fichier dans l'archive (remis à la restauration).
func proprietaire(hd *tar.Header, info fs.FileInfo) {
	if st, ok := info.Sys().(*syscall.Stat_t); ok {
		hd.Uid, hd.Gid = int(st.Uid), int(st.Gid)
	}
	hd.Uname, hd.Gname = "", ""
}

// disqueLibrePct : place libre sur le disque du dossier, en %.
func disqueLibrePct(dossier string) float64 {
	var s syscall.Statfs_t
	if err := syscall.Statfs(dossier, &s); err != nil || s.Blocks == 0 {
		return -1
	}
	return float64(int(1000*float64(s.Bavail)/float64(s.Blocks))) / 10
}

// Les verrous de SQLite (www.sqlite.org/walformat.html et fileformat2.html) : octet 121 du fichier -shm = « je recopie le
// journal dans la base » ; à partir de 0x40000002 dans la base = « je lis ».
const (
	verrouRecopie = 121
	verrouLecture = 0x40000002
	tailleLecture = 510
	// F_OFD_SETLK (Linux) : le verrou tient au fichier ouvert ici. Avec F_SETLK, relire la base ailleurs dans l'agent
	// puis la fermer l'aurait relâché.
	poserVerrou = 37
)

// verrouillerBase empêche la base de changer pendant sa copie, sans arrêter le site : ses écritures vont dans le
// journal. tenu = false : quelqu'un est justement en train d'écrire dans la base, il faut réessayer.
func verrouillerBase(base string) (relacher func(), tenu bool) {
	var ouverts []*os.File
	relacher = func() {
		for _, f := range ouverts {
			f.Close() // fermer le fichier rend le verrou
		}
	}
	prendre := func(chemin string, genre int16, debut, taille int64) bool {
		f, err := os.OpenFile(chemin, os.O_RDWR, 0)
		if err != nil {
			return os.IsNotExist(err) // pas de -shm : personne n'a la base ouverte en ce mode
		}
		ouverts = append(ouverts, f)
		return syscall.FcntlFlock(f.Fd(), poserVerrou, &syscall.Flock_t{Type: genre, Start: debut, Len: taille}) == nil
	}
	tenu = prendre(base, syscall.F_RDLCK, verrouLecture, tailleLecture) &&
		prendre(base+"-shm", syscall.F_WRLCK, verrouRecopie, 1)
	return relacher, tenu
}
