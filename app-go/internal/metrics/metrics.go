// Package metrics registra cada petición atendida por el servidor en un CSV.
// Ese archivo es una de las fuentes de datos del componente de Estadística.
package metrics

import (
	"encoding/csv"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"time"
)

// Registro de una petición.
type Registro struct {
	Inicio    time.Time
	Metodo    string
	Ruta      string
	Estado    int
	Duracion  time.Duration
	Usuario   string
	Sede      string
	IPCliente string
}

// Recolector escribe registros en CSV y mantiene contadores en memoria.
type Recolector struct {
	mu        sync.Mutex
	w         *csv.Writer
	f         *os.File
	inicio    time.Time
	total     int64
	errores5x int64
	porEstado map[int]int64
}

var cabecera = []string{"timestamp", "metodo", "ruta", "estado", "duracion_ms", "usuario", "sede", "ip_cliente"}

// NuevoRecolector abre el CSV (añade cabecera si es nuevo). Con ruta vacía solo cuenta.
func NuevoRecolector(ruta string) (*Recolector, error) {
	r := &Recolector{inicio: time.Now(), porEstado: make(map[int]int64)}
	if ruta == "" {
		return r, nil
	}
	if err := os.MkdirAll(filepath.Dir(ruta), 0o750); err != nil {
		return nil, err
	}
	nuevo := false
	if st, err := os.Stat(ruta); err != nil || st.Size() == 0 {
		nuevo = true
	}
	f, err := os.OpenFile(ruta, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o640)
	if err != nil {
		return nil, err
	}
	r.f, r.w = f, csv.NewWriter(f)
	if nuevo {
		r.w.Write(cabecera)
		r.w.Flush()
	}
	return r, nil
}

// Anotar guarda una petición.
func (r *Recolector) Anotar(x Registro) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.total++
	r.porEstado[x.Estado]++
	if x.Estado >= 500 {
		r.errores5x++
	}
	if r.w != nil {
		r.w.Write([]string{
			x.Inicio.UTC().Format(time.RFC3339Nano), x.Metodo, x.Ruta, strconv.Itoa(x.Estado),
			strconv.FormatFloat(float64(x.Duracion.Microseconds())/1000, 'f', 3, 64),
			x.Usuario, x.Sede, x.IPCliente,
		})
		r.w.Flush()
	}
}

// Resumen devuelve contadores para el panel de administración.
func (r *Recolector) Resumen() map[string]any {
	r.mu.Lock()
	defer r.mu.Unlock()
	estados := map[string]int64{}
	for k, v := range r.porEstado {
		estados[strconv.Itoa(k)] = v
	}
	return map[string]any{
		"peticiones_totales": r.total,
		"errores_5xx":        r.errores5x,
		"por_estado":         estados,
		"activo_desde":       r.inicio.UTC().Format(time.RFC3339),
		"uptime_segundos":    int64(time.Since(r.inicio).Seconds()),
	}
}

// Cerrar vacía el buffer y cierra el archivo.
func (r *Recolector) Cerrar() {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.w != nil {
		r.w.Flush()
		r.f.Close()
	}
}
