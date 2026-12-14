// Cliente de consola de ChatCorp.
//
// Modo interactivo:
//
//	client -server https://10.10.0.194:9443 -ca ../certs/ca.crt -u ana.perez
//
// Modo medición (genera el CSV para el análisis estadístico):
//
//	client -server https://10.10.0.194:9443 -ca ../certs/ca.crt -u bench.matriz \
//	       -bench -n 200 -c 5 -escenario matriz-a-matriz -out ../research/data/mediciones.csv
//
// La contraseña se lee de la variable CHAT_PASSWORD o se pide por la entrada estándar.
package main

import (
	"bufio"
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/csv"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"html"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Cliente encapsula la sesión con el servidor.
type Cliente struct {
	base  string
	http  *http.Client
	token string
}

// ErrHTTP representa una respuesta no exitosa.
type ErrHTTP struct {
	Estado  int
	Detalle string
}

func (e *ErrHTTP) Error() string { return fmt.Sprintf("HTTP %d: %s", e.Estado, e.Detalle) }

// NuevoCliente crea un cliente HTTPS que confía en la CA indicada.
func NuevoCliente(base, rutaCA string) (*Cliente, error) {
	cfg := &tls.Config{MinVersion: tls.VersionTLS12}
	if rutaCA != "" {
		pem, err := os.ReadFile(rutaCA)
		if err != nil {
			return nil, fmt.Errorf("no se pudo leer la CA: %w", err)
		}
		pool := x509.NewCertPool()
		if !pool.AppendCertsFromPEM(pem) {
			return nil, errors.New("la CA no contiene certificados válidos")
		}
		cfg.RootCAs = pool
	}
	return &Cliente{
		base: strings.TrimRight(base, "/"),
		http: &http.Client{Timeout: 10 * time.Second, Transport: &http.Transport{TLSClientConfig: cfg, MaxIdleConnsPerHost: 64}},
	}, nil
}

func (c *Cliente) hacer(metodo, ruta string, cuerpo io.Reader, tipo string, salida any) (int, error) {
	req, err := http.NewRequest(metodo, c.base+ruta, cuerpo)
	if err != nil {
		return 0, err
	}
	if tipo != "" {
		req.Header.Set("Content-Type", tipo)
	}
	if c.token != "" {
		req.Header.Set("Authorization", "Bearer "+c.token)
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return 0, err
	}
	defer resp.Body.Close()
	datos, _ := io.ReadAll(resp.Body)
	if resp.StatusCode >= 300 {
		var e struct {
			Detail any `json:"detail"`
		}
		json.Unmarshal(datos, &e)
		return resp.StatusCode, &ErrHTTP{resp.StatusCode, fmt.Sprint(e.Detail)}
	}
	if salida != nil {
		if err := json.Unmarshal(datos, salida); err != nil {
			return resp.StatusCode, err
		}
	}
	return resp.StatusCode, nil
}

// Login obtiene un JWT del servicio de autenticación (a través del servidor Go).
func (c *Cliente) Login(usuario, clave string) (int, error) {
	form := url.Values{"username": {usuario}, "password": {clave}}
	var r struct {
		AccessToken string `json:"access_token"`
	}
	st, err := c.hacer("POST", "/auth/login", strings.NewReader(form.Encode()), "application/x-www-form-urlencoded", &r)
	if err == nil {
		c.token = r.AccessToken
	}
	return st, err
}

// Mensaje recibido.
type Mensaje struct {
	ID     int64     `json:"id"`
	Autor  string    `json:"autor"`
	Sede   string    `json:"sede"`
	Texto  string    `json:"texto"`
	Creado time.Time `json:"creado"`
}

// Enviar publica un mensaje en un canal.
func (c *Cliente) Enviar(canal, texto string) (int, error) {
	b, _ := json.Marshal(map[string]string{"canal": canal, "texto": texto})
	return c.hacer("POST", "/api/messages", bytes.NewReader(b), "application/json", nil)
}

// Leer obtiene los mensajes posteriores a 'desde'.
func (c *Cliente) Leer(canal string, desde int64) ([]Mensaje, int, error) {
	var ms []Mensaje
	st, err := c.hacer("GET", fmt.Sprintf("/api/messages?canal=%s&desde=%d&limite=50", url.QueryEscape(canal), desde), nil, "", &ms)
	return ms, st, err
}

// Salud consulta /health (no requiere sesión): mide la latencia de red básica.
func (c *Cliente) Salud() (int, error) { return c.hacer("GET", "/health", nil, "", nil) }

// Logout cierra la sesión en el servidor.
func (c *Cliente) Logout() { c.hacer("POST", "/auth/logout", nil, "", nil); c.token = "" }

func main() {
	servidor := flag.String("server", "https://localhost:9443", "URL del servidor de chat")
	ca := flag.String("ca", "../certs/ca.crt", "certificado de la CA del laboratorio")
	usuario := flag.String("u", "", "usuario")
	bench := flag.Bool("bench", false, "modo medición de rendimiento")
	n := flag.Int("n", 100, "operaciones por trabajador (modo medición)")
	conc := flag.Int("c", 1, "trabajadores concurrentes (modo medición)")
	escenario := flag.String("escenario", "local", "etiqueta del escenario, p. ej. matriz-a-matriz o sucursal-a-matriz")
	canal := flag.String("canal", "general", "canal")
	salida := flag.String("out", "mediciones.csv", "archivo CSV de salida (modo medición)")
	flag.Parse()

	if *usuario == "" {
		fmt.Fprintln(os.Stderr, "Indique el usuario con -u")
		os.Exit(2)
	}
	clave := os.Getenv("CHAT_PASSWORD")
	if clave == "" {
		fmt.Print("Contraseña: ")
		l, _ := bufio.NewReader(os.Stdin).ReadString('\n')
		clave = strings.TrimSpace(l)
	}
	c, err := NuevoCliente(*servidor, *ca)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if *bench {
		if err := medir(*servidor, *ca, *usuario, clave, *canal, *escenario, *salida, *n, *conc); err != nil {
			fmt.Fprintln(os.Stderr, "error:", err)
			os.Exit(1)
		}
		return
	}
	if _, err := c.Login(*usuario, clave); err != nil {
		fmt.Fprintln(os.Stderr, "No se pudo iniciar sesión:", err)
		os.Exit(1)
	}
	interactivo(c, *canal)
}

func interactivo(c *Cliente, canal string) {
	fmt.Println("Conectado. Comandos: /canal <id>  /dm <usuario>  /salir   — cualquier otro texto se envía.")
	var mu sync.Mutex
	var ultimo int64
	actual := canal
	imprimir := func() {
		mu.Lock()
		defer mu.Unlock()
		ms, _, err := c.Leer(actual, ultimo)
		if err != nil {
			fmt.Println("!", err)
			return
		}
		for _, m := range ms {
			fmt.Printf("[%s] %s (%s): %s\n", m.Creado.Local().Format("15:04"), m.Autor, m.Sede, html.UnescapeString(m.Texto))
			ultimo = m.ID
		}
	}
	imprimir()
	go func() {
		for range time.Tick(2 * time.Second) {
			imprimir()
		}
	}()
	sc := bufio.NewScanner(os.Stdin)
	for sc.Scan() {
		l := strings.TrimSpace(sc.Text())
		switch {
		case l == "":
		case l == "/salir":
			c.Logout()
			fmt.Println("Sesión cerrada.")
			return
		case strings.HasPrefix(l, "/canal "):
			mu.Lock()
			actual, ultimo = strings.TrimSpace(l[7:]), 0
			mu.Unlock()
			imprimir()
		case strings.HasPrefix(l, "/dm "):
			b, _ := json.Marshal(map[string]string{"con": strings.TrimSpace(l[4:])})
			var r struct {
				ID string `json:"id"`
			}
			if _, err := c.hacer("POST", "/api/dm", bytes.NewReader(b), "application/json", &r); err != nil {
				fmt.Println("!", err)
				continue
			}
			mu.Lock()
			actual, ultimo = r.ID, 0
			mu.Unlock()
			fmt.Println("Chat privado:", r.ID)
			imprimir()
		default:
			mu.Lock()
			cn := actual
			mu.Unlock()
			if _, err := c.Enviar(cn, l); err != nil {
				fmt.Println("!", err)
			}
		}
	}
}

// medir ejecuta 'conc' trabajadores que repiten operaciones y registran su latencia.
// Secuencia por trabajador: login inicial y luego ciclos de health, enviar, leer;
// cada 10 ciclos se repite el login (es más costoso por Argon2id).
func medir(servidor, ca, usuario, clave, canal, escenario, salida string, n, conc int) error {
	nuevo := false
	if st, err := os.Stat(salida); err != nil || st.Size() == 0 {
		nuevo = true
	}
	f, err := os.OpenFile(salida, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()
	w := csv.NewWriter(f)
	if nuevo {
		w.Write([]string{"timestamp", "escenario", "concurrencia", "trabajador", "operacion", "estado", "exito", "latencia_ms"})
	}
	var mu sync.Mutex
	anotar := func(trab int, op string, inicio time.Time, st int, err error) {
		ms := float64(time.Since(inicio).Microseconds()) / 1000
		exito := "1"
		if err != nil {
			exito = "0"
		}
		mu.Lock()
		w.Write([]string{inicio.UTC().Format(time.RFC3339Nano), escenario, strconv.Itoa(conc), strconv.Itoa(trab), op,
			strconv.Itoa(st), exito, strconv.FormatFloat(ms, 'f', 3, 64)})
		mu.Unlock()
	}
	var wg sync.WaitGroup
	for t := 1; t <= conc; t++ {
		wg.Add(1)
		go func(t int) {
			defer wg.Done()
			c, err := NuevoCliente(servidor, ca)
			if err != nil {
				return
			}
			for i := 0; i < n; i++ {
				if i%10 == 0 {
					ini := time.Now()
					st, err := c.Login(usuario, clave)
					anotar(t, "login", ini, st, err)
				}
				ini := time.Now()
				st, err := c.Salud()
				anotar(t, "health", ini, st, err)

				ini = time.Now()
				st, err = c.Enviar(canal, fmt.Sprintf("medición %s t%d #%d", escenario, t, i))
				anotar(t, "enviar", ini, st, err)

				ini = time.Now()
				_, st, err = c.Leer(canal, 0)
				anotar(t, "leer", ini, st, err)
			}
		}(t)
	}
	wg.Wait()
	w.Flush()
	fmt.Printf("Listo: %d trabajadores × %d ciclos → %s\n", conc, n, salida)
	return w.Error()
}
