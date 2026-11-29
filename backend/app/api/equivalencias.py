from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas import EquivalenciaRecursoIn, EquivalenciaRecursoOut
from ..services import equivalencias as srv

router = APIRouter(prefix="/equivalencias-recursos", tags=["equivalencias"])


def _out(e) -> EquivalenciaRecursoOut:
    return EquivalenciaRecursoOut(id=e.id, tipo=e.tipo, nombre_a=e.nombre_a, nombre_b=e.nombre_b)


@router.get("", response_model=list[EquivalenciaRecursoOut])
def listar(db: Session = Depends(get_db)):
    return [_out(e) for e in srv.listar(db)]


@router.post("", response_model=EquivalenciaRecursoOut, status_code=201)
def agregar(datos: EquivalenciaRecursoIn, db: Session = Depends(get_db)):
    try:
        return _out(srv.agregar(db, datos.tipo, datos.nombre_a, datos.nombre_b))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{equivalencia_id}", status_code=204)
def borrar(equivalencia_id: int, db: Session = Depends(get_db)):
    try:
        srv.borrar(db, equivalencia_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return Response(status_code=204)
