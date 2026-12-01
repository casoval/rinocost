"""Memoria de lo que la persona confirma: precios de recursos y cantidades de un recurso en un ítem igual.

Vale para TODOS los proyectos. Lo recordado se usa como dato confiable (verde) y ya no se vuelve a preguntar.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Confirmacion
from ..matching.estimacion import clave_de_recurso


def cargar(db: Session) -> dict[tuple[str, str, str], Decimal]:
    """(dato, clave del recurso, contexto) -> valor confirmado."""
    return {(c.dato, c.clave, c.contexto or ""): Decimal(str(c.valor)) for c in db.scalars(select(Confirmacion)).all()}


def recordar(db: Session, dato: str, tipo: str, nombre: str, valor: Decimal, contexto: str = "", unidad: Optional[str] = None) -> None:
    """Guarda (o actualiza) una confirmación. `contexto` es el ítem normalizado para cantidades y vacío para precios."""
    if dato not in ("precio", "cantidad"):
        raise ValueError("dato debe ser precio o cantidad.")
    if dato == "precio":
        contexto = ""
    clave = clave_de_recurso(tipo, nombre)
    fila = db.scalar(select(Confirmacion).where(Confirmacion.dato == dato, Confirmacion.clave == clave, Confirmacion.contexto == contexto))
    if fila is None:
        fila = Confirmacion(dato=dato, clave=clave, contexto=contexto, nombre=nombre[:200])
        db.add(fila)
    fila.valor, fila.unidad, fila.actualizado_en = valor, (unidad or None), datetime.now(timezone.utc)
    db.flush()


def listar(db: Session) -> list[Confirmacion]:
    return list(db.scalars(select(Confirmacion).order_by(Confirmacion.dato, Confirmacion.nombre)).all())


def borrar(db: Session, confirmacion_id: int) -> None:
    fila = db.get(Confirmacion, confirmacion_id)
    if fila is None:
        raise LookupError("Esa confirmación no existe.")
    db.delete(fila)
    db.commit()
