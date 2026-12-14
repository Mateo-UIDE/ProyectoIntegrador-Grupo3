# 3. Seguridad de la Información

**Qué se evalúa:** controles de seguridad de la aplicación y de la red.

## Dónde está cada cosa
| Control | Ubicación |
|---|---|
| Contraseñas con Argon2id, bloqueo tras 5 intentos, límite por IP | `auth-service/app/security.py`, `auth-service/app/main.py` |
| Políticas de usuario y contraseña (comunes, con el usuario, reservados) | `auth-service/app/politicas.py` |
| JWT HS256 de 15 min, revocación en logout, RBAC | `auth-service/app/security.py`, `auth-service/app/main.py` |
| Validación del JWT en Go + introspección (falla cerrada si FastAPI cae) | `app-go/internal/auth/auth.go` |
| Autorización por canal (chats privados que ni el admin puede leer) | `app-go/internal/domain/domain.go` (`Canal.PuedeLeer`) |
| Mensajes cifrados en disco con AES-256-GCM | `app-go/internal/storage/archivo.go` |
| Neutralización de XSS y caracteres invisibles | `domain.Limpiar`, `html.EscapeString` |
| TLS en todas las conexiones, certificados de una CA propia | `scripts/gen-certs.sh`, `scripts/iniciar.py` |
| Secretos fuera del repositorio | `.gitignore` (`.env`, `certs/`, `*.db`) |
| Seguridad de red: ACL, DHCP snooping, VLAN nativa 999, OSPF con MD5 | `network/packet-tracer/`, `network/openwrt/*/etc/config/firewall` |
| Pruebas de seguridad | `tests/pruebas_seguridad_final.py` (24 pruebas adversarias PS-01 a PS-24: JWT alterado, alg=none, token vencido, inyección SQL, fuerza bruta, IDOR, recorrido de directorios, TLS, cabeceras, CORS, XSS, antiflood), `auth-service/tests/test_auth.py` (33), `tests/pruebas_integracion.py` (20) |
| Cómo ejecutarlas | Con los servicios en marcha, desde la raíz: `SALIDA=tests/resultados python3 tests/pruebas_seguridad_final.py .` (en PowerShell: `$env:SALIDA="tests/resultados"; python tests\pruebas_seguridad_final.py .`) |
| Hallazgos y correcciones | `docs/ACTA_Y_EVALUACIONES.md` |
| Evidencias | `docs/evidencias/02_login_rechazado.png`, `03_chat_general_xss_neutralizado.png` |

## Pendientes
- [ ] Subir el informe final a `docs/informes/Seguridad_Informe_Final.pdf`.
