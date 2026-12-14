# Componente de Probabilidad y Estadística – diseño de la investigación

## 1. Problema de investigación
ChatCorp tiene que sustituir a WhatsApp como canal oficial entre la Matriz y la Sucursal. Para que el
personal lo adopte, tiene que responder rápido, estar disponible y ser fácil de usar, aunque añada
controles de seguridad costosos (Argon2id, TLS, validación de sesión en cada petición).

**Pregunta:** ¿Cumple ChatCorp los umbrales de rendimiento y disponibilidad definidos en los requisitos
(RNF-01, RNF-02) y cómo cambia su tiempo de respuesta cuando aumenta el número de usuarios simultáneos?

## 2. Objetivos
- Medir el tiempo de respuesta de las operaciones principales (enviar, leer, iniciar sesión) y compararlo
  con los umbrales del equipo.
- Determinar si la carga concurrente afecta de forma significativa al tiempo de respuesta.
- Estimar la disponibilidad de los dos servicios y la tasa de errores.
- (Instrumento 2) Medir la usabilidad percibida (SUS) y la confianza en la privacidad.

## 3. Hipótesis (α = 0,05)
| Código | H₀ | H₁ | Prueba |
|---|---|---|---|
| H1 | La mediana de enviar/leer es ≥ 300 ms | Es < 300 ms | Wilcoxon de una muestra (unilateral) + IC bootstrap del p95 |
| H2 | El tiempo de enviar es igual en 1, 5, 10 y 20 usuarios concurrentes | Al menos un nivel difiere | Kruskal-Wallis + ε² + Spearman |
| H3 | Login ≤ enviar | Login > enviar | Mann-Whitney U (unilateral) + correlación biserial |
| H4 | Intra-sede = entre sedes | Difieren | Mann-Whitney (requiere las mediciones en el laboratorio) |
| H5 | SUS medio ≤ 68 | SUS medio > 68 | t de una muestra (requiere la encuesta) |

Se usan pruebas no paramétricas porque los tiempos de respuesta no siguen una distribución normal
(Shapiro-Wilk, p < 0,001; asimetría positiva fuerte).

## 4. Población, muestra y variables
- **Población:** todas las peticiones que ChatCorp atiende durante su operación.
- **Muestra:** 2 480 peticiones generadas de forma controlada y repetible por el cliente Go en modo
  `-bench` (diseño experimental con 4 niveles de concurrencia y 200 ciclos por nivel), más 360 sondeos
  de disponibilidad (1 por segundo durante 3 minutos y por servicio).
- **Unidad de análisis:** una petición HTTP.

### Diccionario de variables – `data/mediciones_rendimiento.csv`
| Variable | Tipo | Escala | Descripción |
|---|---|---|---|
| timestamp | Fecha y hora | Intervalo | Inicio de la petición (UTC, ISO 8601) |
| escenario | Cualitativa | Nominal | Lugar del cliente: `local-laboratorio`, `matriz-a-matriz`, `sucursal-a-matriz` |
| concurrencia | Cuantitativa discreta | Razón (factor de 4 niveles) | Usuarios simultáneos: 1, 5, 10, 20 |
| trabajador | Cuantitativa discreta | Nominal (identificador) | Número del usuario virtual |
| operacion | Cualitativa | Nominal | `health`, `enviar`, `leer`, `login` |
| estado | Cualitativa | Nominal | Código HTTP de la respuesta (0 = sin respuesta) |
| exito | Dicotómica | Nominal | 1 = respuesta 2xx; 0 = error |
| latencia_ms | Cuantitativa continua | Razón | Tiempo de ida y vuelta medido por el cliente (ms) |

### Diccionario – `data/disponibilidad.csv`
| Variable | Tipo | Descripción |
|---|---|---|
| timestamp | Fecha y hora | Momento del sondeo |
| escenario | Nominal | Lugar desde donde se sondea |
| servicio | Nominal | `chat-go` o `auth-fastapi` |
| disponible | Dicotómica | 1 si /health respondió 200 en menos de 3 s |
| estado | Nominal | Código HTTP (0 = sin respuesta) |
| latencia_ms | Continua | Tiempo del sondeo |

### Diccionario – `data/encuesta_sus.csv` (Instrumento 2)
Ver `instruments/encuesta_usabilidad_privacidad.md`. Variables ordinales de 1 a 5 (sus1–sus10,
priv1–priv4, acc1–acc2), `sede` nominal y `puntaje_sus` (calculada, 0–100).

### Fuente adicional
El servidor Go registra cada petición real en `app-go/data/metricas_servidor.csv` (ruta, estado,
duración, sede del usuario). Permite comparar el tiempo medido por el servidor con el del cliente,
que incluye la red.

## 5. Procedimiento (repetible)
```bash
# 1. Servicios en marcha y un usuario de prueba "bench.matriz".
#    El antiflood (10 mensajes cada 10 s por usuario) se amplía SOLO durante la medición:
#    python scripts/iniciar.py --max-mensajes 100000      (al terminar, reinicie sin la opción)
# 2. Rendimiento: 4 niveles de concurrencia
cd app-go
for cfg in "1 200" "5 40" "10 20" "20 10"; do set -- $cfg
  CHAT_PASSWORD='…' ./bin/chatcorp-client -server https://10.10.0.194:9443 -ca ../certs/ca.crt \
    -u bench.matriz -bench -c $1 -n $2 -escenario sucursal-a-matriz -canal sede-matriz \
    -out ../research/data/mediciones_rendimiento.csv
done
# 3. Disponibilidad durante la demostración
python3 research/instruments/sonda_disponibilidad.py --chat https://10.10.0.194:9443 \
  --auth https://10.10.0.195:8443 --minutos 10 --escenario sucursal-a-matriz
# 4. Análisis: tablas y figuras en research/analysis/resultados/
python3 research/analysis/analisis.py
```

Para la entrega final se recomienda repetir el paso 2 desde un PC de la Matriz (`matriz-a-matriz`) y
otro de la Sucursal (`sucursal-a-matriz`) sobre la red real. Con dos escenarios en el CSV, el script
calcula automáticamente H4.

## 6. Depuración de datos
El script elimina los registros con latencia vacía o negativa, separa las peticiones fallidas (cuentan
para la tasa de error, no para los tiempos) y verifica que los puntajes SUS estén entre 1 y 5.
