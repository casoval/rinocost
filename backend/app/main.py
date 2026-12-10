"""API de la app de presupuestos de construcción.

Ejecutar desde backend/:
    uvicorn app.main:app --reload
Documentación interactiva:  http://127.0.0.1:8000/docs
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse

from .api import archivos, bibliotecas, bim, bim_vinculos, configuracion, confirmaciones, equivalencias, modelos, plantillas, proyectos, rendimientos, unidades
from .api.subida import leer_b1_subido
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


@app.exception_handler(RequestValidationError)
async def _validacion(request: Request, exc: RequestValidationError):
    """Igual que el 422 de siempre, salvo cuando el valor rechazado es NaN/Infinity: FastAPI repite el valor recibido en el
    detalle y JSON no puede escribirlo, lo que convertía un dato inválido en un error 500. Se devuelve el 422 sin ese eco."""
    try:
        return await request_validation_exception_handler(request, exc)
    except ValueError:
        errores = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in jsonable_encoder(exc.errors(), custom_encoder={float: lambda f: str(f)})]
        return JSONResponse(status_code=422, content={"detail": errores})


app.include_router(proyectos.router)
app.include_router(bim.router)
app.include_router(bim_vinculos.router)
app.include_router(plantillas.router)
app.include_router(bibliotecas.router)
app.include_router(modelos.router)
app.include_router(archivos.router)
app.include_router(configuracion.router)
app.include_router(unidades.router)
app.include_router(equivalencias.router)
app.include_router(confirmaciones.router)
app.include_router(rendimientos.router)


@app.get("/", include_in_schema=False)
def inicio() -> FileResponse:
    """Pantalla simple de vista previa del B-1 (el frontend React corre aparte, en el puerto 5173)."""
    return FileResponse(PANTALLA)


@app.get("/salud")
def salud() -> dict:
    return {"estado": "ok"}


@app.post("/importar/b1")
def vista_previa_b1(archivo: UploadFile = File(...)) -> dict:
    """Lee el B-1 y devuelve el resultado sin guardar nada."""
    return leer_b1_subido(archivo).to_dict()
