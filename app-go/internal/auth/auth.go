// Package auth valida las sesiones emitidas por el servicio de autenticación (FastAPI).
//
// La validación tiene dos capas:
//  1. Local: firma HS256, algoritmo, emisor y expiración del JWT (rápida, sin red).
//  2. Remota: /auth/introspect en FastAPI confirma que la sesión no fue cerrada
//     (logout), que el usuario sigue activo y cuál es su rol vigente. El resultado
//     se guarda en caché unos segundos para no consultar en cada petición.
package auth

import (
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"

	"chatcorp/internal/domain"
)

var (
	ErrTokenInvalido    = errors.New("token inválido o expirado")
	ErrSesionCerrada    = errors.New("sesión cerrada o usuario inactivo")
	ErrAuthNoDisponible = errors.New("servicio de autenticación no disponible")
)

// Claims del JWT emitido por FastAPI.
type Claims struct {
	Sub  string `json:"sub"`
	Rol  string `json:"rol"`
	Sede string `json:"sede"`
	Iss  string `json:"iss"`
	Exp  int64  `json:"exp"`
	Iat  int64  `json:"iat"`
	Jti  string `json:"jti"`
}

// Autenticador es la abstracción que usa el servidor HTTP.
type Autenticador interface {
	Autenticar(ctx context.Context, token string) (domain.Usuario, error)
}

// Directorio confirma que un usuario existe y está activo (para abrir chats privados).
type Directorio interface {
	Existe(ctx context.Context, username string) (bool, error)
}

// ValidadorJWT verifica tokens HS256 localmente.
type ValidadorJWT struct {
	secreto []byte
	emisor  string
	ahora   func() time.Time
}

// NuevoValidadorJWT crea el validador local.
func NuevoValidadorJWT(secreto, emisor string) *ValidadorJWT {
	return &ValidadorJWT{secreto: []byte(secreto), emisor: emisor, ahora: time.Now}
}

// Validar comprueba estructura, algoritmo (solo HS256), firma, emisor y expiración.
func (v *ValidadorJWT) Validar(token string) (*Claims, error) {
	partes := strings.Split(token, ".")
	if len(partes) != 3 {
		return nil, ErrTokenInvalido
	}
	cab, err := base64.RawURLEncoding.DecodeString(partes[0])
	if err != nil {
		return nil, ErrTokenInvalido
	}
	var h struct {
		Alg string `json:"alg"`
	}
	if json.Unmarshal(cab, &h) != nil || h.Alg != "HS256" { // rechaza alg=none y otros
		return nil, ErrTokenInvalido
	}
	firma, err := base64.RawURLEncoding.DecodeString(partes[2])
	if err != nil {
		return nil, ErrTokenInvalido
	}
	mac := hmac.New(sha256.New, v.secreto)
	mac.Write([]byte(partes[0] + "." + partes[1]))
	if !hmac.Equal(firma, mac.Sum(nil)) { // comparación en tiempo constante
		return nil, ErrTokenInvalido
	}
	cuerpo, err := base64.RawURLEncoding.DecodeString(partes[1])
	if err != nil {
		return nil, ErrTokenInvalido
	}
	var c Claims
	if json.Unmarshal(cuerpo, &c) != nil {
		return nil, ErrTokenInvalido
	}
	if c.Iss != v.emisor || c.Sub == "" || c.Jti == "" || v.ahora().Unix() >= c.Exp {
		return nil, ErrTokenInvalido
	}
	return &c, nil
}

// Autenticar implementa Autenticador solo con validación local.
func (v *ValidadorJWT) Autenticar(_ context.Context, token string) (domain.Usuario, error) {
	c, err := v.Validar(token)
	if err != nil {
		return domain.Usuario{}, err
	}
	return domain.Usuario{Username: c.Sub, Rol: c.Rol, Sede: c.Sede}, nil
}

// ConIntrospeccion añade la verificación remota contra FastAPI.
type ConIntrospeccion struct {
	local      *ValidadorJWT
	url        string
	clave      string
	cliente    *http.Client
	ttl        time.Duration
	mu         sync.Mutex
	cache      map[string]entradaCache
	existentes map[string]time.Time
}

type entradaCache struct {
	u      domain.Usuario
	activo bool
	hasta  time.Time
}

// NuevoConIntrospeccion crea el autenticador completo.
func NuevoConIntrospeccion(local *ValidadorJWT, url, claveServicio string, cliente *http.Client, ttl time.Duration) *ConIntrospeccion {
	return &ConIntrospeccion{local: local, url: url, clave: claveServicio, cliente: cliente, ttl: ttl,
		cache: make(map[string]entradaCache), existentes: make(map[string]time.Time)}
}

// Autenticar valida localmente y luego confirma la sesión en FastAPI.
// Si FastAPI no responde y no hay caché, se rechaza el acceso (falla cerrada).
func (a *ConIntrospeccion) Autenticar(ctx context.Context, token string) (domain.Usuario, error) {
	c, err := a.local.Validar(token)
	if err != nil {
		return domain.Usuario{}, err
	}
	a.mu.Lock()
	e, ok := a.cache[c.Jti]
	a.mu.Unlock()
	if ok && time.Now().Before(e.hasta) {
		if !e.activo {
			return domain.Usuario{}, ErrSesionCerrada
		}
		return e.u, nil
	}

	cuerpo, _ := json.Marshal(map[string]string{"token": token})
	ctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	req, _ := http.NewRequestWithContext(ctx, http.MethodPost, a.url, bytes.NewReader(cuerpo))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Service-Key", a.clave)
	resp, err := a.cliente.Do(req)
	if err != nil {
		return domain.Usuario{}, fmt.Errorf("%w: %v", ErrAuthNoDisponible, err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return domain.Usuario{}, fmt.Errorf("%w: HTTP %d", ErrAuthNoDisponible, resp.StatusCode)
	}
	var r struct {
		Active bool   `json:"active"`
		Sub    string `json:"sub"`
		Rol    string `json:"rol"`
		Sede   string `json:"sede"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&r); err != nil {
		return domain.Usuario{}, fmt.Errorf("%w: respuesta ilegible", ErrAuthNoDisponible)
	}
	u := domain.Usuario{Username: r.Sub, Rol: r.Rol, Sede: r.Sede}
	a.mu.Lock()
	a.cache[c.Jti] = entradaCache{u: u, activo: r.Active, hasta: time.Now().Add(a.ttl)}
	if len(a.cache) > 10000 { // limpieza simple de entradas vencidas
		for k, v := range a.cache {
			if time.Now().After(v.hasta) {
				delete(a.cache, k)
			}
		}
	}
	a.mu.Unlock()
	if !r.Active {
		return domain.Usuario{}, ErrSesionCerrada
	}
	return u, nil
}

// Existe consulta /internal/usuarios/{u} en FastAPI. Las respuestas positivas se
// guardan un minuto; las negativas no, para que un usuario recién creado aparezca al instante.
func (a *ConIntrospeccion) Existe(ctx context.Context, username string) (bool, error) {
	a.mu.Lock()
	hasta, ok := a.existentes[username]
	a.mu.Unlock()
	if ok && time.Now().Before(hasta) {
		return true, nil
	}
	base := strings.TrimSuffix(a.url, "/auth/introspect")
	ctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	req, _ := http.NewRequestWithContext(ctx, http.MethodGet, base+"/internal/usuarios/"+url.PathEscape(username), nil)
	req.Header.Set("X-Service-Key", a.clave)
	resp, err := a.cliente.Do(req)
	if err != nil {
		return false, fmt.Errorf("%w: %v", ErrAuthNoDisponible, err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return false, fmt.Errorf("%w: HTTP %d", ErrAuthNoDisponible, resp.StatusCode)
	}
	var r struct {
		Existe bool `json:"existe"`
		Activo bool `json:"activo"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&r); err != nil {
		return false, fmt.Errorf("%w: respuesta ilegible", ErrAuthNoDisponible)
	}
	if r.Existe && r.Activo {
		a.mu.Lock()
		a.existentes[username] = time.Now().Add(time.Minute)
		a.mu.Unlock()
		return true, nil
	}
	return false, nil
}

// Olvidar elimina un token de la caché (se usa al hacer logout a través de Go).
func (a *ConIntrospeccion) Olvidar(token string) {
	if c, err := a.local.Validar(token); err == nil {
		a.mu.Lock()
		delete(a.cache, c.Jti)
		a.mu.Unlock()
	}
}
