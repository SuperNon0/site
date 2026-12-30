package main

// Mises à jour pilotées par le hub (1.5). Le code vient de GitHub (git), les commandes du
// passerelle.json du dépôt du site. Le .env (non suivi par git) n'est jamais touché.

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

var dureeSante = 120 * time.Second

// attenteVerrou : deux sites peuvent partager le même dépôt (les deux sites d'essai). Mis à jour en même temps, le second
// trouvait le verrou du premier et ratait (29/12/2026) : il attend son tour.
var attenteVerrou = time.Minute

func git(ctx context.Context, j Journal, dossier, utilisateur string, args ...string) (string, error) {
	fin := time.Now().Add(attenteVerrou)
	for {
		s, err := lancer(ctx, nil, dossier, utilisateur, 5*time.Minute, "git", args...)
		if err != nil && verrouGit(s) && time.Now().Before(fin) {
			select {
			case <-time.After(time.Second):
				continue
			case <-ctx.Done():
			}
		}
		noterSortie(j, s)
		return s, err
	}
}

// verrouGit : un autre git travaille dans ce dépôt (« index.lock », ou une branche qu'il est en train d'écrire).
func verrouGit(sortie string) bool {
	return strings.Contains(sortie, ".lock': File exists") || strings.Contains(sortie, "cannot lock ref")
}

func commitActuel(ctx context.Context, dossier, utilisateur string) (string, error) {
	s, err := git(ctx, nil, dossier, utilisateur, "rev-parse", "HEAD")
	return strings.TrimSpace(s), err
}

// versionSite : la version de la première entrée de nouveautes.json, dans le commit donné.
func versionSite(ctx context.Context, dossier string, p *Projet, ref string) string {
	s, err := git(ctx, nil, dossier, p.Utilisateur, "show", ref+":"+cheminDansDepot(ctx, dossier, p, p.Nouveautes))
	if err != nil {
		return ""
	}
	var l []struct {
		Version string `json:"version"`
		Titre   string `json:"titre"`
	}
	if json.Unmarshal([]byte(s), &l) != nil || len(l) == 0 {
		return ""
	}
	return l[0].Version
}

// cheminDansDepot : chemin d'un fichier du dossier du site, vu de la racine du dépôt git
// (le dossier du site peut être un sous-dossier du dépôt, comme passerelle/ pour le hub).
func cheminDansDepot(ctx context.Context, dossier string, p *Projet, f string) string {
	pref, err := git(ctx, nil, dossier, p.Utilisateur, "rev-parse", "--show-prefix")
	if err != nil {
		return f
	}
	return strings.TrimSpace(pref) + f
}

// commitSur : un commit complet, et rien d'autre (jamais une option ou un nom de branche passés à git).
var commitSur = regexp.MustCompile(`^[0-9a-f]{40}$`)

// enPlace : le commit qui tourne pour ce site. D'abord celui noté par son installation (commit_en_place :
// juste aussi après une mise à jour à la main), puis celui noté par l'agent, sinon le HEAD du dépôt.
func enPlace(ctx context.Context, dossier string, p *Projet) (string, error) {
	utilisateur := p.Utilisateur
	notes := []string{lireMemoire().EnPlace}
	if p.CommitEnPlace != "" {
		if b, err := os.ReadFile(filepath.Join(dossier, p.CommitEnPlace)); err == nil {
			if c := strings.TrimSpace(string(b)); commitSur.MatchString(c) {
				notes = []string{c, notes[0]}
			}
		}
	}
	for _, c := range notes {
		if c == "" {
			continue
		}
		if _, err := git(ctx, nil, dossier, utilisateur, "cat-file", "-e", c+"^{commit}"); err == nil {
			return c, nil
		}
	}
	return commitActuel(ctx, dossier, utilisateur)
}

// noterEnPlace : garde le commit installé, sans toucher au reste de la mémoire.
func noterEnPlace(c string) {
	m := lireMemoire()
	m.EnPlace = c
	_ = ecrireMemoire(m)
}

// suivis : les chemins (vus du dossier du site) dont les changements comptent pour ce site.
func suivis(p *Projet) []string {
	return append([]string{"--", "."}, p.Suivre...)
}

type Nouveautes struct {
	Nombre  int      `json:"nombre"`
	Commits []string `json:"commits"`
	Version string   `json:"version"`
	Notes   []Entree `json:"notes,omitempty"` // le « Quoi de neuf » des versions qui arrivent
}

// notesMax : au-delà, les versions les plus anciennes ne sont pas envoyées (le hub en montre déjà bien assez).
// notesOctets : le hub refuse un battement de plus de 64 Ko ; un texte trop long ne doit jamais bloquer les mises à jour.
const notesMax, notesOctets = 8, 24_000

// notesAVenir : les entrées de nouveautes.json (dans le commit cible) plus récentes que la version en place.
// Rien de lisible : liste vide, le hub montre alors les titres des changements.
func notesAVenir(ctx context.Context, dossier string, p *Projet, place, cible string) []Entree {
	s, err := git(ctx, nil, dossier, p.Utilisateur, "show", cible+":"+cheminDansDepot(ctx, dossier, p, p.Nouveautes))
	if err != nil {
		return nil
	}
	avant := versionSite(ctx, dossier, p, place)
	var l []Entree
	reste := notesOctets
	for _, e := range convertirNouveautes([]byte(s)) {
		if !plusRecente(e.Version, avant) {
			break // la plus récente est en tête (charte) : la suite est déjà installée
		}
		b, _ := json.Marshal(e)
		if reste -= len(b); reste < 0 {
			break
		}
		l = append(l, e)
		if avant == "" || len(l) == notesMax {
			break // version en place inconnue : seulement la dernière, pas toute l'histoire du site
		}
	}
	return l
}

// kitHub : le kit du hub (posé par les actions de l'agent ; nil dans les tests = pas de kit à suivre).
var kitHub func(ctx context.Context, dossier string) (*ResultatKit, error)

// kitPrevu : ce que le kit du hub changerait dans ce site (nil si rien, ou hub injoignable : la mise à jour
// du code se fait quand même, le kit suivra la prochaine fois).
func kitPrevu(ctx context.Context, j Journal, dossier string) *ResultatKit {
	if kitHub == nil {
		return nil
	}
	r, err := kitHub(ctx, dossier)
	if err != nil {
		if j != nil {
			j.Ecrire("Kit commun pas vérifié : %v", err)
		}
		return nil
	}
	if len(r.Changes) == 0 {
		return nil
	}
	return r
}

// recuperer : le dernier code de la branche suivie, rangé dans origin/<branche> (rendu). L'endroit est dit exprès : dans un
// dépôt cloné avec une seule branche (git clone --depth 1 ou --single-branch), « fetch origin main » ne le crée pas.
func recuperer(ctx context.Context, j Journal, cfg *Config, p *Projet) (string, error) {
	cible := "origin/" + cfg.Branche
	if _, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "fetch", "--quiet", "origin",
		"+refs/heads/"+cfg.Branche+":refs/remotes/"+cible); err != nil {
		return "", fmt.Errorf("GitHub injoignable : %w", err)
	}
	return cible, nil
}

func chercherMaj(ctx context.Context, j Journal, cfg *Config, p *Projet) (*Nouveautes, error) {
	cible, err := recuperer(ctx, j, cfg, p)
	if err != nil {
		return nil, err
	}
	place, err := enPlace(ctx, cfg.Dossier, p)
	if err != nil {
		return nil, err
	}
	// Seuls les changements du site (et des dossiers qu'il suit) comptent : dans un dépôt partagé,
	// un changement ailleurs (le hub, l'autre site d'essai) n'est pas une mise à jour de CE site.
	args := append([]string{"log", "--format=%s", "--max-count=30", place + ".." + cible}, suivis(p)...)
	s, err := git(ctx, nil, cfg.Dossier, p.Utilisateur, args...)
	if err != nil {
		return nil, err
	}
	n := &Nouveautes{Commits: []string{}, Version: versionSite(ctx, cfg.Dossier, p, cible),
		Notes: notesAVenir(ctx, cfg.Dossier, p, place, cible)}
	for _, l := range strings.Split(strings.TrimSpace(s), "\n") {
		if l != "" {
			n.Commits = append(n.Commits, l)
		}
	}
	if k := kitPrevu(ctx, nil, cfg.Dossier); k != nil {
		n.Commits = append([]string{"Kit commun " + k.Version + " (venu du hub)"}, n.Commits...)
	}
	n.Nombre = len(n.Commits)
	return n, nil
}

type ResultatMaj struct {
	Avant      string `json:"avant"`
	Apres      string `json:"apres"`
	Version    string `json:"version"`
	DejaAJour  bool   `json:"deja_a_jour"`
	Revenu     bool   `json:"revenu"`
	Sauvegarde string `json:"sauvegarde"`
	Message    string `json:"message"`
	Kit        string `json:"kit,omitempty"`
}

// installerEtDemarrer : commandes d'installation (du NOUVEAU passerelle.json), redémarrage, santé.
func installerEtDemarrer(ctx context.Context, j Journal, cfg *Config) error {
	p, err := lireProjet(cfg.Dossier)
	if err != nil {
		return err
	}
	for _, c := range p.Installer {
		if err := shell(ctx, j, cfg.Dossier, p.Utilisateur, c); err != nil {
			return fmt.Errorf("installation : %w", err)
		}
	}
	if err := redemarrer(ctx, j, cfg.Dossier, p); err != nil {
		return err
	}
	return attendreSante(ctx, j, p.Sante, dureeSante)
}

func allerA(ctx context.Context, j Journal, cfg *Config, p *Projet) error {
	cible, err := recuperer(ctx, j, cfg, p)
	if err != nil {
		return err
	}
	actuelle, _ := git(ctx, nil, cfg.Dossier, p.Utilisateur, "rev-parse", "--abbrev-ref", "HEAD")
	if strings.TrimSpace(actuelle) != cfg.Branche {
		// Branche suivie changée dans le hub : on bascule (le .env, non suivi, ne bouge pas).
		j.Ecrire("Passage sur la branche %s", cfg.Branche)
		_, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "checkout", "-B", cfg.Branche, cible)
		return err
	}
	if _, err := git(ctx, nil, cfg.Dossier, p.Utilisateur, "merge-base", "--is-ancestor", "HEAD", cible); err != nil {
		// Le code installé n'est pas dans l'histoire de GitHub (pull request fusionnée en un seul commit, commit fait sur
		// place) : « avancer » est impossible. On prend le code de GitHub et on garde l'ancien sous un nom, rien n'est perdu.
		if _, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "branch", "--force", brancheGardee, "HEAD"); err != nil {
			return err
		}
		j.Ecrire("Histoire du code différente de GitHub : l'ancien code reste sous le nom « %s »", brancheGardee)
		_, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "checkout", "-B", cfg.Branche, cible)
		return err
	}
	_, err = git(ctx, j, cfg.Dossier, p.Utilisateur, "merge", "--ff-only", cible)
	return err
}

// brancheGardee : le code d'avant, quand GitHub a une autre histoire (voir allerA).
const brancheGardee = "avant-passerelle"

func mettreAJour(ctx context.Context, j Journal, cfg *Config, garder int) (*ResultatMaj, error) {
	p, err := lireProjet(cfg.Dossier)
	if err != nil {
		return nil, err
	}
	r := &ResultatMaj{}
	connu := lireMemoire().EnPlace != ""
	j.Ecrire("1. Sauvegarde avant la mise à jour")
	if r.Sauvegarde, err = sauvegarder(ctx, j, cfg.Dossier, p, "avant-maj", garder); err != nil {
		return r, fmt.Errorf("sauvegarde impossible, rien n'a été changé : %w", err)
	}
	if r.Avant, err = enPlace(ctx, cfg.Dossier, p); err != nil {
		return r, err
	}
	if connu {
		noterEnPlace(r.Avant) // une mise à jour à la main a pu l'avancer : juste aussi en cas de retour
	}
	j.Ecrire("2. Version en place : %s", court(r.Avant))
	j.Ecrire("3. Nouveau code depuis GitHub (branche %s)", cfg.Branche)
	remettreKit(ctx, cfg.Dossier, p.Utilisateur)
	if err := allerA(ctx, j, cfg, p); err != nil {
		return r, fmt.Errorf("récupération du code impossible, rien n'a été changé : %w", err)
	}
	r.Apres, _ = commitActuel(ctx, cfg.Dossier, p.Utilisateur)
	r.Version = versionSite(ctx, cfg.Dossier, p, "HEAD")
	// Le kit commun du hub, posé sur le nouveau code (sauvegarde déjà faite, retour automatique plus bas).
	kit := kitPrevu(ctx, j, cfg.Dossier)
	if kit != nil {
		if err := appliquerKit(j, cfg.Dossier, kit); err != nil {
			remettreKit(ctx, cfg.Dossier, p.Utilisateur)
			j.Ecrire("Kit commun pas posé : %v", err)
			kit = nil
		} else {
			r.Kit = kit.Version
		}
	}
	if r.Apres == r.Avant && !connu && kit == nil {
		// Première mise à jour par cet agent : on ne sait pas sur quel code le site a démarré (un autre
		// site du même dépôt a pu l'avancer). On réinstalle et redémarre une fois, pour en être sûr.
		j.Ecrire("4. Réinstallation et redémarrage sur %s", court(r.Apres))
		if err := installerEtDemarrer(ctx, j, cfg); err != nil {
			return r, fmt.Errorf("le site ne redémarre pas : %w", err)
		}
		noterEnPlace(r.Apres)
		r.Message = "Site réinstallé et redémarré."
		j.Ecrire("Site réinstallé et redémarré.")
		return r, nil
	}
	if r.Apres == r.Avant && kit == nil {
		noterEnPlace(r.Apres)
		r.DejaAJour = true
		r.Message = "Déjà à jour."
		j.Ecrire("Déjà à jour : rien à faire.")
		return r, nil
	}
	if r.Apres == r.Avant {
		j.Ecrire("4. Installation et redémarrage (kit commun %s)", kit.Version)
	} else {
		j.Ecrire("4. Installation et redémarrage (%s → %s)", court(r.Avant), court(r.Apres))
	}
	if err := installerEtDemarrer(ctx, j, cfg); err != nil {
		j.Ecrire("ÉCHEC : %v", err)
		j.Ecrire("5. Retour à la version d'avant et aux données d'avant")
		r.Revenu = true
		if e := retour(ctx, j, cfg, p, r.Avant, r.Sauvegarde); e != nil {
			r.Message = "La mise à jour a échoué et le retour en arrière aussi : " + e.Error()
			return r, errors.New(r.Message)
		}
		r.Message = "La mise à jour a échoué (" + err.Error() + ") : le site est revenu à la version d'avant, avec ses données d'avant."
		return r, errors.New(r.Message)
	}
	m := lireMemoire()
	if r.Apres != r.Avant {
		m.Precedente, m.SauvegardeAvant = r.Avant, r.Sauvegarde
	} // seul le kit a changé : « Revenir » garde la vraie version d'avant
	m.EnPlace = r.Apres
	_ = ecrireMemoire(m)
	r.Message = "Mise à jour réussie."
	j.Ecrire("Mise à jour réussie.")
	return r, nil
}

// retour : code d'avant + données de la sauvegarde + installation + redémarrage.
func retour(ctx context.Context, j Journal, cfg *Config, p *Projet, commit, sauvegarde string) error {
	if _, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "reset", "--hard", commit); err != nil {
		return err
	}
	if sauvegarde != "" {
		if err := remettreDonnees(ctx, j, cfg.Dossier, p, sauvegarde); err != nil {
			_ = redemarrer(ctx, j, cfg.Dossier, p)
			return err
		}
	}
	return installerEtDemarrer(ctx, j, cfg)
}

// revenir : « Revenir à la version précédente » (code seulement ; les données actuelles restent).
func revenir(ctx context.Context, j Journal, cfg *Config, garder int) (*ResultatMaj, error) {
	p, err := lireProjet(cfg.Dossier)
	if err != nil {
		return nil, err
	}
	m := lireMemoire()
	if m.Precedente == "" {
		return nil, errors.New("aucune version précédente connue (pas encore de mise à jour faite par l'agent)")
	}
	r := &ResultatMaj{}
	if r.Sauvegarde, err = sauvegarder(ctx, j, cfg.Dossier, p, "avant-retour", garder); err != nil {
		return r, fmt.Errorf("sauvegarde impossible, rien n'a été changé : %w", err)
	}
	r.Avant, _ = commitActuel(ctx, cfg.Dossier, p.Utilisateur)
	j.Ecrire("Retour à %s", court(m.Precedente))
	if _, err := git(ctx, j, cfg.Dossier, p.Utilisateur, "reset", "--hard", m.Precedente); err != nil {
		return r, err
	}
	if err := installerEtDemarrer(ctx, j, cfg); err != nil {
		j.Ecrire("ÉCHEC : %v ; on remet la version qui tournait.", err)
		r.Revenu = true
		if e := retour(ctx, j, cfg, p, r.Avant, ""); e != nil {
			return r, fmt.Errorf("retour impossible, et remise en place ratée : %v", e)
		}
		return r, fmt.Errorf("la version précédente ne démarre pas (%v) : la version actuelle est remise", err)
	}
	r.Apres = m.Precedente
	r.Version = versionSite(ctx, cfg.Dossier, p, "HEAD")
	_ = ecrireMemoire(Memoire{EnPlace: m.Precedente})
	r.Message = "Revenu à la version précédente."
	return r, nil
}

func court(c string) string {
	if len(c) > 7 {
		return c[:7]
	}
	return c
}
