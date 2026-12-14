"""Microservicio de autenticación de ChatCorp (FastAPI).

Endpoints públicos:  POST /auth/register, POST /auth/login, GET /health
Con token:           GET /users/me, GET /users/directory, POST /auth/logout
Con token:           POST /auth/refresh (renueva la sesión sin volver a escribir la clave)
Solo servicio Go:    POST /auth/introspect, GET /internal/usuarios/{u}  (cabecera X-Service-Key)
Solo admin:          GET /admin/users, GET /admin/stats, GET /admin/audit,
                     PATCH /admin/users/{u}/role, PATCH /admin/users/{u}/active
"""
import time
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm

from . import security
from .config import settings
from .db import ahora, auditar, inicializar, transaccion
from .schemas import IntrospectIn, RegistroIn, RolIn, TokenOut, UsuarioOut


ERROR_LOGIN = "Usuario o contraseña incorrectos."

# Límite por IP (complementa el bloqueo por cuenta y evita que un atacante
# pruebe muchas cuentas desde la misma máquina).
_FALLOS_POR_IP: dict[str, deque] = defaultdict(deque)
MAX_FALLOS_IP = 20
VENTANA_IP = 15 * 60

# Límite de registros por IP: evita la creación masiva de cuentas falsas.
_REGISTROS_POR_IP: dict[str, deque] = defaultdict(deque)
MAX_REGISTROS_IP = settings.max_registros_ip
VENTANA_REGISTRO = 15 * 60


def arrancar() -> None:
    inicializar()
    if settings.admin_user and settings.admin_password:
        with transaccion() as con:
            existe = con.execute("SELECT 1 FROM usuarios WHERE username=?", (settings.admin_user,)).fetchone()
            if not existe:
                con.execute(
                    "INSERT INTO usuarios (username, password_hash, rol, sede, creado_en) VALUES (?,?,?,?,?)",
                    (settings.admin_user, security.hash_password(settings.admin_password), "admin", "matriz", ahora()),
                )
                creado = True
            else:
                creado = False
        if creado:
            auditar("ADMIN_INICIAL_CREADO", settings.admin_user)


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    arrancar()
    yield


app = FastAPI(title="ChatCorp – Servicio de autenticación", version="1.0.0", lifespan=ciclo_de_vida)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def cabeceras_seguridad(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "no-store"
    return resp


_CAMPOS = {"username": "usuario", "password": "contraseña", "sede": "sede", "rol": "rol", "token": "token"}


def _mensaje_error(err: dict) -> tuple[str, str]:
    """Traduce un error de validación de Pydantic a (campo, mensaje en español).
    Nunca devuelve el valor recibido: en el registro sería la contraseña en texto plano."""
    campo = next((str(x) for x in reversed(err.get("loc", ())) if isinstance(x, str) and x != "body"), "")
    tipo = err.get("type", "")
    msg = str(err.get("msg", ""))
    if tipo == "value_error":
        msg = msg.removeprefix("Value error, ")
        if msg.startswith("password::"):
            return "password", msg.removeprefix("password::")
        return campo, msg
    if tipo == "missing":
        return campo, f"El campo {_CAMPOS.get(campo, campo)} es obligatorio."
    if tipo == "literal_error" and campo == "sede":
        return campo, "Seleccione una sede válida: Matriz o Sucursal."
    if tipo == "literal_error" and campo == "rol":
        return campo, "El rol debe ser estandar o admin."
    if tipo.startswith("json"):
        return "", "La solicitud no tiene un formato JSON válido."
    if tipo in ("string_type", "bool_parsing", "bool_type", "int_parsing"):
        return campo, f"El valor de {_CAMPOS.get(campo, campo)} no tiene el formato correcto."
    return campo, "Datos de entrada no válidos."


@app.exception_handler(RequestValidationError)
async def errores_validacion(request: Request, exc: RequestValidationError):
    errores: dict[str, str] = {}
    for e in exc.errors():
        campo, msg = _mensaje_error(e)
        errores.setdefault(campo or "general", msg)
    if request.url.path == "/auth/login" and ("username" in errores or "password" in errores):
        errores = {"general": "Escriba su usuario y su contraseña."}
    primero = next(iter(errores.values()), "Datos de entrada no válidos.")
    return JSONResponse(status_code=422, content={"detail": primero, "errores": errores})


def _ip(request: Request) -> str:
    """IP real del cliente. Solo se cree a X-Forwarded-For si la petición viene del
    servidor Go (proxy de confianza); así nadie puede falsificar su IP."""
    directa = request.client.host if request.client else "desconocida"
    if directa in settings.trusted_proxies:
        reenviada = request.headers.get("x-forwarded-for", "")
        if reenviada:
            return reenviada.split(",")[-1].strip()
    return directa


def _ip_bloqueada(ip: str) -> bool:
    q = _FALLOS_POR_IP[ip]
    limite = time.time() - VENTANA_IP
    while q and q[0] < limite:
        q.popleft()
    return len(q) >= MAX_FALLOS_IP


@app.get("/health")
def health():
    return {"estado": "ok", "servicio": "auth-service", "hora": ahora()}


@app.post("/auth/register", status_code=201)
def registrar(datos: RegistroIn, request: Request):
    ip = _ip(request)
    q = _REGISTROS_POR_IP[ip]
    while q and q[0] < time.time() - VENTANA_REGISTRO:
        q.popleft()
    if len(q) >= MAX_REGISTROS_IP:
        auditar("REGISTRO_RECHAZADO_LIMITE_IP", datos.username, None, ip)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Se crearon demasiadas cuentas desde este equipo. Intente de nuevo en 15 minutos.")
    with transaccion() as con:
        if con.execute("SELECT 1 FROM usuarios WHERE username=?", (datos.username,)).fetchone():
            raise HTTPException(status.HTTP_409_CONFLICT, "Ese nombre de usuario ya está en uso. Elija otro.")
        # El rol siempre es 'estandar': solo un administrador puede ascender a alguien.
        con.execute(
            "INSERT INTO usuarios (username, password_hash, rol, sede, creado_en) VALUES (?,?,'estandar',?,?)",
            (datos.username, security.hash_password(datos.password), datos.sede, ahora()),
        )
    q.append(time.time())
    auditar("REGISTRO", datos.username, f"sede={datos.sede}", ip)
    return {"mensaje": "Cuenta creada. Ya puede iniciar sesión.", "username": datos.username, "rol": "estandar", "sede": datos.sede}


@app.post("/auth/login", response_model=TokenOut)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
    ip = _ip(request)
    username = form.username.strip().lower()
    if _ip_bloqueada(ip):
        auditar("LOGIN_RECHAZADO_IP_BLOQUEADA", username, None, ip)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos fallidos desde este equipo. Intente de nuevo en 15 minutos.")

    with transaccion() as con:
        u = con.execute("SELECT * FROM usuarios WHERE username=?", (username,)).fetchone()

        if u is not None and u["bloqueado_hasta"]:
            hasta = datetime.fromisoformat(u["bloqueado_hasta"])
            if hasta > datetime.now(timezone.utc):
                auditar("LOGIN_RECHAZADO_CUENTA_BLOQUEADA", username, None, ip)
                minutos = max(1, -(-int((hasta - datetime.now(timezone.utc)).total_seconds()) // 60))
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                    f"Cuenta bloqueada por varios intentos fallidos. Intente de nuevo en "
                                    f"{minutos} {'minuto' if minutos == 1 else 'minutos'}.")

        ok = security.verificar_password(u["password_hash"] if u else None, form.password)
        if not ok or not u["activo"]:
            _FALLOS_POR_IP[ip].append(time.time())
            if u is not None:
                intentos = u["intentos_fallidos"] + 1
                bloqueo = None
                if intentos >= settings.max_failed:
                    bloqueo = (datetime.now(timezone.utc) + timedelta(minutes=settings.lock_minutes)).isoformat(timespec="seconds")
                    intentos = 0
                con.execute("UPDATE usuarios SET intentos_fallidos=?, bloqueado_hasta=? WHERE id=?",
                            (intentos, bloqueo, u["id"]))
                con.commit()
                auditar("CUENTA_BLOQUEADA" if bloqueo else f"LOGIN_FALLIDO_{intentos}", username, None, ip)
            else:
                auditar("LOGIN_FALLIDO_USUARIO_INEXISTENTE", username, None, ip)
            # Mismo mensaje para usuario inexistente y contraseña incorrecta.
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, ERROR_LOGIN, headers={"WWW-Authenticate": "Bearer"})

        con.execute("UPDATE usuarios SET intentos_fallidos=0, bloqueado_hasta=NULL, ultimo_acceso=? WHERE id=?",
                    (ahora(), u["id"]))
        if security.necesita_rehash(u["password_hash"]):
            con.execute("UPDATE usuarios SET password_hash=? WHERE id=?",
                        (security.hash_password(form.password), u["id"]))

    token, expira = security.emitir_token(u["username"], u["rol"], u["sede"])
    auditar("LOGIN_EXITOSO", username, None, ip)
    return TokenOut(access_token=token, expires_in=expira, rol=u["rol"], sede=u["sede"])


@app.post("/auth/logout")
def logout(usuario: dict = Depends(security.usuario_actual)):
    with transaccion() as con:
        con.execute("INSERT OR IGNORE INTO tokens_revocados (jti, expira_en) VALUES (?,?)",
                    (usuario["jti"], usuario["exp"]))
        con.execute("DELETE FROM tokens_revocados WHERE expira_en < ?", (int(time.time()),))
    auditar("LOGOUT", usuario["username"])
    return {"mensaje": "Sesión cerrada."}


@app.post("/auth/refresh", response_model=TokenOut)
def renovar(usuario: dict = Depends(security.usuario_actual)):
    """Sesión deslizante: mientras la persona usa el chat, el cliente pide un token nuevo
    antes de que venza el actual; el anterior queda revocado. Así no se le expulsa cada
    15 minutos, y una sesión abandonada sigue caducando sola."""
    token, expira = security.emitir_token(usuario["username"], usuario["rol"], usuario["sede"])
    with transaccion() as con:
        con.execute("INSERT OR IGNORE INTO tokens_revocados (jti, expira_en) VALUES (?,?)",
                    (usuario["jti"], usuario["exp"]))
    return TokenOut(access_token=token, expires_in=expira, rol=usuario["rol"], sede=usuario["sede"])


@app.post("/auth/introspect")
def introspect(datos: IntrospectIn, x_service_key: str | None = Header(default=None)):
    """Usado por el servicio Go para confirmar que una sesión sigue activa (no revocada,
    usuario activo, rol vigente). Requiere la clave de servicio."""
    if x_service_key != settings.service_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Servicio no autorizado.")
    try:
        usuario = security.usuario_actual(datos.token)
    except HTTPException:
        return {"active": False}
    return {"active": True, "sub": usuario["username"], "rol": usuario["rol"],
            "sede": usuario["sede"], "exp": usuario["exp"]}


@app.get("/internal/usuarios/{username}")
def usuario_existe(username: str, x_service_key: str | None = Header(default=None)):
    """Usado por Go antes de abrir un chat privado: el destinatario debe existir y estar activo.
    Sin esto, alguien podría escribirle a un nombre aún no registrado y quien lo registre
    después leería esos mensajes."""
    if x_service_key != settings.service_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Servicio no autorizado.")
    with transaccion() as con:
        u = con.execute("SELECT username, sede, activo FROM usuarios WHERE username=?",
                        (username.strip().lower(),)).fetchone()
    if u is None:
        return {"existe": False, "activo": False}
    return {"existe": True, "activo": bool(u["activo"]), "username": u["username"], "sede": u["sede"]}


@app.get("/users/me", response_model=UsuarioOut)
def yo(usuario: dict = Depends(security.usuario_actual)):
    return UsuarioOut(**{k: usuario[k] for k in ("username", "rol", "sede")})


@app.get("/users/directory")
def directorio(usuario: dict = Depends(security.usuario_actual)):
    """Lista de contactos para iniciar chats privados: solo nombre y sede (minimización de datos)."""
    with transaccion() as con:
        filas = con.execute("SELECT username, sede FROM usuarios WHERE activo=1 ORDER BY username").fetchall()
    return [dict(f) for f in filas]


# ----------------------------- Administración (RBAC) -----------------------------

@app.get("/admin/users")
def listar_usuarios(admin: dict = Depends(security.require_role("admin"))):
    with transaccion() as con:
        filas = con.execute(
            "SELECT id, username, rol, sede, activo, creado_en, ultimo_acceso FROM usuarios ORDER BY username").fetchall()
    auditar("ADMIN_LISTAR_USUARIOS", admin["username"])
    return [dict(f) for f in filas]  # nunca incluye password_hash


@app.get("/admin/stats")
def estadisticas(admin: dict = Depends(security.require_role("admin"))):
    with transaccion() as con:
        c = lambda sql: con.execute(sql).fetchone()[0]
        return {
            "usuarios_registrados": c("SELECT COUNT(*) FROM usuarios"),
            "usuarios_activos": c("SELECT COUNT(*) FROM usuarios WHERE activo=1"),
            "por_sede": {r["sede"]: r["n"] for r in con.execute("SELECT sede, COUNT(*) n FROM usuarios GROUP BY sede")},
            "logins_exitosos": c("SELECT COUNT(*) FROM auditoria WHERE evento='LOGIN_EXITOSO'"),
            "logins_fallidos": c("SELECT COUNT(*) FROM auditoria WHERE evento LIKE 'LOGIN_FALLIDO%'"),
            "bloqueos": c("SELECT COUNT(*) FROM auditoria WHERE evento='CUENTA_BLOQUEADA'"),
            "accesos_denegados": c("SELECT COUNT(*) FROM auditoria WHERE evento='ACCESO_DENEGADO'"),
        }


@app.get("/admin/audit")
def ver_auditoria(limite: int = 100, admin: dict = Depends(security.require_role("admin"))):
    limite = max(1, min(limite, 1000))
    with transaccion() as con:
        filas = con.execute("SELECT fecha, usuario, evento, detalle, ip FROM auditoria ORDER BY id DESC LIMIT ?",
                            (limite,)).fetchall()
    return [dict(f) for f in filas]


def _admins_activos(con) -> int:
    return con.execute("SELECT COUNT(*) FROM usuarios WHERE rol='admin' AND activo=1").fetchone()[0]


@app.patch("/admin/users/{username}/role")
def cambiar_rol(username: str, datos: RolIn, admin: dict = Depends(security.require_role("admin"))):
    if username == admin["username"] and datos.rol != "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "No puede quitarse su propio rol de administrador. Pídaselo a otro administrador.")
    with transaccion() as con:
        actual = con.execute("SELECT rol, activo FROM usuarios WHERE username=?", (username,)).fetchone()
        if actual is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado.")
        if actual["rol"] == "admin" and datos.rol != "admin" and actual["activo"] and _admins_activos(con) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Debe quedar al menos un administrador activo.")
        con.execute("UPDATE usuarios SET rol=? WHERE username=?", (datos.rol, username))
    auditar("ADMIN_CAMBIO_ROL", admin["username"], f"{username}->{datos.rol}")
    return {"username": username, "rol": datos.rol}


@app.patch("/admin/users/{username}/active")
def activar(username: str, activo: bool, admin: dict = Depends(security.require_role("admin"))):
    if username == admin["username"] and not activo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No puede desactivar su propia cuenta.")
    with transaccion() as con:
        actual = con.execute("SELECT rol, activo FROM usuarios WHERE username=?", (username,)).fetchone()
        if actual is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado.")
        if not activo and actual["rol"] == "admin" and actual["activo"] and _admins_activos(con) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Debe quedar al menos un administrador activo.")
        con.execute("UPDATE usuarios SET activo=? WHERE username=?", (int(activo), username))
    auditar("ADMIN_ALTA" if activo else "ADMIN_BAJA", admin["username"], username)
    return {"username": username, "activo": activo}
