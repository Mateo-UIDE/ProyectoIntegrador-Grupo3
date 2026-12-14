package auth

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

const secreto = "0123456789abcdef0123456789abcdef"

func firmar(t *testing.T, alg string, claims map[string]any, clave string) string {
	t.Helper()
	cab, _ := json.Marshal(map[string]string{"alg": alg, "typ": "JWT"})
	cue, _ := json.Marshal(claims)
	b64 := base64.RawURLEncoding.EncodeToString
	base := b64(cab) + "." + b64(cue)
	if alg == "none" {
		return base + "."
	}
	mac := hmac.New(sha256.New, []byte(clave))
	mac.Write([]byte(base))
	return base + "." + b64(mac.Sum(nil))
}

func claimsOK() map[string]any {
	return map[string]any{"sub": "ana.perez", "rol": "estandar", "sede": "matriz", "iss": "auth-service",
		"exp": time.Now().Add(time.Minute).Unix(), "jti": "abc"}
}

func TestValidarJWT(t *testing.T) {
	v := NuevoValidadorJWT(secreto, "auth-service")
	if _, err := v.Validar(firmar(t, "HS256", claimsOK(), secreto)); err != nil {
		t.Fatalf("token válido rechazado: %v", err)
	}
	expirado := claimsOK()
	expirado["exp"] = time.Now().Add(-time.Second).Unix()
	otroEmisor := claimsOK()
	otroEmisor["iss"] = "atacante"
	alterado := claimsOK()
	alterado["rol"] = "admin"
	// token con el rol cambiado a admin y una firma que no corresponde
	cue, _ := json.Marshal(alterado)
	malos := map[string]string{
		"expirado":     firmar(t, "HS256", expirado, secreto),
		"otro emisor":  firmar(t, "HS256", otroEmisor, secreto),
		"otra clave":   firmar(t, "HS256", claimsOK(), "clave-del-atacante-0123456789abcd"),
		"alg none":     firmar(t, "none", alterado, ""),
		"basura":       "a.b.c",
		"sin partes":   "token",
		"rol alterado": base64.RawURLEncoding.EncodeToString([]byte(`{"alg":"HS256"}`)) + "." + base64.RawURLEncoding.EncodeToString(cue) + "." + "AAAA",
	}
	for nombre, tok := range malos {
		if _, err := v.Validar(tok); !errors.Is(err, ErrTokenInvalido) {
			t.Errorf("%s: debió rechazarse, err=%v", nombre, err)
		}
	}
}

func TestIntrospeccionYCache(t *testing.T) {
	var llamadas int32
	activo := true
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&llamadas, 1)
		if r.Header.Get("X-Service-Key") != "k" {
			w.WriteHeader(401)
			return
		}
		json.NewEncoder(w).Encode(map[string]any{"active": activo, "sub": "ana.perez", "rol": "admin", "sede": "matriz"})
	}))
	defer srv.Close()

	a := NuevoConIntrospeccion(NuevoValidadorJWT(secreto, "auth-service"), srv.URL, "k", srv.Client(), time.Minute)
	tok := firmar(t, "HS256", claimsOK(), secreto)
	u, err := a.Autenticar(context.Background(), tok)
	if err != nil || u.Rol != "admin" { // el rol vigente viene de FastAPI, no del token
		t.Fatalf("u=%+v err=%v", u, err)
	}
	a.Autenticar(context.Background(), tok)
	if llamadas != 1 {
		t.Fatalf("la caché no funcionó: %d llamadas", llamadas)
	}
	activo = false
	a.Olvidar(tok)
	if _, err := a.Autenticar(context.Background(), tok); !errors.Is(err, ErrSesionCerrada) {
		t.Fatalf("sesión revocada aceptada: %v", err)
	}
}

func TestFallaCerradaSiAuthCae(t *testing.T) {
	srv := httptest.NewServer(http.NotFoundHandler())
	url := srv.URL
	srv.Close() // servicio caído
	a := NuevoConIntrospeccion(NuevoValidadorJWT(secreto, "auth-service"), url, "k", http.DefaultClient, time.Minute)
	_, err := a.Autenticar(context.Background(), firmar(t, "HS256", claimsOK(), secreto))
	if !errors.Is(err, ErrAuthNoDisponible) {
		t.Fatalf("esperado ErrAuthNoDisponible, obtenido %v", err)
	}
}

func TestExisteConsultaFastAPIYCacheaSoloPositivos(t *testing.T) {
	var llamadas int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(&llamadas, 1)
		if r.Header.Get("X-Service-Key") != "k" {
			w.WriteHeader(401)
			return
		}
		existe := r.URL.Path == "/internal/usuarios/luis.mora"
		json.NewEncoder(w).Encode(map[string]any{"existe": existe, "activo": existe})
	}))
	defer srv.Close()
	a := NuevoConIntrospeccion(NuevoValidadorJWT(secreto, "auth-service"), srv.URL+"/auth/introspect", "k", srv.Client(), time.Minute)
	for i := 0; i < 3; i++ {
		if ok, err := a.Existe(context.Background(), "luis.mora"); !ok || err != nil {
			t.Fatalf("luis.mora: %v %v", ok, err)
		}
	}
	if ok, _ := a.Existe(context.Background(), "fantasma.x"); ok {
		t.Fatal("fantasma.x no existe")
	}
	a.Existe(context.Background(), "fantasma.x")
	if llamadas != 3 { // 1 para luis (luego caché) + 2 para fantasma (sin caché negativa)
		t.Fatalf("llamadas = %d", llamadas)
	}
}
