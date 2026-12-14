package storage

import (
	"bufio"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sync"
	"time"

	"chatcorp/internal/domain"
)

// Archivo persiste los mensajes en un archivo JSON Lines (uno por línea).
// El texto de cada mensaje se cifra con AES-256-GCM: es información sensible que
// debe poder recuperarse (a diferencia de las contraseñas, que solo se guardan como hash).
// Reutiliza Memoria como índice para las lecturas (composición).
type Archivo struct {
	*Memoria
	mu   sync.Mutex
	ruta string
	f    *os.File
	aead cipher.AEAD
}

type registro struct {
	ID      int64     `json:"id"`
	Canal   string    `json:"canal"`
	Autor   string    `json:"autor"`
	Sede    string    `json:"sede"`
	Nonce   string    `json:"nonce"`
	Cifrado string    `json:"texto_cifrado"`
	Creado  time.Time `json:"creado"`
}

// NuevoArchivo abre (o crea) el archivo y carga los mensajes existentes.
// clave debe tener 32 bytes (AES-256).
func NuevoArchivo(ruta string, clave []byte) (*Archivo, error) {
	if len(clave) != 32 {
		return nil, errors.New("la clave AES debe tener 32 bytes (64 caracteres hex)")
	}
	bloque, err := aes.NewCipher(clave)
	if err != nil {
		return nil, err
	}
	aead, err := cipher.NewGCM(bloque)
	if err != nil {
		return nil, err
	}
	if err := os.MkdirAll(filepath.Dir(ruta), 0o750); err != nil {
		return nil, err
	}
	a := &Archivo{Memoria: NuevaMemoria(), ruta: ruta, aead: aead}
	if err := a.cargar(); err != nil {
		return nil, err
	}
	a.f, err = os.OpenFile(ruta, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return nil, err
	}
	return a, nil
}

func (a *Archivo) cargar() error {
	f, err := os.Open(a.ruta)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 64*1024), 1024*1024)
	linea := 0
	for sc.Scan() {
		linea++
		var r registro
		if err := json.Unmarshal(sc.Bytes(), &r); err != nil {
			return fmt.Errorf("línea %d dañada: %w", linea, err)
		}
		texto, err := a.descifrar(r.Nonce, r.Cifrado)
		if err != nil {
			return fmt.Errorf("línea %d: no se pudo descifrar (¿clave MSG_KEY distinta?): %w", linea, err)
		}
		a.Memoria.agregar(&domain.Mensaje{ID: r.ID, Canal: r.Canal, Autor: r.Autor, Sede: r.Sede, Texto: texto, Creado: r.Creado})
	}
	return sc.Err()
}

func (a *Archivo) cifrar(texto string) (nonceB64, ctB64 string, err error) {
	nonce := make([]byte, a.aead.NonceSize())
	if _, err = io.ReadFull(rand.Reader, nonce); err != nil {
		return
	}
	ct := a.aead.Seal(nil, nonce, []byte(texto), nil)
	return base64.StdEncoding.EncodeToString(nonce), base64.StdEncoding.EncodeToString(ct), nil
}

func (a *Archivo) descifrar(nonceB64, ctB64 string) (string, error) {
	nonce, err := base64.StdEncoding.DecodeString(nonceB64)
	if err != nil {
		return "", err
	}
	ct, err := base64.StdEncoding.DecodeString(ctB64)
	if err != nil {
		return "", err
	}
	pt, err := a.aead.Open(nil, nonce, ct, nil)
	return string(pt), err
}

func (a *Archivo) escribir(w io.Writer, m domain.Mensaje) error {
	nonce, ct, err := a.cifrar(m.Texto)
	if err != nil {
		return err
	}
	b, err := json.Marshal(registro{ID: m.ID, Canal: m.Canal, Autor: m.Autor, Sede: m.Sede, Nonce: nonce, Cifrado: ct, Creado: m.Creado})
	if err != nil {
		return err
	}
	_, err = w.Write(append(b, '\n'))
	return err
}

// Guardar persiste primero en disco y luego actualiza el índice en memoria.
func (a *Archivo) Guardar(m *domain.Mensaje) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.Memoria.mu.Lock()
	defer a.Memoria.mu.Unlock()
	a.Memoria.ultimoID++
	m.ID = a.Memoria.ultimoID
	if err := a.escribir(a.f, *m); err != nil {
		a.Memoria.ultimoID--
		return err
	}
	if err := a.f.Sync(); err != nil {
		return err
	}
	a.Memoria.porCanal[m.Canal] = append(a.Memoria.porCanal[m.Canal], *m)
	return nil
}

// BorrarCanal reescribe el archivo sin los mensajes del canal (escritura atómica con rename).
func (a *Archivo) BorrarCanal(canal string) (int, error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	n, _ := a.Memoria.BorrarCanal(canal)
	tmp := a.ruta + ".tmp"
	f, err := os.OpenFile(tmp, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o600)
	if err != nil {
		return 0, err
	}
	a.Memoria.mu.RLock()
	var todos []domain.Mensaje
	for _, l := range a.Memoria.porCanal {
		todos = append(todos, l...)
	}
	a.Memoria.mu.RUnlock()
	for _, m := range todos {
		if err := a.escribir(f, m); err != nil {
			f.Close()
			return 0, err
		}
	}
	if err := f.Close(); err != nil {
		return 0, err
	}
	a.f.Close()
	if err := os.Rename(tmp, a.ruta); err != nil {
		return 0, err
	}
	a.f, err = os.OpenFile(a.ruta, os.O_APPEND|os.O_WRONLY, 0o600)
	return n, err
}

// Cerrar libera el archivo.
func (a *Archivo) Cerrar() error {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.f.Close()
}
