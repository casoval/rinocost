"""Conjuntos de columnas reutilizables: se guardan las definiciones (nunca los valores) y se agregan a otro proyecto."""
import copy

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import ColumnaProyecto, ConjuntoColumnas, Proyecto
from . import columnas as col

MAX_CONJUNTOS = 50


def listar(db: Session) -> list[ConjuntoColumnas]:
    return list(db.scalars(select(ConjuntoColumnas).order_by(func.lower(ConjuntoColumnas.nombre), ConjuntoColumnas.id)))


def _conjunto(db: Session, conjunto_id: int) -> ConjuntoColumnas:
    c = db.get(ConjuntoColumnas, conjunto_id)
    if c is None:
        raise LookupError("Conjunto no encontrado.")
    return c


def guardar(db: Session, proyecto: Proyecto, nombre: str) -> ConjuntoColumnas:
    nombre = " ".join(nombre.split())
    if not nombre or len(nombre) > 80:
        raise ValueError("Ponle un nombre al conjunto (hasta 80 caracteres).")
    if not proyecto.columnas:
        raise ValueError("Este proyecto todavía no tiene columnas propias.")
    existentes = listar(db)
    if len(existentes) >= MAX_CONJUNTOS:
        raise ValueError(f"Puedes guardar hasta {MAX_CONJUNTOS} conjuntos.")
    if any(c.nombre.casefold() == nombre.casefold() for c in existentes):
        raise ValueError(f"Ya tienes un conjunto llamado «{nombre}».")
    nuevo = ConjuntoColumnas(nombre=nombre, columnas=[
        {"titulo": c.titulo, "tipo": c.tipo, "config": copy.deepcopy(c.config)}
        for c in sorted(proyecto.columnas, key=lambda c: (c.orden, c.id))])
    db.add(nuevo)
    db.commit()
    return nuevo


def borrar(db: Session, conjunto_id: int) -> None:
    db.delete(_conjunto(db, conjunto_id))
    db.commit()


def aplicar(db: Session, conjunto_id: int, proyecto: Proyecto) -> tuple[list[str], list[str]]:
    """Agrega al proyecto las columnas del conjunto que le falten. No toca las que ya están (aunque se llamen igual).
    Devuelve (nombres agregados, avisos de lo que no se pudo agregar)."""
    pendientes = list(_conjunto(db, conjunto_id).columnas)
    ya = {c.titulo.casefold() for c in proyecto.columnas}
    avisos = [f"«{d['titulo']}» ya existe en el proyecto." for d in pendientes if d["titulo"].casefold() in ya]
    pendientes = [d for d in pendientes if d["titulo"].casefold() not in ya]
    agregadas: list[str] = []
    motivos: dict[str, str] = {}
    avanzo = True
    while pendientes and avanzo:  # una fórmula puede citar a otra que todavía no se agregó: se reintenta
        avanzo = False
        for d in sorted(pendientes, key=lambda d: d["tipo"] == "formula"):
            try:
                if len(proyecto.columnas) >= col.MAX_COLUMNAS:
                    raise ValueError(f"un proyecto admite hasta {col.MAX_COLUMNAS} columnas")
                titulo = col._titulo_valido(proyecto, d["titulo"])
                config = col.normalizar_config(d["tipo"], copy.deepcopy(d["config"]))
                clave = col._clave_nueva(proyecto)
                if d["tipo"] == "formula":
                    col._validar_formula(proyecto, clave, titulo, config["formula"])
            except ValueError as e:
                motivos[d["titulo"]] = str(e)
                continue
            proyecto.columnas.append(ColumnaProyecto(proyecto_id=proyecto.id, clave=clave, titulo=titulo, tipo=d["tipo"], config=config,
                                                     orden=max((c.orden for c in proyecto.columnas), default=0) + 1))
            agregadas.append(titulo)
            pendientes.remove(d)
            avanzo = True
    avisos += [f"«{d['titulo']}» no se agregó: {motivos.get(d['titulo'], 'no es válida')}" for d in pendientes]
    db.commit()
    return agregadas, avisos
