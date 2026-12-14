"""Hash de contraseñas (Argon2id), emisión/validación de JWT y dependencias de autorización."""
import time
import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from .config import settings
from .db import auditar, transaccion

# Argon2id: 64 MiB de memoria, 3 iteraciones, 2 hilos, salt aleatorio de 16 bytes por contraseña.
ph = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)

# Hash señuelo: se verifica contra él cuando el usuario no existe, para que el
# tiempo de respuesta no revele qué usuarios están registrados.
_HASH_SENUELO = ph.hash("senuelo-que-nunca-coincide")

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_password(password: str) -> str:
    return ph.hash(password)


def verificar_password(password_hash: str | None, password: str) -> bool:
    try:
        ph.verify(password_hash or _HASH_SENUELO, password)
        return password_hash is not None
    except (VerifyMismatchError, InvalidHashError):
        return False


def necesita_rehash(password_hash: str) -> bool:
    return ph.check_needs_rehash(password_hash)


def emitir_token(username: str, rol: str, sede: str) -> tuple[str, int]:
    ahora = int(time.time())
    exp = ahora + settings.jwt_minutes * 60
    payload = {
        "sub": username,
        "rol": rol,
        "sede": sede,
        "iss": settings.jwt_issuer,
        "iat": ahora,
        "exp": exp,
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return token, exp - ahora


def token_revocado(jti: str) -> bool:
    with transaccion() as con:
        fila = con.execute("SELECT 1 FROM tokens_revocados WHERE jti=?", (jti,)).fetchone()
        return fila is not None


def decodificar(token: str) -> dict:
    """Valida firma, algoritmo, emisor y expiración. Lanza 401 si algo falla."""
    try:
        datos = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],  # lista blanca: rechaza alg=none y cualquier otro
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "sub", "iss", "jti"]},
        )
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Su sesión expiró o no es válida. Inicie sesión de nuevo.",
                            headers={"WWW-Authenticate": "Bearer"})
    if token_revocado(datos["jti"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "La sesión se cerró. Inicie sesión de nuevo.",
                            headers={"WWW-Authenticate": "Bearer"})
    return datos


def usuario_actual(token: str = Depends(oauth2)) -> dict:
    datos = decodificar(token)
    with transaccion() as con:
        u = con.execute("SELECT username, rol, sede, activo FROM usuarios WHERE username=?",
                        (datos["sub"],)).fetchone()
    if u is None or not u["activo"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Su sesión expiró o no es válida. Inicie sesión de nuevo.")
    # El rol se toma de la base de datos: un cambio de rol surte efecto de inmediato.
    return {"username": u["username"], "rol": u["rol"], "sede": u["sede"], "jti": datos["jti"], "exp": datos["exp"]}


def require_role(*roles: str):
    """Middleware RBAC: responde 403 si el rol del usuario no está permitido."""
    def dependencia(usuario: dict = Depends(usuario_actual)) -> dict:
        if usuario["rol"] not in roles:
            auditar("ACCESO_DENEGADO", usuario["username"], f"rol={usuario['rol']}")
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tiene permisos para esta acción.")
        return usuario
    return dependencia
