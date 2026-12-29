//go:build windows

package main

// Windows (agent du logiciel PC, genre « logiciel ») : pas de propriétaire Unix, pas de groupe de site.

import (
	"archive/tar"
	"io/fs"
	"os/exec"
	"syscall"
	"unsafe"
)

func proprietaire(hd *tar.Header, _ fs.FileInfo) { hd.Uname, hd.Gname = "", "" }

func groupeDuSite(string, string) {}

func arreterToutLeGroupe(*exec.Cmd) {}

var espaceLibre = syscall.NewLazyDLL("kernel32.dll").NewProc("GetDiskFreeSpaceExW")

// disqueLibrePct : place libre sur le disque du dossier, en %.
func disqueLibrePct(dossier string) float64 {
	p, err := syscall.UTF16PtrFromString(dossier)
	if err != nil {
		return -1
	}
	var libre, total, totalLibre uint64
	r, _, _ := espaceLibre.Call(uintptr(unsafe.Pointer(p)), uintptr(unsafe.Pointer(&libre)),
		uintptr(unsafe.Pointer(&total)), uintptr(unsafe.Pointer(&totalLibre)))
	if r == 0 || total == 0 {
		return -1
	}
	return float64(int(1000*float64(libre)/float64(total))) / 10
}

// verrouillerBase : pas de sauvegarde par l'agent sur un PC.
func verrouillerBase(string) (func(), bool) { return func() {}, true }
