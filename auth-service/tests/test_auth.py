"""Pruebas unitarias del servicio de autenticación (pytest + TestClient)."""
import os
import sqlite3
import tempfile

import jwt
import pytest

_tmp = tempfile.mkdtemp()
os.environ.update({
    "AUTH_DB": os.path.join(_tmp, "test.db"),
    "JWT_SECRET": "a" * 64,
    "SERVICE_API_KEY": "clave-servicio-test",
    "ADMIN_USERNAME": "admin.ti",
    "ADMIN_PASSWORD": "AdminSeguro2026",
})

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

PWD = "ClaveSegura123"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.post("/auth/register", json={"username": "ana.perez", "password": PWD, "rol": "admin"})
        c.post("/auth/register", json={"username": "luis.mora", "password": PWD, "sede": "sucursal"})
        yield c


def login(c, u, p=PWD):
    return c.post("/auth/login", data={"username": u, "password": p})


def bearer(c, u, p=PWD):
    return {"Authorization": f"Bearer {login(c, u, p).json()['access_token']}"}


def test_registro_ignora_rol_admin(client):
    r = client.post("/auth/register", json={"username": "eva.ruiz", "password": PWD, "rol": "admin"})
    assert r.status_code == 201 and r.json()["rol"] == "estandar"


def test_registro_password_debil(client):
    r = client.post("/auth/register", json={"username": "pedro.debil", "password": "12345"})
    assert r.status_code == 422


def test_registro_duplicado(client):
    r = client.post("/auth/register", json={"username": "ana.perez", "password": PWD})
    assert r.status_code == 409


def test_login_valido_emite_jwt(client):
    r = login(client, "ana.perez")
    assert r.status_code == 200
    datos = jwt.decode(r.json()["access_token"], "a" * 64, algorithms=["HS256"], issuer="auth-service")
    assert datos["sub"] == "ana.perez" and datos["rol"] == "estandar" and "jti" in datos


def test_login_invalido_mensaje_generico(client):
    a = login(client, "ana.perez", "Incorrecta999")
    b = login(client, "no.existe", "Incorrecta999")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_sin_token_y_token_alterado(client):
    assert client.get("/users/me").status_code == 401
    falso = jwt.encode({"sub": "ana.perez", "rol": "admin", "iss": "auth-service", "exp": 9999999999, "jti": "x"},
                       "otra-clave", algorithm="HS256")
    assert client.get("/admin/users", headers={"Authorization": f"Bearer {falso}"}).status_code == 401
    sin_firma = jwt.encode({"sub": "ana.perez", "rol": "admin", "iss": "auth-service", "exp": 9999999999, "jti": "y"},
                           None, algorithm="none")
    assert client.get("/admin/users", headers={"Authorization": f"Bearer {sin_firma}"}).status_code == 401


def test_rbac_estandar_recibe_403(client):
    h = bearer(client, "ana.perez")
    assert client.get("/admin/users", headers=h).status_code == 403
    assert client.get("/admin/stats", headers=h).status_code == 403
    assert client.patch("/admin/users/ana.perez/role", json={"rol": "admin"}, headers=h).status_code == 403


def test_admin_permitido_sin_hash(client):
    h = bearer(client, "admin.ti", "AdminSeguro2026")
    r = client.get("/admin/users", headers=h)
    assert r.status_code == 200
    assert all("password_hash" not in u for u in r.json())


def test_hash_argon2_sin_texto_plano():
    con = sqlite3.connect(os.environ["AUTH_DB"])
    filas = con.execute("SELECT username, password_hash FROM usuarios").fetchall()
    hashes = {u: h for u, h in filas}
    assert all(h.startswith("$argon2id$") for h in hashes.values())
    assert all(PWD not in h for h in hashes.values())
    assert hashes["ana.perez"] != hashes["luis.mora"]  # misma contraseña, salt distinto


def test_logout_revoca_token(client):
    h = bearer(client, "luis.mora")
    assert client.get("/users/me", headers=h).status_code == 200
    assert client.post("/auth/logout", headers=h).status_code == 200
    assert client.get("/users/me", headers=h).status_code == 401


def test_introspect_requiere_clave_de_servicio(client):
    tok = login(client, "ana.perez").json()["access_token"]
    assert client.post("/auth/introspect", json={"token": tok}).status_code == 401
    r = client.post("/auth/introspect", json={"token": tok}, headers={"X-Service-Key": "clave-servicio-test"})
    assert r.json()["active"] is True and r.json()["sub"] == "ana.perez"


def test_bloqueo_tras_5_fallos(client):
    client.post("/auth/register", json={"username": "victima.uno", "password": PWD})
    for _ in range(5):
        assert login(client, "victima.uno", "Incorrecta999").status_code == 401
    assert login(client, "victima.uno").status_code == 429


# ------------------------------------------------------------ versión final: detalles
from app import politicas  # noqa: E402


@pytest.mark.parametrize("usuario, fragmento", [
    ("ana@empresa.com", "no un correo"),
    ("ana perez", "espacios"),
    ("josé.nuñez", "tildes"),
    ("a..b", "sin repetirlos"),
    ("anita.", "sin repetirlos"),
    ("1ana", "empezar con una letra"),
    ("ab", "entre 3 y 32"),
    ("admin", "reservado"),
    ("soporte", "reservado"),
    ("admin.falso", "reservado"),
])
def test_usuarios_rechazados_con_motivo(usuario, fragmento):
    with pytest.raises(ValueError) as e:
        politicas.validar_username(usuario)
    assert fragmento in str(e.value)


@pytest.mark.parametrize("clave, fragmento", [
    ("Password123", "común"),
    ("Ecuador2026", "común"),
    ("corta1A", "10 caracteres"),
    ("todominuscula1", "mayúscula"),
    (" ClaveSegura2026", "espacios"),
    ("Aaaaaaaaaa1", "repite"),
    ("Pedrolopez2026", "nombre de usuario"),
])
def test_contrasenas_rechazadas_con_motivo(clave, fragmento):
    with pytest.raises(ValueError) as e:
        politicas.validar_password(clave, "pedro.lopez")
    assert fragmento in str(e.value)


def test_error_422_en_espanol_y_sin_eco_de_la_clave(client):
    r = client.post("/auth/register", json={"username": "x.prueba", "password": "MiClaveSecreta"})
    assert r.status_code == 422
    cuerpo = r.text
    assert "MiClaveSecreta" not in cuerpo and "Value error" not in cuerpo and "Field required" not in cuerpo
    assert r.json()["errores"]["password"].startswith("La contraseña necesita")
    vacio = client.post("/auth/register", json={})
    assert vacio.json()["errores"]["username"] == "El campo usuario es obligatorio."
    assert client.post("/auth/login", data={}).json()["detail"] == "Escriba su usuario y su contraseña."


def test_refresh_emite_token_nuevo_y_revoca_el_anterior(client):
    viejo = login(client, "ana.perez").json()["access_token"]
    r = client.post("/auth/refresh", headers={"Authorization": f"Bearer {viejo}"})
    assert r.status_code == 200
    nuevo = r.json()["access_token"]
    assert client.get("/users/me", headers={"Authorization": f"Bearer {nuevo}"}).status_code == 200
    assert client.get("/users/me", headers={"Authorization": f"Bearer {viejo}"}).status_code == 401


def test_consulta_interna_de_usuario(client):
    k = {"X-Service-Key": "clave-servicio-test"}
    assert client.get("/internal/usuarios/ana.perez").status_code == 401
    assert client.get("/internal/usuarios/ana.perez", headers=k).json()["existe"] is True
    assert client.get("/internal/usuarios/fantasma.x", headers=k).json()["existe"] is False


def test_no_queda_sin_administradores(client):
    h = bearer(client, "admin.ti", "AdminSeguro2026")
    assert client.patch("/admin/users/admin.ti/role", json={"rol": "estandar"}, headers=h).status_code == 400
    assert client.patch("/admin/users/admin.ti/active", params={"activo": False}, headers=h).status_code == 400
    assert client.patch("/admin/users/no.existe/role", json={"rol": "admin"}, headers=h).status_code == 404
