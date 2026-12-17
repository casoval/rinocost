from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..schemas import ProyectoOut
from ..services import conjuntos as srv
from ..services import proyectos as proyectos_srv

router = APIRouter(prefix="/conjuntos-columnas", tags=["columnas"])


class ConjuntoOut(BaseModel):
    id: int
    nombre: str
    creado_en: datetime
    columnas: list[str]


class ConjuntoNuevoIn(BaseModel):
    nombre: str = Field(max_length=200)
    proyecto_id: int


class AplicarIn(BaseModel):
    proyecto_id: int


class AplicadoOut(BaseModel):
    proyecto: ProyectoOut
    agregadas: list[str]
    avisos: list[str]


def _salida(c) -> ConjuntoOut:
    return ConjuntoOut(id=c.id, nombre=c.nombre, creado_en=c.creado_en, columnas=[d["titulo"] for d in c.columnas])


def _proyecto(db: Session, proyecto_id: int) -> Proyecto:
    p = db.get(Proyecto, proyecto_id)
    if p is None:
        raise HTTPException(404, "Proyecto no encontrado.")
    return p


def _errores(accion):
    try:
        return accion()
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("", response_model=list[ConjuntoOut])
def listar(db: Session = Depends(get_db)):
    return [_salida(c) for c in srv.listar(db)]


@router.post("", response_model=ConjuntoOut, status_code=201)
def guardar(datos: ConjuntoNuevoIn, db: Session = Depends(get_db)):
    p = _proyecto(db, datos.proyecto_id)
    return _salida(_errores(lambda: srv.guardar(db, p, datos.nombre)))


@router.delete("/{conjunto_id}", status_code=204)
def borrar(conjunto_id: int, db: Session = Depends(get_db)):
    _errores(lambda: srv.borrar(db, conjunto_id))


@router.post("/{conjunto_id}/aplicar", response_model=AplicadoOut)
def aplicar(conjunto_id: int, datos: AplicarIn, db: Session = Depends(get_db)):
    p = _proyecto(db, datos.proyecto_id)
    agregadas, avisos = _errores(lambda: srv.aplicar(db, conjunto_id, p))
    return AplicadoOut(proyecto=proyectos_srv.a_proyecto_out(p), agregadas=agregadas, avisos=avisos)
