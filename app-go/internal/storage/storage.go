// Package storage define cómo se guardan los mensajes. La interfaz Store permite
// cambiar la implementación (memoria para pruebas, archivo cifrado en producción)
// sin tocar el resto del programa (polimorfismo por interfaces).
package storage

import (
	"sort"
	"strings"
	"sync"

	"chatcorp/internal/domain"
)

// Store es el contrato de almacenamiento de mensajes.
type Store interface {
	Guardar(m *domain.Mensaje) error
	// Listar devuelve los mensajes de un canal con ID > desde, en orden cronológico.
	Listar(canal string, desde int64, limite int) ([]domain.Mensaje, error)
	// BorrarCanal elimina todos los mensajes de un canal y devuelve cuántos borró.
	BorrarCanal(canal string) (int, error)
	// CanalesPrivadosDe lista los canales privados en los que participa un usuario.
	CanalesPrivadosDe(username string) []string
	// UltimoID devuelve el ID del mensaje más reciente del canal (0 si está vacío);
	// el cliente lo usa para marcar los canales con mensajes sin leer.
	UltimoID(canal string) int64
	Total() int
}

// Memoria implementa Store en RAM, protegida con sync.RWMutex.
type Memoria struct {
	mu       sync.RWMutex
	ultimoID int64
	porCanal map[string][]domain.Mensaje
}

// NuevaMemoria crea un almacén vacío.
func NuevaMemoria() *Memoria {
	return &Memoria{porCanal: make(map[string][]domain.Mensaje)}
}

func (s *Memoria) Guardar(m *domain.Mensaje) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.agregar(m)
	return nil
}

// agregar asigna ID si falta y guarda; el llamador debe tener el candado.
func (s *Memoria) agregar(m *domain.Mensaje) {
	if m.ID == 0 {
		s.ultimoID++
		m.ID = s.ultimoID
	} else if m.ID > s.ultimoID {
		s.ultimoID = m.ID
	}
	s.porCanal[m.Canal] = append(s.porCanal[m.Canal], *m)
}

func (s *Memoria) Listar(canal string, desde int64, limite int) ([]domain.Mensaje, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	todos := s.porCanal[canal]
	i := sort.Search(len(todos), func(i int) bool { return todos[i].ID > desde })
	res := todos[i:]
	if limite > 0 && len(res) > limite {
		res = res[len(res)-limite:]
	}
	copia := make([]domain.Mensaje, len(res)) // copia: el llamador no toca el estado interno
	copy(copia, res)
	return copia, nil
}

func (s *Memoria) BorrarCanal(canal string) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	n := len(s.porCanal[canal])
	delete(s.porCanal, canal)
	return n, nil
}

func (s *Memoria) CanalesPrivadosDe(username string) []string {
	s.mu.RLock()
	defer s.mu.RUnlock()
	var res []string
	for id := range s.porCanal {
		if c, err := domain.ResolverCanal(id); err == nil && c.Tipo == domain.CanalPrivado &&
			(strings.HasPrefix(id, "dm:"+username+":") || strings.HasSuffix(id, ":"+username)) {
			res = append(res, id)
		}
	}
	sort.Strings(res)
	return res
}

func (s *Memoria) UltimoID(canal string) int64 {
	s.mu.RLock()
	defer s.mu.RUnlock()
	l := s.porCanal[canal]
	if len(l) == 0 {
		return 0
	}
	return l[len(l)-1].ID
}

func (s *Memoria) Total() int {
	s.mu.RLock()
	defer s.mu.RUnlock()
	n := 0
	for _, l := range s.porCanal {
		n += len(l)
	}
	return n
}
