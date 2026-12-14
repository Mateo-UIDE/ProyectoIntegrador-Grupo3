#!/usr/bin/env bash
# Crea el archivo .env con secretos aleatorios (no se sube a Git).
# Uso: ./scripts/gen-env.sh   → luego edite ADMIN_PASSWORD y las IPs si es necesario.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then echo ".env ya existe; no se sobrescribe."; exit 0; fi
cat > .env <<EOF
# --- Secretos (generados aleatoriamente; NO subir a Git) ---
JWT_SECRET=$(openssl rand -hex 32)
SERVICE_API_KEY=$(openssl rand -hex 24)
MSG_KEY=$(openssl rand -hex 32)
ADMIN_USERNAME=admin.ti
ADMIN_PASSWORD=Cambiar$(openssl rand -hex 4)A1

# --- Red (despliegue en VLAN 30 de la Matriz) ---
# Servidor Go:   10.10.0.194   (puertos 9443 HTTPS, 9080 → 308)
# FastAPI:       10.10.0.195   (puertos 8443 HTTPS, 8080 → 308)
# En una sola máquina de laboratorio use localhost en ambos.
AUTH_URL=https://localhost:8443
AUTH_PUBLIC_HOST=localhost
CHAT_PUBLIC_HOST=localhost
TRUSTED_PROXIES=127.0.0.1
CORS_ORIGINS=https://localhost:9443
EOF
chmod 600 .env
echo "Creado .env (contraseña inicial del admin: ver ADMIN_PASSWORD)"
