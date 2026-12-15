//go:build !windows

package main

import (
	"os"
	"os/user"
	"strconv"
)

// groupeDuSite : site.json lisible par le compte du site (root:<groupe du site>, 0640).
func groupeDuSite(chemin, utilisateur string) {
	u, err := user.Lookup(utilisateur)
	if err != nil {
		return
	}
	if gid, err := strconv.Atoi(u.Gid); err == nil {
		_ = os.Chown(chemin, 0, gid)
		_ = os.Chown(dossierEtat, 0, gid)
		_ = os.Chmod(dossierEtat, 0o750)
	}
}
