#!/usr/bin/env python3
"""Arranca ChatCorp (FastAPI + servidor Go) en Windows, Linux o macOS con un solo comando.

    Windows (PowerShell o CMD):  python scripts\\iniciar.py
    Linux / macOS / Git Bash:    python3 scripts/iniciar.py

Opciones:
    --red              Permite que otras computadoras de la red entren al chat (muestra la URL y la IP).
    --ip 10.10.0.194   Agrega una IP al certificado (se puede repetir). Con --red se agrega sola la IP local.
    --max-mensajes N   Antiflood por usuario cada 10 s (amplíelo SOLO para las mediciones de Estadística).

Este script reemplaza a run-all.sh, gen-certs.sh y gen-env.sh: no depende de bash, openssl ni curl.
Así se evitan los problemas de Git Bash en Windows: conversión de rutas, /dev/fd y rutas /c/Users.
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# La consola de Windows usa cp1252 por defecto: sin esto, imprimir ✔, ✘ o → produce UnicodeEncodeError.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")


RAIZ = Path(__file__).resolve().parent.parent  # ruta nativa del sistema (C:\... en Windows)
CERTS = RAIZ / "certs"
ENV = RAIZ / ".env"
ES_WINDOWS = os.name == "nt"
PUERTOS = {"auth HTTPS": 8443, "auth HTTP": 8080, "chat HTTPS": 9443, "chat HTTP": 9080}
SAN_BASE_DNS = ["localhost", "chatcorp.gta1.local", "auth.gta1.local"]
SAN_BASE_IP = ["127.0.0.1", "10.10.0.194", "10.10.0.195"]


def info(msg: str) -> None:
    print(f"[ChatCorp] {msg}", flush=True)


def salir(msg: str, codigo: int = 1) -> None:
    print(f"\n[ChatCorp] ERROR: {msg}\n", file=sys.stderr, flush=True)
    sys.exit(codigo)


# --------------------------------------------------------------------------- requisitos

def revisar_requisitos() -> str:
    if sys.version_info < (3, 10):
        salir(f"Se necesita Python 3.10 o superior (tiene {sys.version.split()[0]}).")
    faltan = []
    for modulo, paquete in (("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("jwt", "pyjwt"),
                            ("argon2", "argon2-cffi"), ("multipart", "python-multipart"),
                            ("cryptography", "cryptography")):
        try:
            __import__(modulo)
        except ImportError:
            faltan.append(paquete)
    if faltan:
        salir("Faltan paquetes de Python: " + ", ".join(faltan) + ".\n  Instálelos con:\n    "
              f'"{sys.executable}" -m pip install -r auth-service/requirements.txt')
    go = shutil.which("go")
    if not go:
        salir("No se encontró Go. Instálelo desde https://go.dev/dl/ (versión 1.22 o superior) "
              "y abra una terminal nueva.")
    return go


def revisar_puertos(host_auth: str) -> None:
    ocupados = []
    for nombre, puerto in PUERTOS.items():
        host = host_auth if nombre.startswith("auth") else "0.0.0.0"
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not ES_WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, puerto))
            except OSError:
                ocupados.append(f"{puerto} ({nombre})")
    if ocupados:
        pista = ("netstat -ano | findstr :9443   y luego   taskkill /PID <número> /F" if ES_WINDOWS
                 else "lsof -i :9443   y luego   kill <PID>")
        salir("Estos puertos ya están en uso: " + ", ".join(ocupados) +
              ".\n  Probablemente quedó abierto otro ChatCorp. Ciérrelo con Ctrl+C en su ventana, o busque el "
              f"proceso con:\n    {pista}")


# --------------------------------------------------------------------------- certificados

def ip_local() -> str | None:
    """IP de esta computadora en la red local (no envía tráfico)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            return None if ip.startswith("127.") else ip
    except OSError:
        return None


def _escribir_clave(ruta: Path, clave) -> None:
    from cryptography.hazmat.primitives import serialization
    ruta.write_bytes(clave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                         serialization.NoEncryption()))
    try:
        ruta.chmod(0o600)
    except OSError:
        pass  # en Windows los permisos se manejan distinto


def certificados(ips_extra: list[str]) -> None:
    """Crea (o reutiliza) la CA del laboratorio y un certificado de servidor con todas las IP necesarias."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    CERTS.mkdir(exist_ok=True)
    ca_crt, ca_key, srv_crt, srv_key = (CERTS / n for n in ("ca.crt", "ca.key", "server.crt", "server.key"))
    ahora = datetime.now(timezone.utc)
    ips = list(dict.fromkeys(SAN_BASE_IP + ips_extra))

    # 1. CA: se conserva si ya existe, para que los equipos que ya la instalaron sigan confiando
    if ca_crt.exists() and ca_key.exists():
        ca = x509.load_pem_x509_certificate(ca_crt.read_bytes())
        clave_ca = serialization.load_pem_private_key(ca_key.read_bytes(), password=None)
    else:
        info("Creando la autoridad certificadora del laboratorio (certs/ca.crt)…")
        clave_ca = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        nombre = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "EC"),
                            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Teamwhite"),
                            x509.NameAttribute(NameOID.COMMON_NAME, "ChatCorp Lab CA")])
        ca = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre)
              .public_key(clave_ca.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(ahora - timedelta(minutes=5)).not_valid_after(ahora + timedelta(days=365))
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                           data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                           crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(clave_ca.public_key()), critical=False)
              .sign(clave_ca, hashes.SHA256()))
        _escribir_clave(ca_key, clave_ca)
        ca_crt.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        srv_crt.unlink(missing_ok=True)  # un certificado firmado por otra CA ya no sirve

    # 2. Certificado del servidor: se regenera si falta, vence pronto o no incluye alguna IP pedida
    if srv_crt.exists() and srv_key.exists():
        actual = x509.load_pem_x509_certificate(srv_crt.read_bytes())
        san = actual.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        ips_actuales = {str(i) for i in san.get_values_for_type(x509.IPAddress)}
        vence = actual.not_valid_after_utc
        if set(ips) <= ips_actuales and vence - ahora > timedelta(days=7) and actual.issuer == ca.subject:
            return
        info("Actualizando certificado del servidor (IP nuevas o próximo a vencer)…")
    else:
        info("Creando certificado del servidor (certs/server.crt)…")
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    alt = [x509.DNSName(d) for d in SAN_BASE_DNS] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "EC"),
                                     x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Teamwhite"),
                                     x509.NameAttribute(NameOID.COMMON_NAME, "chatcorp.gta1.local")]))
            .issuer_name(ca.subject).public_key(clave.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(ahora - timedelta(minutes=5)).not_valid_after(ahora + timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=True,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(clave.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(clave_ca.public_key()), critical=False)
            .sign(clave_ca, hashes.SHA256()))
    _escribir_clave(srv_key, clave)
    srv_crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    info("Certificado válido para: " + ", ".join(SAN_BASE_DNS + ips))


# --------------------------------------------------------------------------- .env

def leer_env() -> dict[str, str]:
    """Lee el .env tolerando finales de línea de Windows (CRLF), comillas y comentarios."""
    datos: dict[str, str] = {}
    for linea in ENV.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valor = valor.split(" #", 1)[0].strip().strip('"').strip("'")
        datos[clave.strip()] = valor
    return datos


def crear_env() -> None:
    clave_admin = "Cambiar" + secrets.token_hex(4) + "A1"
    ENV.write_text(
        "# --- Secretos generados al instalar (NO subir a Git) ---\n"
        f"JWT_SECRET={secrets.token_hex(32)}\n"
        f"SERVICE_API_KEY={secrets.token_hex(24)}\n"
        f"MSG_KEY={secrets.token_hex(32)}\n"
        "ADMIN_USERNAME=admin.ti\n"
        f"ADMIN_PASSWORD={clave_admin}\n"
        "\n# --- Despliegue en dos servidores (VLAN 30), ver docs/MANUAL_INSTALACION.md ---\n"
        "# AUTH_URL=https://10.10.0.195:8443\n"
        "# TRUSTED_PROXIES=10.10.0.194\n",
        encoding="utf-8", newline="\n")
    try:
        ENV.chmod(0o600)
    except OSError:
        pass
    info(f"Creado .env con secretos aleatorios. Administrador inicial: admin.ti / {clave_admin}")


# --------------------------------------------------------------------------- arranque

def esperar_salud(url: str, proceso: subprocess.Popen, nombre: str, segundos: int = 40) -> None:
    ctx = ssl.create_default_context(cafile=str(CERTS / "ca.crt"))
    fin = time.time() + segundos
    while time.time() < fin:
        if proceso.poll() is not None:
            salir(f"{nombre} se cerró al arrancar (código {proceso.returncode}). El error está justo arriba.")
        try:
            with urllib.request.urlopen(url, context=ctx, timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:  # noqa: BLE001 - todavía arrancando
            time.sleep(0.5)
    salir(f"{nombre} no respondió en {segundos} s en {url}.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Arranca ChatCorp en esta computadora.")
    ap.add_argument("--red", action="store_true", help="aceptar conexiones de otras computadoras")
    ap.add_argument("--ip", action="append", default=[], help="IP extra para el certificado")
    ap.add_argument("--max-mensajes", type=int, help="antiflood (solo para mediciones)")
    args = ap.parse_args()

    # Ctrl+C, cerrar la ventana (SIGHUP / CTRL_BREAK en Windows) o un "kill" detienen los DOS servicios.
    # Se instala explícitamente porque, si el script se lanza en segundo plano, puede heredar SIGINT ignorado.
    def detener(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT, signal.default_int_handler)
    for nombre in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, nombre):
            signal.signal(getattr(signal, nombre), detener)

    go = revisar_requisitos()
    host_auth = "127.0.0.1"  # FastAPI no se expone: los clientes solo hablan con Go (9443)
    revisar_puertos(host_auth)

    ips = list(args.ip)
    local = ip_local()
    if args.red and local:
        ips.append(local)
    certificados(ips)
    if not ENV.exists():
        crear_env()
    cfg = leer_env()

    entorno = {**os.environ, **cfg}
    entorno.update({
        # Rutas nativas (C:\... en Windows): Python y Go las entienden sin conversión
        "TLS_CERT": str(CERTS / "server.crt"), "TLS_KEY": str(CERTS / "server.key"),
        "AUTH_CA": str(CERTS / "ca.crt"), "AUTH_DB": str(RAIZ / "auth-service" / "usuarios.db"),
        "AUTH_HOST": cfg.get("AUTH_HOST", host_auth),
        "AUTH_URL": cfg.get("AUTH_URL", "https://localhost:8443"),
        "TRUSTED_PROXIES": cfg.get("TRUSTED_PROXIES", "127.0.0.1"),
        "CHAT_DATA": str(RAIZ / "app-go" / "data" / "mensajes.jsonl"),
        "CHAT_METRICS": str(RAIZ / "app-go" / "data" / "metricas_servidor.csv"),
        "CHAT_AUDIT": str(RAIZ / "app-go" / "data" / "auditoria_chat.log"),
        "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
    })
    # Host al que redirige http://…:9080 → https://…:9443
    publico = (args.ip or [local])[0] if args.red and (args.ip or local) else "localhost"
    entorno["CHAT_PUBLIC_HOST"] = cfg.get("CHAT_PUBLIC_HOST", publico)
    if args.max_mensajes:
        entorno["CHAT_MAX_MENSAJES"] = str(args.max_mensajes)
    (RAIZ / "app-go" / "data").mkdir(parents=True, exist_ok=True)

    procesos: list[subprocess.Popen] = []
    try:
        info("Iniciando el servicio de autenticación (FastAPI)…")
        auth = subprocess.Popen([sys.executable, "run.py"], cwd=RAIZ / "auth-service", env=entorno)
        procesos.append(auth)
        esperar_salud("https://localhost:8443/health", auth, "El servicio de autenticación")

        info("Compilando el servidor y el cliente Go…")
        ext = ".exe" if ES_WINDOWS else ""
        for prog in ("server", "client"):
            r = subprocess.run([go, "build", "-o", str(RAIZ / "app-go" / "bin" / f"chatcorp-{prog}{ext}"),
                                f"./cmd/{prog}"], cwd=RAIZ / "app-go", env=entorno)
            if r.returncode != 0:
                salir("La compilación de Go falló (ver el error arriba).")

        info("Iniciando el servidor de chat (Go)…")
        chat = subprocess.Popen([str(RAIZ / "app-go" / "bin" / f"chatcorp-server{ext}")],
                                cwd=RAIZ / "app-go", env=entorno)
        procesos.append(chat)
        esperar_salud("https://localhost:9443/health", chat, "El servidor de chat")

        print("\n" + "=" * 66)
        print("  ChatCorp está funcionando")
        print("  En esta computadora:   https://localhost:9443")
        if args.red and local:
            print(f"  Desde otra computadora: https://{local}:9443")
            if ES_WINDOWS:
                print("  (abra el puerto una vez, en PowerShell como administrador:")
                print('   New-NetFirewallRule -DisplayName "ChatCorp" -Direction Inbound -Protocol TCP '
                      "-LocalPort 9443,9080 -Action Allow)")
        print(f"  Administrador: {cfg.get('ADMIN_USERNAME', 'admin.ti')} (contraseña en el archivo .env)")
        print("  Primera vez: instale certs/ca.crt como entidad de confianza o acepte el aviso del navegador.")
        print("  Para detener: Ctrl+C")
        print("=" * 66 + "\n", flush=True)

        while all(p.poll() is None for p in procesos):
            time.sleep(1)
        caido = next(p for p in procesos if p.poll() is not None)
        salir(f"{'El servicio de autenticación' if caido is auth else 'El servidor de chat'} se detuvo "
              f"(código {caido.returncode}). Se cierra el otro servicio.")
    except KeyboardInterrupt:
        info("Deteniendo ChatCorp…")
    finally:
        for p in reversed(procesos):
            if p.poll() is None:
                p.terminate()
        for p in procesos:
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    main()
