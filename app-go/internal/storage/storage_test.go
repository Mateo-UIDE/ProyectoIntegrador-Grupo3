package storage

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"testing"

	"chatcorp/internal/domain"
)

var ana = domain.Usuario{Username: "ana.perez", Rol: "estandar", Sede: "matriz"}

func clave(b byte) []byte { return bytes.Repeat([]byte{b}, 32) }

// probarStore verifica el contrato de Store para cualquier implementación.
func probarStore(t *testing.T, s Store) {
	for i := 0; i < 3; i++ {
		m, _ := domain.NuevoMensaje("general", ana, fmt.Sprintf("m%d", i))
		if err := s.Guardar(m); err != nil {
			t.Fatal(err)
		}
	}
	m, _ := domain.NuevoMensaje("dm:ana.perez:luis.mora", ana, "privado")
	s.Guardar(m)

	if s.UltimoID("general") == 0 || s.UltimoID("canal-vacio") != 0 {
		t.Fatal("UltimoID incorrecto")
	}
	todos, _ := s.Listar("general", 0, 0)
	if len(todos) != 3 || todos[0].Texto != "m0" || todos[2].ID <= todos[0].ID {
		t.Fatalf("orden incorrecto: %+v", todos)
	}
	nuevos, _ := s.Listar("general", todos[1].ID, 0)
	if len(nuevos) != 1 || nuevos[0].Texto != "m2" {
		t.Fatalf("filtro 'desde' incorrecto: %+v", nuevos)
	}
	if got := s.CanalesPrivadosDe("luis.mora"); len(got) != 1 {
		t.Fatalf("canales privados: %v", got)
	}
	if got := s.CanalesPrivadosDe("eva.ruiz"); len(got) != 0 {
		t.Fatalf("eva no participa: %v", got)
	}
	if n, _ := s.BorrarCanal("general"); n != 3 {
		t.Fatalf("borrados %d", n)
	}
	if s.Total() != 1 {
		t.Fatalf("total %d", s.Total())
	}
}

func TestMemoria(t *testing.T) { probarStore(t, NuevaMemoria()) }

func TestArchivo(t *testing.T) {
	a, err := NuevoArchivo(filepath.Join(t.TempDir(), "m.jsonl"), clave(7))
	if err != nil {
		t.Fatal(err)
	}
	defer a.Cerrar()
	probarStore(t, a)
}

func TestArchivoPersisteYCifra(t *testing.T) {
	ruta := filepath.Join(t.TempDir(), "m.jsonl")
	a, _ := NuevoArchivo(ruta, clave(1))
	m, _ := domain.NuevoMensaje("general", ana, "dato confidencial 123")
	a.Guardar(m)
	a.Cerrar()

	crudo, _ := os.ReadFile(ruta)
	if bytes.Contains(crudo, []byte("confidencial")) {
		t.Fatal("el texto aparece en claro en el archivo")
	}
	b, err := NuevoArchivo(ruta, clave(1)) // reinicio del servidor
	if err != nil {
		t.Fatal(err)
	}
	defer b.Cerrar()
	ms, _ := b.Listar("general", 0, 0)
	if len(ms) != 1 || ms[0].Texto != "dato confidencial 123" {
		t.Fatalf("no se recuperó tras reiniciar: %+v", ms)
	}
	if _, err := NuevoArchivo(ruta, clave(2)); err == nil {
		t.Fatal("con otra clave no debe poder abrirse")
	}
}

func TestConcurrencia(t *testing.T) {
	a, _ := NuevoArchivo(filepath.Join(t.TempDir(), "m.jsonl"), clave(3))
	defer a.Cerrar()
	var wg sync.WaitGroup
	for g := 0; g < 20; g++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := 0; i < 25; i++ {
				m, _ := domain.NuevoMensaje("general", ana, "x")
				a.Guardar(m)
				a.Listar("general", 0, 10)
			}
		}()
	}
	wg.Wait()
	ms, _ := a.Listar("general", 0, 0)
	if len(ms) != 500 {
		t.Fatalf("esperados 500, obtenidos %d", len(ms))
	}
	vistos := map[int64]bool{}
	for _, m := range ms {
		if vistos[m.ID] {
			t.Fatalf("ID duplicado %d", m.ID)
		}
		vistos[m.ID] = true
	}
}
