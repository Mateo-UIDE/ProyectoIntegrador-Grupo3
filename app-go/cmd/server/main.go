// Servidor del chat empresarial ChatCorp.
//
// Atiende HTTPS (por defecto :9443) y un puerto HTTP (:9080) que solo redirige
// con 308 a HTTPS. Valida cada sesión contra el servicio de autenticación FastAPI.
package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"chatcorp/internal/auth"
	"chatcorp/internal/config"
	"chatcorp/internal/httpapi"
	"chatcorp/internal/metrics"
	"chatcorp/internal/storage"
	"chatcorp/web"
)

func main() {
	if err := ejecutar(); err != nil {
		log.Fatalf("error: %v", err)
	}
}

func ejecutar() error {
	cfg, err := config.Cargar()
	if err != nil {
		return err
	}

	// Cliente HTTPS hacia FastAPI que confía solo en la CA del laboratorio.
	tlsAuth := &tls.Config{MinVersion: tls.VersionTLS12}
	if pem, err := os.ReadFile(cfg.AuthCA); err == nil {
		pool := x509.NewCertPool()
		if !pool.AppendCertsFromPEM(pem) {
			return errors.New("AUTH_CA no contiene certificados válidos")
		}
		tlsAuth.RootCAs = pool
	} else {
		log.Printf("aviso: no se pudo leer AUTH_CA (%v); se usarán las CA del sistema", err)
	}
	transporte := &http.Transport{TLSClientConfig: tlsAuth, MaxIdleConnsPerHost: 32, IdleConnTimeout: 90 * time.Second}
	clienteAuth := &http.Client{Transport: transporte, Timeout: 5 * time.Second}

	validador := auth.NuevoValidadorJWT(cfg.JWTSecret, cfg.JWTIssuer)
	autenticador := auth.NuevoConIntrospeccion(validador, cfg.AuthURL+"/auth/introspect", cfg.ServiceKey, clienteAuth, cfg.CacheSesion)

	store, err := storage.NuevoArchivo(cfg.ArchivoDatos, cfg.ClaveMensajes)
	if err != nil {
		return err
	}
	defer store.Cerrar()

	rec, err := metrics.NuevoRecolector(cfg.ArchivoMetricas)
	if err != nil {
		return err
	}
	defer rec.Cerrar()

	srv, err := httpapi.Nuevo(httpapi.Opciones{
		Auth: autenticador, Store: store, Metricas: rec,
		AuthURL: cfg.AuthURL, AuthTransport: transporte,
		Web: web.FS(), ArchivoAudit: cfg.ArchivoAuditoria, MaxMensajes: cfg.MaxMensajes,
	})
	if err != nil {
		return err
	}

	https := &http.Server{
		Addr:              cfg.Direccion,
		Handler:           srv,
		TLSConfig:         &tls.Config{MinVersion: tls.VersionTLS12},
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       120 * time.Second,
	}
	redir := &http.Server{
		Addr:              cfg.DireccionHTTP,
		ReadHeaderTimeout: 5 * time.Second,
		Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			http.Redirect(w, r, "https://"+cfg.HostPublico+":"+cfg.PuertoHTTPS+r.URL.RequestURI(), http.StatusPermanentRedirect)
		}),
	}

	errs := make(chan error, 2)
	go func() { errs <- https.ListenAndServeTLS(cfg.TLSCert, cfg.TLSKey) }()
	go func() { errs <- redir.ListenAndServe() }()
	log.Printf("ChatCorp escuchando en https://%s%s (HTTP %s -> 308) | auth: %s | %d mensajes cargados",
		cfg.HostPublico, cfg.Direccion, cfg.DireccionHTTP, cfg.AuthURL, store.Total())

	// Apagado ordenado con Ctrl+C o SIGTERM.
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	select {
	case err := <-errs:
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
	case <-sig:
		log.Print("apagando…")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	redir.Shutdown(ctx)
	return https.Shutdown(ctx)
}
