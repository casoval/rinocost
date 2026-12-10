"""Ayuda SOLO para las pruebas: hace que las peticiones de un TestClient entren como un usuario sin pasar por el inicio de sesión."""
from types import SimpleNamespace

from fastapi import FastAPI

from .dependencias import usuario_actual


def usuario_de_prueba(app: FastAPI, rol: str = "usuario", id: int = 1) -> SimpleNamespace:
    u = SimpleNamespace(id=id, correo=f"prueba{id}@ejemplo.bo", nombre="Persona de prueba", rol=rol, activo=True)
    app.dependency_overrides[usuario_actual] = lambda: u
    return u
