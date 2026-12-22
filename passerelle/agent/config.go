package main

// Fichiers de l'agent dans le LXC du site (ARCHITECTURE.md §4).

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

// Chemins, changeables par variables d'environnement (tests).
// Sur Windows (agent du logiciel PC) : tout dans %APPDATA%\MultiOutils\passerelle\ (sans droits administrateur).
var (
	cheminConfig = envOu("PASSERELLE_AGENT_CONF", cheminParDefaut("/etc/passerelle-agent/agent.json", "agent.json"))
	dossierEtat  = envOu("PASSERELLE_AGENT_ETAT", cheminParDefaut("/var/lib/passerelle-agent", ""))
)

func cheminParDefaut(linux, fichier string) string {
	if runtime.GOOS != "windows" {
		return linux
	}
	d := filepath.Join(os.Getenv("APPDATA"), "MultiOutils", "passerelle")
	if fichier == "" {
		return d
	}
	return filepath.Join(d, fichier)
}

func envOu(cle, defaut string) string {
	if v := os.Getenv(cle); v != "" {
		return v
	}
	return defaut
}

// Config : /etc/passerelle-agent/agent.json (0600 root), écrit par installer.sh.
type Config struct {
	Hub     string `json:"hub"`     // https://super-nono.cc
	Jeton   string `json:"jeton"`   // secret de 256 bits, jamais écrit dans un journal
	Dossier string `json:"dossier"` // dossier du site (dépôt git), ex. /opt/cine
	Branche string `json:"branche"` // branche suivie, main par défaut
}

func lireConfig(chemin string) (*Config, error) {
	b, err := os.ReadFile(chemin)
	if err != nil {
		return nil, fmt.Errorf("configuration illisible (%s) : %w", chemin, err)
	}
	var c Config
	if err := json.Unmarshal(b, &c); err != nil {
		return nil, fmt.Errorf("configuration abîmée (%s) : %w", chemin, err)
	}
	c.Hub = strings.TrimRight(c.Hub, "/")
	if c.Branche == "" {
		c.Branche = "main"
	}
	// Le jeton ne passe jamais en clair sur le réseau : https, sauf vers cette machine (essais).
	if !strings.HasPrefix(c.Hub, "https://") && !strings.HasPrefix(c.Hub, "http://127.0.0.1:") &&
		!strings.HasPrefix(c.Hub, "http://localhost:") {
		return nil, errors.New("adresse du hub invalide (https:// obligatoire)")
	}
	if len(c.Jeton) < 32 || c.Dossier == "" {
		return nil, errors.New("jeton ou dossier manquant")
	}
	return &c, nil
}

// Projet : passerelle.json, à la racine du dossier du site (vient du dépôt du site, jamais du hub).
type Projet struct {
	Format int    `json:"format"`
	Nom    string `json:"nom"`
	// Genre : "site" (défaut, un LXC) ou "logiciel" (programme sur un PC : pas de service, pas de sauvegarde,
	// pas de git ; voir logiciel.go).
	Genre       string `json:"genre"`
	Langage     string `json:"langage"`
	Utilisateur string `json:"utilisateur"` // les commandes tournent sous ce compte ("" = root)
	Service     struct {
		Type     string   `json:"type"`     // systemd | docker-compose | aucun
		Nom      string   `json:"nom"`      // nom du service systemd
		Dossier  string   `json:"dossier"`  // dossier du compose (relatif au dossier du site), "." par défaut
		Services []string `json:"services"` // docker compose : services à redémarrer (vide = tous)
	} `json:"service"`
	Installer  []string `json:"installer"`
	Sante      string   `json:"sante"`
	Sauvegarde struct {
		Avant   []string `json:"avant"`
		Chemins []string `json:"chemins"`
		Exclure []string `json:"exclure"`
	} `json:"sauvegarde"`
	Modules    []string `json:"modules"`
	Nouveautes string   `json:"nouveautes"`
	Idees      string   `json:"idees"`
	// Suivre : en plus du dossier du site, les dossiers du dépôt dont il dépend (ex. "../../kits/python"
	// quand le kit est dans le même dépôt). Seuls les changements de ces dossiers comptent comme mise à jour.
	Suivre []string `json:"suivre"`
	// CommitEnPlace : fichier où l'installation du site note elle-même le commit installé (facultatif). Pour un
	// site qu'on peut aussi mettre à jour à la main, sans l'agent (la Passerelle : maj/apres-git.sh).
	CommitEnPlace string `json:"commit_en_place"`
}

func lireProjet(dossier string) (*Projet, error) {
	b, err := os.ReadFile(filepath.Join(dossier, "passerelle.json"))
	if err != nil {
		return nil, fmt.Errorf("passerelle.json introuvable dans %s", dossier)
	}
	var p Projet
	if err := json.Unmarshal(b, &p); err != nil {
		return nil, fmt.Errorf("passerelle.json abîmé : %w", err)
	}
	if p.Format != 1 {
		return nil, fmt.Errorf("passerelle.json : format %d inconnu (attendu : 1)", p.Format)
	}
	switch p.Genre {
	case "", "site":
		p.Genre = "site"
	case "logiciel":
		if p.Service.Type != "" && p.Service.Type != "aucun" {
			return nil, errors.New("passerelle.json : un logiciel n'a pas de service (service.type « aucun »)")
		}
		p.Service.Type = "aucun"
		if len(p.Sauvegarde.Chemins) > 0 {
			return nil, errors.New("passerelle.json : un logiciel n'a pas de sauvegarde par l'agent")
		}
	default:
		return nil, fmt.Errorf("passerelle.json : genre « %s » inconnu (site ou logiciel)", p.Genre)
	}
	switch p.Service.Type {
	case "systemd":
		if p.Service.Nom == "" {
			return nil, errors.New("passerelle.json : service.nom manquant")
		}
	case "docker-compose", "aucun":
	default:
		return nil, fmt.Errorf("passerelle.json : service.type « %s » inconnu", p.Service.Type)
	}
	for _, c := range p.Sauvegarde.Chemins {
		if !cheminSur(c) {
			return nil, fmt.Errorf("passerelle.json : chemin de sauvegarde interdit « %s »", c)
		}
	}
	if p.Nouveautes == "" {
		p.Nouveautes = "nouveautes.json"
	}
	if p.Genre == "logiciel" && !cheminSur(p.Nouveautes) {
		return nil, fmt.Errorf("passerelle.json : fichier de nouveautés interdit « %s »", p.Nouveautes)
	}
	for _, c := range p.Suivre {
		if c == "" || filepath.IsAbs(c) || strings.HasPrefix(c, ":") || strings.HasPrefix(c, "-") || len(p.Suivre) > 20 {
			return nil, fmt.Errorf("passerelle.json : dossier suivi interdit « %s »", c)
		}
	}
	if p.CommitEnPlace != "" && !cheminSur(p.CommitEnPlace) {
		return nil, fmt.Errorf("passerelle.json : fichier du commit en place interdit « %s »", p.CommitEnPlace)
	}
	return &p, nil
}

// cheminSur : un chemin relatif qui reste dans le dossier du site.
func cheminSur(c string) bool {
	if c == "" || filepath.IsAbs(c) {
		return false
	}
	// Les « \ » comptent comme des séparateurs partout (agent Windows) : « ..\x » sort du dossier.
	n := filepath.ToSlash(filepath.Clean(strings.ReplaceAll(c, "\\", "/")))
	return n != "." && n != ".." && !strings.HasPrefix(n, "../") && !strings.HasPrefix(n, "/") &&
		!strings.Contains(n, ":")
}

// Petit état gardé entre deux démarrages (version d'avant la dernière mise à jour…).
type Memoire struct {
	Precedente      string `json:"precedente"`       // commit d'avant la dernière mise à jour réussie
	SauvegardeAvant string `json:"sauvegarde_avant"` // sauvegarde faite juste avant
	// EnPlace : le commit sur lequel CE site a été installé et redémarré la dernière fois. Il peut différer
	// du HEAD du dépôt quand deux sites partagent un dépôt (sites d'essai) : l'un a pu avancer le code
	// sans que l'autre ait redémarré.
	EnPlace string `json:"en_place"`
	// ErreursLues : logiciel, où l'agent en est dans erreurs.jsonl (octets déjà envoyés au hub).
	ErreursLues int64 `json:"erreurs_lues,omitempty"`
}

func lireMemoire() Memoire {
	var m Memoire
	if b, err := os.ReadFile(filepath.Join(dossierEtat, "memoire.json")); err == nil {
		_ = json.Unmarshal(b, &m)
	}
	return m
}

func ecrireMemoire(m Memoire) error {
	b, _ := json.MarshalIndent(m, "", "  ")
	return ecrireAtomique(filepath.Join(dossierEtat, "memoire.json"), b, 0o600)
}

// ecrireAtomique : écrit à côté puis renomme (jamais de fichier à moitié écrit).
func ecrireAtomique(chemin string, contenu []byte, mode os.FileMode) error {
	if err := os.MkdirAll(filepath.Dir(chemin), 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(filepath.Dir(chemin), ".tmp-*")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	if _, err := tmp.Write(contenu); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Chmod(mode); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	return os.Rename(tmp.Name(), chemin)
}
