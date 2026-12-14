// Package config lee la configuración del servidor desde variables de entorno.
package config

import (
	"encoding/hex"
	"errors"
	"os"
	"strconv"
	"time"
)

// Config del servidor de chat.
type Config struct {
	Direccion        string // ":9443"
	DireccionHTTP    string // ":9080" (solo redirige a HTTPS)
	HostPublico      string // nombre/IP usado en la redirección
	PuertoHTTPS      string
	TLSCert          string
	TLSKey           string
	AuthURL          string // https://10.10.0.195:8443
	AuthCA           string // CA para verificar el certificado de FastAPI
	JWTSecret        string
	JWTIssuer        string
	ServiceKey       string
	CacheSesion      time.Duration
	ArchivoDatos     string
	ClaveMensajes    []byte
	ArchivoMetricas  string
	ArchivoAuditoria string
	MaxMensajes      int // mensajes por usuario cada 10 s (antiflood)
}

func env(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

// Cargar construye la configuración y valida lo obligatorio.
func Cargar() (*Config, error) {
	ttl, err := strconv.Atoi(env("SESSION_CACHE_SECONDS", "10"))
	if err != nil {
		return nil, errors.New("SESSION_CACHE_SECONDS debe ser un número")
	}
	maxMsg, err := strconv.Atoi(env("CHAT_MAX_MENSAJES", "10"))
	if err != nil || maxMsg < 1 {
		return nil, errors.New("CHAT_MAX_MENSAJES debe ser un número mayor que 0")
	}
	c := &Config{
		MaxMensajes:      maxMsg,
		Direccion:        env("CHAT_ADDR", ":9443"),
		DireccionHTTP:    env("CHAT_HTTP_ADDR", ":9080"),
		HostPublico:      env("CHAT_PUBLIC_HOST", "localhost"),
		PuertoHTTPS:      env("CHAT_PUBLIC_PORT", "9443"),
		TLSCert:          env("TLS_CERT", "../certs/server.crt"),
		TLSKey:           env("TLS_KEY", "../certs/server.key"),
		AuthURL:          env("AUTH_URL", "https://localhost:8443"),
		AuthCA:           env("AUTH_CA", "../certs/ca.crt"),
		JWTSecret:        os.Getenv("JWT_SECRET"),
		JWTIssuer:        env("JWT_ISSUER", "auth-service"),
		ServiceKey:       os.Getenv("SERVICE_API_KEY"),
		CacheSesion:      time.Duration(ttl) * time.Second,
		ArchivoDatos:     env("CHAT_DATA", "data/mensajes.jsonl"),
		ArchivoMetricas:  env("CHAT_METRICS", "data/metricas_servidor.csv"),
		ArchivoAuditoria: env("CHAT_AUDIT", "data/auditoria_chat.log"),
	}
	if len(c.JWTSecret) < 32 {
		return nil, errors.New("JWT_SECRET es obligatorio (mínimo 32 caracteres) y debe ser igual al de FastAPI")
	}
	if c.ServiceKey == "" {
		return nil, errors.New("SERVICE_API_KEY es obligatorio")
	}
	clave, err := hex.DecodeString(os.Getenv("MSG_KEY"))
	if err != nil || len(clave) != 32 {
		return nil, errors.New("MSG_KEY es obligatorio: 64 caracteres hexadecimales (AES-256)")
	}
	c.ClaveMensajes = clave
	return c, nil
}
