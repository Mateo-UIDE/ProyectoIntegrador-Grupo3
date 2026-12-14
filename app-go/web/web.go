// Package web incrusta el cliente web (HTML, CSS y JavaScript) en el binario del servidor.
package web

import (
	"embed"
	"io/fs"
)

//go:embed static
var archivos embed.FS

// FS devuelve los archivos estáticos con raíz en static/.
func FS() fs.FS {
	sub, err := fs.Sub(archivos, "static")
	if err != nil {
		panic(err)
	}
	return sub
}
