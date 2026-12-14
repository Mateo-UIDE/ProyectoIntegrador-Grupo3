#!/usr/bin/env bash
# Atajo para Linux, macOS y Git Bash: delega en scripts/iniciar.py, que funciona igual en todos los
# sistemas (no depende de openssl, curl ni de cómo Git Bash convierte rutas en Windows).
# Uso: ./scripts/run-all.sh [--red] [--ip 10.10.0.194] [--max-mensajes N]
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
# En Windows, "python3" suele ser un acceso directo a la Microsoft Store que no ejecuta nada.
for py in python3 python py; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    exec "$py" "$RAIZ/scripts/iniciar.py" "$@"
  fi
done
echo "No se encontró Python 3.10 o superior. Instálelo desde https://www.python.org/downloads/" >&2
exit 1
