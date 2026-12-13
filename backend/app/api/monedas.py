"""Monedas y cotizaciones: catálogo, cotizaciones de los bancos centrales, cómo ve cada persona los montos y la moneda de cada proyecto."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth.dependencias import usuario_actual
from ..db.models import Proyecto, Usuario
from ..db.session import get_db
from ..services import monedas as srv

router = APIRouter(tags=["monedas"])


def _validar(f):
    """Lo que la persona escribió mal (moneda desconocida, cambio absurdo, sin cotización) vuelve como 422 con un mensaje claro."""
    try:
        return f()
    except ValueError as e:  # incluye SinCotizacion
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/monedas")
def catalogo() -> list[dict]:
    """Monedas disponibles. `automatica`: la app sabe obtener su cotización sola; las demás se escriben a mano."""
    return srv.catalogo_monedas()


@router.get("/cotizaciones")
def cotizaciones(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    """La última cotización guardada de cada moneda (con su banco central, su fecha y si es cálculo cruzado), más lo que esta persona
    escribió a mano. «oficial» = lo publica el BCB; «cruzado» = se calcula pasando por el dólar."""
    return {"cotizaciones": srv.cotizaciones_vigentes(db), "preferencia": srv.ver_preferencia(db, u.id)}


@router.post("/cotizaciones/actualizar")
def actualizar(db: Session = Depends(get_db), _u: Usuario = Depends(usuario_actual)) -> dict:
    """Botón «Actualizar»: consulta los bancos centrales. Cada fuente que falla se informa; las demás se guardan. No consulta de nuevo si
    se hizo hace pocos minutos."""
    return srv.actualizar_cotizaciones(db)


@router.get("/cotizaciones/efectiva")
def efectiva(moneda: str, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    """El cambio que ESTA persona usaría hoy para esa moneda (el suyo si lo escribió; si no, el oficial). Sirve para ver un proyecto en otra
    moneda solo como referencia, sin guardar nada."""
    return _validar(lambda: srv.tipo_cambio_efectivo(db, u.id, moneda).a_dict())


class PreferenciaIn(BaseModel):
    moneda: str = Field(max_length=3)
    secundaria: Optional[str] = Field(default=None, max_length=3)
    ver_ambas: bool = False


class CambioManualIn(BaseModel):
    moneda: str = Field(max_length=3)
    valor: Optional[str] = Field(default=None, max_length=30)  # bolivianos por 1 unidad; vacío = volver a la cotización oficial


@router.get("/configuracion/moneda")
def ver_preferencia(db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    return srv.ver_preferencia(db, u.id)


@router.put("/configuracion/moneda")
def guardar_preferencia(datos: PreferenciaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    return _validar(lambda: srv.guardar_preferencia(db, u.id, datos.moneda, datos.secundaria, datos.ver_ambas))


@router.put("/configuracion/moneda/cambio")
def cambio_manual(datos: CambioManualIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    """Escribe SU cambio para una moneda (o, con `valor` vacío, vuelve a usar la cotización oficial)."""
    return _validar(lambda: srv.fijar_cambio_manual(db, u.id, datos.moneda, datos.valor))


class MonedaProyectoIn(BaseModel):
    moneda: str = Field(max_length=3)
    valor: Optional[str] = Field(default=None, max_length=30)  # cambio escrito para este proyecto; vacío = el mío de hoy (manual u oficial)
    mantener: Literal["bs", "origen"] = "bs"  # al actualizar el cambio: dejar fijos los precios en Bs o los que escribí en esa moneda


def _proyecto_o_404(db: Session, proyecto_id: int) -> Proyecto:
    p = db.get(Proyecto, proyecto_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return p


@router.get("/proyectos/{proyecto_id}/moneda")
def ver_moneda_proyecto(proyecto_id: int, db: Session = Depends(get_db)) -> dict:
    return srv.estado_proyecto(_proyecto_o_404(db, proyecto_id))


@router.put("/proyectos/{proyecto_id}/moneda")
def fijar_moneda_proyecto(proyecto_id: int, datos: MonedaProyectoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_actual)) -> dict:
    """Elige la moneda del proyecto y congela su cambio. Volver a llamarla con la misma moneda lo actualiza a la cotización de hoy
    (o al valor que se escriba). Todo sigue guardado en bolivianos."""
    p = _proyecto_o_404(db, proyecto_id)
    return _validar(lambda: srv.fijar_moneda_proyecto(db, p, datos.moneda, u.id, datos.valor, datos.mantener))
