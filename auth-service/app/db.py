"""Capa de persistencia (SQLite) del servicio de autenticación."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    rol             TEXT NOT NULL DEFAULT 'estandar' CHECK (rol IN ('estandar','admin')),
    sede            TEXT NOT NULL DEFAULT 'matriz' CHECK (sede IN ('matriz','sucursal')),
    activo          INTEGER NOT NULL DEFAULT 1,
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta TEXT,
    creado_en       TEXT NOT NULL,
    ultimo_acceso   TEXT
);
CREATE TABLE IF NOT EXISTS auditoria (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha    TEXT NOT NULL,
    usuario  TEXT,
    evento   TEXT NOT NULL,
    detalle  TEXT,
    ip       TEXT
);
CREATE TABLE IF NOT EXISTS tokens_revocados (
    jti        TEXT PRIMARY KEY,
    expira_en  INTEGER NOT NULL
);
"""


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(settings.db_path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


@contextmanager
def transaccion():
    con = conectar()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def inicializar() -> None:
    with transaccion() as con:
        con.executescript(SCHEMA)
        # Migración: columna agregada en la versión final (bases creadas antes no la tienen).
        columnas = {r["name"] for r in con.execute("PRAGMA table_info(usuarios)")}
        if "ultimo_acceso" not in columnas:
            con.execute("ALTER TABLE usuarios ADD COLUMN ultimo_acceso TEXT")


def auditar(evento: str, usuario: str | None = None, detalle: str | None = None, ip: str | None = None) -> None:
    with transaccion() as con:
        con.execute(
            "INSERT INTO auditoria (fecha, usuario, evento, detalle, ip) VALUES (?,?,?,?,?)",
            (ahora(), usuario, evento, detalle, ip),
        )
