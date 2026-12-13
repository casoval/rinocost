"""Plantillas de proyecto: un molde (módulos e ítems con cantidades fijas y su análisis de precio) para empezar proyectos nuevos.

Una plantilla ES un proyecto marcado con `es_plantilla`: así guardar, duplicar y aplicar reutilizan `proyectos.duplicar`, que ya hace
una copia completa e independiente (módulos, ítems, APU con todas sus líneas, modelo de cálculo). Se edita con el mismo editor de
proyectos. Aplicarla NO deja ningún vínculo: cambiar el proyecto no cambia la plantilla y viceversa."""
import copy
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db.models import PreguntaOmitida, Proyecto
from ..schemas import PlantillaOut
from . import proyectos as proyectos_srv


def a_resumen(p: Proyecto) -> PlantillaOut:
    return PlantillaOut(
        id=p.id, nombre=p.nombre, descripcion=p.notas, total_modulos=len(p.modulos),
        total_items=sum(len(m.items) for m in p.modulos), modulos=[m.nombre for m in p.modulos[:8]], creado_en=p.creado_en,
    )


def listar(db: Session) -> list[PlantillaOut]:
    filas = db.scalars(select(Proyecto).where(Proyecto.es_plantilla.is_(True))).all()
    return [a_resumen(p) for p in sorted(filas, key=lambda p: p.nombre.lower())]


def obtener(db: Session, plantilla_id: int) -> Proyecto:
    p = db.get(Proyecto, plantilla_id)
    if p is None or not p.es_plantilla:
        raise LookupError("Plantilla no encontrada.")
    return p


def _titulo(nombre: Optional[str]) -> str:
    t = " ".join((nombre or "").split())[:200]
    if not t:
        raise ValueError("Escribe un nombre para la plantilla.")
    return t


def _libre(db: Session, titulo: str, ignorar_id: Optional[int] = None) -> str:
    """El nombre no puede repetirse entre plantillas (sin importar mayúsculas), para no confundirlas al elegir."""
    usados = {p.nombre.lower() for p in db.scalars(select(Proyecto).where(Proyecto.es_plantilla.is_(True))).all() if p.id != ignorar_id}
    if titulo.lower() in usados:
        raise ValueError(f"Ya tienes una plantilla llamada «{titulo}». Elige otro nombre.")
    return titulo


def _descripcion(texto: Optional[str]) -> Optional[str]:
    return (texto or "").strip()[:1000] or None


def _como_plantilla(descripcion: Optional[str]):
    def ajustar(p: Proyecto) -> None:
        p.es_plantilla = True
        p.notas = _descripcion(descripcion)
        p.entidad, p.ubicacion, p.archivo_b1 = None, None, None
        p.precio_referencial = None   # el tope es de ESA licitación, no del molde
        p.alertas.clear()   # los avisos de la importación pertenecen al proyecto original, no al molde
        for m in p.modulos:   # lo del pliego es de ESE proyecto: la plantilla guarda lo genérico (ítems, cantidades, APU con precios)
            for it in m.items:
                it.especificacion = None
                it.requisitos = []
                it.datos_tecnicos = []
    return ajustar


def _sin_preguntas(db: Session, p: Proyecto) -> Proyecto:
    db.execute(delete(PreguntaOmitida).where(PreguntaOmitida.proyecto_id == p.id))   # «omitir» era decisión de otro proyecto
    db.commit()
    db.refresh(p)
    return p


def crear_vacia(db: Session, nombre: str, descripcion: Optional[str] = None) -> Proyecto:
    """Plantilla sin módulos: se arma en el editor de proyectos, trayendo ítems de las bibliotecas."""
    titulo = _libre(db, _titulo(nombre))
    p = proyectos_srv.crear_vacio(db, titulo, notas=descripcion, es_plantilla=True)
    p.es_plantilla, p.notas = True, _descripcion(descripcion)
    db.commit()
    db.refresh(p)
    return p


def desde_proyecto(db: Session, proyecto: Proyecto, nombre: str, descripcion: Optional[str] = None) -> Proyecto:
    """Guarda una copia del proyecto como plantilla. El proyecto original no cambia."""
    if proyecto.es_plantilla:
        raise ValueError("Eso ya es una plantilla: usa «Duplicar».")
    titulo = _libre(db, _titulo(nombre))
    return _sin_preguntas(db, proyectos_srv.duplicar(db, proyecto, titulo, ajustar=_como_plantilla(descripcion)))


def duplicar(db: Session, plantilla: Proyecto, nombre: Optional[str] = None) -> Proyecto:
    if nombre is not None and nombre.strip():
        titulo = _libre(db, _titulo(nombre))
    else:   # «X (copia)», «X (copia 2)»…
        base, n = f"{plantilla.nombre} (copia)", 1
        titulo = base
        while True:
            try:
                titulo = _libre(db, titulo[:200]); break
            except ValueError:
                n += 1; titulo = f"{plantilla.nombre} (copia {n})"
    return _sin_preguntas(db, proyectos_srv.duplicar(db, plantilla, titulo, ajustar=_como_plantilla(plantilla.notas)))


def editar(db: Session, plantilla: Proyecto, cambios: dict) -> Proyecto:
    if "nombre" in cambios and cambios["nombre"] is not None:
        plantilla.nombre = _libre(db, _titulo(cambios["nombre"]), ignorar_id=plantilla.id)
    if "descripcion" in cambios:
        plantilla.notas = _descripcion(cambios["descripcion"])
    db.commit()
    db.refresh(plantilla)
    return plantilla


def eliminar(db: Session, plantilla: Proyecto) -> None:
    """Borra solo la plantilla: los proyectos que se crearon con ella no cambian (son copias)."""
    db.delete(plantilla)
    db.commit()


def aplicar(db: Session, plantilla: Proyecto, nombre: str, entidad: Optional[str] = None, ubicacion: Optional[str] = None,
            notas: Optional[str] = None, modelo: Optional[dict] = None) -> Proyecto:
    """Crea un proyecto nuevo con todo lo de la plantilla. Los ítems quedan editables (cantidades, nombres, precios)."""
    titulo = " ".join((nombre or "").split())[:200]
    if not titulo:
        raise ValueError("Escribe un nombre para el proyecto.")
    limpio = proyectos_srv._limpio

    def ajustar(p: Proyecto) -> None:
        p.es_plantilla = False
        p.nombre, p.entidad, p.ubicacion = titulo, limpio(entidad, 200), limpio(ubicacion, 200)
        p.notas = (notas or "").strip() or None
        p.archivo_b1 = None
        p.modelo_costos = copy.deepcopy(modelo) if modelo else p.modelo_costos
        p.alertas.clear()
        for m in p.modulos:
            for it in m.items:
                it.origen, it.bloqueado, it.original = "plantilla", False, None

    nuevo = proyectos_srv.duplicar(db, plantilla, titulo, ajustar=ajustar)
    db.execute(delete(PreguntaOmitida).where(PreguntaOmitida.proyecto_id == nuevo.id))   # las respuestas «omitir» eran de otro proyecto
    db.commit()
    return nuevo
