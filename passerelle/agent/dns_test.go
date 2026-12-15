package main

import (
	"context"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestNomTrouveParLeSysteme(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("ok")) }))
	defer srv.Close()
	_, port, _ := net.SplitHostPort(strings.TrimPrefix(srv.URL, "http://"))
	avant := parSysteme
	defer func() { parSysteme = avant }()
	parSysteme = func(ctx context.Context, hote string) ([]string, error) {
		if hote != "hub-introuvable.invalid" {
			t.Fatalf("hôte %s", hote)
		}
		return []string{"127.0.0.1"}, nil
	}
	r, err := nouveauClient(5e9).Get("http://hub-introuvable.invalid:" + port + "/")
	if err != nil {
		t.Fatal(err)
	}
	r.Body.Close()
	parSysteme = func(ctx context.Context, hote string) ([]string, error) { return nil, &net.DNSError{IsNotFound: true} }
	if _, err := nouveauClient(5e9).Get("http://hub-introuvable.invalid:" + port + "/"); err == nil {
		t.Fatal("aurait dû échouer")
	}
}
