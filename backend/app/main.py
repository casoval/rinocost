"""API de la app de presupuestos de construcción.

Ejecutar desde backend/:
    uvicorn app.main:app --reload
Documentación interactiva:  http://127.0.0.1:8000/docs
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, UploadFile
from fastapi.responses import FileResponse

from .api import auth, bibliotecas, configuracion, confirmaciones, equivalencias, modelos, plantillas, proyectos, rendimientos, unidades
from .api.subida import leer_b1_subido
from .auth.dependencias import usuario_actual
from .db.init_db import crear, sembrar_regiones

PANTALLA = Path(__file__).parent / "static" / "index.html"


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    # Aplica las migraciones pendientes de Alembic (crea o actualiza la base sin perder datos).
    # En producción con varios procesos: AUTO_CREATE_DB=0 y ejecutar `alembic upgrade head` una vez al desplegar.
    if os.environ.get("AUTO_CREATE_DB", "1") == "1":
        crear()
        sembrar_regiones()
    yield


app = FastAPI(title="Presupuestos de Construcción", version="0.3.0", lifespan=ciclo_de_vida)
app.include_router(auth.router)  # la única parte pública (registro, inicio de sesión)

# Todo lo demás exige haber iniciado sesión (autenticación). OJO: el aislamiento por dueño llega en la etapa 0.2; hasta entonces
# todas las cuentas ven los mismos datos, así que no abrir el registro a desconocidos antes de esa etapa.
_protegido = [Depends(usuario_actual)]
for _router in (proyectos.router, plantillas.router, bibliotecas.router, modelos.router, configuracion.router,
                unidades.router, equivalencias.router, confirmaciones.router, rendimientos.router):
    app.include_router(_router, dependencies=_protegido)


@app.get("/", include_in_schema=False)
def inicio() -> FileResponse:
    """Pantalla simple de vista previa del B-1 (el frontend React corre aparte, en el puerto 5173)."""
    return FileResponse(PANTALLA)


@app.get("/salud")
def salud() -> dict:
    return {"estado": "ok"}


@app.post("/importar/b1", dependencies=_protegido)
def vista_previa_b1(archivo: UploadFile = File(...)) -> dict:
    """Lee el B-1 y devuelve el resultado sin guardar nada."""
    return leer_b1_subido(archivo).to_dict()
