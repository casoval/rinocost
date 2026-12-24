from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..schemas import VistaColumnaOut, VistaColumnasOut
from ..services import proyectos as proyectos_srv
from ..services import vista_columnas as vista_srv
from ..services import vistas_guardadas as srv

router = APIRouter(prefix="/vistas-columnas", tags=["columnas"])


class VistaGuardadaOut(BaseModel):
    id: int
    nombre: str


class VistaNuevaIn(BaseModel):
    nombre: str = Field(max_length=200)
    proyecto_id: int


class AplicarVistaIn(BaseModel):
    proyecto_id: int


class VistaAplicadaOut(VistaColumnasOut):
    avisos: list[str]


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


@router.get("", response_model=list[VistaGuardadaOut])
def listar(db: Session = Depends(get_db)):
    return [VistaGuardadaOut(id=v.id, nombre=v.nombre) for v in srv.listar(db)]


@router.post("", response_model=VistaGuardadaOut, status_code=201)
def guardar(datos: VistaNuevaIn, db: Session = Depends(get_db)):
    p = _proyecto(db, datos.proyecto_id)
    v = _errores(lambda: srv.guardar(db, p, datos.nombre))
    return VistaGuardadaOut(id=v.id, nombre=v.nombre)


@router.delete("/{vista_id}", status_code=204)
def borrar(vista_id: int, db: Session = Depends(get_db)):
    _errores(lambda: srv.borrar(db, vista_id))


@router.post("/{vista_id}/aplicar", response_model=VistaAplicadaOut)
def aplicar(vista_id: int, datos: AplicarVistaIn, db: Session = Depends(get_db)):
    p = _proyecto(db, datos.proyecto_id)
    avisos = _errores(lambda: srv.aplicar(db, vista_id, p))
    return VistaAplicadaOut(vista_columnas=[VistaColumnaOut(**e) for e in vista_srv.vista_de(p)], columnas=proyectos_srv.columnas_out(p), avisos=avisos)
