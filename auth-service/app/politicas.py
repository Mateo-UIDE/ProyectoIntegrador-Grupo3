"""Reglas de nombre de usuario y contraseña, con mensajes claros en español.

Cada regla devuelve un mensaje que explica QUÉ corregir, no solo que algo está mal.
"""
import re
import unicodedata

# Segmentos de letras/números separados por UN punto, guion o guion bajo.
# Válidos: ana.perez, luis_mora2, m-charro   Inválidos: a..b, anita., .ana, ana-.b
USERNAME_RE = re.compile(r"^[a-z][a-z0-9]*([._-][a-z0-9]+)*$")

# Nombres que podrían usarse para suplantar al personal de TI o al sistema.
RESERVADOS = {
    "admin", "administrador", "administrator", "root", "sistema", "system", "soporte", "support",
    "ti", "it", "seguridad", "security", "chatcorp", "teamwhite", "null", "undefined", "anonimo",
    "anonymous", "todos", "everyone", "general", "moderador", "rrhh", "gerencia", "noreply",
}

# Contraseñas que cumplen "mayúscula + minúscula + número" pero son de las primeras
# que prueba un atacante (listas públicas de contraseñas filtradas y variantes locales).
COMUNES = {
    "password123", "password1234", "password2026", "contrasena123", "contraseña123",
    "qwerty12345", "qwerty123456", "abcdef12345", "abc1234567", "abcd123456", "1234567890a",
    "a123456789", "welcome123", "bienvenido1", "bienvenido123", "admin12345", "admin123456",
    "administrador1", "ecuador2026", "ecuador2025", "ecuador123", "quito12345", "quito2026",
    "sangolqui2026", "iloveyou123", "teamwhite2026", "chatcorp2026", "uide2026", "uide12345",
    "cambiar123", "cambiar1234", "temporal123", "passw0rd123", "p4ssw0rd123", "football123",
    "monkey12345", "dragon12345", "superman123", "sunshine123", "princess123", "letmein1234",
}

MIN_PWD, MAX_PWD = 10, 128


def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def validar_username(v: str) -> str:
    """Normaliza (minúsculas, sin espacios extremos) y valida. Lanza ValueError con la causa."""
    v = (v or "").strip().lower()
    if not v:
        raise ValueError("Escriba un nombre de usuario.")
    if "@" in v:
        raise ValueError("Escriba un nombre de usuario (por ejemplo, ana.perez), no un correo electrónico.")
    if " " in v:
        raise ValueError("El usuario no puede tener espacios. Use un punto: ana.perez")
    if _sin_tildes(v) != v or "ñ" in v:
        raise ValueError("El usuario no puede tener tildes ni ñ (use, por ejemplo, jose.nunez).")
    if len(v) < 3 or len(v) > 32:
        raise ValueError("El usuario debe tener entre 3 y 32 caracteres.")
    if not v[0].isalpha():
        raise ValueError("El usuario debe empezar con una letra.")
    if not USERNAME_RE.match(v):
        raise ValueError("Use solo letras, números y un punto, guion o guion bajo entre palabras "
                         "(sin repetirlos ni ponerlos al final). Ejemplo: ana.perez")
    if v in RESERVADOS or v.split(".")[0] in {"admin", "root", "soporte", "sistema"}:
        raise ValueError("Ese nombre está reservado. Elija uno que lo identifique, por ejemplo nombre.apellido.")
    return v


def problemas_password(password: str, username: str | None = None) -> list[str]:
    """Lista de reglas incumplidas (vacía = contraseña aceptada)."""
    p = password or ""
    fallas: list[str] = []
    if len(p) < MIN_PWD:
        fallas.append(f"al menos {MIN_PWD} caracteres")
    if len(p) > MAX_PWD:
        fallas.append(f"como máximo {MAX_PWD} caracteres")
    if not re.search(r"[A-ZÁÉÍÓÚÑ]", p):
        fallas.append("una letra mayúscula")
    if not re.search(r"[a-záéíóúñ]", p):
        fallas.append("una letra minúscula")
    if not re.search(r"\d", p):
        fallas.append("un número")
    return fallas


def validar_password(password: str, username: str | None = None) -> str:
    p = password or ""
    if not p:
        raise ValueError("Escriba una contraseña.")
    if p != p.strip():
        raise ValueError("La contraseña no puede empezar ni terminar con espacios.")
    fallas = problemas_password(p, username)
    if fallas:
        raise ValueError("La contraseña necesita " + ", ".join(fallas[:-1]) +
                         (" y " if len(fallas) > 1 else "") + fallas[-1] + ".")
    if len(set(p.lower())) <= 3:
        raise ValueError("La contraseña repite demasiado los mismos caracteres.")
    plano = _sin_tildes(p.lower())
    if plano in COMUNES or re.sub(r"\d+$", "", plano) in {"password", "contrasena", "qwerty", "bienvenido", "admin"}:
        raise ValueError("Esa contraseña es demasiado común y se adivina fácilmente. Elija otra.")
    if username:
        u = username.lower()
        partes = [x for x in re.split(r"[._-]", u) if len(x) >= 4]
        if u in plano or any(x in plano for x in partes):
            raise ValueError("La contraseña no puede contener su nombre de usuario.")
    return p
