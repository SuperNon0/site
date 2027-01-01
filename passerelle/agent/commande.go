package main

// Lancer une commande, sous le compte du site, en gardant sa sortie dans le journal de l'action.

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"os/exec"
	"strings"
	"time"
)

// Journal : les lignes d'une action, envoyées au hub au fil de l'eau.
type Journal interface {
	Ecrire(format string, args ...any)
}

type journalMuet struct{}

func (journalMuet) Ecrire(string, ...any) {}

// lancer exécute nom+args dans dossier, sous le compte utilisateur si l'agent est root.
// La sortie (stdout+stderr, 4 000 derniers caractères) va dans le journal si journal != nil.
func lancer(ctx context.Context, j Journal, dossier, utilisateur string, duree time.Duration, nom string, args ...string) (string, error) {
	if duree <= 0 {
		duree = 10 * time.Minute
	}
	ctx, annuler := context.WithTimeout(ctx, duree)
	defer annuler()
	if utilisateur != "" && os.Geteuid() == 0 {
		args = append([]string{"-u", utilisateur, "--", nom}, args...)
		nom = "runuser"
	}
	cmd := exec.CommandContext(ctx, nom, args...)
	cmd.Dir = dossier
	cmd.Env = append(os.Environ(), "LC_ALL=C.UTF-8", "GIT_TERMINAL_PROMPT=0")
	var sortie bytes.Buffer
	cmd.Stdout = &sortie
	cmd.Stderr = &sortie
	arreterToutLeGroupe(cmd) // trop long : la commande ET ce qu'elle a lancé s'arrêtent, rien ne continue en cachette
	cmd.WaitDelay = 10 * time.Second
	err := cmd.Run()
	texte := strings.TrimSpace(sortie.String())
	noterSortie(j, texte)
	if err != nil && ctx.Err() == context.DeadlineExceeded {
		return texte, fmt.Errorf("%s : trop long (plus de %s)", nom, duree)
	}
	if err != nil {
		return texte, fmt.Errorf("%s a échoué : %w", nom, err)
	}
	return texte, nil
}

// noterSortie : la fin de ce qu'une commande a écrit, dans le journal de l'action.
func noterSortie(j Journal, texte string) {
	if j == nil || texte == "" {
		return
	}
	if len(texte) > 4000 {
		texte = "…" + strings.ToValidUTF8(texte[len(texte)-4000:], "") // jamais un « é » coupé en deux
	}
	j.Ecrire("%s", texte)
}

// dureeCommande : une installation peut être longue sur une machine chargée. 20 minutes ne suffisaient pas : une
// mise à jour de la Passerelle qui avait réussi a été annulée (22/12/2026).
var dureeCommande = 60 * time.Minute

// shell : une commande écrite dans passerelle.json (vient du dépôt du site).
func shell(ctx context.Context, j Journal, dossier, utilisateur, commande string) error {
	j.Ecrire("$ %s", commande)
	_, err := lancer(ctx, j, dossier, utilisateur, dureeCommande, "sh", "-c", commande)
	return err
}
