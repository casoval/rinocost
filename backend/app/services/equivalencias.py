"""Equivalencias de recursos: dos nombres que son lo mismo (p. ej. «Plomero» y «Plomero certificado»).

Valen en los dos sentidos y por tipo de recurso. Las usa el método automático al buscar en la biblioteca lo que pide el pliego:
un dato que sale de una equivalencia confirmada queda marcado como «equivalente» y se avisa.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import EquivalenciaRecurso
from ..matching import clave_nombre, indice_equivalencias

TIPOS = ("material", "mano_obra", "equipo")
# Las que ya se sabe que valen en esta obra; se cargan una sola vez, al crear la tabla (después se pueden borrar).
INICIALES = [("mano_obra", "Plomero", "Plomero certificado")]


def listar(db: Session) -> list[EquivalenciaRecurso]:
    return list(db.scalars(select(EquivalenciaRecurso).order_by(EquivalenciaRecurso.tipo, EquivalenciaRecurso.nombre_a)).all())


def indice(db: Session) -> dict[tuple[str, str], frozenset[str]]:
    return indice_equivalencias((e.tipo, e.clave_a, e.clave_b) for e in db.scalars(select(EquivalenciaRecurso)).all())


def agregar(db: Session, tipo: str, nombre_a: str, nombre_b: str, confirmar: bool = True) -> EquivalenciaRecurso:
    if tipo not in TIPOS:
        raise ValueError("Tipo no válido: usa material, mano_obra o equipo.")
    a, b = (nombre_a or "").strip(), (nombre_b or "").strip()
    if not a or not b:
        raise ValueError("Escribe los dos nombres.")
    if len(a) > 200 or len(b) > 200:
        raise ValueError("Los nombres no pueden pasar de 200 caracteres.")
    ca, cb = clave_nombre(a), clave_nombre(b)
    if not ca or not cb:
        raise ValueError("Los nombres deben tener letras.")
    if ca == cb:
        raise ValueError("Son el mismo nombre: no hace falta una equivalencia.")
    if cb < ca:  # forma canónica: así «A = B» y «B = A» son la misma
        a, b, ca, cb = b, a, cb, ca
    ya = db.scalar(select(EquivalenciaRecurso).where(
        EquivalenciaRecurso.tipo == tipo, EquivalenciaRecurso.clave_a == ca, EquivalenciaRecurso.clave_b == cb))
    if ya is not None:
        raise ValueError("Esa equivalencia ya existe.")
    e = EquivalenciaRecurso(tipo=tipo, nombre_a=a, nombre_b=b, clave_a=ca, clave_b=cb)
    db.add(e)
    if confirmar:
        db.commit()
    else:
        db.flush()
    return e


def borrar(db: Session, equivalencia_id: int) -> None:
    e = db.get(EquivalenciaRecurso, equivalencia_id)
    if e is None:
        raise LookupError("No existe esa equivalencia.")
    db.delete(e)
    db.commit()


def sembrar(db: Session) -> None:
    for tipo, a, b in INICIALES:
        try:
            agregar(db, tipo, a, b)
        except ValueError:
            db.rollback()
