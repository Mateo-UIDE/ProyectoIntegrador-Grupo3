"""Configuración del servicio de autenticación.

Todos los secretos se leen de variables de entorno: nunca se escriben en el código.
"""
import os
import secrets


class Settings:
    def __init__(self) -> None:
        # Clave de firma HS256 compartida con el servicio Go (256 bits).
        self.jwt_secret: str = os.environ.get("JWT_SECRET") or secrets.token_hex(32)
        self.jwt_issuer: str = os.environ.get("JWT_ISSUER", "auth-service")
        self.jwt_minutes: int = int(os.environ.get("JWT_MINUTES", "15"))

        # Clave que el servicio Go presenta para usar /auth/introspect.
        self.service_api_key: str = os.environ.get("SERVICE_API_KEY") or secrets.token_hex(16)

        self.db_path: str = os.environ.get("AUTH_DB", "usuarios.db")

        # Política de bloqueo por intentos fallidos.
        self.max_failed: int = int(os.environ.get("MAX_FAILED", "5"))
        self.lock_minutes: int = int(os.environ.get("LOCK_MINUTES", "15"))
        # Cuentas nuevas permitidas por IP cada 15 minutos.
        self.max_registros_ip: int = int(os.environ.get("MAX_REGISTROS_IP", "10"))

        # Administrador inicial (solo si se definen ambas variables).
        self.admin_user: str | None = os.environ.get("ADMIN_USERNAME")
        self.admin_password: str | None = os.environ.get("ADMIN_PASSWORD")

        # Red / TLS
        self.host: str = os.environ.get("AUTH_HOST", "0.0.0.0")
        self.https_port: int = int(os.environ.get("AUTH_HTTPS_PORT", "8443"))
        self.http_port: int = int(os.environ.get("AUTH_HTTP_PORT", "8080"))
        self.public_host: str = os.environ.get("AUTH_PUBLIC_HOST", "localhost")
        self.tls_cert: str = os.environ.get("TLS_CERT", "../certs/server.crt")
        self.tls_key: str = os.environ.get("TLS_KEY", "../certs/server.key")

        # IPs de proxies de confianza (el servidor Go) cuyo X-Forwarded-For se acepta.
        self.trusted_proxies: set[str] = {
            o.strip() for o in os.environ.get("TRUSTED_PROXIES", "127.0.0.1").split(",") if o.strip()
        }

        # Orígenes permitidos para CORS (el cliente web lo sirve Go).
        self.cors_origins: list[str] = [
            o.strip() for o in os.environ.get("CORS_ORIGINS", "https://localhost:9443").split(",") if o.strip()
        ]


settings = Settings()
