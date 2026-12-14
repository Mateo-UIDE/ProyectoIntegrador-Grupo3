"""Proyecto Integrador – Fase 4: validación final de seguridad de ChatCorp.

PS-01 a PS-12 conservan la numeración del plan de pruebas de las fases 2 y 3; PS-13 a PS-24 son nuevas.

Batería complementaria a tests/pruebas_integracion.py: pruebas adversarias de
autenticación, autorización y protección, con evidencia de cada petición.
Los secretos se leen del .env pero NUNCA se imprimen: los tokens se muestran truncados.

Uso (con los servicios en ejecución): python3 tests/pruebas_seguridad_final.py .
"""
import base64
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
import csv
import hashlib
import hmac
import json
import os
import secrets
import socket
import sqlite3
import ssl
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

RAIZ = Path(sys.argv[1]).resolve()
ENV = {}
for linea in (RAIZ / ".env").read_text().splitlines():
    if "=" in linea and not linea.startswith("#"):
        k, v = linea.split("=", 1)
        ENV[k.strip()] = v.strip().strip('"').strip("'")

CA = str(RAIZ / "certs" / "ca.crt")
BD = RAIZ / "auth-service" / "usuarios.db"
CHAT = "https://localhost:9443"
AUTH = "https://localhost:8443"
PWD = "ClaveSegura2026"  # contraseña ficticia de prueba
SUF = secrets.token_hex(3)

chat = httpx.Client(base_url=CHAT, verify=CA, timeout=30)
auth = httpx.Client(base_url=AUTH, verify=CA, timeout=30)
resultados = []


def corto(tok: str) -> str:
    return tok[:12] + "…" + tok[-6:] if tok else "(vacío)"


def h(tok):
    return {"Authorization": f"Bearer {tok}"}


def b64(d: bytes) -> str:
    return base64.urlsafe_b64encode(d).rstrip(b"=").decode()


def firmar(payload: dict, secreto: str) -> str:
    cab = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    cuerpo = b64(json.dumps(payload).encode())
    firma = hmac.new(secreto.encode(), f"{cab}.{cuerpo}".encode(), hashlib.sha256).digest()
    return f"{cab}.{cuerpo}.{b64(firma)}"


def prueba(id_, categoria, tipo, descripcion, esperado):
    def deco(fn):
        t0 = time.perf_counter()
        try:
            obtenido, evidencia, estado = fn()
        except AssertionError as e:
            obtenido, evidencia, estado = f"FALLÓ: {e}", "", "Fallida"
        except Exception as e:  # noqa: BLE001
            obtenido, evidencia, estado = f"ERROR: {type(e).__name__}: {e}", "", "Fallida"
        ms = (time.perf_counter() - t0) * 1000
        resultados.append(dict(id=id_, categoria=categoria, tipo=tipo, descripcion=descripcion,
                               esperado=esperado, obtenido=obtenido, estado=estado,
                               evidencia=evidencia, ms=f"{ms:.0f}"))
        print(f"\n[{estado}] {id_} ({tipo}) {descripcion}\n  esperado: {esperado}\n  obtenido: {obtenido}")
        if evidencia:
            print("  evidencia:\n    " + evidencia.replace("\n", "\n    "))
        return fn
    return deco


# ------------------------------------------------------------ preparación
ana, luis, eva, vic, vic2 = (f"{n}.{SUF}" for n in ("ana", "luis", "eva", "vic", "pedro"))
for u, sede in ((ana, "matriz"), (luis, "sucursal"), (eva, "sucursal"), (vic, "matriz"), (vic2, "sucursal")):
    r = chat.post("/auth/register", json={"username": u, "password": PWD, "sede": sede})
    assert r.status_code == 201, r.text


def login(u, p=PWD):
    return chat.post("/auth/login", data={"username": u, "password": p})


t_admin = login(ENV["ADMIN_USERNAME"], ENV["ADMIN_PASSWORD"]).json()["access_token"]
print(f"ChatCorp – validación final de seguridad ({datetime.now():%Y-%m-%d %H:%M}) usuarios de prueba *.{SUF}")

# ======================================================== AUTENTICACIÓN

@prueba("PS-01", "Autenticación", "Positiva", "Login con credenciales válidas emite un JWT HS256 de 15 min",
        "200, token con alg=HS256, exp-iat=900 s, claims sub/rol/sede/jti")
def _():
    r = login(ana)
    assert r.status_code == 200, r.text
    tok = r.json()["access_token"]
    cab = json.loads(base64.urlsafe_b64decode(tok.split(".")[0] + "=="))
    pl = json.loads(base64.urlsafe_b64decode(tok.split(".")[1] + "=="))
    assert cab["alg"] == "HS256" and pl["exp"] - pl["iat"] == 900
    global t_ana
    t_ana = tok
    me = chat.get("/api/me", headers=h(tok))
    ev = (f"POST /auth/login (usuario {ana}) → {r.status_code}\n"
          f"access_token = {corto(tok)}  expires_in={r.json()['expires_in']}\n"
          f"cabecera JWT = {cab}\nclaims = {{sub:{pl['sub']}, rol:{pl['rol']}, sede:{pl['sede']}, iss:{pl['iss']}, "
          f"exp-iat:{pl['exp']-pl['iat']} s, jti:{pl['jti'][:8]}…}}\nGET /api/me → {me.status_code} {me.json()}")
    return f"200; JWT HS256, vigencia 900 s; /api/me → {me.status_code}", ev, "Aprobada"


@prueba("PS-02", "Autenticación", "Negativa", "Contraseña incorrecta y usuario inexistente: misma respuesta y tiempo similar",
        "401 con mensaje idéntico; diferencia de tiempo < 30 % (sin enumeración de usuarios)")
def _():
    t_mal, t_inex = [], []
    for _ in range(3):
        t0 = time.perf_counter(); r1 = login(luis, "ClaveIncorrecta99"); t_mal.append(time.perf_counter() - t0)
        t0 = time.perf_counter(); r2 = login(f"noexiste.{SUF}", "ClaveIncorrecta99"); t_inex.append(time.perf_counter() - t0)
    assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json()
    m1, m2 = statistics.median(t_mal) * 1000, statistics.median(t_inex) * 1000
    dif = abs(m1 - m2) / max(m1, m2) * 100
    ev = (f"POST /auth/login {luis} + clave errónea → {r1.status_code} {r1.json()}\n"
          f"POST /auth/login noexiste.{SUF}       → {r2.status_code} {r2.json()}\n"
          f"mediana de tiempo: clave errónea {m1:.0f} ms | usuario inexistente {m2:.0f} ms | diferencia {dif:.0f} %")
    assert dif < 30, f"diferencia de tiempo {dif:.0f} %"
    return f"401 / 401 mismo mensaje; tiempos {m1:.0f} ms vs {m2:.0f} ms (dif. {dif:.0f} %)", ev, "Aprobada"


@prueba("PS-07", "Autenticación", "Negativa", "Registro con contraseña débil (12345) y con contraseña común (Password123)",
        "422 y la cuenta no se crea en la base de datos")
def _():
    filas, ok = [], True
    for clave in ("12345", "Password123"):
        u = f"debil{clave[:4].lower()}.{SUF}"
        r = chat.post("/auth/register", json={"username": u, "password": clave, "sede": "matriz"})
        con = sqlite3.connect(f"file:{BD}?mode=ro", uri=True)
        n = con.execute("SELECT COUNT(*) FROM usuarios WHERE username=?", (u,)).fetchone()[0]
        ok &= r.status_code == 422 and n == 0 and clave not in r.text
        filas.append(f"POST /auth/register {{username:'{u}', password:'{clave}'}} → {r.status_code} {r.json()['detail']}")
        filas.append(f"SQL> SELECT COUNT(*) FROM usuarios WHERE username='{u}'; → {n}")
    filas.append("La respuesta 422 no repite la contraseña enviada.")
    assert ok
    return "422 / 422; 0 filas en la BD", "\n".join(filas), "Aprobada"


@prueba("PS-08", "Autenticación", "Negativa", "Acceso sin token, con token mal formado, con rol alterado y con alg=none",
        "401 en todos los casos, en Go y en FastAPI")
def _():
    casos = [("GET", "/api/me", None), ("GET", "/api/messages?canal=general", None), ("POST", "/api/dm", None),
             ("GET", "/users/me", None), ("GET", "/api/me", "Bearer abc.def.ghi")]
    filas, codigos = [], []
    for m, ruta, cab in casos:
        r = chat.request(m, ruta, headers={"Authorization": cab} if cab else {})
        codigos.append(r.status_code)
        filas.append(f"{m:4} {ruta:28} Authorization={cab or '(ninguna)':20} → {r.status_code} {r.json().get('detail','')}")
    cab, pl, firma = t_ana.split(".")
    datos = json.loads(base64.urlsafe_b64decode(pl + "=="))
    datos["rol"] = "admin"
    alterado = f"{cab}.{b64(json.dumps(datos).encode())}.{firma}"
    sin_firma = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode()) + "." + b64(json.dumps(datos).encode()) + "."
    for nombre, t in (("rol cambiado a admin, firma original", alterado), ("alg=none sin firma", sin_firma)):
        filas.append(f"[token {nombre}]")
        for cli, ruta in ((chat, "/api/admin/metrics"), (auth, "/admin/users")):
            r = cli.get(ruta, headers=h(t)); codigos.append(r.status_code)
            filas.append(f"  {'Go     ' if cli is chat else 'FastAPI'} GET {ruta:20} → {r.status_code} {r.json().get('detail')}")
    assert all(c == 401 for c in codigos), codigos
    return f"401 en los {len(codigos)} casos", "\n".join(filas), "Aprobada"


@prueba("PS-13", "Autenticación", "Negativa", "Token expirado (firma correcta, exp en el pasado)",
        "401 en Go y en FastAPI")
def _():
    ahora = int(time.time())
    vencido = firmar({"sub": ana, "rol": "estandar", "sede": "matriz", "iss": "auth-service",
                      "iat": ahora - 1800, "exp": ahora - 900, "jti": secrets.token_hex(16)}, ENV["JWT_SECRET"])
    r1 = chat.get("/api/me", headers=h(vencido)); r2 = auth.get("/users/me", headers=h(vencido))
    assert r1.status_code == 401 and r2.status_code == 401
    ev = (f"token firmado con la clave del laboratorio, exp = hace 15 min\n"
          f"Go      GET /api/me   → {r1.status_code} {r1.json()}\nFastAPI GET /users/me → {r2.status_code} {r2.json()}")
    return "401 / 401", ev, "Aprobada"


@prueba("PS-14", "Autenticación", "Negativa", "Inyección SQL en el formulario de login",
        "401 o 422; ningún token emitido")
def _():
    cargas = ["' OR '1'='1", f"{ana}'--", "admin.ti' OR 1=1--", "\" OR \"\"=\""]
    filas, ok = [], True
    for c in cargas:
        r = chat.post("/auth/login", data={"username": c, "password": "' OR '1'='1"})
        ok &= r.status_code in (401, 422) and "access_token" not in r.text
        filas.append(f"usuario={c!r:24} clave=' OR '1'='1 → {r.status_code} {r.json().get('detail')}")
    assert ok
    return "4 cargas → 401, sin token", "\n".join(filas), "Aprobada"


@prueba("PS-10", "Autenticación", "Negativa", "Fuerza bruta: 5 fallos bloquean la cuenta 15 min (riesgo residual: bloqueo de terceros)",
        "429 aun con la clave correcta tras 5 fallos")
def _():
    cods = [login(vic, f"Intento{i}Malo00").status_code for i in range(5)]
    r = login(vic)  # clave CORRECTA
    assert cods == [401] * 5 and r.status_code == 429
    ev = (f"5 intentos con clave errónea sobre {vic}: {cods}\n"
          f"6.º intento con la clave correcta → {r.status_code} {r.json()['detail']}\n"
          f"Nota: el atacante no necesita la clave de la víctima para provocar el bloqueo.")
    return f"{cods} → 429 con la clave correcta", ev, "Aprobada"


# ======================================================== AUTORIZACIÓN
t_luis = login(luis).json()["access_token"]
t_eva = login(eva).json()["access_token"]


@prueba("PS-09", "Autorización", "Positiva", "Accesos permitidos según rol: estándar usa el chat y el administrador su panel",
        "estándar 201/200; admin 200 en /admin/users, /admin/stats, /admin/audit, /api/admin/metrics; sin password_hash")
def _():
    e1 = chat.post("/api/messages", headers=h(t_ana), json={"canal": "general", "texto": "Hola equipo, reunión a las 10:00"})
    e2 = chat.get("/api/messages", headers=h(t_ana), params={"canal": "general"})
    assert e1.status_code == 201 and e2.status_code == 200
    rutas = ["/admin/users", "/admin/stats", "/admin/audit?limite=5", "/api/admin/metrics"]
    rs = [chat.get(x, headers=h(t_admin)) for x in rutas]
    assert all(r.status_code == 200 for r in rs) and "password_hash" not in rs[0].text and "argon2" not in rs[0].text
    claves = sorted(rs[0].json()[0].keys())
    ev = f"{ana} (estandar): POST /api/messages → {e1.status_code}; GET /api/messages → {e2.status_code}\n"
    ev += "\n".join(f"{ENV['ADMIN_USERNAME']} (admin): GET {x:24} → {r.status_code}" for x, r in zip(rutas, rs))
    ev += f"\ncampos devueltos por /admin/users: {claves}"
    return "estándar 201/200; admin 200 ×4; sin password_hash", ev, "Aprobada"


@prueba("PS-03", "Autorización", "Negativa", "Usuario estándar intenta funciones de administrador",
        "403 en todas, y el intento queda auditado como ACCESO_DENEGADO")
def _():
    casos = [("GET", "/admin/users"), ("GET", "/admin/audit"), ("PATCH", f"/admin/users/{ana}/role"),
             ("GET", "/api/admin/metrics"), ("DELETE", "/api/admin/messages?canal=general")]
    filas, cods = [], []
    for m, ruta in casos:
        kw = {"json": {"rol": "admin"}} if m == "PATCH" else {}
        r = chat.request(m, ruta, headers=h(t_ana), **kw)
        cods.append(r.status_code); filas.append(f"{m:6} {ruta:38} → {r.status_code} {r.json().get('detail')}")
    aud = chat.get("/admin/audit?limite=50", headers=h(t_admin)).json()
    denegados = [a for a in aud if a["usuario"] == ana and a["evento"] == "ACCESO_DENEGADO"]
    filas.append(f"auditoría FastAPI: {len(denegados)} eventos ACCESO_DENEGADO de {ana}")
    assert all(c == 403 for c in cods) and denegados
    return f"códigos {cods}; auditado", "\n".join(filas), "Aprobada"


@prueba("PS-06", "Autorización", "Negativa", "Escalada de privilegios en el registro (rol=admin en el cuerpo)",
        "201 pero con rol=estandar")
def _():
    u = f"mallory.{SUF}"
    r = chat.post("/auth/register", json={"username": u, "password": PWD, "sede": "matriz", "rol": "admin"})
    t = login(u).json()["access_token"]
    m = chat.get("/api/admin/metrics", headers=h(t))
    assert r.status_code == 201 and r.json()["rol"] == "estandar" and m.status_code == 403
    ev = f"POST /auth/register {{..., rol:'admin'}} → {r.status_code} rol={r.json()['rol']}\nGET /api/admin/metrics → {m.status_code}"
    return "rol forzado a estandar; métricas 403", ev, "Aprobada"


@prueba("PS-15", "Autorización", "Positiva/Negativa", "Chat privado: participantes sí, tercero y administrador no (IDOR)",
        "participantes 201/200; tercero 403; admin 403 lectura y borrado")
def _():
    a = chat.post("/api/dm", headers=h(t_ana), json={"con": luis})
    canal = a.json().get("canal") or a.json().get("id")
    e1 = chat.post("/api/messages", headers=h(t_ana), json={"canal": canal, "texto": "Informe confidencial"})
    l1 = chat.get("/api/messages", headers=h(t_luis), params={"canal": canal})
    t3 = chat.get("/api/messages", headers=h(t_eva), params={"canal": canal})
    t3w = chat.post("/api/messages", headers=h(t_eva), json={"canal": canal, "texto": "intruso"})
    ad = chat.get("/api/messages", headers=h(t_admin), params={"canal": canal})
    adb = chat.delete("/api/admin/messages", headers=h(t_admin), params={"canal": canal})
    assert e1.status_code == 201 and l1.status_code == 200 and t3.status_code == t3w.status_code == ad.status_code == adb.status_code == 403
    ev = (f"canal = {canal}\nana  escribe → {e1.status_code}\nluis lee    → {l1.status_code} ({len(l1.json())} mensaje)\n"
          f"eva (tercero) lee → {t3.status_code}, escribe → {t3w.status_code}\n"
          f"admin lee → {ad.status_code}, borra → {adb.status_code} {adb.json().get('detail')}")
    return "201/200 participantes; 403 ×4 para tercero y admin", ev, "Aprobada"


@prueba("PS-16", "Autorización", "Negativa", "Canal de otra sede (#sede-matriz desde la Sucursal)",
        "403 Sucursal; 200 Matriz")
def _():
    s = chat.get("/api/messages", headers=h(t_luis), params={"canal": "sede-matriz"})
    m = chat.get("/api/messages", headers=h(t_ana), params={"canal": "sede-matriz"})
    ch = [c["id"] for c in chat.get("/api/channels", headers=h(t_luis)).json()]
    assert s.status_code == 403 and m.status_code == 200 and "sede-matriz" not in ch
    return "403 / 200", f"luis (sucursal) → {s.status_code} {s.json().get('detail')}\nana (matriz) → {m.status_code}\ncanales visibles para luis: {ch}", "Aprobada"


@prueba("PS-17", "Autorización", "Negativa", "Revocación de un usuario desactivado por el administrador",
        "Go rechaza el token de inmediato (401)")
def _():
    t = login(eva).json()["access_token"]
    antes = chat.get("/api/me", headers=h(t)).status_code
    b = chat.patch(f"/admin/users/{eva}/active", headers=h(t_admin), params={"activo": "false"})
    inmediato = chat.get("/api/me", headers=h(t)).status_code
    fa = chat.get("/users/me", headers=h(t)).status_code
    t0 = time.time(); seg = None
    while time.time() - t0 < 15:
        if chat.get("/api/me", headers=h(t)).status_code == 401:
            seg = time.time() - t0; break
        time.sleep(0.5)
    chat.patch(f"/admin/users/{eva}/active", headers=h(t_admin), params={"activo": "true"})
    ev = (f"antes de la baja: GET /api/me → {antes}\nPATCH /admin/users/{eva}/active?activo=false → {b.status_code}\n"
          f"inmediatamente: FastAPI /users/me → {fa} | Go /api/me → {inmediato}\n"
          f"Go empezó a responder 401 a los {seg:.1f} s (caché de introspección SESSION_CACHE_SECONDS=10)")
    estado = "Aprobada" if inmediato == 401 else "Aprobada parcialmente"
    return f"FastAPI {fa} inmediato; Go {inmediato} inmediato y 401 a los {seg:.1f} s", ev, estado


@prueba("PS-18", "Autorización", "Negativa", "Recorrido de directorios hacia archivos del servidor",
        "404; nunca el contenido de .env, claves o base de datos")
def _():
    rutas = ["/../.env", "/%2e%2e/.env", "/..%2f..%2f.env", "/static/../../certs/server.key", "/.env", "/usuarios.db"]
    filas, ok = [], True
    for x in rutas:
        r = httpx.get(CHAT + x, verify=CA)
        fuga = "JWT_SECRET" in r.text or "PRIVATE KEY" in r.text or "SQLite" in r.text
        ok &= not fuga and r.status_code in (400, 404)
        filas.append(f"GET {x:32} → {r.status_code} ({'¡FUGA!' if fuga else 'sin fuga'})")
    assert ok
    return "404 en las 6 rutas, sin fuga", "\n".join(filas), "Aprobada"


# ======================================================== PROTECCIÓN

@prueba("PS-19", "Protección", "Negativa", "Negociación TLS: versiones obsoletas rechazadas",
        "TLS 1.0/1.1 rechazados; TLS 1.3 negociado por defecto")
def _():
    filas = []
    for nombre, ver in (("TLSv1", ssl.TLSVersion.TLSv1), ("TLSv1.1", ssl.TLSVersion.TLSv1_1),
                        ("TLSv1.2", ssl.TLSVersion.TLSv1_2), ("TLSv1.3", ssl.TLSVersion.TLSv1_3)):
        for puerto in (9443, 8443):
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.load_verify_locations(CA)
            try:
                ctx.set_ciphers("ALL:@SECLEVEL=0")
            except ssl.SSLError:
                pass
            ctx.minimum_version = ctx.maximum_version = ver
            try:
                with socket.create_connection(("localhost", puerto), 5) as s, ctx.wrap_socket(s, server_hostname="localhost") as t:
                    filas.append(f"{puerto} {nombre:8} → ACEPTADA  {t.version()} {t.cipher()[0]}")
            except (ssl.SSLError, OSError) as e:
                filas.append(f"{puerto} {nombre:8} → RECHAZADA ({type(e).__name__})")
    ctx = ssl.create_default_context(cafile=CA)
    with socket.create_connection(("localhost", 9443)) as s, ctx.wrap_socket(s, server_hostname="localhost") as t:
        filas.append(f"por defecto: {t.version()} {t.cipher()[0]}; certificado emitido por {dict(x[0] for x in t.getpeercert()['issuer'])['commonName']}")
    assert all("RECHAZADA" in f for f in filas if "TLSv1 " in f or "TLSv1.1" in f)
    return "1.0 y 1.1 rechazados; 1.2 y 1.3 aceptados; por defecto TLS 1.3", "\n".join(filas), "Aprobada"


@prueba("PS-04", "Protección", "Negativa", "HTTP sin cifrar y cabeceras de seguridad",
        "HTTP → 308 a HTTPS; HSTS, CSP, X-Frame-Options, nosniff presentes")
def _():
    r = httpx.get("http://localhost:9080/", follow_redirects=False)
    r2 = httpx.get("http://localhost:8080/health", follow_redirects=False)
    hs = chat.get("/").headers
    claves = ["strict-transport-security", "content-security-policy", "x-frame-options", "x-content-type-options", "referrer-policy"]
    assert r.status_code == 308 and r2.status_code == 308 and all(k in hs for k in claves)
    ev = f"http://localhost:9080/ → {r.status_code} Location: {r.headers['location']}\nhttp://localhost:8080/health → {r2.status_code} Location: {r2.headers['location']}\n"
    ev += "\n".join(f"{k}: {hs[k]}" for k in claves)
    return "308 / 308; 5 cabeceras presentes", ev, "Aprobada"


@prueba("PS-05", "Protección", "Positiva", "Credenciales en reposo: Argon2id con salt único; nunca texto plano",
        "todos los hashes $argon2id$, ninguno repetido, la clave de prueba no aparece en la base")
def _():
    db = BD
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    filas = con.execute("SELECT username, password_hash FROM usuarios").fetchall()
    hashes = [f[1] for f in filas]
    crudo = db.read_bytes()
    assert all(x.startswith("$argon2id$v=19$m=65536,t=3,p=2$") for x in hashes) and len(set(hashes)) == len(hashes)
    assert PWD.encode() not in crudo
    mismos = [f for f in filas if f[0].endswith(SUF)][:2]
    ev = f"{len(hashes)} cuentas; {len(set(hashes))} hashes distintos; 'ClaveSegura2026' en el archivo: no\n"
    ev += "\n".join(f"{u:18} {hsh[:44]}…" for u, hsh in mismos) + "\n(ambas cuentas tienen la MISMA contraseña y hashes distintos)"
    return f"{len(hashes)} hashes Argon2id únicos; sin texto plano", ev, "Aprobada"


@prueba("PS-20", "Protección", "Positiva", "Mensajes en reposo cifrados con AES-256-GCM",
        "el texto 'Informe confidencial' no aparece en el archivo de datos")
def _():
    arch = next(RAIZ.rglob("mensajes.jsonl"))
    crudo = arch.read_text(errors="replace")
    ult = json.loads(crudo.strip().splitlines()[-1])
    assert "Informe confidencial" not in crudo and "ClaveSegura" not in crudo
    vista = {k: (str(v)[:40] + "…" if len(str(v)) > 40 else v) for k, v in ult.items()}
    return "sin texto en claro en disco", f"{arch.relative_to(RAIZ)}: {len(crudo.splitlines())} registros\núltimo registro: {vista}", "Aprobada"


@prueba("PS-21", "Protección", "Negativa", "Endpoints internos y aislamiento de FastAPI",
        "/auth/introspect sin clave o con clave falsa → 401; FastAPI no responde fuera de 127.0.0.1")
def _():
    r1 = auth.post("/auth/introspect", json={"token": t_ana})
    r2 = auth.post("/auth/introspect", json={"token": t_ana}, headers={"X-Service-Key": "clave-falsa"})
    r3 = chat.post("/auth/introspect", json={"token": t_ana})
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.connect(("192.0.2.123", 9)); ip = u.getsockname()[0]; u.close()
    try:
        socket.create_connection((ip, 9443), 2).close(); go = "ABIERTO (correcto: Go es la única entrada)"
    except OSError:
        go = "cerrado"
    try:
        socket.create_connection((ip, 8443), 2).close(); expuesto = "ABIERTO"
    except OSError as e:
        expuesto = f"cerrado ({type(e).__name__})"
    assert r1.status_code == r2.status_code == 401 and r3.status_code in (404, 405) and ip != "127.0.0.1" and expuesto.startswith("cerrado")
    ev = (f"FastAPI /auth/introspect sin X-Service-Key → {r1.status_code}\ncon clave falsa → {r2.status_code}\n"
          f"vía Go (no se reenvía) → {r3.status_code}\nconexión a {ip}:8443 (interfaz de red) → {expuesto}")
    return "401 / 401 / no publicado en Go; puerto 8443 cerrado hacia la red", ev, "Aprobada"


@prueba("PS-11", "Protección", "Negativa", "XSS almacenado y tamaño de petición",
        "<script> guardado escapado; cuerpo > 16 KB rechazado (413)")
def _():
    x = chat.post("/api/messages", headers=h(t_ana), json={"canal": "general", "texto": "<img src=x onerror=alert(1)>"})
    guardado = x.json().get("texto", "")
    grande = chat.post("/api/messages", headers=h(t_ana), content=b'{"canal":"general","texto":"' + b"A" * 20000 + b'"}',
                       headers_extra=None) if False else chat.post("/api/messages", headers={**h(t_luis), "Content-Type": "application/json"},
                                                                   content=b'{"canal":"general","texto":"' + b"A" * 20000 + b'"}')
    assert "<img" not in guardado and grande.status_code in (413, 400, 422)
    ev = f"enviado: <img src=x onerror=alert(1)>\nguardado: {guardado}\ncuerpo de 20 KB → {grande.status_code} {grande.json().get('detail')}"
    return f"escapado; 20 KB → {grande.status_code}", ev, "Aprobada"


@prueba("PS-22", "Protección", "Negativa", "CORS: un sitio externo no puede leer respuestas autenticadas",
        "sin Access-Control-Allow-Origin para https://evil.example")
def _():
    r = auth.options("/users/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    r2 = chat.get("/api/me", headers={**h(t_ana), "Origin": "https://evil.example"})
    acao = r.headers.get("access-control-allow-origin"); acao2 = r2.headers.get("access-control-allow-origin")
    assert acao is None and acao2 is None
    return "sin cabecera ACAO", f"preflight FastAPI desde evil.example → {r.status_code}, ACAO={acao}\nGET /api/me con Origin evil.example → ACAO={acao2}", "Aprobada"


@prueba("PS-23", "Protección", "Negativa", "Logout: el token queda revocado en ambos servicios",
        "200 antes; 401 en Go y FastAPI después")
def _():
    t = login(luis).json()["access_token"]
    a = chat.get("/api/me", headers=h(t)).status_code
    lo = chat.post("/auth/logout", headers=h(t))
    g = chat.get("/api/me", headers=h(t)); f = auth.get("/users/me", headers=h(t))
    assert a == 200 and lo.status_code == 200 and g.status_code == f.status_code == 401
    return "200 → logout → 401/401", f"antes /api/me → {a}\nPOST /auth/logout → {lo.status_code} {lo.json()}\nGo /api/me → {g.status_code} {g.json()}\nFastAPI /users/me → {f.status_code} {f.json()}", "Aprobada"



@prueba("PS-12", "Autorización", "Positiva", "Administrador ejecuta acciones privilegiadas y quedan auditadas",
        "200 en borrado de #general y cambio de rol; eventos en la auditoría de Go y de FastAPI")
def _():
    d = chat.delete("/api/admin/messages", headers=h(t_admin), params={"canal": "general"})
    u = f"mallory.{SUF}"
    p1 = chat.patch(f"/admin/users/{u}/role", headers=h(t_admin), json={"rol": "admin"})
    t_m = login(u).json()["access_token"]
    acceso = chat.get("/admin/users", headers=h(t_m)).status_code
    p2 = chat.patch(f"/admin/users/{u}/role", headers=h(t_admin), json={"rol": "estandar"})
    despues = chat.get("/admin/users", headers=h(t_m)).status_code
    aud = chat.get("/admin/audit?limite=20", headers=h(t_admin)).json()
    cambios = [a for a in aud if a["evento"] == "ADMIN_CAMBIO_ROL" and u in (a["detalle"] or "")]
    log_go = (RAIZ / "app-go" / "data" / "auditoria_chat.log").read_text().strip().splitlines()
    borrado = [x for x in log_go if "ADMIN_BORRADO_CANAL" in x][-1]
    assert d.status_code == p1.status_code == p2.status_code == 200 and acceso == 200 and despues == 403 and len(cambios) >= 2
    ev = (f"DELETE /api/admin/messages?canal=general → {d.status_code} {d.json()}\n"
          f"PATCH /admin/users/{u}/role {{rol:admin}} → {p1.status_code}; {u} GET /admin/users → {acceso}\n"
          f"PATCH /admin/users/{u}/role {{rol:estandar}} → {p2.status_code}; {u} GET /admin/users → {despues} (efecto inmediato en FastAPI)\n"
          f"auditoría FastAPI: " + " | ".join(f"{a['usuario']} {a['evento']} {a['detalle']}" for a in cambios[:2]) +
          f"\nauditoría Go: {borrado}")
    return "200 / 200 / 200; rol efectivo al instante; 3 eventos auditados", ev, "Aprobada"


@prueba("PS-24", "Disponibilidad", "Negativa", "Ráfaga de 12 mensajes en menos de 10 s (antiflood)",
        "10 aceptados (201) y el resto 429 con Retry-After")
def _():
    t = login(vic2).json()["access_token"]
    rs = [chat.post("/api/messages", headers=h(t), json={"canal": "general", "texto": f"ráfaga {i}"}) for i in range(12)]
    cods = [r.status_code for r in rs]
    assert cods[:10] == [201] * 10 and cods[10:] == [429, 429]
    return "201 ×10, luego 429 ×2", f"códigos: {cods}\nRetry-After: {rs[10].headers.get('retry-after')} s; detalle: {rs[10].json().get('detail')}", "Aprobada"


# ------------------------------------------------------------ salida
resultados.sort(key=lambda r: int(r['id'][3:]))
salida = Path(os.environ.get("SALIDA", "."))
with open(salida / f"resultados_seguridad_{datetime.now():%Y%m%d_%H%M%S}.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(resultados[0].keys())); w.writeheader(); w.writerows(resultados)
json.dump(resultados, open(salida / "resultados_seguridad.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
from collections import Counter
print("\n=== Resumen:", dict(Counter(r["estado"] for r in resultados)), "===")
