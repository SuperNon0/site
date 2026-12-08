package main

// Redémarrer le site, lire son journal, attendre qu'il réponde.

import (
	"context"
	"fmt"
	"net/http"
	"path/filepath"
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

func redemarrer(ctx context.Context, j Journal, dossier string, p *Projet) error {
	switch p.Service.Type {
	case "systemd":
		j.Ecrire("Redémarrage du service %s", p.Service.Nom)
		_, err := lancer(ctx, j, "/", "", 3*time.Minute, "systemctl", "restart", p.Service.Nom)
		return err
	case "docker-compose":
		j.Ecrire("Redémarrage des conteneurs (docker compose up -d)")
		_, err := lancer(ctx, j, dossierCompose(dossier, p), "", 15*time.Minute, "docker", "compose", "up", "-d", "--remove-orphans")
		return err
	}
	j.Ecrire("(aucun service à redémarrer)")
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
		return lancer(ctx, nil, dossierCompose(dossier, p), "", 30*time.Second, "docker", "compose", "logs", "--tail", n, "--no-color")
	}
	return "", fmt.Errorf("ce site n'a pas de service")
}

// attendreSante : GET sante jusqu'à 200, au plus duree.
func attendreSante(ctx context.Context, j Journal, url string, duree time.Duration) error {
	if url == "" {
		j.Ecrire("(pas d'adresse de santé dans passerelle.json : rien à attendre)")
		return nil
	}
	j.Ecrire("Attente de %s (au plus %s)", url, duree)
	client := &http.Client{Timeout: 5 * time.Second}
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
