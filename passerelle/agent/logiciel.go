package main

// Genre « logiciel » (passerelle.json : "genre": "logiciel") : l'agent d'un programme sur un PC (le logiciel
// MultiOutils, sous Windows). Même code que pour un site, mais :
//   - pas de git, de service, de sauvegarde ni de retour en arrière : ces actions sont refusées ;
//   - il tourne avec le logiciel (lancé par lui) et garde ses fichiers dans dossierEtat
//     (%APPDATA%\MultiOutils\passerelle\ sous Windows) ;
//   - le hub ne peut pas appeler le PC : les nouveautés et les erreurs partent avec le battement ;
//   - la version est la première entrée du fichier de nouveautés du logiciel (son format est converti) ;
//   - « Mettre à jour » écrit une demande que le logiciel lit pour lancer SA mise à jour.
//
// Fichiers partagés avec le logiciel (dans dossierEtat) :
//   site.json          écrit par l'agent (configuration, apparence de Noë, interface commune voulue)
//   commun/v1/         copie de l'interface commune
//   erreurs.jsonl      écrit par le logiciel : une erreur par ligne {t | quand, message, detail?, chemin?}
//   maj-dispo.json     écrit par le logiciel quand il trouve une nouvelle version : {"version": "0.9.0"}
//   demande-maj.json   écrit par l'agent : {"id", "le"} ; le logiciel lance sa mise à jour puis l'efface

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

func (p *Projet) logiciel() bool { return p != nil && p.Genre == "logiciel" }

// Les actions qui ont un sens pour un logiciel ; toutes les autres sont refusées.
var actionsLogiciel = map[string]bool{
	"etat": true, "chercher_maj": true, "mettre_a_jour": true, "lire_idees": true,
	"appliquer_config": true, "copier_commun": true, "maj_agent": true,
}

// ----------------------------------------------------------------- nouveautés et version

// Entree : une entrée au format de la charte (nouveautes.json des sites).
type Entree struct {
	Version     string   `json:"version"`
	Date        string   `json:"date,omitempty"`
	Titre       string   `json:"titre,omitempty"`
	Resume      string   `json:"resume,omitempty"`
	Points      []string `json:"points"`
	Corrections []string `json:"corrections,omitempty"`
}

// convertirNouveautes lit le fichier de nouveautés du logiciel et le rend au format de la charte.
// Accepté : une liste d'entrées, ou un objet qui contient la liste (ex. {"versions": [...]}). Les points
// viennent de « points », « ajouts » ou « nouveautes » (format de MultiOutils) ; « corrections » reste à part.
func convertirNouveautes(b []byte) []Entree {
	var brut []map[string]any
	if json.Unmarshal(b, &brut) != nil {
		var obj map[string]json.RawMessage
		if json.Unmarshal(b, &obj) != nil {
			return nil
		}
		for _, cle := range []string{"versions", "entrees", "changelog", "nouveautes"} {
			if v, ok := obj[cle]; ok && json.Unmarshal(v, &brut) == nil {
				break
			}
		}
	}
	texte := func(m map[string]any, cle string, max int) string {
		s, _ := m[cle].(string)
		if n, ok := m[cle].(float64); ok {
			s = strconv.FormatFloat(n, 'f', -1, 64)
		}
		if len(s) > max {
			s = strings.ToValidUTF8(s[:max], "")
		}
		return strings.TrimSpace(s)
	}
	liste := func(m map[string]any, cles ...string) []string {
		out := []string{}
		for _, c := range cles {
			l, _ := m[c].([]any)
			for _, x := range l {
				switch v := x.(type) {
				case string:
					out = append(out, v)
				case map[string]any: // {"texte": "..."} ou {"titre": "..."}
					if t := texte(v, "texte", 300); t != "" {
						out = append(out, t)
					} else if t := texte(v, "titre", 300); t != "" {
						out = append(out, t)
					}
				}
			}
		}
		if len(out) > 30 {
			out = out[:30]
		}
		return out
	}
	var l []Entree
	for _, m := range brut {
		e := Entree{Version: texte(m, "version", 40), Date: texte(m, "date", 10), Titre: texte(m, "titre", 200),
			Resume: texte(m, "resume", 600), Points: liste(m, "points", "ajouts", "nouveautes"),
			Corrections: liste(m, "corrections")}
		if e.Version == "" && e.Titre == "" {
			continue
		}
		l = append(l, e)
		if len(l) == 50 {
			break
		}
	}
	return l
}

func nouveautesLogiciel(dossier string, p *Projet) []Entree {
	b, err := os.ReadFile(filepath.Join(dossier, filepath.Clean(p.Nouveautes)))
	if err != nil {
		return nil
	}
	return convertirNouveautes(b)
}

func versionLogiciel(dossier string, p *Projet) string {
	if l := nouveautesLogiciel(dossier, p); len(l) > 0 {
		return l[0].Version
	}
	return ""
}

// plusRecente : a > b pour des versions X.Y.Z (les morceaux non numériques comptent pour 0).
func plusRecente(a, b string) bool {
	pa, pb := strings.Split(strings.TrimPrefix(a, "v"), "."), strings.Split(strings.TrimPrefix(b, "v"), ".")
	for i := 0; i < len(pa) || i < len(pb); i++ {
		var x, y int
		if i < len(pa) {
			x, _ = strconv.Atoi(pa[i])
		}
		if i < len(pb) {
			y, _ = strconv.Atoi(pb[i])
		}
		if x != y {
			return x > y
		}
	}
	return false
}

// ----------------------------------------------------------------- mise à jour (par le logiciel)

// chercherMajLogiciel : la nouvelle version, c'est le logiciel qui la trouve (sa propre recherche GitHub) et
// l'écrit dans maj-dispo.json ; l'agent la compare à la version installée.
func chercherMajLogiciel(cfg *Config, p *Projet) *Nouveautes {
	n := &Nouveautes{Commits: []string{}}
	b, err := os.ReadFile(filepath.Join(dossierEtat, "maj-dispo.json"))
	if err != nil {
		return n
	}
	var d struct {
		Version string `json:"version"`
	}
	if json.Unmarshal(b, &d) != nil || d.Version == "" || len(d.Version) > 40 {
		return n
	}
	if plusRecente(d.Version, versionLogiciel(cfg.Dossier, p)) {
		n.Nombre, n.Version = 1, d.Version
		n.Commits = []string{"Version " + d.Version}
	}
	return n
}

// demanderMajLogiciel : « Mettre à jour » écrit la demande ; le logiciel lance sa mise à jour et redémarre (l'agent
// avec lui). La nouvelle version se voit au battement suivant le redémarrage.
func demanderMajLogiciel(j Journal, id int64) (any, error) {
	b, _ := json.Marshal(map[string]any{"id": id, "le": time.Now().UTC().Format(time.RFC3339)})
	if err := ecrireAtomique(filepath.Join(dossierEtat, "demande-maj.json"), b, 0o600); err != nil {
		return nil, err
	}
	j.Ecrire("Demande envoyée au logiciel : il lance sa mise à jour, puis redémarre.")
	return map[string]any{"demande": true}, nil
}

// ----------------------------------------------------------------- erreurs (envoyées avec le battement)

const maxErreursParEnvoi = 200

// erreursNouvelles lit erreurs.jsonl après « deja » octets ; rend les erreurs au format du hub
// ({t, message, detail, chemin, version}) et la nouvelle position. Un fichier raccourci (le logiciel l'a vidé)
// est relu depuis le début.
func erreursNouvelles(deja int64, version string) ([]map[string]any, int64) {
	f, err := os.Open(filepath.Join(dossierEtat, "erreurs.jsonl"))
	if err != nil {
		return nil, deja
	}
	defer f.Close()
	if st, err := f.Stat(); err != nil || st.Size() < deja {
		deja = 0
	}
	if _, err := f.Seek(deja, io.SeekStart); err != nil {
		return nil, deja
	}
	var out []map[string]any
	pos := deja
	r := bufio.NewReaderSize(f, 64<<10)
	for len(out) < maxErreursParEnvoi {
		ligne, err := r.ReadString('\n')
		if err != nil { // ligne pas finie : le logiciel est en train de l'écrire
			break
		}
		pos += int64(len(ligne))
		var e map[string]any
		if json.Unmarshal([]byte(ligne), &e) != nil {
			continue
		}
		t, _ := e["t"].(float64)
		if t == 0 {
			if q, _ := e["quand"].(string); q != "" {
				if d, err := time.Parse(time.RFC3339, q); err == nil {
					t = float64(d.UnixMilli()) / 1000
				}
			}
		}
		if t == 0 {
			t = float64(time.Now().UnixMilli()) / 1000
		}
		coupe := func(cle string, max int) string {
			s, _ := e[cle].(string)
			if len(s) > max {
				s = strings.ToValidUTF8(s[:max], "")
			}
			return s
		}
		msg := coupe("message", 500)
		if msg == "" {
			continue
		}
		v := coupe("version", 40)
		if v == "" {
			v = version
		}
		out = append(out, map[string]any{"t": t, "message": msg, "detail": coupe("detail", 8000),
			"chemin": coupe("chemin", 300), "version": v})
	}
	return out, pos
}

// envoisLogiciel : ce qui part avec le battement d'un logiciel. Rend aussi la fonction à appeler quand le hub a
// bien reçu (on ne relit pas deux fois les mêmes erreurs, on ne renvoie les nouveautés que quand elles changent).
func (a *Agent) envoisLogiciel(p *Projet, corps map[string]any) func() {
	version := versionLogiciel(a.cfg.Dossier, p)
	m := lireMemoire()
	errs, pos := erreursNouvelles(m.ErreursLues, version)
	if len(errs) > 0 {
		corps["erreurs"] = errs
	}
	var empreinte string
	if l := nouveautesLogiciel(a.cfg.Dossier, p); len(l) > 0 {
		b, _ := json.Marshal(l)
		h := sha256.Sum256(b)
		empreinte = hex.EncodeToString(h[:8])
		if empreinte != a.nouvEnvoyees || time.Since(a.nouvLe) > 30*time.Minute {
			corps["nouveautes"] = l
		}
	}
	return func() {
		if pos != m.ErreursLues {
			m2 := lireMemoire()
			m2.ErreursLues = pos
			_ = ecrireMemoire(m2)
		}
		if _, ok := corps["nouveautes"]; ok {
			a.nouvEnvoyees, a.nouvLe = empreinte, time.Now()
		}
	}
}

// etatLogiciel : ce que la fiche du panel affiche pour un logiciel.
func (a *Agent) etatLogiciel(m map[string]any, p *Projet) map[string]any {
	m["genre"] = "logiciel"
	m["version"] = versionLogiciel(a.cfg.Dossier, p)
	m["systeme"] = "windows"
	if b, err := os.ReadFile(filepath.Join(dossierEtat, "maj-dispo.json")); err == nil {
		var d struct {
			Version string `json:"version"`
		}
		if json.Unmarshal(b, &d) == nil && len(d.Version) <= 40 {
			m["version_trouvee"] = d.Version
		}
	}
	if _, err := os.Stat(filepath.Join(dossierEtat, "demande-maj.json")); err == nil {
		m["maj_demandee"] = true
	}
	return m
}

// refuserPourLogiciel : nil si l'action est permise ; sinon le message de refus.
func refuserPourLogiciel(ctx context.Context, a *Agent, action string) string {
	p, err := lireProjet(a.cfg.Dossier)
	if err != nil || !p.logiciel() || actionsLogiciel[action] {
		return ""
	}
	_ = ctx
	return "« " + action + " » ne sert pas pour un logiciel PC (pas de serveur, de service ni de sauvegarde)."
}
