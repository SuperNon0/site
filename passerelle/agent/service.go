package main

// Redémarrer le site, lire son journal, attendre qu'il réponde.

import (
	"context"
	"fmt"
	"net/http"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

func dossierCompose(dossier string, p *Projet) string {
	d := p.Service.Dossier
	if d == "" || !cheminSur(d) {
		return dossier
	}
	return filepath.Join(dossier, filepath.Clean(d))
}

// servicesSurs : les services docker compose nommés dans passerelle.json (vide = tous).
func servicesSurs(p *Projet) []string {
	var l []string
	for _, s := range p.Service.Services {
		if reService.MatchString(s) {
			l = append(l, s)
		}
	}
	return l
}

var reService = regexp.MustCompile(`^[a-z0-9][a-z0-9_.-]{0,62}$`)

func redemarrer(ctx context.Context, j Journal, dossier string, p *Projet) error {
	switch p.Service.Type {
	case "systemd":
		j.Ecrire("Redémarrage du service %s", p.Service.Nom)
		_, err := lancer(ctx, j, "/", "", 3*time.Minute, "systemctl", "restart", p.Service.Nom)
		return err
	case "docker-compose":
		j.Ecrire("Redémarrage des conteneurs (docker compose up -d, puis restart)")
		d := dossierCompose(dossier, p)
		if _, err := lancer(ctx, j, d, "", 15*time.Minute, "docker", "compose", "up", "-d", "--remove-orphans"); err != nil {
			return err
		}
		// « up -d » ne relance pas un conteneur inchangé : après une restauration, il faut un vrai redémarrage.
		_, err := lancer(ctx, j, d, "", 5*time.Minute, "docker", append([]string{"compose", "restart"}, servicesSurs(p)...)...)
		return err
	}
	j.Ecrire("(aucun service à redémarrer)")
	return nil
}

// arreter : le site ne tourne pas pendant qu'on remet ses données (une base ouverte serait abîmée).
// « redemarrer » le relance ensuite.
func arreter(ctx context.Context, j Journal, dossier string, p *Projet) error {
	switch p.Service.Type {
	case "systemd":
		j.Ecrire("Arrêt du service %s", p.Service.Nom)
		_, err := lancer(ctx, j, "/", "", 3*time.Minute, "systemctl", "stop", p.Service.Nom)
		return err
	case "docker-compose":
		j.Ecrire("Arrêt des conteneurs du site")
		_, err := lancer(ctx, j, dossierCompose(dossier, p), "", 5*time.Minute, "docker",
			append([]string{"compose", "stop"}, servicesSurs(p)...)...)
		return err
	}
	return nil
}

func serviceActif(ctx context.Context, p *Projet) string {
	switch p.Service.Type {
	case "systemd":
		s, _ := lancer(ctx, nil, "/", "", 10*time.Second, "systemctl", "is-active", p.Service.Nom)
		return strings.TrimSpace(s)
	case "docker-compose":
		return "docker"
	}
	return ""
}

func journalService(ctx context.Context, dossier string, p *Projet, lignes int) (string, error) {
	n := strconv.Itoa(lignes)
	switch p.Service.Type {
	case "systemd":
		return lancer(ctx, nil, "/", "", 30*time.Second, "journalctl", "-u", p.Service.Nom, "-n", n, "--no-pager", "-o", "short-iso")
	case "docker-compose":
		return lancer(ctx, nil, dossierCompose(dossier, p), "", 30*time.Second, "docker",
			append([]string{"compose", "logs", "--tail", n, "--no-color"}, servicesSurs(p)...)...)
	}
	return "", fmt.Errorf("ce site n'a pas de service")
}

// attendreSante : GET sante jusqu'à 200, au plus duree.
// hubURL : « {hub} » dans l'adresse de santé (ex. la passerelle elle-même : {hub}/sante).
var hubURL string

func attendreSante(ctx context.Context, j Journal, url string, duree time.Duration) error {
	url = strings.ReplaceAll(url, "{hub}", strings.TrimRight(hubURL, "/"))
	if url == "" {
		j.Ecrire("(pas d'adresse de santé dans passerelle.json : rien à attendre)")
		return nil
	}
	j.Ecrire("Attente de %s (au plus %s)", url, duree)
	client := nouveauClient(5 * time.Second)
	fin := time.Now().Add(duree)
	for {
		req, _ := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
		if r, err := client.Do(req); err == nil {
			r.Body.Close()
			if r.StatusCode == 200 {
				j.Ecrire("Le site répond.")
				return nil
			}
		}
		if time.Now().After(fin) {
			return fmt.Errorf("le site ne répond pas après %s", duree)
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(2 * time.Second):
		}
	}
}
