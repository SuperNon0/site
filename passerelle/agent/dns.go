package main

// Résolution des noms. L'agent est un binaire statique : il lit /etc/resolv.conf lui-même, sans passer
// par la bibliothèque du système. Sur certains réseaux (DNS local, Pi-hole, AdGuard…), cela échoue alors
// que curl, qui passe par le système, trouve l'adresse. Dans ce cas on demande au système (getent), comme
// curl : même réponse, même réseau, rien de contourné.

import (
	"context"
	"errors"
	"log"
	"net"
	"net/http"
	"os/exec"
	"strings"
	"sync"
	"time"
)

var (
	parSysteme     = getentHote // remplacé dans les tests
	signaleUneFois sync.Once
)

// getentHote : les adresses que le système donne pour ce nom (getent ahosts).
func getentHote(ctx context.Context, hote string) ([]string, error) {
	out, err := exec.CommandContext(ctx, "getent", "ahosts", hote).Output()
	if err != nil {
		return nil, err
	}
	vues := map[string]bool{}
	var ips []string
	for _, l := range strings.Split(string(out), "\n") {
		champs := strings.Fields(l)
		if len(champs) > 0 && net.ParseIP(champs[0]) != nil && !vues[champs[0]] {
			vues[champs[0]] = true
			ips = append(ips, champs[0])
		}
	}
	if len(ips) == 0 {
		return nil, &net.DNSError{Err: "aucune adresse", Name: hote, IsNotFound: true}
	}
	return ips, nil
}

// composer : ouvre la connexion ; si le nom ne se résout pas, réessaie avec les adresses du système.
func composer(ctx context.Context, reseau, adresse string) (net.Conn, error) {
	d := &net.Dialer{Timeout: 10 * time.Second, KeepAlive: 30 * time.Second}
	c, err := d.DialContext(ctx, reseau, adresse)
	if err == nil {
		return c, nil
	}
	hote, port, e := net.SplitHostPort(adresse)
	var dnsErr *net.DNSError
	if e != nil || net.ParseIP(hote) != nil || !errors.As(err, &dnsErr) {
		return nil, err
	}
	ips, e := parSysteme(ctx, hote)
	if e != nil {
		return nil, err
	}
	signaleUneFois.Do(func() { log.Printf("%s : nom trouvé par le système (DNS lu par l'agent : %v)", hote, err) })
	for _, ip := range ips {
		if c, e2 := d.DialContext(ctx, reseau, net.JoinHostPort(ip, port)); e2 == nil {
			return c, nil
		}
	}
	return nil, err
}

// nouveauClient : client HTTP de l'agent (le nom TLS reste celui du hub : le certificat est bien vérifié).
func nouveauClient(delai time.Duration) *http.Client {
	t := http.DefaultTransport.(*http.Transport).Clone()
	t.DialContext = composer
	return &http.Client{Timeout: delai, Transport: t}
}
