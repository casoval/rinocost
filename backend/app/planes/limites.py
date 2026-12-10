"""Límites del plan al CREAR proyectos, plantillas y bibliotecas.

Solo actúa en sesiones «con dueño» (peticiones de una persona con sesión iniciada): los scripts, migraciones y el administrador
no tienen tope. Quien ya está por encima del límite (por ejemplo tras bajar de plan) conserva y edita lo que tiene; lo que no
puede es crear más. Los datos nunca se borran por cambiar de plan.
"""
from sqlalchemy import event
from sqlalchemy.orm import Session

from ..db import alcance
from ..db.models import Biblioteca, Proyecto, Usuario
from . import servicio

_NOMBRES = {"proyectos": "proyectos", "plantillas": "plantillas", "bibliotecas": "bibliotecas"}


class ErrorLimite(Exception):
    def __init__(self, recurso: str, limite: int, plan: str):
        super().__init__(f"Tu plan «{plan}» permite hasta {limite} {_NOMBRES[recurso]}. Para crear más, cambia de plan.")
        self.recurso, self.limite, self.plan = recurso, limite, plan


def _recurso(obj) -> str | None:
    if isinstance(obj, Proyecto):
        return "plantillas" if obj.es_plantilla else "proyectos"
    if isinstance(obj, Biblioteca):
        return "bibliotecas"
    return None


# Una plantilla nace como proyecto y se marca después (ver services/plantillas.py), así que el tipo definitivo solo se conoce
# al confirmar. Por eso se anotan los objetos nuevos al guardar y se revisa el conteo justo antes del commit.
_CLAVE = "_limites_nuevos"


@event.listens_for(Session, "before_flush")
def _anotar_nuevos(db: Session, _ctx, _instancias) -> None:
    if alcance.dueno(db) is None:
        return
    nuevos = [o for o in db.new if isinstance(o, (Proyecto, Biblioteca))]
    if nuevos:
        db.info.setdefault(_CLAVE, []).extend(nuevos)


@event.listens_for(Session, "after_soft_rollback")
def _olvidar(db: Session, _previo) -> None:
    db.info.pop(_CLAVE, None)


@event.listens_for(Session, "before_commit")
def _controlar_limites(db: Session) -> None:
    uid = alcance.dueno(db)
    # Al commit, SQLAlchemy llama a este gancho ANTES de su último flush: lo ya guardado está en _CLAVE y lo pendiente, en db.new.
    nuevos = db.info.pop(_CLAVE, None) or []
    nuevos = nuevos + [o for o in db.new if isinstance(o, (Proyecto, Biblioteca))]
    if uid is None or not nuevos:
        return
    db.flush()  # que el estado definitivo (p. ej. es_plantilla) ya esté en la base antes de contar
    with db.no_autoflush:
        if getattr(db.get(Usuario, uid), "rol", None) == "admin":
            return  # el personal de la plataforma no tiene tope en sus propios datos
        sit = servicio.situacion(db, uid)
        if sit.plan is None:
            return  # base sin planes sembrados: sin límites
        creados = {r for o in nuevos if (r := _recurso(o))}
        for recurso in creados:
            limite = getattr(sit.plan, f"max_{recurso}")
            if limite is not None and servicio.contar(db, uid, recurso) > limite:
                raise ErrorLimite(recurso, limite, sit.plan.nombre)
