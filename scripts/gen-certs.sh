#!/usr/bin/env bash
# Genera una CA propia del laboratorio y un certificado de servidor válido para
# las IPs y nombres de los servidores (VLAN 30 – Servidores, sede Matriz).
# Uso: ./scripts/gen-certs.sh [IP_extra ...]
set -euo pipefail
# Git Bash (Windows) convierte todo argumento que empieza con "/" en una ruta de Windows:
# "-subj /C=EC/..." llegaba a openssl como "C:/Program Files/Git/C=EC/...". Se desactiva.
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
# Alternativa recomendada en cualquier sistema: python scripts/iniciar.py (no necesita openssl).
cd "$(dirname "$0")/.."
mkdir -p certs && cd certs

SAN="DNS:localhost,DNS:chatcorp.gta1.local,DNS:auth.gta1.local,IP:127.0.0.1,IP:10.10.0.194,IP:10.10.0.195"
for ip in "$@"; do SAN="$SAN,IP:$ip"; done

if [[ ! -f ca.key ]]; then
  openssl req -x509 -newkey rsa:3072 -nodes -days 365 -sha256 \
    -subj "/C=EC/O=Teamwhite/CN=ChatCorp Lab CA" -keyout ca.key -out ca.crt \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash"
fi
openssl req -newkey rsa:2048 -nodes -sha256 -subj "/C=EC/O=Teamwhite/CN=chatcorp.gta1.local" \
  -keyout server.key -out server.csr
# Las extensiones van a un archivo real: con "<(printf …)" bash crea /dev/fd/63, que el openssl
# de Windows no puede abrir (el certificado del servidor no se generaba).
printf "subjectAltName=%s\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n" "$SAN" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -sha256 \
  -extfile server.ext -out server.crt
rm -f server.csr server.ext
chmod 600 ca.key server.key
echo "Certificados en certs/: ca.crt (instalar como confiable en los clientes), server.crt, server.key"
echo "SAN: $SAN"
