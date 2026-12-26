"""API de la app de presupuestos de construcción.

Ejecutar desde backend/:
    uvicorn app.main:app --reload
Documentación interactiva:  http://127.0.0.1:8000/docs
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi.middleware.gzip import GZipMiddleware
from .lentas import RegistroLentas
from fastapi import Depends, FastAPI, File, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse

from .api import (admin, admin_ia, ia as api_ia, ia_llamada as api_ia_llamada, archivos, auth, bibliotecas, bim, bim_vinculos, comunidad, configuracion, confirmaciones, equivalencias, foro, modelos, monedas,
                  planes as api_planes, plantillas, proyectos, conjuntos, rendimientos, unidades, vistas)
from .api.subida import leer_b1_subido
from .auth.dependencias import usuario_actual
from .db.alcance import ErrorAislamiento
from .db.init_db import crear, sembrar_regiones
from .ia.medicion import ErrorIa
from .planes.limites import ErrorLimite

PANTALLA = Path(__file__).parent / "static" / "index.html"


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    # Aplica las migraciones pendientes de Alembic (crea o actualiza la base sin perder datos).
    # En producción con varios procesos: AUTO_CREATE_DB=0 y ejecutar `alembic upgrade head` una vez al desplegar.
    if os.environ.get("AUTO_CREATE_DB", "1") == "1":
        crear()
        sembrar_regiones()
    yield


from .api import apps

app = FastAPI(title="Presupuestos de Construcción", version="0.3.0", lifespan=ciclo_de_vida)
# Las listas grandes (miles de recursos) pasan de megas a unos cientos de KB. No afecta a text/event-stream.
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)
app.add_middleware(RegistroLentas)  # el más externo: mide también la compresión (ver lentas.py)
app.include_router(auth.router)  # la única parte pública (registro, inicio de sesión)
app.include_router(apps.router)  # cada ruta pide sesión


@app.exception_handler(RequestValidationError)
async def _validacion(request: Request, exc: RequestValidationError):
    """Igual que el 422 de siempre, salvo cuando el valor rechazado es NaN/Infinity: FastAPI repite el valor recibido en el
    detalle y JSON no puede escribirlo, lo que convertía un dato inválido en un error 500. Se devuelve el 422 sin ese eco."""
    try:
        return await request_validation_exception_handler(request, exc)
    except ValueError:
        errores = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in jsonable_encoder(exc.errors(), custom_encoder={float: lambda f: str(f)})]
        return JSONResponse(status_code=422, content={"detail": errores})


# Todo lo demás exige haber iniciado sesión; cada petición ve solo los datos de su dueño (db/alcance.py).
_protegido = [Depends(usuario_actual)]
for _router in (conjuntos.router, vistas.router, proyectos.router, bim.router, bim_vinculos.router, plantillas.router, bibliotecas.router, modelos.router, archivos.router,
                configuracion.router, unidades.router, equivalencias.router, confirmaciones.router, rendimientos.router, api_planes.router, api_ia.router,
                monedas.router):
    app.include_router(_router, dependencies=_protegido)
app.include_router(api_ia_llamada.router)  # WebSocket de voz: comprueba sesión y origen por su cuenta
app.include_router(admin.router)  # cada ruta exige rol admin
app.include_router(admin_ia.router)  # administración de la IA: también solo admin
app.include_router(foro.router)  # el foro de la comunidad: mirar es público; abrir temas, responder y reportar piden sesión (lo decide cada ruta)
app.include_router(comunidad.router)  # mirar es público; publicar, llevar, calificar y comentar piden sesión (lo decide cada ruta)


@app.exception_handler(ErrorLimite)
async def _limite(_r: Request, e: ErrorLimite) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": str(e), "codigo": "LIMITE_PLAN", "recurso": e.recurso, "limite": e.limite})


@app.exception_handler(ErrorIa)
async def _ia(_r: Request, e: ErrorIa) -> JSONResponse:
    return JSONResponse(status_code=e.codigo, content={"detail": e.mensaje, "codigo": "IA", **e.extra})


@app.exception_handler(ErrorAislamiento)
async def _ajeno(_r: Request, _e: ErrorAislamiento) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": "No encontrado."})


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
