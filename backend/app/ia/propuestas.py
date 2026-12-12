"""Propuestas de cambio: la IA propone, la persona decide. La IA NUNCA escribe en los datos por su cuenta.

Ciclo:  pendiente → aplicada → deshecha   (o pendiente → rechazada)
  * proponer(): valida todo contra los datos REALES (ids, alcance, ítems editables, APU de biblioteca, cantidades) y guarda la propuesta con una
    vista previa calculada por el servidor. Aún no cambia nada.
  * aplicar(): solo la persona. Reutiliza los servicios de siempre (los mismos que usan los botones de la app), uno por uno, y anota cada efecto.
    Si algo falla a medias, se revierte lo ya hecho y la propuesta queda pendiente.
  * deshacer(): revierte los efectos. Lo que la persona modificó después se CONSERVA y se avisa (no se borra trabajo suyo).
Operaciones permitidas (lista cerrada; el modelo no puede inventar otras):
  crear_modulo · agregar_item · agregar_desde_biblioteca · editar_item
Los precios salen de los APU de las bibliotecas o de los que la persona fije: la IA no fija precios por su cuenta.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db.models import Apu, Item, Modulo, Proyecto, PropuestaIa
from ..importers.b1_parser import parse_cantidad
from ..matching import LineaApuNueva
from ..services import costos as costos_srv, proyectos as srv
from .medicion import ErrorIa

MAX_OPERACIONES = 60
OPERACIONES = ("crear_modulo", "agregar_item", "agregar_desde_biblioteca", "editar_item")


class ErrorPropuesta(ErrorIa):
    """Algo que el modelo (al proponer) o la persona (al aplicar) deben saber. `codigo` es el HTTP que le corresponde (main.py lo convierte en respuesta)."""


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _texto(v, nombre: str, maximo: int, obligatorio: bool = True) -> Optional[str]:
    if v is None or (isinstance(v, str) and not v.strip()):
        if obligatorio:
            raise ErrorPropuesta(f"Falta «{nombre}».")
        return None
    if not isinstance(v, str):
        raise ErrorPropuesta(f"«{nombre}» debe ser texto.")
    return " ".join(v.split())[:maximo]


def _cantidad(v) -> Optional[str]:
    """Texto de cantidad con coma decimal (la convención del servidor). Acepta número o texto; vacío = sin cantidad todavía."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ErrorPropuesta("La cantidad debe ser un número.")
    t = format(Decimal(str(v)), "f").replace(".", ",") if isinstance(v, (int, float)) else str(v).strip()
    valor = parse_cantidad(t)
    if valor is None or valor < 0:
        raise ErrorPropuesta(f"Cantidad no válida: «{v}». Usa solo números no negativos.")
    return t


def _precio_en_proyecto(proyecto: Proyecto, apu: Apu) -> Optional[Decimal]:
    """El precio unitario que tendrá el ítem al vincular este APU: el MISMO cálculo que hace la app (con el modelo de costos del proyecto)."""
    d = lambda v: None if v is None else Decimal(str(v))  # noqa: E731
    lineas = [LineaApuNueva(l.tipo, l.descripcion, l.unidad, d(l.cantidad), d(l.precio_unitario), l.origen_dato, l.origen_rendimiento, l.requerido_por_pliego, l.estado)
              for l in apu.lineas]
    return costos_srv.precio_unitario(costos_srv.modelo_del_proyecto(proyecto), lineas)


def _num(v) -> Optional[str]:
    """Número comparable sin importar cómo lo devuelva la base (124.74 / 124.7400)."""
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def _entero(v, nombre: str) -> int:
    if isinstance(v, bool) or not (isinstance(v, int) or (isinstance(v, float) and v == int(v)) or (isinstance(v, str) and v.strip().isdigit())):
        raise ErrorPropuesta(f"«{nombre}» debe ser un número entero.")
    return int(v)


# ---- Validar y previsualizar ------------------------------------------------------------------------------

def validar(db: Session, proyecto: Proyecto, cambios) -> tuple[list[dict], dict]:
    """(operaciones limpias, vista previa). Lanza ErrorPropuesta con un mensaje que el modelo puede usar para corregirse."""
    if not isinstance(cambios, list) or not cambios:
        raise ErrorPropuesta("«cambios» debe ser una lista con al menos una operación.")
    if len(cambios) > MAX_OPERACIONES:
        raise ErrorPropuesta(f"Demasiadas operaciones ({len(cambios)}): máximo {MAX_OPERACIONES} por propuesta. Divídela en varias.")
    refs: dict[str, str] = {}  # ref de módulo nuevo -> nombre (para la vista previa)
    modulos_del_proyecto = {m.id: m for m in proyecto.modulos}
    limpias: list[dict] = []
    lineas: list[dict] = []
    total = Decimal(0)
    hay_total = False
    editados: set[int] = set()

    def destino(op: dict, n: int) -> tuple[object, str]:
        m = op.get("modulo")
        if isinstance(m, str) and not m.strip().isdigit():
            if m not in refs:
                raise ErrorPropuesta(f"Operación {n}: el módulo «{m}» no se creó antes en esta propuesta. Usa crear_modulo primero o un id de módulo existente.")
            return m, refs[m]
        mid = _entero(m, "modulo")
        if mid not in modulos_del_proyecto:
            raise ErrorPropuesta(f"Operación {n}: el módulo {mid} no existe en este proyecto.")
        return mid, modulos_del_proyecto[mid].nombre

    for n, op in enumerate(cambios, 1):
        if not isinstance(op, dict) or op.get("op") not in OPERACIONES:
            raise ErrorPropuesta(f"Operación {n}: «op» debe ser una de {', '.join(OPERACIONES)}.")
        tipo = op["op"]
        try:
            if tipo == "crear_modulo":
                ref = _texto(op.get("ref"), "ref", 20)
                if ref in refs:
                    raise ErrorPropuesta(f"Operación {n}: la ref «{ref}» está repetida.")
                nombre = _texto(op.get("nombre"), "nombre", 200)
                refs[ref] = nombre
                limpias.append(dict(op=tipo, ref=ref, nombre=nombre, codigo=_texto(op.get("codigo"), "codigo", 20, False)))
                lineas.append(dict(op=tipo, texto=f"Módulo nuevo: {nombre}"))
            elif tipo == "agregar_item":
                mod, mod_nombre = destino(op, n)
                desc, uni, cant = _texto(op.get("descripcion"), "descripcion", 1000), _texto(op.get("unidad"), "unidad", 20), _cantidad(op.get("cantidad"))
                limpias.append(dict(op=tipo, modulo=mod, descripcion=desc, unidad=uni, cantidad=cant))
                lineas.append(dict(op=tipo, texto=desc, modulo=mod_nombre, unidad=uni, cantidad=cant, nota="Sin precio: lo defines tú o vinculas un APU."))
            elif tipo == "agregar_desde_biblioteca":
                mod, mod_nombre = destino(op, n)
                apu = db.get(Apu, _entero(op.get("apu_id"), "apu_id"))  # filtrado por dueño: el de otra persona «no existe»
                if apu is None or apu.biblioteca_id is None:
                    raise ErrorPropuesta(f"Operación {n}: ese apu_id no existe en tus bibliotecas. Búscalo con buscar_apus_biblioteca.")
                cant = _cantidad(op.get("cantidad"))
                limpias.append(dict(op=tipo, modulo=mod, apu_id=apu.id, cantidad=cant))
                costo = _precio_en_proyecto(proyecto, apu)
                tot = None
                if costo is not None and cant is not None:
                    tot = Decimal(str(costo)) * parse_cantidad(cant)
                    total += tot
                    hay_total = True
                lineas.append(dict(op=tipo, texto=apu.nombre, modulo=mod_nombre, unidad=apu.unidad or apu.unidad_normalizada, cantidad=cant,
                                   precio_unitario=None if costo is None else str(Decimal(str(costo)).quantize(Decimal("0.01"))),
                                   total=None if tot is None else str(tot.quantize(Decimal("0.01"))),
                                   nota="Con el APU de tu biblioteca (se copia al proyecto)." if costo is not None else "El APU de tu biblioteca tiene líneas sin precio o sin cantidad: el ítem quedará pendiente."))
            else:  # editar_item
                iid = _entero(op.get("item_id"), "item_id")
                it = db.get(Item, iid)
                if it is None or it.modulo_id not in modulos_del_proyecto:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} no existe en este proyecto.")
                if it.bloqueado:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} viene del Formulario B-1 y no se modifica.")
                if iid in editados:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya se edita en otra operación; júntalas.")
                editados.add(iid)
                cam: dict = {}
                if op.get("descripcion") is not None:
                    cam["descripcion"] = _texto(op["descripcion"], "descripcion", 1000)
                if op.get("unidad") is not None:
                    cam["unidad"] = _texto(op["unidad"], "unidad", 20)
                if "cantidad" in op and op["cantidad"] is not None:
                    cam["cantidad"] = _cantidad(op["cantidad"]) or ""
                if not cam:
                    raise ErrorPropuesta(f"Operación {n}: no indica nada que cambiar.")
                limpias.append(dict(op=tipo, item_id=iid, **cam))
                antes = dict(descripcion=it.descripcion, unidad=it.unidad, cantidad=it.cantidad_texto or None)
                lineas.append(dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion}"[:200], cambios={k: dict(antes=antes[k], despues=v or None) for k, v in cam.items()}))
        except ErrorPropuesta as e:
            if str(e).startswith("Operación"):
                raise
            raise ErrorPropuesta(f"Operación {n}: {e}") from None
    previa = dict(lineas=lineas, total_estimado=str(total.quantize(Decimal("0.01"))) if hay_total else None,
                  aviso="Suma solo lo que trae APU de tu biblioteca y cantidad, con el precio que la app calculará según el modelo de costos de este proyecto. Los ítems sin APU quedan pendientes de precio.")
    return limpias, previa


def proponer(db: Session, usuario_id: int, sesion_id: Optional[int], proyecto: Proyecto, agente: str, titulo: str, cambios) -> PropuestaIa:
    titulo = _texto(titulo, "titulo", 160)
    limpias, previa = validar(db, proyecto, cambios)
    p = PropuestaIa(usuario_id=usuario_id, sesion_id=sesion_id, proyecto_id=proyecto.id, agente=agente, titulo=titulo, cambios=limpias, vista_previa=previa)
    db.add(p)
    db.commit()
    return p


# ---- Aplicar ---------------------------------------------------------------------------------------------

def _instantanea(it: Item) -> dict:
    return dict(descripcion=it.descripcion, unidad=it.unidad, cantidad_texto=it.cantidad_texto, modo_precio=it.modo_precio,
                precio_unitario=_num(it.precio_unitario), apu_id=it.apu_id)


def _propuesta(db: Session, propuesta_id: int) -> PropuestaIa:
    p = db.get(PropuestaIa, propuesta_id)  # filtrado por dueño: la ajena «no existe»
    if p is None:
        raise ErrorPropuesta("No existe esa propuesta.", 404)
    return p


def aplicar(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    # Se «reclama» con un UPDATE condicional: un doble clic o dos pestañas no la aplican dos veces.
    reclamada = db.execute(update(PropuestaIa).where(PropuestaIa.id == p.id, PropuestaIa.estado == "pendiente").values(estado="aplicando")).rowcount
    db.commit()
    if reclamada != 1:
        db.refresh(p)
        raise ErrorPropuesta(f"Esta propuesta ya está «{p.estado}»: no se puede aplicar de nuevo.", 409)
    db.refresh(p)
    efectos: list[dict] = []
    try:
        proyecto = db.get(Proyecto, p.proyecto_id)
        if proyecto is None:
            raise ErrorPropuesta("El proyecto ya no existe.", 404)
        limpias, _ = validar(db, proyecto, p.cambios)  # los datos pudieron cambiar desde que se propuso
        modulos: dict[str, int] = {}

        def mid(v) -> int:
            return v if isinstance(v, int) else modulos[v]

        for op in limpias:
            t = op["op"]
            if t == "crear_modulo":
                m = srv.crear_modulo(db, proyecto, op["nombre"], op.get("codigo"))
                modulos[op["ref"]] = m.id
                efectos.append(dict(t="modulo", id=m.id))
            elif t == "agregar_item":
                it = srv.crear_item(db, mid(op["modulo"]), op["descripcion"], op["unidad"], op["cantidad"])
                efectos.append(dict(t="item", id=it.id, despues=_instantanea(it)))
            elif t == "agregar_desde_biblioteca":
                for it in srv.agregar_desde_biblioteca(db, mid(op["modulo"]), [(op["apu_id"], op["cantidad"])]):
                    efectos.append(dict(t="item", id=it.id, despues=_instantanea(it)))
            else:
                it = db.get(Item, op["item_id"])
                antes = dict(descripcion=it.descripcion, unidad=it.unidad, cantidad=it.cantidad_texto)
                cam = {k: op[k] for k in ("descripcion", "unidad", "cantidad") if k in op}
                srv.editar_item(db, it.id, cam)
                db.refresh(it)
                efectos.append(dict(t="edicion", id=it.id, antes=antes, despues=_instantanea(it)))
    except Exception as e:  # noqa: BLE001 — se revierte lo hecho, sea cual sea el fallo
        db.rollback()
        _revertir(db, efectos, forzar=True)
        p = db.get(PropuestaIa, propuesta_id)
        p.estado, p.efectos, p.resultado = "pendiente", None, dict(error=str(e)[:300])
        db.commit()
        if isinstance(e, ErrorPropuesta):
            raise
        if isinstance(e, (ValueError, LookupError)):
            raise ErrorPropuesta(f"No se pudo aplicar: {e}. No se cambió nada.") from None
        raise
    p = db.get(PropuestaIa, propuesta_id)
    p.estado, p.efectos, p.resultado, p.resuelta_en = "aplicada", efectos, None, _ahora()
    db.commit()
    return p


# ---- Rechazar y deshacer ---------------------------------------------------------------------------------

def rechazar(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    if p.estado != "pendiente":
        raise ErrorPropuesta(f"Esta propuesta ya está «{p.estado}».", 409)
    p.estado, p.resuelta_en = "rechazada", _ahora()
    db.commit()
    return p


def _revertir(db: Session, efectos: list[dict], forzar: bool = False) -> dict:
    """Revierte en orden inverso. Sin `forzar`, lo que la persona tocó después NO se borra ni se pisa: se conserva y se avisa."""
    conservados: list[str] = []
    revertidos = 0
    for e in reversed(efectos or []):
        try:
            if e["t"] == "item":
                it = db.get(Item, e["id"])
                if it is None:
                    continue  # ya lo borró la persona
                if not forzar and _instantanea(it) != e["despues"]:
                    conservados.append(f"Ítem {it.numero} «{it.descripcion[:60]}»: lo modificaste después, se conserva.")
                    continue
                srv.borrar_item(db, it.id)
                revertidos += 1
            elif e["t"] == "edicion":
                it = db.get(Item, e["id"])
                if it is None:
                    continue
                if not forzar and _instantanea(it) != e["despues"]:
                    conservados.append(f"Ítem {it.numero}: lo modificaste después, se conserva tu versión.")
                    continue
                srv.editar_item(db, it.id, dict(descripcion=e["antes"]["descripcion"], unidad=e["antes"]["unidad"], cantidad=e["antes"]["cantidad"]))
                revertidos += 1
            elif e["t"] == "modulo":
                m = db.get(Modulo, e["id"])
                if m is None:
                    continue
                if m.items:
                    conservados.append(f"Módulo «{m.nombre}»: tiene ítems que no son de esta propuesta, se conserva.")
                    continue
                srv.borrar_modulo(db, m.id)
                revertidos += 1
        except (ValueError, LookupError) as ex:
            db.rollback()
            conservados.append(f"No se pudo revertir uno de los cambios: {ex}")
    return dict(revertidos=revertidos, conservados=conservados)


def deshacer(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    if p.estado != "aplicada":
        raise ErrorPropuesta("Solo se puede deshacer una propuesta aplicada.", 409)
    reclamada = db.execute(update(PropuestaIa).where(PropuestaIa.id == p.id, PropuestaIa.estado == "aplicada").values(estado="deshaciendo")).rowcount
    db.commit()
    if reclamada != 1:
        raise ErrorPropuesta("Esta propuesta ya se está deshaciendo.", 409)
    res = _revertir(db, list(db.get(PropuestaIa, propuesta_id).efectos or []))
    p = db.get(PropuestaIa, propuesta_id)
    p.estado, p.resultado, p.resuelta_en = "deshecha", res, _ahora()
    db.commit()
    return p
