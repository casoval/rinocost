"""Modelo de costos del proyecto: del costo directo del APU al precio unitario (B-2).

Cada proyecto guarda una COPIA del modelo (JSON). Sin modelo (proyectos anteriores) el precio sigue siendo el costo
directo, como antes. Cambiar el modelo recalcula todos los ítems con APU.
"""
from decimal import Decimal
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..costos import ModeloCostos, ResultadoCostos, calcular, obtener_predefinido, validar_modelo
from ..db.models import Item, PerfilCostos, Proyecto
from ..matching import LineaApuNueva, costos_directos


def modelo_del_proyecto(proyecto: Optional[Proyecto]) -> ModeloCostos:
    if proyecto is None or not proyecto.modelo_costos:
        return obtener_predefinido("costo_directo")
    return ModeloCostos.desde_dict(proyecto.modelo_costos)


def calcular_apu(modelo: ModeloCostos, lineas: Sequence[LineaApuNueva]) -> Optional[ResultadoCostos]:
    """None si el APU está incompleto (nunca se inventa un precio)."""
    d = costos_directos(lineas, modelo.decimales_lineas)
    if d is None:
        return None
    return calcular(modelo, d["material"], d["mano_obra"], d["equipo"])


def precio_unitario(modelo: ModeloCostos, lineas: Sequence[LineaApuNueva]) -> Optional[Decimal]:
    r = calcular_apu(modelo, lineas)
    return None if r is None else r.precio


def asignar_modelo(db: Session, proyecto: Proyecto, definicion: dict) -> list[str]:
    """Valida y guarda el modelo del proyecto, y recalcula sus ítems. Devuelve los problemas (vacío = guardado)."""
    try:
        modelo = ModeloCostos.desde_dict(definicion)
    except ValueError as e:
        return [str(e)]
    except (KeyError, TypeError, ArithmeticError, AttributeError) as e:
        return [f"El modelo no tiene el formato esperado ({type(e).__name__}: {e})."]
    problemas = validar_modelo(modelo)
    if problemas:
        return problemas
    proyecto.modelo_costos = modelo.a_dict()
    db.flush()
    from .apu import recalcular_item  # import tardío: apu.py usa este módulo
    for it in db.scalars(select(Item).join(Item.modulo).where(Item.modulo.has(proyecto_id=proyecto.id))).all():
        if it.apu_id is not None:
            recalcular_item(it)
    db.commit()
    return []


def restaurar_modelo(db: Session, proyecto: Proyecto, antes: Optional[dict]) -> None:
    """Devuelve el modelo del proyecto EXACTAMENTE a como estaba (None = «solo costo directo») y recalcula sus ítems."""
    proyecto.modelo_costos = antes
    db.flush()
    from .apu import recalcular_item  # import tardío: apu.py usa este módulo
    for it in db.scalars(select(Item).join(Item.modulo).where(Item.modulo.has(proyecto_id=proyecto.id))).all():
        if it.apu_id is not None:
            recalcular_item(it)
    db.commit()


# ---- Perfiles del usuario y elección del modelo ------------------------------------------------------------

def _validado(definicion: dict) -> ModeloCostos:
    try:
        m = ModeloCostos.desde_dict(definicion)
    except ValueError:
        raise
    except (KeyError, TypeError, ArithmeticError, AttributeError) as e:
        raise ValueError(f"El modelo no tiene el formato esperado ({type(e).__name__}: {e}).") from e
    problemas = validar_modelo(m)
    if problemas:
        raise ValueError(" | ".join(problemas))
    return m


def _candidatos(db: Session) -> list[tuple[str, ModeloCostos, Optional[PerfilCostos]]]:
    """Todos los modelos de partida: (clave, modelo con su nombre, perfil o None). Un perfil dañado se salta."""
    from ..costos import MODELOS_PREDEFINIDOS
    out: list[tuple[str, ModeloCostos, Optional[PerfilCostos]]] = [
        (f"predefinido:{c}", obtener_predefinido(c), None) for c in MODELOS_PREDEFINIDOS]
    for p in db.scalars(select(PerfilCostos).order_by(PerfilCostos.nombre)).all():
        try:
            m = ModeloCostos.desde_dict({**p.definicion, "origen": None})
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
            continue
        m.nombre = p.nombre
        out.append((f"perfil:{p.id}", m, p))
    return out


def listar_modelos(db: Session) -> list[dict]:
    """Predefinidos + perfiles propios, cada uno con su `clave` (predefinido:<codigo> | perfil:<id>) y su `origen`
    (para que la copia que se haga de él ya sepa de dónde viene)."""
    out = []
    for clave, m, perfil in _candidatos(db):
        d = m.con_origen(clave).a_dict()
        if perfil is None:
            out.append({**d, "clave": clave, "propio": False, "id": None})
        else:
            out.append({**d, "descripcion": perfil.descripcion or m.descripcion, "clave": clave, "propio": True, "id": perfil.id})
    return out


def resolver_modelo(db: Session, clave: Optional[str]) -> ModeloCostos:
    """'predefinido:bolivia_b2' | 'perfil:3' | None (= B-2 de Bolivia). Lanza LookupError si no existe.
    El modelo devuelto es una copia que ya anota de dónde viene (`origen`)."""
    clave = clave or "predefinido:bolivia_b2"
    tipo, _, valor = clave.partition(":")
    if tipo == "predefinido":
        try:
            return obtener_predefinido(valor).con_origen(clave)
        except KeyError as e:
            raise LookupError(str(e)) from e
    if tipo == "perfil" and valor.isdigit():
        perfil = db.get(PerfilCostos, int(valor))
        if perfil is None:
            raise LookupError("Ese perfil de cálculo ya no existe.")
        m = ModeloCostos.desde_dict({**perfil.definicion, "origen": None})
        m.nombre = perfil.nombre
        return m.con_origen(clave)
    raise LookupError(f"Modelo desconocido: '{clave}'.")


def guardar_perfil(db: Session, nombre: str, definicion: dict, perfil_id: Optional[int] = None) -> PerfilCostos:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError("El perfil necesita un nombre.")
    m = _validado(definicion)
    m.origen = None   # un perfil es un punto de partida: no arrastra el origen del proyecto del que salió
    existente = db.scalar(select(PerfilCostos).where(PerfilCostos.nombre == nombre))
    if existente is not None and existente.id != perfil_id:
        raise ValueError(f"Ya tienes un perfil llamado «{nombre}».")
    perfil = db.get(PerfilCostos, perfil_id) if perfil_id is not None else None
    if perfil_id is not None and perfil is None:
        raise LookupError("Ese perfil ya no existe.")
    if perfil is None:
        perfil = PerfilCostos(nombre=nombre, definicion=m.a_dict())
        db.add(perfil)
    perfil.nombre, perfil.definicion, perfil.descripcion = nombre, m.a_dict(), m.descripcion
    db.commit()
    return perfil


def borrar_perfil(db: Session, perfil_id: int) -> None:
    perfil = db.get(PerfilCostos, perfil_id)
    if perfil is None:
        raise LookupError("Ese perfil ya no existe.")
    db.delete(perfil)  # los proyectos conservan su copia
    db.commit()


# ---- Reconocer un modelo que viene de afuera (.rino, otro equipo) -------------------------------------------------

def _valores(m: ModeloCostos) -> dict:
    return {p.codigo: (p.porcentaje, p.activo, s.activo) for s in m.secciones for p in s.pasos}


def reconocer_modelo(db: Session, definicion: dict) -> tuple[dict, Optional[ModeloCostos]]:
    """Compara un modelo con los predefinidos y los perfiles de ESTA instalación. Devuelve (info, candidato):
    exacto = mismos conceptos, bases y valores · parecido = mismos conceptos y bases, valores distintos (se listan los cambios)
    · nuevo = ningún modelo tiene esa estructura. `candidato` es el modelo reconocido (con su origen) o None."""
    m = ModeloCostos.desde_dict({**definicion, "origen": None})
    mios = _valores(m)
    mejor = None
    for clave, cand, _ in _candidatos(db):
        if cand.estructura() != m.estructura():
            continue
        suyos = _valores(cand)
        cambios = [{"codigo": c, "etiqueta": next(p.etiqueta.split(" = ")[0] for s in m.secciones for p in s.pasos if p.codigo == c),
                    "de": str(suyos[c][0]), "a": str(mios[c][0])} for c in mios if mios[c] != suyos[c]]
        if mejor is None or len(cambios) < len(mejor[2]):
            mejor = (clave, cand, cambios)
        if not cambios:
            break
    if mejor is None:
        return {"tipo": "nuevo", "clave": None, "nombre": None, "cambios": []}, None
    clave, cand, cambios = mejor
    return ({"tipo": "parecido" if cambios else "exacto", "clave": clave, "nombre": cand.nombre, "cambios": cambios},
            cand.con_origen(clave))
