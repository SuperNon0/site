//go:build !windows

package main

import (
	"os"
	"os/exec"
	"os/user"
	"strconv"
	"syscall"
)

// arreterToutLeGroupe : à l'annulation, tue la commande et tous les programmes qu'elle a lancés.
func arreterToutLeGroupe(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
}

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
