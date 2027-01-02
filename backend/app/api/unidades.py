from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..schemas import UnidadIn, UnidadOut
from ..services import unidades as srv

router = APIRouter(prefix="/unidades", tags=["unidades"])


def _out(u, usos: int = 0) -> UnidadOut:
    return UnidadOut(id=u.id, tipo=u.tipo, simbolo=u.simbolo, nombre=u.nombre, predefinida=u.predefinida, usos=usos)


@router.get("", response_model=list[UnidadOut])
def listar(tipo: Optional[str] = None, db: Session = Depends(get_db)):
    """Unidades para elegir: primero las predefinidas del tipo (material, mano_obra, equipo, item) y luego las tuyas.
    Siempre se puede escribir otra: se agrega sola."""
    filas = srv.listar(db, tipo)
    usos = srv.usos(db, tipo)
    salida = [_out(u, usos.get((u.tipo, u.simbolo), 0)) for u in filas]
    # Las escritas en los datos que aún no están en el catálogo también se muestran (id negativo: no hay fila que editar).
    sin_fila = sorted(set(usos) - {(u.tipo, u.simbolo) for u in filas})
    salida += [UnidadOut(id=-n, tipo=t, simbolo=s, predefinida=False, usos=usos[(t, s)]) for n, (t, s) in enumerate(sin_fila, 1)]
    return salida


@router.post("", response_model=UnidadOut, status_code=201)
def agregar(datos: UnidadIn, db: Session = Depends(get_db)):
    try:
        return _out(srv.agregar(db, datos.tipo, datos.simbolo, datos.nombre))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.patch("/{unidad_id}", response_model=UnidadOut)
def cambiar(unidad_id: int, datos: UnidadIn, db: Session = Depends(get_db)):
    try:
        return _out(srv.cambiar(db, unidad_id, datos.simbolo, datos.nombre))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{unidad_id}", status_code=204)
def borrar(unidad_id: int, db: Session = Depends(get_db)):
    try:
        srv.borrar(db, unidad_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return Response(status_code=204)
