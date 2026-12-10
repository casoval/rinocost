"""Vínculos entre elementos de un modelo IFC e ítems del presupuesto, y comparación con el B-1.

Nada de esto modifica el presupuesto, salvo «usar la cantidad del modelo» en ítems propios (no bloqueados) y por pedido expreso.
"""
from decimal import Decimal
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..services import bim_vinculos as srv

router = APIRouter(prefix="/proyectos/{proyecto_id}/bim", tags=["bim-vinculos"])

_Texto = Annotated[str, StringConstraints(max_length=255)]


class FiltroIn(BaseModel):
    clases: list[_Texto] = Field(default_factory=list, max_length=300)
    tipos: list[_Texto] = Field(default_factory=list, max_length=1000)  # "" = sin tipo
    niveles: list[_Texto] = Field(default_factory=list, max_length=300)  # "" = sin nivel
    materiales: list[_Texto] = Field(default_factory=list, max_length=300)
    global_ids: list[Annotated[str, StringConstraints(min_length=1, max_length=22)]] = Field(default_factory=list, max_length=srv.MAX_GLOBAL_IDS)


class VinculoIn(BaseModel):
    item_id: int
    modelo_id: int
    filtro: FiltroIn
    conjunto: Optional[str] = Field(default=None, max_length=120)
    nombre: str = Field(min_length=1, max_length=120)
    factor: float = Field(default=1, gt=0, le=1_000_000, allow_inf_nan=False)
    nota: Optional[str] = Field(default=None, max_length=300)


class PrevisualizarIn(BaseModel):
    modelo_id: int
    filtro: FiltroIn
    conjunto: Optional[str] = Field(default=None, max_length=120)
    nombre: Optional[str] = Field(default=None, max_length=120)
    factor: float = Field(default=1, gt=0, le=1_000_000, allow_inf_nan=False)
    item_id: Optional[int] = None


class VinculoOut(BaseModel):
    id: int
    modelo_id: int
    modelo: str
    filtro: dict
    conjunto: Optional[str]
    nombre: str
    factor: float
    nota: Optional[str]
    elementos: int
    con_cantidad: int
    sin_cantidad: int
    cantidad: Optional[float]  # ya en la unidad del ítem; None = no se pudo calcular (ver `aviso`)
    aviso: Optional[str]


class ItemComparacionOut(BaseModel):
    item_id: int
    numero: int
    modulo: str
    descripcion: str
    unidad: str
    bloqueado: bool
    origen: str
    cantidad_b1: Optional[float]
    cantidad_modelo: Optional[float]
    diferencia: Optional[float]  # modelo − B-1
    porcentaje: Optional[float]
    estado: str  # coincide | difiere_poco | difiere_mucho | revisar | sin_b1 | sin_vinculo
    vinculos: list[VinculoOut]


class ComparacionOut(BaseModel):
    umbrales: dict[str, float]
    resumen: dict[str, int]
    items: list[ItemComparacionOut]


class CantidadDisponibleOut(BaseModel):
    conjunto: Optional[str]
    nombre: str
    tipo: str
    unidad: str
    total: float
    en_elementos: int
    compatible: Optional[bool] = None  # ¿se puede comparar con la unidad del ítem? (None si no se indicó ítem)


class OpcionOut(BaseModel):
    valor: str  # "" = sin tipo / sin nivel
    elementos: int


class OpcionesOut(BaseModel):
    clases: list[OpcionOut]
    tipos: list[OpcionOut]
    niveles: list[OpcionOut]
    materiales: list[OpcionOut]


class ResultadoOut(BaseModel):
    elementos: int
    con_cantidad: int
    sin_cantidad: int
    cantidad: Optional[float]
    tipo: Optional[str]
    aviso: Optional[str]


class ComparacionItemOut(BaseModel):
    unidad: str
    cantidad_b1: Optional[float]
    bloqueado: bool
    estado: str
    diferencia: Optional[float]
    porcentaje: Optional[float]


class PrevisualizacionOut(BaseModel):
    elementos: int
    cantidades: list[CantidadDisponibleOut]
    resultado: Optional[ResultadoOut]
    comparacion: Optional[ComparacionItemOut]


class CoberturaClaseOut(BaseModel):
    clase: str
    total: int
    vinculados: int
    sin_vincular: int


class CoberturaOut(BaseModel):
    total: int
    vinculados: int
    sin_vincular: int
    clases: list[CoberturaClaseOut]


def _proyecto_o_404(db: Session, proyecto_id: int) -> None:
    if db.get(Proyecto, proyecto_id) is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")


def _manejar(e: srv.VinculoError) -> HTTPException:
    return HTTPException(status_code=e.codigo, detail=str(e))


def _vinculo_out(db: Session, proyecto_id: int, vinculo_id: int) -> dict:
    for fila in srv.comparar(db, proyecto_id)["items"]:
        for v in fila["vinculos"]:
            if v["id"] == vinculo_id:
                return v
    raise HTTPException(status_code=404, detail="Vínculo no encontrado.")


@router.get("/comparacion", response_model=ComparacionOut)
def comparacion(proyecto_id: int, db: Session = Depends(get_db)):
    """Cada ítem del proyecto con su cantidad del B-1, la que sale del modelo y la diferencia."""
    _proyecto_o_404(db, proyecto_id)
    return srv.comparar(db, proyecto_id)


@router.post("/vinculos/previsualizar", response_model=PrevisualizacionOut)
def previsualizar(proyecto_id: int, datos: PrevisualizarIn, db: Session = Depends(get_db)):
    """Qué daría un vínculo, sin guardarlo: elementos que lo cumplen, cantidades disponibles y resultado."""
    _proyecto_o_404(db, proyecto_id)
    try:
        r = srv.previsualizar(db, proyecto_id, datos.modelo_id, datos.filtro.model_dump(), datos.conjunto, datos.nombre, datos.factor, datos.item_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e
    res, b1 = r["resultado"], r.get("b1")
    comp = None
    if b1 is not None and "comparacion" in r:
        estado, dif, pct = r["comparacion"]
        comp = {"unidad": b1["unidad"], "cantidad_b1": srv.a_float(b1["cantidad"]), "bloqueado": b1["bloqueado"], "estado": estado,
                "diferencia": srv.a_float(dif), "porcentaje": None if pct is None else float(pct)}
    return {
        "elementos": r["elementos"],
        "cantidades": [{**c, "total": float(c["total"])} for c in r["cantidades"]],
        "resultado": None if res is None else {
            "elementos": res.elementos, "con_cantidad": res.con_cantidad, "sin_cantidad": res.sin_cantidad,
            "cantidad": srv.a_float(res.cantidad), "tipo": res.tipo, "aviso": res.aviso},
        "comparacion": comp,
    }


@router.post("/vinculos", response_model=VinculoOut, status_code=201)
def crear(proyecto_id: int, datos: VinculoIn, db: Session = Depends(get_db)):
    _proyecto_o_404(db, proyecto_id)
    try:
        v = srv.crear_vinculo(db, proyecto_id, datos.model_dump())
    except srv.VinculoError as e:
        raise _manejar(e) from e
    return _vinculo_out(db, proyecto_id, v.id)


@router.put("/vinculos/{vinculo_id}", response_model=VinculoOut)
def editar(proyecto_id: int, vinculo_id: int, datos: VinculoIn, db: Session = Depends(get_db)):
    _proyecto_o_404(db, proyecto_id)
    try:
        v = srv.editar_vinculo(db, proyecto_id, vinculo_id, datos.model_dump())
    except srv.VinculoError as e:
        raise _manejar(e) from e
    return _vinculo_out(db, proyecto_id, v.id)


@router.delete("/vinculos/{vinculo_id}", status_code=204)
def borrar(proyecto_id: int, vinculo_id: int, db: Session = Depends(get_db)):
    _proyecto_o_404(db, proyecto_id)
    try:
        srv.borrar_vinculo(db, proyecto_id, vinculo_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e


@router.post("/items/{item_id}/aplicar-cantidad")
def aplicar_cantidad(proyecto_id: int, item_id: int, db: Session = Depends(get_db)):
    """Pone en un ítem PROPIO la cantidad que sale del modelo. Un ítem del B-1 responde 409: el B-1 manda."""
    _proyecto_o_404(db, proyecto_id)
    try:
        return srv.aplicar_cantidad(db, proyecto_id, item_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e
    except ValueError as e:  # editar_item rechaza lo que no se puede editar
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/{modelo_id}/opciones", response_model=OpcionesOut)
def opciones(proyecto_id: int, modelo_id: int, db: Session = Depends(get_db)):
    """Clases, tipos, niveles y materiales del modelo, con su cantidad de elementos: para armar un filtro."""
    _proyecto_o_404(db, proyecto_id)
    try:
        return srv.opciones_filtro(db, proyecto_id, modelo_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e


@router.get("/{modelo_id}/cobertura", response_model=CoberturaOut)
def cobertura(proyecto_id: int, modelo_id: int, db: Session = Depends(get_db)):
    """Elementos del modelo vinculados a algún ítem y los que faltan, por clase."""
    _proyecto_o_404(db, proyecto_id)
    try:
        return srv.cobertura(db, proyecto_id, modelo_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e


@router.get("/{modelo_id}/estados", response_model=dict[str, list[str]])
def estados(proyecto_id: int, modelo_id: int, db: Session = Depends(get_db)):
    """GlobalId de los elementos vinculados agrupados por el estado de su ítem (para pintarlos en el visor 3D)."""
    _proyecto_o_404(db, proyecto_id)
    try:
        return srv.estados_por_elemento(db, proyecto_id, modelo_id)
    except srv.VinculoError as e:
        raise _manejar(e) from e
