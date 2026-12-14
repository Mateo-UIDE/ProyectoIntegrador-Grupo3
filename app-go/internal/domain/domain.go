// Package domain contiene las entidades del chat y sus reglas de negocio,
// independientes de la red y del almacenamiento.
package domain

import (
	"errors"
	"fmt"
	"html"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

// MaxTexto es la longitud máxima de un mensaje (control C-07) y MaxLineas el
// número máximo de líneas (evita mensajes que "empujan" la conversación con saltos).
const (
	MaxTexto  = 1000
	MaxLineas = 40
)

// Roles reconocidos.
const (
	RolEstandar = "estandar"
	RolAdmin    = "admin"
)

var (
	ErrTextoVacio    = errors.New("El mensaje está vacío. Escriba algo antes de enviarlo.")
	ErrTextoLargo    = fmt.Errorf("El mensaje supera los %d caracteres. Divídalo en varios mensajes.", MaxTexto)
	ErrMuchasLineas  = fmt.Errorf("El mensaje tiene más de %d líneas. Divídalo en varios mensajes.", MaxLineas)
	ErrCanalInvalido = errors.New("El canal no existe.")
	ErrUsuario       = errors.New("Nombre de usuario no válido.")
	ErrSinAcceso     = errors.New("No tiene acceso a este canal.")
)

var usernameRE = regexp.MustCompile(`^[a-z][a-z0-9._-]{2,31}$`)

// Usuario es la identidad autenticada que el servicio de autenticación certifica.
type Usuario struct {
	Username string `json:"username"`
	Rol      string `json:"rol"`
	Sede     string `json:"sede"`
}

// EsAdmin indica si el usuario tiene rol de administrador.
func (u Usuario) EsAdmin() bool { return u.Rol == RolAdmin }

// Mensaje es un mensaje de chat ya validado.
type Mensaje struct {
	ID     int64     `json:"id"`
	Canal  string    `json:"canal"`
	Autor  string    `json:"autor"`
	Sede   string    `json:"sede"`
	Texto  string    `json:"texto"`
	Creado time.Time `json:"creado"`
}

// Limpiar quita lo que el usuario no ve pero que puede engañar o molestar:
//   - caracteres de control (campana, secuencias de escape de terminal), salvo salto de línea y tabulador
//   - controles de dirección bidireccional (U+202A–202E, U+2066–2069), usados para disfrazar
//     nombres de archivo: "factura\u202Efdp.exe" se ve como "facturaexe.pdf"
//   - espacios de ancho cero (U+200B, U+200C, U+200E, U+200F, U+2060, U+FEFF); se conserva U+200D,
//     que une emojis compuestos (familias, banderas)
//
// Además normaliza los saltos de línea y deja como máximo una línea en blanco seguida.
func Limpiar(texto string) string {
	texto = strings.ReplaceAll(texto, "\r\n", "\n")
	texto = strings.ReplaceAll(texto, "\r", "\n")
	var b strings.Builder
	for _, r := range texto {
		switch {
		case r == '\n' || r == '\t':
			b.WriteRune(r)
		case unicode.IsControl(r):
		case r >= 0x202A && r <= 0x202E, r >= 0x2066 && r <= 0x2069:
		case r == 0x200B, r == 0x200C, r == 0x200E, r == 0x200F, r == 0x2060, r == 0xFEFF:
		default:
			b.WriteRune(r)
		}
	}
	lineas := strings.Split(b.String(), "\n")
	out := make([]string, 0, len(lineas))
	vacias := 0
	for _, l := range lineas {
		l = strings.TrimRight(l, " \t")
		if l == "" {
			vacias++
			if vacias > 1 {
				continue
			}
		} else {
			vacias = 0
		}
		out = append(out, l)
	}
	return strings.TrimSpace(strings.Join(out, "\n"))
}

// NuevoMensaje valida y neutraliza el texto antes de crear el mensaje.
// El texto se escapa (html.EscapeString) para que nunca pueda ejecutarse como código.
func NuevoMensaje(canal string, autor Usuario, texto string) (*Mensaje, error) {
	if !utf8.ValidString(texto) {
		return nil, ErrTextoVacio
	}
	texto = Limpiar(texto)
	if texto == "" {
		return nil, ErrTextoVacio
	}
	if utf8.RuneCountInString(texto) > MaxTexto {
		return nil, ErrTextoLargo
	}
	if strings.Count(texto, "\n")+1 > MaxLineas {
		return nil, ErrMuchasLineas
	}
	return &Mensaje{
		Canal:  canal,
		Autor:  autor.Username,
		Sede:   autor.Sede,
		Texto:  html.EscapeString(texto),
		Creado: time.Now().UTC(),
	}, nil
}

// Tipo de canal.
type TipoCanal int

const (
	CanalPublico TipoCanal = iota // visible para todos los usuarios autenticados
	CanalSede                     // visible solo para el personal de una sede (y admin)
	CanalPrivado                  // conversación 1 a 1: solo los dos participantes
)

// Canal describe un canal y decide quién puede leerlo y escribir en él.
type Canal struct {
	ID       string    `json:"id"`
	Nombre   string    `json:"nombre"`
	Tipo     TipoCanal `json:"-"`
	TipoTx   string    `json:"tipo"`
	sede     string
	miembros [2]string
}

// CanalesFijos son los canales que existen siempre.
var CanalesFijos = []Canal{
	{ID: "general", Nombre: "#general", Tipo: CanalPublico, TipoTx: "publico"},
	{ID: "sede-matriz", Nombre: "#sede-matriz", Tipo: CanalSede, TipoTx: "sede", sede: "matriz"},
	{ID: "sede-sucursal", Nombre: "#sede-sucursal", Tipo: CanalSede, TipoTx: "sede", sede: "sucursal"},
}

// IDPrivado devuelve el identificador canónico de la conversación entre dos usuarios.
func IDPrivado(a, b string) (string, error) {
	if !usernameRE.MatchString(a) || !usernameRE.MatchString(b) || a == b {
		return "", ErrUsuario
	}
	p := []string{a, b}
	sort.Strings(p)
	return "dm:" + p[0] + ":" + p[1], nil
}

// ResolverCanal interpreta un identificador de canal.
func ResolverCanal(id string) (Canal, error) {
	for _, c := range CanalesFijos {
		if c.ID == id {
			return c, nil
		}
	}
	if strings.HasPrefix(id, "dm:") {
		partes := strings.Split(strings.TrimPrefix(id, "dm:"), ":")
		if len(partes) == 2 {
			canon, err := IDPrivado(partes[0], partes[1])
			if err == nil && canon == id {
				return Canal{ID: id, Nombre: "@" + partes[0] + " / @" + partes[1], Tipo: CanalPrivado,
					TipoTx: "privado", miembros: [2]string{partes[0], partes[1]}}, nil
			}
		}
	}
	return Canal{}, ErrCanalInvalido
}

// PuedeLeer aplica la política de autorización por canal:
//   - público: cualquier usuario autenticado
//   - sede: personal de esa sede y administradores
//   - privado: solo los dos participantes (ni siquiera el administrador:
//     protege la confidencialidad de las conversaciones privadas)
func (c Canal) PuedeLeer(u Usuario) bool {
	switch c.Tipo {
	case CanalPublico:
		return true
	case CanalSede:
		return u.Sede == c.sede || u.EsAdmin()
	case CanalPrivado:
		return u.Username == c.miembros[0] || u.Username == c.miembros[1]
	}
	return false
}

// PuedeEscribir: en esta versión coincide con PuedeLeer.
func (c Canal) PuedeEscribir(u Usuario) bool { return c.PuedeLeer(u) }

// Contraparte devuelve el otro participante de un canal privado.
func (c Canal) Contraparte(yo string) string {
	if c.miembros[0] == yo {
		return c.miembros[1]
	}
	return c.miembros[0]
}
