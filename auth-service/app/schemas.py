"""Modelos de entrada/salida (validación de datos con Pydantic)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from . import politicas


class RegistroIn(BaseModel):
    # "extra=ignore": si el cliente envía "rol": "admin", el campo se descarta.
    model_config = ConfigDict(extra="ignore")

    username: str
    password: str
    sede: Literal["matriz", "sucursal"] = "matriz"

    @field_validator("username")
    @classmethod
    def validar_username(cls, v: str) -> str:
        return politicas.validar_username(v)

    @model_validator(mode="after")
    def validar_password(self) -> "RegistroIn":
        try:
            politicas.validar_password(self.password, self.username)
        except ValueError as e:
            # Se informa como error del campo "password" (ver el manejador en main.py).
            raise ValueError(f"password::{e}") from None
        return self


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    rol: str
    sede: str


class UsuarioOut(BaseModel):
    username: str
    rol: str
    sede: str


class RolIn(BaseModel):
    rol: Literal["estandar", "admin"]


class IntrospectIn(BaseModel):
    token: str
