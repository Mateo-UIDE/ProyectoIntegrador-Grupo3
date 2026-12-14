# ChatCorp – Plataforma empresarial distribuida (Proyecto Integrador, Tercer Nivel)

Chat empresarial cliente-servidor para una empresa con dos sedes: **Matriz (Quito)** y **Sucursal (Sangolquí)**.
El servidor de mensajería está escrito en **Go** y valida cada sesión contra un servicio de autenticación en
**FastAPI**. La red entre sedes usa **VLAN, Router-on-a-Stick, OSPF, EtherChannel, RSTP, DHCP, NAT y firewall**,
en Packet Tracer y sobre Raspberry Pi con OpenWrt.

**Grupo 3 (Teamwhite) – UIDE, Ingeniería en Sistemas de Información, Tercero "A", periodo sep 2026 – ene 2027**
Anthony Jhoel Herrera Coque · Mateo Nicolás Charro Jácome · Edison Francisco Muela Guacapiña

## Entregas por materia
Un solo sistema, evaluado por varias materias. La carpeta [`entregas/`](entregas/README.md) indica a cada docente
dónde está lo que le corresponde:

| Materia | Guía | Informe |
|---|---|---|
| Programación Orientada a Objetos | [entregas/01_POO.md](entregas/01_POO.md) | [PDF](docs/informes/POO_Informe_Tecnico_Final.pdf) |
| Redes | [entregas/02_Redes.md](entregas/02_Redes.md) | pendiente |
| Seguridad de la Información | [entregas/03_Seguridad.md](entregas/03_Seguridad.md) | pendiente |
| Probabilidad y Estadística | [entregas/04_Estadistica.md](entregas/04_Estadistica.md) | pendiente |
| Tecnología y Sociedad | [entregas/05_Tecnologia_y_Sociedad.md](entregas/05_Tecnologia_y_Sociedad.md) | pendiente |

---

## Arquitectura

```
 Navegador / cliente CLI (VLAN 10, 20 o 40)
        │  HTTPS 9443 (TLS 1.3)
        ▼
 ┌────────────────────────── Servidor Go 10.10.0.194 (VLAN 30) ──────────────────────────┐
 │ cliente web (HTML/JS) · API /api/* · métricas · auditoría · mensajes cifrados AES-256-GCM │
 │ /auth/*, /users/*, /admin/* ──proxy──┐      validación JWT local + introspección        │
 └──────────────────────────────────────┼──────────────────────────────────────────────────┘
                                        ▼ HTTPS 8443 (solo desde el servidor Go)
 ┌──────────── FastAPI 10.10.0.195 (VLAN 30) ────────────┐
 │ registro · login (Argon2id) · JWT HS256 15 min        │
 │ logout/revocación · RBAC · bloqueo · auditoría (SQLite)│
 └────────────────────────────────────────────────────────┘
```

| Componente | Tecnología | Carpeta |
|---|---|---|
| Servidor y clientes de chat | Go 1.22+ (solo biblioteca estándar) | `app-go/` |
| Servicio de autenticación | Python 3.11+, FastAPI, PyJWT, argon2-cffi, SQLite | `auth-service/` |
| Red | Cisco IOS (Packet Tracer 8.2+/9), OpenWrt 23.05/24.10 + FRR | `network/` |
| Estadística | Python (pandas, SciPy, matplotlib) | `research/` |
| Pruebas extremo a extremo | Python (httpx) | `tests/` |
| Informe, manuales y actas | Markdown | `docs/` |

### Funcionalidades
- Registro e inicio de sesión. Contraseñas con Argon2id. Bloqueo de 15 minutos tras 5 intentos fallidos y límite de intentos por IP.
- Canales: `#general` (todos), `#sede-matriz` y `#sede-sucursal` (solo el personal de cada sede) y **chats privados 1 a 1**, que solo leen sus participantes. Ni el administrador puede leerlos ni borrarlos.
- Historial persistente: sobrevive a los reinicios, con el texto cifrado en disco (AES-256-GCM).
- Cierre de sesión con revocación inmediata del token en los dos servicios.
- Panel de administración: usuarios, estadísticas, métricas, cambio de rol, altas y bajas, y borrado de canales públicos. Todo queda auditado.
- Cliente web accesible (contraste AA, navegación con teclado, tamaño de letra ajustable, `aria-live`) y cliente de consola.
- Sesión que se renueva sola mientras la persona usa el chat y vence por inactividad.
- Avisos de mensajes nuevos por canal y en el título de la pestaña.
- Medición de rendimiento incorporada (`client -bench`) y registro de cada petición en CSV.

## Detalles de calidad (lo que no pide la guía, pero un usuario nota)

| Detalle | Dónde |
|---|---|
| Si escribe un **correo** (con @) en lugar del usuario, se le explica que use `nombre.apellido` | Registro y login (cliente y servidor) |
| Usuario normalizado a minúsculas; rechaza espacios, tildes/ñ, puntos repetidos o al final, y nombres reservados (`admin`, `soporte`…) | `auth-service/app/politicas.py` |
| Contraseña: requisitos que se marcan mientras escribe, **confirmación**, botón Mostrar/Ocultar, aviso de **Bloq Mayús**, rechazo de contraseñas comunes (`Password123`) y de las que contienen el usuario | Registro |
| La sede no viene preseleccionada: obliga a elegirla (evita registrar a alguien en la sede equivocada) | Registro |
| Errores **en español, junto al campo que falla**, y la respuesta de error **nunca devuelve la contraseña** escrita | FastAPI + cliente |
| Botones con estado "cargando" (sin doble envío), contador `0 / 1000`, Enter envía y Shift+Enter hace salto de línea, el texto no se pierde si falla el envío | Chat |
| Se eliminan caracteres invisibles o engañosos (control, ancho cero, inversión de dirección `\u202E`) y se limitan las líneas en blanco | `domain.Limpiar` |
| No se puede abrir un chat privado con un usuario inexistente (quien lo registrara después leería esos mensajes) | `destinoValido` |
| Antiflood: 10 mensajes cada 10 s por usuario; máximo 10 cuentas nuevas por IP cada 15 min | Go y FastAPI |
| Nunca se queda sin administradores: nadie puede quitarse su propio rol ni desactivar al último admin | FastAPI |
| Separadores "Hoy / Ayer", hora en formato de 24 h, mensajes propios resaltados, descripción de quién puede leer cada canal | Chat |
| Página 404 propia, errores JSON en la API, favicon, sin foco automático en celulares (no abre el teclado sin pedirlo) | Web |
| Red: hora por NTP, syslog central, OSPF con MD5, DHCP snooping, puertos sin uso en VLAN 999, sin CDP hacia el ISP, ninguna contraseña en texto plano | `network/` |

## Requisitos
- **Software:** Go ≥ 1.22, Python ≥ 3.11, OpenSSL y Git. Para la red: Cisco Packet Tracer 8.2 o superior.
- **Hardware de despliegue:** 1 PC o Raspberry Pi para los servidores (VLAN 30) y 2 Raspberry Pi 4 con OpenWrt
  y un adaptador USB-Ethernet cada una (ver `network/openwrt/README.md`).

## Instalación y ejecución rápida (Windows, Linux o macOS)
Un solo comando, igual en todos los sistemas. No necesita bash, openssl ni curl.

**Windows** (PowerShell o CMD):
```powershell
git clone https://github.com/Mateo-UIDE/ProyectoIntegrador-Grupo3.git
cd ProyectoIntegrador-Grupo3
python -m pip install -r auth-service\requirements.txt
python scripts\iniciar.py
```
**Linux / macOS** (o Git Bash):
```bash
python3 -m pip install -r auth-service/requirements.txt
python3 scripts/iniciar.py          # o ./scripts/run-all.sh, que hace lo mismo
```
La primera vez crea los certificados y el `.env` con secretos aleatorios, y muestra la contraseña del
administrador. Abra **https://localhost:9443** (instale `certs/ca.crt` como entidad de confianza o acepte el aviso
del navegador). Para que **otras computadoras** entren al chat: `python scripts/iniciar.py --red`; muestra la URL
con la IP de la máquina y el comando para abrir el puerto en el firewall de Windows. Detener: **Ctrl+C**
(cierra los dos servicios).

Despliegue en dos servidores de la VLAN 30 y en dos sedes: **`docs/MANUAL_INSTALACION.md`**.

## Variables de entorno
| Variable | Servicio | Descripción |
|---|---|---|
| `JWT_SECRET` | ambos | Clave HS256 compartida (≥ 32 caracteres). **Igual en los dos.** |
| `SERVICE_API_KEY` | ambos | Clave con la que Go usa `/auth/introspect` |
| `MSG_KEY` | Go | 64 hex (AES-256) para cifrar los mensajes en disco |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | FastAPI | Administrador inicial (solo se crea si no existe) |
| `AUTH_URL` / `AUTH_CA` | Go | URL de FastAPI y CA que lo firma |
| `TLS_CERT` / `TLS_KEY` | ambos | Certificado del servidor |
| `TRUSTED_PROXIES` | FastAPI | IP del servidor Go (para la IP real del cliente) |
| `CHAT_DATA`, `CHAT_METRICS`, `CHAT_AUDIT` | Go | Archivos de mensajes, métricas y auditoría |
| `SESSION_CACHE_SECONDS` | Go | Caché de la introspección (10 s por defecto) |
| `CHAT_MAX_MENSAJES` | Go | Antiflood: mensajes por usuario cada 10 s (10 por defecto; ampliar solo para medir rendimiento) |
| `MAX_REGISTROS_IP` | FastAPI | Cuentas nuevas por IP cada 15 min (10 por defecto) |

`scripts/iniciar.py` genera el `.env` con secretos aleatorios la primera vez. **El `.env` y las claves nunca se suben a Git.**

**Datos de prueba seguros:** los scripts de prueba crean usuarios desechables (`ana.<aleatorio>`) con la
contraseña ficticia `ClaveSegura2026`. No se usan datos personales reales.

## Estructura
```
.
├── app-go/                 Servidor y clientes Go
│   ├── cmd/server/         main del servidor HTTPS
│   ├── cmd/client/         cliente de consola + modo medición (-bench)
│   ├── internal/domain/    entidades y reglas (Mensaje, Canal, políticas de acceso)
│   ├── internal/storage/   interfaz Store; Memoria y Archivo (JSONL + AES-GCM)
│   ├── internal/auth/      validación JWT + introspección con caché
│   ├── internal/httpapi/   rutas, middleware RBAC, cabeceras de seguridad, proxy a FastAPI
│   ├── internal/metrics/   registro CSV de peticiones
│   └── web/static/         cliente web (HTML, CSS, JS)
├── auth-service/           FastAPI: app/, tests/, run.py, requirements.txt
├── network/                packet-tracer/, openwrt/, addressing/, diagrams/, configs-originales/
├── research/               instruments/, data/, analysis/ (+ resultados/)
├── tests/                  pruebas de integración y resultados
├── entregas/               índice por materia: qué evalúa cada una y dónde está
├── scripts/                iniciar.py (arranque en cualquier sistema); gen-certs.sh y gen-env.sh (despliegue en 2 servidores)
└── docs/                   manual, guion, actas, declaración de IA
    ├── informes/           informes finales en PDF (uno por materia)
    ├── diagramas/          diagrama de paquetes Go
    ├── evidencias/         capturas de pantalla
    └── fases-anteriores/   entregas parciales (prototipo TCP de POO, etapa 1)
```

## Pruebas
```bash
cd app-go && go test -race ./...                     # 32 casos unitarios Go (dominio, storage, auth, API)
cd auth-service && python3 -m pytest -q              # 33 casos unitarios FastAPI
python3 tests/pruebas_integracion.py                 # 20 pruebas extremo a extremo (lee el .env solo)
SALIDA=tests/resultados python3 tests/pruebas_seguridad_final.py .   # 24 pruebas de seguridad PS-01 a PS-24
python3 research/analysis/analisis.py                # regenera tablas y figuras estadísticas
```
Última ejecución: 32/32, 33/33 y 20/20 aprobadas, 85 en total (`tests/resultados/`).

## Licencia
[MIT](LICENSE) © 2026 Teamwhite. Elegida porque permite reutilizar el código con fines académicos y
comerciales con la única condición de conservar el aviso de autoría.

## Créditos y atribución
- Bibliotecas: FastAPI y Starlette (MIT), Uvicorn (BSD-3), PyJWT (MIT), argon2-cffi (MIT), httpx (BSD-3),
  pandas (BSD-3), SciPy (BSD-3), matplotlib (PSF), FRRouting (GPL-2.0, usado como programa), OpenWrt (GPL-2.0).
- Go: solo la biblioteca estándar (BSD-3).
- Escala SUS: Brooke, J. (1996), de uso libre con atribución.
- Imágenes: las capturas y los diagramas los generó el equipo. No se usan imágenes de terceros.

## Declaración de uso de inteligencia artificial
El equipo usó asistentes de IA (Google Gemini en las fases 1 a 3 y Claude de Anthropic en la fase final) para:
estructurar documentos, revisar redacción, proponer y depurar código, generar configuraciones de red y
el script de análisis estadístico. **Todo el contenido fue revisado, ejecutado y probado por el equipo**,
que es responsable de él y puede explicarlo en la defensa. Los datos estadísticos provienen de mediciones
reales del sistema. Ningún dato fue generado por IA. Detalle en `docs/DECLARACION_IA.md`.

## Autores y contribuciones
| Integrante | Rol principal | Componentes |
|---|---|---|
| Anthony Jhoel Herrera Coque | Líder de infraestructura de red y del repositorio | Topología, VLAN, trunk, EtherChannel, RSTP, OSPF; integración Go |
| Edison Francisco Muela Guacapiña | Servicios e integración / OpenWrt | Raspberry Pi + OpenWrt, DHCP, NAT, despliegue de Go y FastAPI |
| Mateo Nicolás Charro Jácome | Seguridad, direccionamiento y validación | FastAPI, controles de seguridad, ACL/firewall, pruebas y estadística |

La contribución de cada integrante se verifica con el historial de commits (`git shortlog -sn`) y con
`docs/ACTA_Y_EVALUACIONES.md`.
