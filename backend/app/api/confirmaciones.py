"""Lo que la persona confirmó (precios y cantidades): se recuerda para todos los proyectos y se puede revisar o borrar."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas import ConfirmacionOut
from ..services import confirmaciones as srv

router = APIRouter(prefix="/confirmaciones", tags=["confirmaciones"])


@router.get("", response_model=list[ConfirmacionOut])
def listar(db: Session = Depends(get_db)):
    return [ConfirmacionOut(id=c.id, dato=c.dato, nombre=c.nombre, contexto=c.contexto or "", valor=format(Decimal(str(c.valor)).normalize(), "f"),
                            unidad=c.unidad) for c in srv.listar(db)]


@router.delete("/{confirmacion_id}", status_code=204)
def borrar(confirmacion_id: int, db: Session = Depends(get_db)):
    try:
        srv.borrar(db, confirmacion_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return Response(status_code=204)
