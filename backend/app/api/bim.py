"""Modelos BIM (IFC) de un proyecto: subir, ver el resumen de cantidades y listar elementos.

Las cantidades del IFC no modifican el presupuesto por sí solas: se muestran y, en un paso posterior, se vinculan a ítems
(el B-1 sigue mandando).
"""
import hashlib
import os
import tempfile
import threading
from datetime import datetime
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from ..db.models import ModeloBim, Proyecto
from ..db.session import get_db
from ..importers.ifc_parser import IfcError
from ..services import bim as srv

router = APIRouter(prefix="/proyectos/{proyecto_id}/bim", tags=["bim"])

# --- Límites (todos configurables por variable de entorno) ---------------------------------------------------------------
# Medido con IfcOpenShell: ~60 MB fijos + ~8,6 MB de RAM por cada MB de .ifc (modelo sin geometría: orientativo). Un archivo de
# 200 MB pide entonces ~1,8 GB, y con UNA importación pesada a la vez cabe en un servidor de 4 GB. Subirlo solo tras medir con
# modelos reales y más RAM. Los modelos más grandes deben ir por el navegador (importación por lotes), que no pasa por aquí.
MAX_BYTES = int(os.environ.get("IFC_MAX_MB", "200")) * 1024 * 1024  # tamaño máximo del .ifc subido al servidor
MAX_ELEMENTOS_MODELO = int(os.environ.get("IFC_MAX_ELEMENTOS", "500000"))  # por modelo (~300 MB de base según lo medido)
MAX_LOTE = 5000  # elementos por lote del navegador
_ESPERA_SEG = int(os.environ.get("IFC_ESPERA_SEG", "120"))  # cuánto espera una subida si otra importación pesada está en curso
_SEMAFORO = threading.Semaphore(int(os.environ.get("IFC_IMPORTACIONES_SIMULTANEAS", "1")))
_TROZO = 1024 * 1024


class AvisoOut(BaseModel):
    nivel: str
    mensaje: str
    cantidad: Optional[int] = None


class ModeloBimOut(BaseModel):
    id: int
    archivo: str
    esquema: Optional[str]
    unidad_longitud: Optional[str]
    elementos: int
    avisos: list[AvisoOut]
    creado_en: datetime
    estado: str  # importando | listo
    origen: str  # servidor | navegador
    huella: Optional[str] = None  # SHA-256 del .ifc: el visor 3D la usa para comprobar que el archivo elegido es el mismo


# --- Importación por lotes (el navegador lee el IFC y manda solo lo extraído) ---
_Texto = Annotated[str, StringConstraints(max_length=1000)]  # se recorta al largo de la columna en el servidor


class ImportacionIn(BaseModel):
    archivo: str = Field(min_length=1, max_length=255)
    huella: str = Field(pattern=r"^[0-9a-f]{64}$")  # SHA-256 (hex minúsculas) del contenido del .ifc
    esquema: Optional[str] = Field(default=None, max_length=20)
    unidad_longitud: Optional[str] = Field(default=None, max_length=20)


class CantidadIn(BaseModel):
    conjunto: str = Field(min_length=1, max_length=120)
    nombre: str = Field(min_length=1, max_length=120)
    tipo: Literal["longitud", "area", "volumen", "peso", "conteo"]
    valor: float = Field(allow_inf_nan=False, ge=-1e15, le=1e15)  # CRUDO, tal como está en el IFC
    factor: float = Field(allow_inf_nan=False, gt=0, le=1e9)  # a SI (m, m², m³, kg); el servidor multiplica con Decimal


class ElementoIn(BaseModel):
    global_id: str = Field(min_length=1, max_length=22)
    clase: str = Field(pattern=r"^Ifc\w{1,56}$")
    nombre: Optional[_Texto] = None
    tipo: Optional[_Texto] = None
    nivel: Optional[_Texto] = None
    materiales: list[Annotated[str, StringConstraints(max_length=255)]] = Field(default_factory=list, max_length=50)
    cantidades: list[CantidadIn] = Field(default_factory=list, max_length=300)


class LoteIn(BaseModel):
    elementos: list[ElementoIn] = Field(min_length=1, max_length=MAX_LOTE)


class LoteOut(BaseModel):
    recibidos: int
    guardados: int
    repetidos: int  # GlobalId ya recibidos: se descartan y se avisan al finalizar
    total: int  # elementos del modelo hasta ahora


class FinalizarIn(BaseModel):
    cantidades_con_unidad_propia: int = Field(default=0, ge=0, le=100_000_000)  # solo informativo (aviso)


class CantidadOut(BaseModel):
    conjunto: str
    nombre: str
    tipo: str
    valor: float
    unidad: str


class ElementoBimOut(BaseModel):
    id: int
    global_id: str
    clase: str
    nombre: Optional[str]
    tipo: Optional[str]
    nivel: Optional[str]
    materiales: list[str]
    cantidades: list[CantidadOut]


class ElementosPagina(BaseModel):
    total: int
    elementos: list[ElementoBimOut]


class CantidadResumenOut(BaseModel):
    conjunto: str
    nombre: str
    tipo: str
    unidad: str
    total: float
    en_elementos: int  # en cuántos elementos del grupo aparece esta cantidad


class GrupoResumenOut(BaseModel):
    clase: str
    tipo: Optional[str]
    nivel: Optional[str]
    elementos: int
    sin_cantidades: int  # elementos del grupo que no traen ninguna cantidad
    cantidades: list[CantidadResumenOut]


def _proyecto_o_404(db: Session, proyecto_id: int) -> Proyecto:
    p = db.get(Proyecto, proyecto_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return p


def _modelo_o_404(db: Session, proyecto_id: int, modelo_id: int) -> ModeloBim:
    m = db.get(ModeloBim, modelo_id)
    if m is None or m.proyecto_id != proyecto_id:
        raise HTTPException(status_code=404, detail="Modelo no encontrado en este proyecto.")
    return m


def _demasiado_grande() -> HTTPException:
    return HTTPException(
        status_code=413,
        detail=f"El archivo supera el máximo de {MAX_BYTES // (1024 * 1024)} MB para procesarlo en el servidor. "
               "Abre el modelo desde el navegador (la importación por lotes no tiene este límite de tamaño).",
    )


@router.post("", response_model=ModeloBimOut, status_code=201)
def subir_ifc(proyecto_id: int, request: Request, archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    """Sube un .ifc, lo lee en el servidor y guarda sus elementos con las cantidades que trae."""
    _proyecto_o_404(db, proyecto_id)
    nombre = archivo.filename or "modelo.ifc"
    if not nombre.lower().endswith(".ifc"):
        raise HTTPException(status_code=422, detail="El archivo debe ser un .ifc (si es .ifczip, descomprímelo primero).")
    anunciado = request.headers.get("content-length")
    if anunciado and anunciado.isdigit() and int(anunciado) > MAX_BYTES + _TROZO:  # rechazo temprano, antes de recibir nada
        raise _demasiado_grande()
    sha = hashlib.sha256()
    tamano = 0
    # Se escribe a disco por trozos: un IFC grande no se carga entero en memoria.
    with tempfile.NamedTemporaryFile(suffix=".ifc", delete=False) as tmp:
        ruta = tmp.name
        try:
            while trozo := archivo.file.read(_TROZO):
                tamano += len(trozo)
                if tamano > MAX_BYTES:
                    raise _demasiado_grande()
                sha.update(trozo)
                tmp.write(trozo)
        except HTTPException:
            tmp.close()
            os.unlink(ruta)
            raise
    # Leer el IFC es lo que gasta memoria: una importación pesada a la vez (las demás esperan un rato y luego se les pide reintentar).
    if not _SEMAFORO.acquire(timeout=_ESPERA_SEG):
        os.unlink(ruta)
        raise HTTPException(status_code=503, detail="Hay otra importación pesada en curso. Intenta de nuevo en unos minutos.",
                            headers={"Retry-After": "120"})
    try:
        modelo = srv.importar_ifc(db, proyecto_id, ruta, nombre, sha.hexdigest())
    except srv.ModeloRepetido as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except IfcError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    finally:
        _SEMAFORO.release()
        os.unlink(ruta)
    return next(m for m in srv.listar_modelos(db, proyecto_id) if m["id"] == modelo.id)


def _un_modelo(db: Session, proyecto_id: int, modelo_id: int) -> dict:
    return next(m for m in srv.listar_modelos(db, proyecto_id) if m["id"] == modelo_id)


@router.post("/importaciones", response_model=ModeloBimOut, status_code=201)
def abrir_importacion(proyecto_id: int, datos: ImportacionIn, db: Session = Depends(get_db)):
    """Paso 1 de la importación desde el navegador: abre el modelo (aquí se detecta si ya estaba cargado)."""
    _proyecto_o_404(db, proyecto_id)
    try:
        m = srv.crear_importacion(db, proyecto_id, datos.archivo, datos.huella, datos.esquema, datos.unidad_longitud)
    except srv.ModeloRepetido as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _un_modelo(db, proyecto_id, m.id)


@router.post("/{modelo_id}/lote", response_model=LoteOut)
def enviar_lote(proyecto_id: int, modelo_id: int, lote: LoteIn, db: Session = Depends(get_db)):
    """Paso 2: un lote de elementos con valores crudos y su factor a SI (el servidor convierte con Decimal)."""
    m = _modelo_o_404(db, proyecto_id, modelo_id)
    try:
        return srv.agregar_lote(db, m, [e.model_dump() for e in lote.elementos], MAX_ELEMENTOS_MODELO)
    except srv.ImportacionInvalida as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/{modelo_id}/finalizar", response_model=ModeloBimOut)
def finalizar(proyecto_id: int, modelo_id: int, datos: Optional[FinalizarIn] = Body(default=None), db: Session = Depends(get_db)):
    """Paso 3: cierra la importación; los avisos los calcula el servidor con lo que recibió."""
    m = _modelo_o_404(db, proyecto_id, modelo_id)
    try:
        srv.finalizar_importacion(db, m, (datos.cantidades_con_unidad_propia if datos else 0))
    except srv.ImportacionInvalida as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _un_modelo(db, proyecto_id, m.id)


def _modelo_listo_o_409(db: Session, proyecto_id: int, modelo_id: int) -> ModeloBim:
    m = _modelo_o_404(db, proyecto_id, modelo_id)
    try:
        srv.exigir_listo(m)
    except srv.ModeloEnImportacion as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return m


class AvisoCopiaOut(BaseModel):
    aviso: Optional[str]  # None = no hay nada que avisar (el proyecto no tiene modelos BIM)


@router.get("/aviso-copia", response_model=AvisoCopiaOut)
def aviso_copia(proyecto_id: int, destino: Literal["rino", "duplicado"] = "duplicado", db: Session = Depends(get_db)):
    """Qué NO viaja con este proyecto al guardarlo como .rino o al duplicarlo (los modelos BIM y sus vínculos)."""
    _proyecto_o_404(db, proyecto_id)
    return {"aviso": srv.aviso_al_copiar(db, proyecto_id, destino)}


@router.get("", response_model=list[ModeloBimOut])
def listar(proyecto_id: int, db: Session = Depends(get_db)):
    _proyecto_o_404(db, proyecto_id)
    return srv.listar_modelos(db, proyecto_id)


@router.get("/{modelo_id}/resumen", response_model=list[GrupoResumenOut])
def resumen(proyecto_id: int, modelo_id: int, db: Session = Depends(get_db)):
    """Totales de cantidades por clase IFC, tipo y nivel."""
    _modelo_listo_o_409(db, proyecto_id, modelo_id)
    return srv.resumen(db, modelo_id)


@router.get("/{modelo_id}/elementos", response_model=ElementosPagina)
def elementos(
    proyecto_id: int, modelo_id: int,
    clase: Optional[str] = None, nivel: Optional[str] = None, tipo: Optional[str] = None, buscar: Optional[str] = None,
    global_id: list[str] = Query(default=[], max_length=500),  # varios: ?global_id=a&global_id=b
    limite: int = Query(100, ge=1, le=1000), desde: int = Query(0, ge=0), db: Session = Depends(get_db),
):
    _modelo_listo_o_409(db, proyecto_id, modelo_id)
    total, filas = srv.elementos(db, modelo_id, clase=clase, nivel=nivel, tipo=tipo, buscar=buscar, global_ids=global_id, limite=limite, desde=desde)
    return {"total": total, "elementos": [{**{c: getattr(e, c) for c in ("id", "global_id", "clase", "nombre", "tipo", "nivel")},
                                           "materiales": e.materiales or [], "cantidades": e.cantidades or []} for e in filas]}


@router.delete("/{modelo_id}", status_code=204)
def borrar(proyecto_id: int, modelo_id: int, db: Session = Depends(get_db)):
    m = _modelo_o_404(db, proyecto_id, modelo_id)
    srv.borrar_modelo(db, m)
    db.commit()
