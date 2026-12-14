# Fase 8 – Acta de correcciones, autoevaluación, coevaluación y retrospectiva

> Plantilla para completar **después de la defensa** (semana 16).

## 1. Acta de correcciones

| N.º | Observación del docente (defensa) | Materia | Acción realizada | Evidencia (commit / archivo) | Responsable | Estado |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |

**Correcciones ya hechas antes de la defensa (respecto a las entregas parciales):**

| N.º | Pendiente detectado | Origen | Corrección | Evidencia |
|---|---|---|---|---|
| 1 | Solo existía el canal #general; faltaba impedir leer chats privados ajenos | Seguridad F3, pendiente 1 | Chats privados 1 a 1 y canales por sede con autorización por canal | `internal/domain`, PI-04 a PI-06 |
| 2 | Mensajes en memoria volátil | Seguridad F3 pendiente 2; TyS F3 | Persistencia en archivo con cifrado AES-256-GCM | `internal/storage/archivo.go`, PI-14 |
| 3 | Un JWT robado seguía siendo válido 15 min | Seguridad F3 pendiente 4 | Logout con revocación (lista `jti`) + introspección desde Go | PI-10 |
| 4 | Bloqueo por cuenta usable para bloquear a otros | Seguridad F3 pendiente 6; TyS F3 | Límite adicional por IP | `auth-service/app/main.py` |
| 5 | Cliente fijo en `localhost:8080`, sin autenticación (prototipo TCP) | POO F2 | Cliente web y CLI con URL configurable y login contra FastAPI | `cmd/client`, `web/` |
| 6 | Red con todo en la VLAN 1 y rutas estáticas | Redes F2 | VLAN, Router-on-a-Stick, OSPF, EtherChannel, RSTP, NAT y ACL | `network/packet-tracer/` |
| 7 | No existía componente estadístico | Estadística | Diseño, instrumentos, 2 480 mediciones, análisis | `research/` |

**Revisión de calidad previa a la entrega (auditoría interna del 9 de diciembre de 2026).**

| N.º | Hallazgo | Gravedad | Corrección | Evidencia |
|---|---|---|---|---|
| 8 | El chat y el botón "Cerrar sesión" se veían antes de iniciar sesión (el CSS anulaba `hidden`) | Alta | Regla `[hidden]{display:none!important}` | `styles.css`, captura 02 |
| 9 | La respuesta 422 del registro devolvía la contraseña en texto plano | Alta | Manejador de errores propio, sin eco de la entrada | PI-18 |
| 10 | Chat privado con usuarios inexistentes (otro podía registrarse y leerlo) | Alta | Verificación del destinatario contra FastAPI | PI-16 |
| 11 | Las métricas del servidor no registraban usuario ni sede | Media | Puntero compartido entre la sesión y las métricas | `TestMetricasRegistranUsuarioYSede` |
| 12 | Mensajes de error en inglés ("Field required") | Media | Traducción al español junto a cada campo | PI-18, captura 01 |
| 13 | Se aceptaban `Password123`, contraseñas con el usuario, nombres `admin`, `a..b`, `anita.` | Media | `politicas.py` | 21 pruebas unitarias |
| 14 | La sesión expulsaba a la persona cada 15 min aunque estuviera activa | Media | Renovación (`/auth/refresh`) y cierre por inactividad | PI-19 |
| 15 | Sin límite de mensajes ni de registros por IP | Media | Antiflood configurable | PI-17 |
| 16 | Caracteres invisibles y de control en los mensajes | Baja | `domain.Limpiar` | PI-20 |
| 17 | Sin favicon, sin página 404, errores 404 en texto plano | Baja | `favicon.svg`, `404.html`, errores JSON | captura 07 |
| 18 | Red sin NTP, syslog, autenticación OSPF ni DHCP snooping; claves en texto plano en los scripts | Media | Scripts `01`–`07` y FRR actualizados | V10–V13, PR-14, PR-15 |

**Prueba en Windows (Mateo Charro, 9 de diciembre de 2026).** Al levantar el sistema en Windows con Git Bash,
Mateo encontró y diagnosticó tres incompatibilidades que impedían abrir los puertos 8443 y 9443. A partir de su
reporte se revisó el arranque completo y aparecieron seis problemas más del mismo tipo.

| N.º | Hallazgo | Encontrado por | Corrección |
|---|---|---|---|
| 19 | Git Bash convertía `-subj /C=EC/...` en una ruta de Windows y openssl fallaba sin mensaje | Mateo | `MSYS_NO_PATHCONV=1` en `gen-certs.sh`; ya no se ocultan los errores de openssl |
| 20 | `-extfile <(printf …)` creaba `/dev/fd/63`, que openssl de Windows no puede leer | Mateo | Archivo `server.ext` temporal |
| 21 | Rutas `/c/Users/...` que Python para Windows no entiende | Mateo | `scripts/iniciar.py` con rutas nativas (`pathlib`) |
| 22 | `python3` en Windows abre la Microsoft Store; los binarios de Go no tenían `.exe` | Revisión posterior | Detección del intérprete; `.exe` en Windows |
| 23 | Si FastAPI no arrancaba, `run-all.sh` iniciaba Go igual y el login daba 503 sin explicación | Revisión posterior | `iniciar.py` espera a que cada servicio responda y dice cuál falló |
| 24 | Al cerrar la ventana, los servicios quedaban abiertos ocupando los puertos | Revisión posterior | Manejo de Ctrl+C, SIGTERM, SIGHUP y CTRL_BREAK; aviso de puertos ocupados |
| 25 | Finales de línea CRLF rompían bash (`$'\r'`) y `source .env` no existe en PowerShell | Revisión posterior | `.gitattributes`; las pruebas leen el `.env` directamente |
| 26 | Los símbolos ✔/✘ rompían los scripts en la consola de Windows (cp1252) | Revisión posterior | Salida UTF-8 forzada |
| 27 | FastAPI escuchaba en todas las interfaces en el modo de una sola máquina | Revisión posterior | Escucha en 127.0.0.1; solo Go (9443) queda expuesto |

## 2. Autoevaluación (cada integrante, escala 1 a 4)

| Criterio | Anthony | Mateo | Edison |
|---|---|---|---|
| Cumplí mis tareas a tiempo | | | |
| Mi trabajo tuvo calidad técnica | | | |
| Me comuniqué de forma asertiva con el equipo | | | |
| Puedo explicar todo el proyecto, no solo mi parte | | | |
| **Contribución principal (verificable en commits)** | | | |
| **Reflexión honesta (2 o 3 líneas)** | | | |

## 3. Coevaluación (cada uno evalúa a los otros dos, 1 a 4)

| Evaluado → / Evaluador ↓ | Anthony | Mateo | Edison |
|---|---|---|---|
| Anthony | — | | |
| Mateo | | — | |
| Edison | | | — |

Criterios: responsabilidad, calidad del aporte, colaboración y comunicación.

## 4. Verificación de contribuciones
```bash
git shortlog -sn --all            # commits por autor
git log --author="Mateo" --stat   # archivos de cada integrante
```

## 5. Retrospectiva

| | Contenido (borrador para ajustar) |
|---|---|
| **Logros** | Plataforma integrada (Go + FastAPI + TLS) con 46 pruebas automáticas aprobadas; red completa de dos sedes; análisis estadístico con datos reales |
| **Limitaciones** | Mediciones hechas en una sola máquina (falta repetirlas entre sedes); encuesta SUS por aplicar; certificado autofirmado; el login con Argon2id supera 1 s con 20 inicios de sesión simultáneos en un servidor de 2 núcleos |
| **Decisiones clave** | Pasar de TCP plano a HTTPS/REST; Go como única puerta de entrada (FastAPI aislado); el administrador no puede leer chats privados (privacidad por diseño) |
| **Trabajo futuro** | WebSockets en lugar de sondeo; base de datos relacional; certificados de una CA real; MFA para administradores; OSPF multiárea con resumen /23 por sede; CI con pruebas automáticas |
| **Lecciones aprendidas** | Integrar pronto evita tener dos versiones del mismo sistema; la seguridad tiene un costo de rendimiento que hay que medir; la documentación de cada fase acelera el cierre |
