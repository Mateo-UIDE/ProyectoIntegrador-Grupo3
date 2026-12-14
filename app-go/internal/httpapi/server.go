// Package httpapi expone la API REST del chat, sirve el cliente web y hace de
// puerta de entrada única: las rutas /auth, /users y /admin se reenvían al
// servicio FastAPI, que así puede quedar aislado detrás del firewall.
package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"

	"chatcorp/internal/auth"
	"chatcorp/internal/domain"
	"chatcorp/internal/metrics"
	"chatcorp/internal/storage"
)

type claveCtx struct{}

// claveMetrica: puntero donde la capa de sesión deja al usuario para el registro de métricas.
type claveMetrica struct{}

// Servidor agrupa las dependencias de la API.
type Servidor struct {
	auth      auth.Autenticador
	store     storage.Store
	metricas  *metrics.Recolector
	proxyAuth http.Handler
	web       fs.FS
	auditMu   sync.Mutex
	auditW    *os.File
	mux       *http.ServeMux
	olvidar   func(token string)
	dir       auth.Directorio
	limite    *limitador
}

// limitador: como máximo 'max' mensajes por usuario en cada ventana deslizante.
type limitador struct {
	mu      sync.Mutex
	max     int
	ventana time.Duration
	envios  map[string][]time.Time
}

func (l *limitador) permitir(usuario string) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	ahora := time.Now()
	recientes := l.envios[usuario][:0]
	for _, t := range l.envios[usuario] {
		if ahora.Sub(t) < l.ventana {
			recientes = append(recientes, t)
		}
	}
	if len(recientes) >= l.max {
		l.envios[usuario] = recientes
		return false
	}
	l.envios[usuario] = append(recientes, ahora)
	return true
}

// Opciones para construir el servidor.
type Opciones struct {
	Auth          auth.Autenticador
	Store         storage.Store
	Metricas      *metrics.Recolector
	AuthURL       string
	AuthTransport http.RoundTripper
	Web           fs.FS
	ArchivoAudit  string
	Directorio    auth.Directorio // opcional: si falta y Auth es ConIntrospeccion, se usa ese
	MaxMensajes   int             // por usuario cada 10 s (0 = 10)
}

// Nuevo crea el servidor y registra las rutas.
func Nuevo(o Opciones) (*Servidor, error) {
	if o.MaxMensajes <= 0 {
		o.MaxMensajes = 10
	}
	s := &Servidor{auth: o.Auth, store: o.Store, metricas: o.Metricas, web: o.Web, mux: http.NewServeMux(),
		dir:    o.Directorio,
		limite: &limitador{max: o.MaxMensajes, ventana: 10 * time.Second, envios: map[string][]time.Time{}}}
	if ci, ok := o.Auth.(*auth.ConIntrospeccion); ok {
		s.olvidar = ci.Olvidar
		if s.dir == nil {
			s.dir = ci
		}
	}
	if o.AuthURL != "" {
		destino, err := url.Parse(o.AuthURL)
		if err != nil {
			return nil, err
		}
		p := httputil.NewSingleHostReverseProxy(destino)
		if o.AuthTransport != nil {
			p.Transport = o.AuthTransport
		}
		p.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
			log.Printf("proxy auth: %v", err)
			jsonError(w, http.StatusServiceUnavailable, "El servicio de autenticación no responde. Intente en unos segundos.")
		}
		s.proxyAuth = p
	}
	if o.ArchivoAudit != "" {
		f, err := os.OpenFile(o.ArchivoAudit, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o640)
		if err != nil {
			return nil, err
		}
		s.auditW = f
	}
	s.rutas()
	return s, nil
}

func (s *Servidor) rutas() {
	s.manejar("GET /health", s.health)

	// API del chat (requiere sesión)
	s.manejar("GET /api/me", s.conSesion(s.yo))
	s.manejar("GET /api/channels", s.conSesion(s.canales))
	s.manejar("GET /api/messages", s.conSesion(s.listar))
	s.manejar("POST /api/messages", s.conSesion(s.enviar))
	s.manejar("POST /api/dm", s.conSesion(s.abrirPrivado))

	// Administración (RBAC)
	s.manejar("DELETE /api/admin/messages", s.conSesion(s.soloRol(domain.RolAdmin, s.borrarCanal)))
	s.manejar("GET /api/admin/metrics", s.conSesion(s.soloRol(domain.RolAdmin, s.verMetricas)))

	// Reenvío al servicio de autenticación
	if s.proxyAuth != nil {
		s.manejar("POST /auth/login", s.proxyAuth.ServeHTTP)
		s.manejar("POST /auth/register", s.proxyAuth.ServeHTTP)
		s.manejar("POST /auth/logout", s.logout)
		s.manejar("POST /auth/refresh", s.renovar)
		s.manejar("GET /users/me", s.proxyAuth.ServeHTTP)
		s.manejar("GET /users/directory", s.proxyAuth.ServeHTTP)
		s.manejar("GET /admin/", s.proxyAuth.ServeHTTP)
		s.manejar("PATCH /admin/", s.proxyAuth.ServeHTTP)
	}

	// Rutas inexistentes de la API: respuesta JSON en español (no el texto en inglés de Go)
	for _, m := range []string{"GET", "POST", "PUT", "PATCH", "DELETE"} {
		s.manejar(m+" /api/", s.noEncontrada)
	}

	// Cliente web
	if s.web != nil {
		archivos := http.FileServer(http.FS(s.web))
		s.manejar("GET /favicon.ico", func(w http.ResponseWriter, r *http.Request) {
			http.Redirect(w, r, "/favicon.svg", http.StatusMovedPermanently)
		})
		s.manejar("GET /", func(w http.ResponseWriter, r *http.Request) {
			ruta := strings.TrimPrefix(r.URL.Path, "/")
			if ruta != "" {
				if _, err := fs.Stat(s.web, ruta); err != nil {
					pagina404(w, s.web)
					return
				}
			}
			archivos.ServeHTTP(w, r)
		})
	}
}

// rutasConocidas sirve para distinguir "ruta inexistente" (404) de "método equivocado" (405).
var rutasConocidas = map[string]string{
	"/api/me": "GET", "/api/channels": "GET", "/api/messages": "GET, POST", "/api/dm": "POST",
	"/api/admin/messages": "DELETE", "/api/admin/metrics": "GET",
}

func (s *Servidor) noEncontrada(w http.ResponseWriter, r *http.Request) {
	if permitidos, ok := rutasConocidas[r.URL.Path]; ok {
		w.Header().Set("Allow", permitidos)
		jsonError(w, http.StatusMethodNotAllowed, fmt.Sprintf("Método %s no permitido en esta ruta. Use: %s.", r.Method, permitidos))
		return
	}
	jsonError(w, http.StatusNotFound, "La ruta solicitada no existe.")
}

func pagina404(w http.ResponseWriter, web fs.FS) {
	html, err := fs.ReadFile(web, "404.html")
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(http.StatusNotFound)
	if err != nil {
		w.Write([]byte("<!DOCTYPE html><html lang='es'><meta charset='utf-8'><title>Página no encontrada</title><p>Página no encontrada. <a href='/'>Volver a ChatCorp</a></p></html>"))
		return
	}
	w.Write(html)
}

// ServeHTTP aplica cabeceras de seguridad a todo.
func (s *Servidor) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	h := w.Header()
	h.Set("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
	h.Set("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("X-Frame-Options", "DENY")
	h.Set("Referrer-Policy", "no-referrer")
	h.Set("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
	s.mux.ServeHTTP(w, r)
}

// ----------------------------------------------------------------- middleware

type grabador struct {
	http.ResponseWriter
	estado int
}

func (g *grabador) WriteHeader(c int) { g.estado = c; g.ResponseWriter.WriteHeader(c) }
func (g *grabador) Write(b []byte) (int, error) {
	if g.estado == 0 {
		g.estado = http.StatusOK
	}
	return g.ResponseWriter.Write(b)
}

// manejar registra la ruta y mide su duración.
func (s *Servidor) manejar(patron string, h http.HandlerFunc) {
	etiqueta := patron
	s.mux.HandleFunc(patron, func(w http.ResponseWriter, r *http.Request) {
		inicio := time.Now()
		g := &grabador{ResponseWriter: w}
		r.Body = http.MaxBytesReader(w, r.Body, 16*1024)
		// conSesion guarda aquí al usuario autenticado: el contexto que crea no
		// vuelve hacia afuera, así que sin este puntero la métrica no sabría quién fue.
		quien := &domain.Usuario{}
		r = r.WithContext(context.WithValue(r.Context(), claveMetrica{}, quien))
		h(g, r)
		if s.metricas != nil && etiqueta != "GET /" {
			u := *quien
			if g.estado == 0 {
				g.estado = http.StatusOK
			}
			s.metricas.Anotar(metrics.Registro{Inicio: inicio, Metodo: r.Method, Ruta: etiqueta, Estado: g.estado,
				Duracion: time.Since(inicio), Usuario: u.Username, Sede: u.Sede, IPCliente: ipCliente(r)})
		}
	})
}

func ipCliente(r *http.Request) string {
	h, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return r.RemoteAddr
	}
	return h
}

func tokenDe(r *http.Request) string {
	a := r.Header.Get("Authorization")
	if len(a) > 7 && strings.EqualFold(a[:7], "bearer ") {
		return strings.TrimSpace(a[7:])
	}
	return ""
}

// conSesion exige un token válido emitido por FastAPI (RF-SW-03).
func (s *Servidor) conSesion(h http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		tok := tokenDe(r)
		if tok == "" {
			w.Header().Set("WWW-Authenticate", "Bearer")
			jsonError(w, http.StatusUnauthorized, "Inicie sesión para continuar.")
			return
		}
		u, err := s.auth.Autenticar(r.Context(), tok)
		if errors.Is(err, auth.ErrAuthNoDisponible) {
			log.Printf("auth no disponible: %v", err)
			jsonError(w, http.StatusServiceUnavailable, "El servicio de autenticación no responde. Intente en unos segundos.")
			return
		}
		if err != nil {
			w.Header().Set("WWW-Authenticate", "Bearer")
			jsonError(w, http.StatusUnauthorized, "Su sesión expiró o no es válida. Inicie sesión de nuevo.")
			return
		}
		if quien, ok := r.Context().Value(claveMetrica{}).(*domain.Usuario); ok {
			*quien = u
		}
		h(w, r.WithContext(context.WithValue(r.Context(), claveCtx{}, u)))
	}
}

// soloRol es el middleware RBAC del servicio Go.
func (s *Servidor) soloRol(rol string, h http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		u := usuario(r)
		if u.Rol != rol {
			s.auditar(u.Username, "ACCESO_DENEGADO", r.Method+" "+r.URL.Path)
			jsonError(w, http.StatusForbidden, "No tiene permisos para esta acción.")
			return
		}
		h(w, r)
	}
}

func usuario(r *http.Request) domain.Usuario {
	u, _ := r.Context().Value(claveCtx{}).(domain.Usuario)
	return u
}

func (s *Servidor) auditar(usuario, evento, detalle string) {
	linea := fmt.Sprintf("%s | %s | %s | %s\n", time.Now().UTC().Format(time.RFC3339), usuario, evento, detalle)
	log.Print("AUDITORIA " + strings.TrimSpace(linea))
	if s.auditW != nil {
		s.auditMu.Lock()
		s.auditW.WriteString(linea)
		s.auditMu.Unlock()
	}
}

// -------------------------------------------------------------------- helpers

func jsonOK(w http.ResponseWriter, estado int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(estado)
	json.NewEncoder(w).Encode(v)
}

func jsonError(w http.ResponseWriter, estado int, msg string) {
	jsonOK(w, estado, map[string]string{"detail": msg})
}

// ------------------------------------------------------------------- handlers

func (s *Servidor) health(w http.ResponseWriter, r *http.Request) {
	jsonOK(w, http.StatusOK, map[string]any{"estado": "ok", "servicio": "chat-go", "mensajes": s.store.Total(),
		"hora": time.Now().UTC().Format(time.RFC3339)})
}

func (s *Servidor) yo(w http.ResponseWriter, r *http.Request) {
	jsonOK(w, http.StatusOK, usuario(r))
}

type canalOut struct {
	ID       string `json:"id"`
	Nombre   string `json:"nombre"`
	Tipo     string `json:"tipo"`
	UltimoID int64  `json:"ultimo_id"`
}

func (s *Servidor) canales(w http.ResponseWriter, r *http.Request) {
	u := usuario(r)
	out := []canalOut{}
	for _, c := range domain.CanalesFijos {
		if c.PuedeLeer(u) {
			out = append(out, canalOut{c.ID, c.Nombre, c.TipoTx, s.store.UltimoID(c.ID)})
		}
	}
	for _, id := range s.store.CanalesPrivadosDe(u.Username) {
		c, _ := domain.ResolverCanal(id)
		out = append(out, canalOut{id, "@" + c.Contraparte(u.Username), "privado", s.store.UltimoID(id)})
	}
	jsonOK(w, http.StatusOK, out)
}

func (s *Servidor) canalAutorizado(w http.ResponseWriter, r *http.Request, id string) (domain.Canal, bool) {
	c, err := domain.ResolverCanal(id)
	if err != nil {
		jsonError(w, http.StatusBadRequest, "El canal no existe.")
		return c, false
	}
	u := usuario(r)
	if !c.PuedeLeer(u) {
		s.auditar(u.Username, "ACCESO_CANAL_DENEGADO", id)
		jsonError(w, http.StatusForbidden, "No tiene acceso a este canal.")
		return c, false
	}
	return c, true
}

func (s *Servidor) listar(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	id := q.Get("canal")
	if id == "" {
		id = "general"
	}
	if _, ok := s.canalAutorizado(w, r, id); !ok {
		return
	}
	desde, _ := strconv.ParseInt(q.Get("desde"), 10, 64)
	limite, err := strconv.Atoi(q.Get("limite"))
	if err != nil || limite <= 0 || limite > 500 {
		limite = 200
	}
	msgs, err := s.store.Listar(id, desde, limite)
	if err != nil {
		jsonError(w, http.StatusInternalServerError, "No se pudieron cargar los mensajes. Intente de nuevo.")
		return
	}
	jsonOK(w, http.StatusOK, msgs)
}

func (s *Servidor) enviar(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Canal string `json:"canal"`
		Texto string `json:"texto"`
	}
	if !decodificar(w, r, &in) {
		return
	}
	if in.Canal == "" {
		in.Canal = "general"
	}
	c, ok := s.canalAutorizado(w, r, in.Canal)
	if !ok {
		return
	}
	u := usuario(r)
	if c.Tipo == domain.CanalPrivado && !s.destinoValido(w, r, c.Contraparte(u.Username)) {
		return
	}
	if !s.limite.permitir(u.Username) {
		w.Header().Set("Retry-After", "10")
		jsonError(w, http.StatusTooManyRequests, "Está enviando mensajes muy rápido. Espere unos segundos.")
		return
	}
	m, err := domain.NuevoMensaje(in.Canal, u, in.Texto)
	if err != nil {
		jsonError(w, http.StatusUnprocessableEntity, err.Error())
		return
	}
	if err := s.store.Guardar(m); err != nil {
		log.Printf("guardar mensaje: %v", err)
		jsonError(w, http.StatusInternalServerError, "No se pudo guardar el mensaje. Intente de nuevo.")
		return
	}
	jsonOK(w, http.StatusCreated, m)
}

func (s *Servidor) abrirPrivado(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Con string `json:"con"`
	}
	if !decodificar(w, r, &in) {
		return
	}
	u := usuario(r)
	destino := strings.ToLower(strings.TrimSpace(in.Con))
	if destino == u.Username {
		jsonError(w, http.StatusUnprocessableEntity, "No puede abrir un chat privado consigo mismo.")
		return
	}
	id, err := domain.IDPrivado(u.Username, destino)
	if err != nil {
		jsonError(w, http.StatusUnprocessableEntity, "Escriba un nombre de usuario válido.")
		return
	}
	if !s.destinoValido(w, r, destino) {
		return
	}
	c, _ := domain.ResolverCanal(id)
	jsonOK(w, http.StatusOK, canalOut{id, "@" + c.Contraparte(u.Username), "privado", s.store.UltimoID(id)})
}

// destinoValido impide escribir a usuarios que no existen o están desactivados: si no,
// quien registre ese nombre más tarde leería los mensajes enviados antes.
func (s *Servidor) destinoValido(w http.ResponseWriter, r *http.Request, destino string) bool {
	if s.dir == nil {
		return true
	}
	existe, err := s.dir.Existe(r.Context(), destino)
	if errors.Is(err, auth.ErrAuthNoDisponible) {
		jsonError(w, http.StatusServiceUnavailable, "El servicio de autenticación no responde. Intente en unos segundos.")
		return false
	}
	if err != nil || !existe {
		jsonError(w, http.StatusNotFound, "Ese usuario no existe o su cuenta está desactivada.")
		return false
	}
	return true
}

// decodificar lee el JSON del cuerpo con mensajes de error claros.
func decodificar(w http.ResponseWriter, r *http.Request, destino any) bool {
	err := json.NewDecoder(r.Body).Decode(destino)
	var grande *http.MaxBytesError
	switch {
	case err == nil:
		return true
	case errors.As(err, &grande):
		jsonError(w, http.StatusRequestEntityTooLarge, "El mensaje es demasiado grande.")
	default:
		jsonError(w, http.StatusBadRequest, "La solicitud no tiene un formato válido.")
	}
	return false
}

func (s *Servidor) borrarCanal(w http.ResponseWriter, r *http.Request) {
	id := r.URL.Query().Get("canal")
	if id == "" {
		id = "general"
	}
	c, err := domain.ResolverCanal(id)
	if err != nil {
		jsonError(w, http.StatusBadRequest, "El canal no existe.")
		return
	}
	u := usuario(r)
	// Ni el administrador puede borrar conversaciones privadas ajenas.
	if c.Tipo == domain.CanalPrivado {
		s.auditar(u.Username, "ACCESO_DENEGADO", "borrar canal privado "+id)
		jsonError(w, http.StatusForbidden, "La administración no puede borrar conversaciones privadas.")
		return
	}
	n, err := s.store.BorrarCanal(id)
	if err != nil {
		jsonError(w, http.StatusInternalServerError, "No se pudo borrar el historial. Intente de nuevo.")
		return
	}
	s.auditar(u.Username, "ADMIN_BORRADO_CANAL", fmt.Sprintf("%s (%d mensajes)", id, n))
	jsonOK(w, http.StatusOK, map[string]any{"borrados": n, "canal": id, "por": u.Username})
}

func (s *Servidor) verMetricas(w http.ResponseWriter, r *http.Request) {
	res := map[string]any{"mensajes_almacenados": s.store.Total()}
	if s.metricas != nil {
		for k, v := range s.metricas.Resumen() {
			res[k] = v
		}
	}
	jsonOK(w, http.StatusOK, res)
}

// renovar reenvía la renovación de sesión a FastAPI y olvida el token anterior en la caché.
func (s *Servidor) renovar(w http.ResponseWriter, r *http.Request) {
	if s.olvidar != nil {
		s.olvidar(tokenDe(r))
	}
	s.proxyAuth.ServeHTTP(w, r)
}

func (s *Servidor) logout(w http.ResponseWriter, r *http.Request) {
	if s.olvidar != nil {
		s.olvidar(tokenDe(r))
	}
	s.proxyAuth.ServeHTTP(w, r)
}
