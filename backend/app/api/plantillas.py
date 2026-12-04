from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db.models import Proyecto
from ..db.session import get_db
from ..schemas import (
    PlantillaAplicarIn, PlantillaDesdeProyectoIn, PlantillaDuplicarIn, PlantillaEditIn, PlantillaNuevaIn, PlantillaOut, ProyectoOut,
)
from ..services import costos as costos_srv
from ..services import plantillas as srv
from ..services import proyectos as proyectos_srv

router = APIRouter(prefix="/plantillas", tags=["plantillas"])


def _o_404(db: Session, plantilla_id: int) -> Proyecto:
    try:
        return srv.obtener(db, plantilla_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


def _validar(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("", response_model=list[PlantillaOut])
def listar(db: Session = Depends(get_db)):
    return srv.listar(db)


@router.post("", response_model=PlantillaOut, status_code=201)
def crear_vacia(datos: PlantillaNuevaIn, db: Session = Depends(get_db)):
    """Plantilla vacía para armarla en el editor de proyectos (se abre con GET /proyectos/{id})."""
    return srv.a_resumen(_validar(lambda: srv.crear_vacia(db, datos.nombre, datos.descripcion)))


@router.post("/desde-proyecto", response_model=PlantillaOut, status_code=201)
def desde_proyecto(datos: PlantillaDesdeProyectoIn, db: Session = Depends(get_db)):
    """Guarda una copia de un proyecto como plantilla; el proyecto no cambia."""
    proyecto = db.get(Proyecto, datos.proyecto_id)
    if proyecto is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return srv.a_resumen(_validar(lambda: srv.desde_proyecto(db, proyecto, datos.nombre, datos.descripcion)))


@router.patch("/{plantilla_id}", response_model=PlantillaOut)
def editar(plantilla_id: int, datos: PlantillaEditIn, db: Session = Depends(get_db)):
    p = _o_404(db, plantilla_id)
    return srv.a_resumen(_validar(lambda: srv.editar(db, p, datos.model_dump(exclude_unset=True))))


@router.post("/{plantilla_id}/duplicar", response_model=PlantillaOut, status_code=201)
def duplicar(plantilla_id: int, datos: PlantillaDuplicarIn | None = None, db: Session = Depends(get_db)):
    p = _o_404(db, plantilla_id)
    return srv.a_resumen(_validar(lambda: srv.duplicar(db, p, datos.nombre if datos else None)))


@router.delete("/{plantilla_id}", status_code=204)
def eliminar(plantilla_id: int, db: Session = Depends(get_db)):
    srv.eliminar(db, _o_404(db, plantilla_id))


@router.post("/{plantilla_id}/aplicar", response_model=ProyectoOut, status_code=201)
def aplicar(plantilla_id: int, datos: PlantillaAplicarIn, db: Session = Depends(get_db)):
    """Crea un proyecto nuevo con los módulos, ítems y análisis de la plantilla (copia independiente)."""
    p = _o_404(db, plantilla_id)
    modelo = None
    if datos.modelo:
        try:
            modelo = costos_srv.resolver_modelo(db, datos.modelo).a_dict()
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
    nuevo = _validar(lambda: srv.aplicar(db, p, datos.nombre, datos.entidad, datos.ubicacion, datos.notas, modelo))
    return proyectos_srv.a_proyecto_out(nuevo)
