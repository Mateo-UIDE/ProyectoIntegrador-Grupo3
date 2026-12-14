# Manual de instalación, configuración y ejecución – ChatCorp

## 1. Escenario A: todo en una máquina (demostración)

Requisitos: **Python 3.10+** y **Go 1.22+**. En Windows, al instalar Python marque "Add python.exe to PATH".

```powershell
python -m pip install -r auth-service/requirements.txt
python scripts/iniciar.py            # Linux/macOS: python3 scripts/iniciar.py
```
El script revisa los requisitos y que los puertos 8443, 8080, 9443 y 9080 estén libres. Luego crea los
certificados y el `.env` (solo la primera vez), arranca FastAPI, compila y arranca Go, y espera a que los dos
respondan antes de decir "ChatCorp está funcionando". Si uno de los dos se cae, cierra el otro y explica cuál
falló. Con **Ctrl+C** se detienen ambos.

- Abrir `https://localhost:9443`. La primera vez el navegador avisa del certificado: importe `certs/ca.crt`
  como entidad de certificación de confianza o acepte el aviso.
- Iniciar sesión como administrador con la contraseña que mostró el script (también está en `.env`).
- FastAPI escucha solo en 127.0.0.1: desde fuera solo se ve el servidor Go (9443), como en el diseño de red.

### 1.1 Windows: demostración con varias computadoras
```powershell
python scripts\iniciar.py --red
```
Muestra la dirección para las otras computadoras (`https://<IP de esta PC>:9443`) y agrega esa IP al
certificado. Hay que abrir el puerto una sola vez, en **PowerShell como administrador**:
```powershell
New-NetFirewallRule -DisplayName "ChatCorp" -Direction Inbound -Protocol TCP -LocalPort 9443,9080 -Action Allow -Profile Private,Domain
```
Si Windows muestra "¿Permitir acceso?" al arrancar `chatcorp-server.exe`, elija **Redes privadas**. No abra el
8443: FastAPI no debe ser accesible desde la red.

## 2. Escenario B: despliegue en la red de las dos sedes (VLAN 30 de la Matriz)

Este escenario asume servidores **Linux** (Ubuntu o Raspberry Pi OS), como en el laboratorio. Para una
demostración en una sola PC con Windows use el Escenario A.

| Host | IP | Servicio | Puertos |
|---|---|---|---|
| SRV-CHAT | 10.10.0.194/27, gw 10.10.0.193 | Servidor Go | 9443 (HTTPS), 9080 (redirige) |
| SRV-AUTH | 10.10.0.195/27, gw 10.10.0.193 | FastAPI | 8443 (HTTPS), 8080 (redirige) |

Si solo hay un servidor, use 10.10.0.194 para los dos y `AUTH_URL=https://127.0.0.1:8443`.

### 2.1 Certificados (una sola vez, en cualquier equipo)
```bash
./scripts/gen-certs.sh            # ya incluye 10.10.0.194, 10.10.0.195 y chatcorp.gta1.local
```
Copie `certs/ca.crt`, `certs/server.crt` y `certs/server.key` a los dos servidores. Instale
`certs/ca.crt` como CA de confianza en los PCs cliente.

### 2.2 Secretos compartidos
```bash
python scripts/iniciar.py          # crea .env y certificados (Ctrl+C después de que arranque)
```
Si usa `./scripts/gen-env.sh` / `gen-certs.sh` en lugar de `iniciar.py`, en Windows ejecútelos desde Git Bash
(ya incluyen las correcciones para Git Bash). Copie el mismo `.env` a los dos servidores. `JWT_SECRET` y `SERVICE_API_KEY` deben ser idénticos en
ambos. Ajuste en `.env`:
```
AUTH_URL=https://10.10.0.195:8443
AUTH_PUBLIC_HOST=10.10.0.195
CHAT_PUBLIC_HOST=10.10.0.194
TRUSTED_PROXIES=10.10.0.194
CORS_ORIGINS=https://10.10.0.194:9443
```

### 2.3 SRV-AUTH (FastAPI)
```bash
sudo apt install python3-pip
cd auth-service && python3 -m pip install -r requirements.txt
set -a; source ../.env; set +a
export TLS_CERT=../certs/server.crt TLS_KEY=../certs/server.key
python3 run.py
```

### 2.4 SRV-CHAT (Go)
```bash
cd app-go && go build -o bin/chatcorp-server ./cmd/server && go build -o bin/chatcorp-client ./cmd/client
set -a; source ../.env; set +a
export TLS_CERT=../certs/server.crt TLS_KEY=../certs/server.key AUTH_CA=../certs/ca.crt
./bin/chatcorp-server
```
Compilación cruzada para una Raspberry Pi (64 bits): `GOOS=linux GOARCH=arm64 go build ./cmd/server`.

### 2.5 Firewall de los servidores
Ver `network/openwrt/README.md`, sección "Firewall del host FastAPI".

### 2.6 Ejecutar como servicio (opcional, systemd)
```ini
# /etc/systemd/system/chatcorp.service
[Unit]
Description=ChatCorp servidor Go
After=network-online.target
[Service]
WorkingDirectory=/opt/chatcorp/app-go
EnvironmentFile=/opt/chatcorp/.env
Environment=TLS_CERT=/opt/chatcorp/certs/server.crt TLS_KEY=/opt/chatcorp/certs/server.key AUTH_CA=/opt/chatcorp/certs/ca.crt
ExecStart=/opt/chatcorp/app-go/bin/chatcorp-server
Restart=on-failure
User=chatcorp
[Install]
WantedBy=multi-user.target
```

## 3. Clientes
- **Web:** `https://10.10.0.194:9443` desde cualquier PC de las VLAN 10, 20 o 40.
- **Consola:** `./bin/chatcorp-client -server https://10.10.0.194:9443 -ca ../certs/ca.crt -u ana.perez`
  (comandos `/canal general`, `/dm luis.mora`, `/salir`).

## 4. Red
- Packet Tracer: `network/packet-tracer/00_GUIA_CONSTRUCCION.md`
- Raspberry Pi + OpenWrt: `network/openwrt/README.md`

## 5. Pruebas y estadística
Ver la sección "Pruebas" del `README.md` y `research/README.md`.

## 6. Problemas frecuentes
| Síntoma | Causa | Solución |
|---|---|---|
| `JWT_SECRET es obligatorio` al iniciar Go | Se arrancó Go a mano sin cargar `.env` | Use `python scripts/iniciar.py` (carga el `.env` solo) |
| "Estos puertos ya están en uso" | Quedó abierto otro ChatCorp | Ciérrelo con Ctrl+C; o en Windows `netstat -ano \| findstr :9443` y `taskkill /PID <n> /F` |
| `run-all.sh` termina sin mensajes en Git Bash; `C:/Program Files/Git/C=EC/...` | Git Bash convierte `-subj /C=EC/...` en ruta de Windows | Corregido (`MSYS_NO_PATHCONV=1` en `gen-certs.sh`); mejor use `iniciar.py` |
| No se crea `server.crt`; `-extfile /dev/fd/63` | openssl de Windows no lee la sustitución de procesos de bash | Corregido (se escribe `server.ext`); `iniciar.py` no usa openssl |
| `FileNotFoundError: '/c/Users/.../server.crt'` | Rutas de Git Bash que Python para Windows no entiende | Corregido: `iniciar.py` usa rutas nativas (`C:\...`) aunque el `.env` tenga rutas viejas |
| `$'\r': command not found` | Archivos con finales de línea de Windows (CRLF) | `.gitattributes` fuerza LF en `.sh`; `iniciar.py` y las pruebas leen `.env` con CRLF sin problema |
| `python3` abre la Microsoft Store | En Windows `python3` es un acceso directo | Use `python` (o `py`) |
| `UnicodeEncodeError` al ver ✔/✘ en la consola | La consola de Windows usa cp1252 | Corregido: los scripts fuerzan UTF-8 |
| Otras PC no abren `https://IP:9443` | Firewall de Windows o certificado sin esa IP | `iniciar.py --red` y la regla `New-NetFirewallRule` de la sección 1.1 |
| 503 "Servicio de autenticación no disponible" | FastAPI caído o puerto 8443 bloqueado | Revisar FastAPI y el firewall del host |
| Todos los tokens dan 401 | `JWT_SECRET` distinto en Go y FastAPI | Usar el mismo `.env` |
| `no se pudo descifrar (¿clave MSG_KEY distinta?)` | Se cambió `MSG_KEY` | Restaurar la clave original (sin ella los mensajes no se recuperan) |
| `certificate verify failed` | El cliente no confía en la CA | Instalar `certs/ca.crt` o pasar `-ca` |
| `go: downloading go1.27…` | Versión de Go antigua | `GOTOOLCHAIN=local go build …` (el módulo pide Go 1.22) |
