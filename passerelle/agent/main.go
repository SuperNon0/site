// passerelle-agent : l'agent du panel, un seul binaire dans chaque LXC (ARCHITECTURE.md §4).
//
//	passerelle-agent            tourne (service systemd)
//	passerelle-agent version    affiche la version
//	passerelle-agent verifier   vérifie agent.json et passerelle.json, puis appelle le hub une fois
package main

import (
	"context"
	_ "embed"
	"fmt"
	"log"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"
)

//go:embed VERSION
var versionBrute string

var Version = strings.TrimSpace(versionBrute)

var quitter = make(chan struct{}, 1)

// quitterBientot : après sa propre mise à jour, l'agent s'arrête ; systemd le relance.
func quitterBientot() {
	select {
	case quitter <- struct{}{}:
	default:
	}
}

func main() {
	log.SetFlags(0)
	if len(os.Args) > 1 {
		switch os.Args[1] {
		case "version", "--version":
			fmt.Println(Version)
			return
		case "verifier":
			os.Exit(verifier())
		default:
			fmt.Fprintln(os.Stderr, "usage : passerelle-agent [version|verifier]")
			os.Exit(2)
		}
	}
	cfg, err := lireConfig(cheminConfig)
	if err != nil {
		log.Fatal(err)
	}
	nettoyerAncien()
	ctx, arreter := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer arreter()
	a := nouvelAgent(cfg)
	log.Printf("passerelle-agent %s : hub %s, dossier %s, branche %s", Version, cfg.Hub, cfg.Dossier, cfg.Branche)
	go a.tourner(ctx)
	select {
	case <-ctx.Done():
	case <-quitter:
		// Le résultat de la mise à jour part au battement suivant ; on attend qu'il soit envoyé.
		time.Sleep(12 * time.Second)
		log.Print("redémarrage pour le nouvel agent")
		os.Exit(0)
	}
}

func verifier() int {
	cfg, err := lireConfig(cheminConfig)
	if err != nil {
		fmt.Println("✗", err)
		return 1
	}
	fmt.Println("✓ agent.json : hub", cfg.Hub, "dossier", cfg.Dossier)
	p, err := lireProjet(cfg.Dossier)
	if err != nil {
		fmt.Println("✗", err)
		return 1
	}
	if p.logiciel() {
		fmt.Printf("✓ passerelle.json : %s (logiciel, version %s)\n", p.Nom, versionLogiciel(cfg.Dossier, p))
	} else {
		fmt.Printf("✓ passerelle.json : %s (%s, service %s)\n", p.Nom, p.Langage, p.Service.Type)
	}
	a := nouvelAgent(cfg)
	ctx, annuler := context.WithTimeout(context.Background(), 30*time.Second)
	defer annuler()
	if err := a.battement(ctx); err != nil {
		fmt.Println("✗ hub :", err)
		return 1
	}
	fmt.Println("✓ le hub répond et accepte le jeton")
	return 0
}
