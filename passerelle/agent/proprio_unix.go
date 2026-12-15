//go:build !windows

package main

import (
	"archive/tar"
	"io/fs"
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
