"""Vistas guardadas: qué columnas se ven, en qué orden y con qué ancho, para usar la misma forma de ver la tabla en cualquier proyecto.

A diferencia de los conjuntos (conjuntos.py, que copian las columnas propias), una vista no crea ni borra columnas: las integradas se guardan
por su id y las propias por su TÍTULO (la clave cambia de un proyecto a otro)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Proyecto, VistaGuardada
from . import vista_columnas as vista_srv

MAX_VISTAS = 50


def listar(db: Session) -> list[VistaGuardada]:
    return list(db.scalars(select(VistaGuardada).order_by(func.lower(VistaGuardada.nombre), VistaGuardada.id)))


def _vista(db: Session, vista_id: int) -> VistaGuardada:
    v = db.get(VistaGuardada, vista_id)
    if v is None:
        raise LookupError("Vista no encontrada.")
    return v


def guardar(db: Session, proyecto: Proyecto, nombre: str) -> VistaGuardada:
    """Guarda como `nombre` la vista actual del proyecto. Con un nombre que ya existe, la reemplaza."""
    nombre = " ".join(nombre.split())
    if not nombre or len(nombre) > 80:
        raise ValueError("Ponle un nombre a la vista (hasta 80 caracteres).")
    propias = {vista_srv.id_de_propia(c): c for c in proyecto.columnas}
    columnas = []
    for e in vista_srv.vista_de(proyecto):
        c = propias.get(e["id"])
        if c is None:
            columnas.append({"id": e["id"], "visible": e["visible"], "ancho": e.get("ancho")})
        else:
            columnas.append({"titulo": c.titulo, "visible": e["visible"], "ancho": (c.config or {}).get("ancho")})
    existentes = listar(db)
    v = next((v for v in existentes if v.nombre.casefold() == nombre.casefold()), None)
    if v is None:
        if len(existentes) >= MAX_VISTAS:
            raise ValueError(f"Puedes guardar hasta {MAX_VISTAS} vistas.")
        v = VistaGuardada(nombre=nombre, columnas=columnas)
        db.add(v)
    else:
        v.nombre, v.columnas = nombre, columnas
    db.commit()
    return v


def borrar(db: Session, vista_id: int) -> None:
    db.delete(_vista(db, vista_id))
    db.commit()


def aplicar(db: Session, vista_id: int, proyecto: Proyecto) -> list[str]:
    """Pone el proyecto como dice la vista. Las columnas propias que la vista no nombra quedan ocultas al final. Devuelve avisos."""
    guardada = _vista(db, vista_id).columnas
    por_titulo = {c.titulo.casefold(): c for c in proyecto.columnas}
    pedidas, puestas, avisos = [], set(), []
    for e in guardada:
        if "id" in e:
            pedidas.append({"id": e["id"], "visible": e["visible"], "ancho": e.get("ancho")})
            continue
        c = por_titulo.get(e["titulo"].casefold())
        if c is None:
            if e["visible"]:
                avisos.append(f"Este proyecto no tiene la columna «{e['titulo']}».")
            continue
        entrada = {"id": vista_srv.id_de_propia(c), "visible": e["visible"]}
        if e.get("ancho"):
            entrada["ancho"] = e["ancho"]
        pedidas.append(entrada)
        puestas.add(c.id)
    pedidas += [{"id": vista_srv.id_de_propia(c), "visible": False}
                for c in sorted(proyecto.columnas, key=lambda c: (c.orden, c.id)) if c.id not in puestas]
    vista_srv.guardar(db, proyecto, pedidas)
    return avisos
