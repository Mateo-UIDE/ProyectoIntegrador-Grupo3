package domain

import (
	"strings"
	"testing"
)

var (
	ana   = Usuario{Username: "ana.perez", Rol: RolEstandar, Sede: "matriz"}
	luis  = Usuario{Username: "luis.mora", Rol: RolEstandar, Sede: "sucursal"}
	eva   = Usuario{Username: "eva.ruiz", Rol: RolEstandar, Sede: "matriz"}
	admin = Usuario{Username: "admin.ti", Rol: RolAdmin, Sede: "matriz"}
)

func TestNuevoMensajeValida(t *testing.T) {
	casos := []struct {
		nombre string
		texto  string
		err    error
	}{
		{"normal", "Hola equipo", nil},
		{"vacio", "   ", ErrTextoVacio},
		{"limite exacto", strings.Repeat("a", MaxTexto), nil},
		{"demasiado largo", strings.Repeat("a", MaxTexto+1), ErrTextoLargo},
		{"acentos cuentan como 1", strings.Repeat("ñ", MaxTexto), nil},
	}
	for _, c := range casos {
		t.Run(c.nombre, func(t *testing.T) {
			_, err := NuevoMensaje("general", ana, c.texto)
			if err != c.err {
				t.Fatalf("esperado %v, obtenido %v", c.err, err)
			}
		})
	}
}

func TestNuevoMensajeEscapaHTML(t *testing.T) {
	m, err := NuevoMensaje("general", ana, `<script>alert("x")</script>`)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(m.Texto, "<script>") || !strings.Contains(m.Texto, "&lt;script&gt;") {
		t.Fatalf("el texto no se neutralizó: %q", m.Texto)
	}
}

func TestIDPrivadoCanonico(t *testing.T) {
	a, _ := IDPrivado("luis.mora", "ana.perez")
	b, _ := IDPrivado("ana.perez", "luis.mora")
	if a != b || a != "dm:ana.perez:luis.mora" {
		t.Fatalf("ids distintos: %s %s", a, b)
	}
	if _, err := IDPrivado("ana.perez", "ana.perez"); err == nil {
		t.Fatal("no debe permitir chat consigo mismo")
	}
	if _, err := IDPrivado("ana.perez", "<b>"); err == nil {
		t.Fatal("debe rechazar usuarios inválidos")
	}
}

func TestResolverCanalRechazaNoCanonicos(t *testing.T) {
	for _, id := range []string{"", "otro", "dm:luis.mora:ana.perez", "dm:ana.perez", "dm:a:b:c"} {
		if _, err := ResolverCanal(id); err == nil {
			t.Errorf("%q debería ser inválido", id)
		}
	}
}

func TestPoliticaDeAcceso(t *testing.T) {
	general, _ := ResolverCanal("general")
	matriz, _ := ResolverCanal("sede-matriz")
	priv, _ := ResolverCanal("dm:ana.perez:luis.mora")
	casos := []struct {
		canal Canal
		u     Usuario
		ok    bool
	}{
		{general, luis, true},
		{matriz, ana, true},
		{matriz, luis, false}, // otra sede
		{matriz, admin, true},
		{priv, ana, true},
		{priv, luis, true},
		{priv, eva, false},   // tercero
		{priv, admin, false}, // ni el admin lee privados
	}
	for _, c := range casos {
		if got := c.canal.PuedeLeer(c.u); got != c.ok {
			t.Errorf("%s / %s: esperado %v, obtenido %v", c.canal.ID, c.u.Username, c.ok, got)
		}
	}
}

func TestLimpiarQuitaLoInvisible(t *testing.T) {
	casos := map[string]string{
		"hola\u0007\u001b[31mrojo": "hola[31mrojo",   // campana y escape de terminal
		"factura‮fdp.exe":          "facturafdp.exe", // inversión de dirección (disfraza extensiones)
		"​​":                       "",               // solo espacios de ancho cero
		"a\r\nb":                   "a\nb",           // saltos de Windows
		"a\n\n\n\n\nb":             "a\n\nb",         // como máximo una línea en blanco
		"familia 👨‍👩‍👧":            "familia 👨‍👩‍👧",  // ZWJ de emojis se conserva
		"  texto con espacios   ":  "texto con espacios",
	}
	for entrada, esperado := range casos {
		if got := Limpiar(entrada); got != esperado {
			t.Errorf("Limpiar(%q) = %q, esperado %q", entrada, got, esperado)
		}
	}
}

func TestMensajeInvisibleOMuchasLineas(t *testing.T) {
	if _, err := NuevoMensaje("general", ana, "​​\n\n"); err != ErrTextoVacio {
		t.Fatalf("mensaje invisible aceptado: %v", err)
	}
	if _, err := NuevoMensaje("general", ana, strings.Repeat("línea\n", MaxLineas+1)); err != ErrMuchasLineas {
		t.Fatalf("demasiadas líneas aceptadas: %v", err)
	}
}
