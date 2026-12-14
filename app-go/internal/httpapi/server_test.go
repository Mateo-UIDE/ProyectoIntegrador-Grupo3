package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"net/http/httptest"
	"os"
	"strings"
	"testing"

	"chatcorp/internal/auth"
	"chatcorp/internal/domain"
	"chatcorp/internal/metrics"
	"chatcorp/internal/storage"
)

// authFalso asocia tokens fijos a usuarios (sustituye a FastAPI en las pruebas).
type authFalso map[string]domain.Usuario

func (a authFalso) Autenticar(_ context.Context, tok string) (domain.Usuario, error) {
	if tok == "caido" {
		return domain.Usuario{}, auth.ErrAuthNoDisponible
	}
	if u, ok := a[tok]; ok {
		return u, nil
	}
	return domain.Usuario{}, errors.New("inválido")
}

// dirFalso: usuarios que "existen" en FastAPI.
type dirFalso map[string]bool

func (d dirFalso) Existe(_ context.Context, u string) (bool, error) { return d[u], nil }

func nuevoServidor(t *testing.T) *Servidor {
	rec, _ := metrics.NuevoRecolector("")
	s, err := Nuevo(Opciones{Store: storage.NuevaMemoria(), Metricas: rec, MaxMensajes: 5,
		Directorio: dirFalso{"ana.perez": true, "luis.mora": true, "eva.ruiz": true, "admin.ti": true},
		Auth: authFalso{
			"t-ana":   {Username: "ana.perez", Rol: "estandar", Sede: "matriz"},
			"t-luis":  {Username: "luis.mora", Rol: "estandar", Sede: "sucursal"},
			"t-eva":   {Username: "eva.ruiz", Rol: "estandar", Sede: "matriz"},
			"t-admin": {Username: "admin.ti", Rol: "admin", Sede: "matriz"},
		}})
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func pedir(s *Servidor, metodo, ruta, token, cuerpo string) *httptest.ResponseRecorder {
	r := httptest.NewRequest(metodo, ruta, strings.NewReader(cuerpo))
	if token != "" {
		r.Header.Set("Authorization", "Bearer "+token)
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, r)
	return w
}

func TestSinTokenEs401(t *testing.T) {
	s := nuevoServidor(t)
	if w := pedir(s, "GET", "/api/messages", "", ""); w.Code != 401 {
		t.Fatalf("código %d", w.Code)
	}
	if w := pedir(s, "GET", "/api/messages", "falso", ""); w.Code != 401 {
		t.Fatalf("código %d", w.Code)
	}
}

func TestAuthCaidoEs503(t *testing.T) {
	if w := pedir(nuevoServidor(t), "GET", "/api/messages", "caido", ""); w.Code != 503 {
		t.Fatalf("código %d", w.Code)
	}
}

func TestEnviarYLeer(t *testing.T) {
	s := nuevoServidor(t)
	w := pedir(s, "POST", "/api/messages", "t-ana", `{"canal":"general","texto":"<b>hola</b>"}`)
	if w.Code != 201 {
		t.Fatalf("enviar: %d %s", w.Code, w.Body)
	}
	w = pedir(s, "GET", "/api/messages?canal=general", "t-luis", "")
	var ms []domain.Mensaje
	json.Unmarshal(w.Body.Bytes(), &ms)
	if len(ms) != 1 || ms[0].Texto != "&lt;b&gt;hola&lt;/b&gt;" {
		t.Fatalf("leer: %s", w.Body)
	}
	if w := pedir(s, "POST", "/api/messages", "t-ana", `{"texto":"`+strings.Repeat("a", 1001)+`"}`); w.Code != 422 {
		t.Fatalf("1001 caracteres: %d", w.Code)
	}
}

func TestPrivadosSoloParticipantes(t *testing.T) {
	s := nuevoServidor(t)
	canal := "dm:ana.perez:luis.mora"
	if w := pedir(s, "POST", "/api/messages", "t-ana", `{"canal":"`+canal+`","texto":"secreto"}`); w.Code != 201 {
		t.Fatalf("ana: %d", w.Code)
	}
	if w := pedir(s, "GET", "/api/messages?canal="+canal, "t-luis", ""); w.Code != 200 {
		t.Fatalf("luis: %d", w.Code)
	}
	for _, tok := range []string{"t-eva", "t-admin"} {
		if w := pedir(s, "GET", "/api/messages?canal="+canal, tok, ""); w.Code != 403 {
			t.Fatalf("%s pudo leer el privado: %d", tok, w.Code)
		}
	}
	if w := pedir(s, "DELETE", "/api/admin/messages?canal="+canal, "t-admin", ""); w.Code != 403 {
		t.Fatalf("admin borró un privado: %d", w.Code)
	}
}

func TestCanalDeSede(t *testing.T) {
	s := nuevoServidor(t)
	if w := pedir(s, "GET", "/api/messages?canal=sede-matriz", "t-luis", ""); w.Code != 403 {
		t.Fatalf("sucursal leyó matriz: %d", w.Code)
	}
	if w := pedir(s, "GET", "/api/messages?canal=sede-matriz", "t-ana", ""); w.Code != 200 {
		t.Fatalf("matriz no pudo leer: %d", w.Code)
	}
}

func TestRBACAdmin(t *testing.T) {
	s := nuevoServidor(t)
	pedir(s, "POST", "/api/messages", "t-ana", `{"texto":"uno"}`)
	if w := pedir(s, "DELETE", "/api/admin/messages?canal=general", "t-ana", ""); w.Code != 403 {
		t.Fatalf("estándar borró: %d", w.Code)
	}
	if w := pedir(s, "GET", "/api/admin/metrics", "t-ana", ""); w.Code != 403 {
		t.Fatalf("estándar vio métricas: %d", w.Code)
	}
	w := pedir(s, "DELETE", "/api/admin/messages?canal=general", "t-admin", "")
	if w.Code != 200 || !strings.Contains(w.Body.String(), `"borrados":1`) {
		t.Fatalf("admin: %d %s", w.Code, w.Body)
	}
}

func TestCabecerasDeSeguridad(t *testing.T) {
	w := pedir(nuevoServidor(t), "GET", "/health", "", "")
	for _, h := range []string{"Content-Security-Policy", "Strict-Transport-Security", "X-Content-Type-Options", "X-Frame-Options"} {
		if w.Header().Get(h) == "" {
			t.Errorf("falta %s", h)
		}
	}
}

func TestPrivadoConUsuarioInexistente(t *testing.T) {
	s := nuevoServidor(t)
	if w := pedir(s, "POST", "/api/dm", "t-ana", `{"con":"fantasma.x"}`); w.Code != 404 {
		t.Fatalf("abrir chat con inexistente: %d", w.Code)
	}
	if w := pedir(s, "POST", "/api/messages", "t-ana", `{"canal":"dm:ana.perez:fantasma.x","texto":"hola"}`); w.Code != 404 {
		t.Fatalf("enviar a inexistente: %d", w.Code)
	}
	if w := pedir(s, "POST", "/api/dm", "t-ana", `{"con":"ana.perez"}`); w.Code != 422 || !strings.Contains(w.Body.String(), "consigo mismo") {
		t.Fatalf("chat consigo mismo: %d %s", w.Code, w.Body)
	}
}

func TestLimiteDeMensajes(t *testing.T) {
	s := nuevoServidor(t)
	for i := 0; i < 5; i++ {
		if w := pedir(s, "POST", "/api/messages", "t-ana", `{"texto":"hola"}`); w.Code != 201 {
			t.Fatalf("mensaje %d: %d", i, w.Code)
		}
	}
	w := pedir(s, "POST", "/api/messages", "t-ana", `{"texto":"spam"}`)
	if w.Code != 429 || w.Header().Get("Retry-After") == "" {
		t.Fatalf("sin límite: %d", w.Code)
	}
	if w := pedir(s, "POST", "/api/messages", "t-luis", `{"texto":"otro usuario"}`); w.Code != 201 {
		t.Fatalf("el límite afectó a otro usuario: %d", w.Code)
	}
}

func TestErroresJSONEnEspanol(t *testing.T) {
	s := nuevoServidor(t)
	w := pedir(s, "GET", "/api/no-existe", "t-ana", "")
	if w.Code != 404 || !strings.Contains(w.Body.String(), "no existe") || !strings.HasPrefix(w.Header().Get("Content-Type"), "application/json") {
		t.Fatalf("404: %d %s", w.Code, w.Body)
	}
	if w := pedir(s, "PUT", "/api/messages", "t-ana", ""); w.Code != 405 || w.Header().Get("Allow") == "" {
		t.Fatalf("405: %d", w.Code)
	}
	if w := pedir(s, "POST", "/api/messages", "t-ana", `{"texto":`); w.Code != 400 || !strings.Contains(w.Body.String(), "formato") {
		t.Fatalf("JSON roto: %d %s", w.Code, w.Body)
	}
}

func TestCanalesIncluyenUltimoID(t *testing.T) {
	s := nuevoServidor(t)
	pedir(s, "POST", "/api/messages", "t-ana", `{"texto":"uno"}`)
	w := pedir(s, "GET", "/api/channels", "t-luis", "")
	if !strings.Contains(w.Body.String(), `"id":"general","nombre":"#general","tipo":"publico","ultimo_id":1`) {
		t.Fatalf("canales: %s", w.Body)
	}
}

func TestMetricasRegistranUsuarioYSede(t *testing.T) {
	ruta := t.TempDir() + "/m.csv"
	rec, _ := metrics.NuevoRecolector(ruta)
	s, _ := Nuevo(Opciones{Store: storage.NuevaMemoria(), Metricas: rec,
		Auth: authFalso{"t-luis": {Username: "luis.mora", Rol: "estandar", Sede: "sucursal"}}})
	pedir(s, "GET", "/api/messages", "t-luis", "")
	rec.Cerrar()
	datos, _ := os.ReadFile(ruta)
	if !strings.Contains(string(datos), ",luis.mora,sucursal,") {
		t.Fatalf("la métrica no registró usuario y sede:\n%s", datos)
	}
}
