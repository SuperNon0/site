package main

// Mise à jour de l'agent lui-même : le binaire vient du hub, mais n'est accepté que si son
// SHA-256 figure dans passerelle/agent/SHA256SUMS lu sur GitHub (branche suivie).
// Un hub piraté ne peut donc pas faire tourner un autre programme dans les LXC.

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

var (
	depotBrut = envOu("PASSERELLE_AGENT_DEPOT", "https://raw.githubusercontent.com/SuperNon0/site")
	cheminSoi = ""
)

func nomBinaire() string { return "passerelle-agent-linux-" + runtime.GOARCH }

// empreintesPubliees lit SHA256SUMS sur GitHub : nom du binaire → empreinte.
func empreintesPubliees(ctx context.Context, client *http.Client, branche string) (map[string]string, error) {
	url := fmt.Sprintf("%s/%s/passerelle/agent/SHA256SUMS", depotBrut, branche)
	req, _ := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	r, err := client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("GitHub injoignable : %w", err)
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		return nil, fmt.Errorf("SHA256SUMS introuvable sur GitHub (%d)", r.StatusCode)
	}
	m := map[string]string{}
	sc := bufio.NewScanner(io.LimitReader(r.Body, 64<<10))
	for sc.Scan() {
		champs := strings.Fields(sc.Text())
		if len(champs) == 2 && len(champs[0]) == 64 {
			m[strings.TrimPrefix(champs[1], "*")] = strings.ToLower(champs[0])
		}
	}
	return m, nil
}

func (a *Agent) majAgent(ctx context.Context, j Journal) (any, error) {
	// L'empreinte se lit sur la branche du HUB (d'où vient le programme qu'il sert), pas sur celle du
	// site : un site d'un autre dépôt (BotPanel…) suit « main », où l'agent peut ne pas encore exister.
	branche, _ := a.brancheHub.Load().(string)
	if branche == "" {
		branche = a.cfg.Branche // ancien hub qui ne la donne pas
	}
	publiees, err := empreintesPubliees(ctx, a.client, branche)
	if err != nil {
		return nil, err
	}
	attendue, ok := publiees[nomBinaire()]
	if !ok {
		return nil, fmt.Errorf("%s absent de SHA256SUMS", nomBinaire())
	}
	resp, err := a.requete(ctx, http.MethodGet, "/agent/"+nomBinaire(), nil)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("le hub n'a pas le binaire (%d)", resp.StatusCode)
	}
	soi := cheminSoi
	if soi == "" {
		if soi, err = os.Executable(); err != nil {
			return nil, err
		}
	}
	tmp, err := os.CreateTemp(filepath.Dir(soi), ".passerelle-agent-*")
	if err != nil {
		return nil, err
	}
	defer os.Remove(tmp.Name())
	h := sha256.New()
	if _, err := io.Copy(io.MultiWriter(tmp, h), io.LimitReader(resp.Body, 64<<20)); err != nil {
		tmp.Close()
		return nil, err
	}
	tmp.Close()
	recu := hex.EncodeToString(h.Sum(nil))
	if recu != attendue {
		return nil, errors.New("binaire refusé : son empreinte n'est pas celle publiée sur GitHub")
	}
	if err := os.Chmod(tmp.Name(), 0o755); err != nil {
		return nil, err
	}
	if err := os.Rename(tmp.Name(), soi); err != nil {
		return nil, err
	}
	j.Ecrire("Nouvel agent installé (empreinte vérifiée) : redémarrage.")
	quitterBientot() // le résultat part au battement suivant, puis systemd relance le nouveau binaire
	return map[string]string{"empreinte": recu}, nil
}
