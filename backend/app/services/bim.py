"""Modelos BIM (IFC) de un proyecto: guardar lo leído, resumir cantidades y listar elementos.

Las cantidades del modelo viven aparte de Item.cantidad (el B-1 manda). Aquí solo se guardan y se resumen,
con la trazabilidad hasta el GlobalId de cada elemento.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Optional

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..db.models import ElementoBim, ModeloBim, VinculoBim
from ..importers.ifc_comun import UNIDAD_POR_TIPO, construir_avisos, convertir
from ..importers.ifc_parser import ResultadoIfc, leer_ifc

_CUATRO = Decimal("0.0001")


class ModeloRepetido(Exception):
    """El mismo archivo (misma huella) ya está cargado en el proyecto."""

    def __init__(self, modelo: ModeloBim):
        super().__init__(f"Este archivo ya está cargado en el proyecto como «{modelo.archivo}» (modelo {modelo.id}).")
        self.modelo = modelo


class ImportacionInvalida(Exception):
    """La importación por lotes no admite esta operación (modelo ya finalizado, tope de elementos, etc.). Va como 409."""


_CANCELADA = "La importación ya no existe: se canceló o se reemplazó mientras llegaban los datos."


class ModeloEnImportacion(Exception):
    """El modelo todavía está recibiendo lotes: sus totales serían parciales y no se muestran."""


def importar_ifc(db: Session, proyecto_id: int, ruta: str | Path, nombre_archivo: str, huella: Optional[str] = None) -> ModeloBim:
    """Lee el IFC y guarda el modelo con sus elementos. Todo o nada: si falla, no queda nada a medias."""
    if huella:
        previo = db.scalar(select(ModeloBim).where(ModeloBim.proyecto_id == proyecto_id, ModeloBim.huella == huella))
        if previo is not None:
            raise ModeloRepetido(previo)
    leido: ResultadoIfc = leer_ifc(ruta)  # puede lanzar IfcError
    modelo = ModeloBim(
        proyecto_id=proyecto_id, archivo=nombre_archivo[:255], esquema=leido.esquema, huella=huella,
        unidad_longitud=leido.unidad_longitud, avisos=leido.avisos,
    )
    modelo.elementos = [
        ElementoBim(
            global_id=e.global_id, clase=e.clase, nombre=(e.nombre or None) and e.nombre[:255],
            tipo=(e.tipo or None) and e.tipo[:255], nivel=(e.nivel or None) and e.nivel[:120],
            materiales=e.materiales, cantidades=[c.a_dict() for c in e.cantidades],
        )
        for e in leido.elementos
    ]
    db.add(modelo)
    db.commit()
    return modelo


def borrar_modelo(db: Session, modelo: ModeloBim) -> None:
    """Borra el modelo y sus elementos con un DELETE directo: el ORM, por su cuenta, cargaría en memoria todos los elementos
    (hasta cientos de miles) solo para eliminarlos de a uno."""
    db.execute(delete(ElementoBim).where(ElementoBim.modelo_id == modelo.id))
    db.expire(modelo, ["elementos"])
    db.delete(modelo)


def crear_importacion(
    db: Session, proyecto_id: int, archivo: str, huella: str, esquema: Optional[str], unidad_longitud: Optional[str],
) -> ModeloBim:
    """Abre un modelo vacío en estado «importando» para recibir los elementos por lotes (camino del navegador).

    Un modelo ya terminado con la misma huella es un repetido (409). Uno que quedó a medias (cierre de pestaña, corte de
    internet) se reemplaza: así reintentar el mismo archivo no se queda bloqueado para siempre."""
    previo = db.scalar(select(ModeloBim).where(ModeloBim.proyecto_id == proyecto_id, ModeloBim.huella == huella))
    if previo is not None:
        if previo.estado == "listo":
            raise ModeloRepetido(previo)
        borrar_modelo(db, previo)
        db.flush()
    modelo = ModeloBim(
        proyecto_id=proyecto_id, archivo=archivo[:255], esquema=esquema, huella=huella, unidad_longitud=unidad_longitud,
        estado="importando", origen="navegador", avisos=[], ignorados=0,
        conteos={"total": 0, "sin_nivel": 0, "sin_cantidades": {}},
    )
    db.add(modelo)
    db.commit()
    return modelo


def agregar_lote(db: Session, modelo: ModeloBim, elementos: list[dict], max_elementos: int) -> dict:
    """Agrega un lote de elementos. El navegador manda valores CRUDOS y el factor a SI; aquí se convierte con Decimal.

    Un GlobalId ya recibido (en este lote o en uno anterior) se descarta y se cuenta: el aviso lo calcula el servidor."""
    if modelo.estado != "importando":
        raise ImportacionInvalida("Este modelo ya está finalizado: no admite más elementos.")
    conteos = dict(modelo.conteos or {})
    sin_cant = dict(conteos.get("sin_cantidades") or {})
    total = int(conteos.get("total", 0))
    if total + len(elementos) > max_elementos:
        raise ImportacionInvalida(f"El modelo superaría el máximo de {max_elementos:,} elementos.".replace(",", "."))

    ids = [e["global_id"] for e in elementos]
    ya = set(db.scalars(select(ElementoBim.global_id).where(ElementoBim.modelo_id == modelo.id, ElementoBim.global_id.in_(ids))))
    filas, repetidos = [], 0
    for e in elementos:
        if e["global_id"] in ya:
            repetidos += 1
            continue
        ya.add(e["global_id"])
        cantidades = [
            {"conjunto": c["conjunto"], "nombre": c["nombre"], "tipo": c["tipo"],
             "valor": convertir(c["valor"], c["factor"]), "unidad": UNIDAD_POR_TIPO[c["tipo"]]}
            for c in e["cantidades"]
        ]
        nivel = (e.get("nivel") or None) and e["nivel"][:120]
        if not cantidades:
            sin_cant[e["clase"]] = sin_cant.get(e["clase"], 0) + 1
        if nivel is None:
            conteos["sin_nivel"] = int(conteos.get("sin_nivel", 0)) + 1
        filas.append({
            "modelo_id": modelo.id, "global_id": e["global_id"], "clase": e["clase"],
            "nombre": (e.get("nombre") or None) and e["nombre"][:255], "tipo": (e.get("tipo") or None) and e["tipo"][:255],
            "nivel": nivel, "materiales": e.get("materiales") or [], "cantidades": cantidades,
        })
    conteos.update(total=total + len(filas), sin_cantidades=sin_cant)
    try:
        if filas:
            db.execute(insert(ElementoBim), filas)
        modelo.conteos = conteos  # se reasigna entero: SQLAlchemy no detecta cambios dentro de un JSON mutable
        modelo.ignorados = (modelo.ignorados or 0) + repetidos
        db.commit()
    except (IntegrityError, StaleDataError) as e:
        # El navegador canceló (y borró el modelo) mientras este lote todavía viajaba: no es un fallo del servidor.
        db.rollback()
        raise ImportacionInvalida(_CANCELADA) from e
    return {"recibidos": len(elementos), "guardados": len(filas), "repetidos": repetidos, "total": total + len(filas)}


def finalizar_importacion(db: Session, modelo: ModeloBim, unidad_propia: int = 0) -> ModeloBim:
    """Cierra la importación y calcula los avisos en el servidor, con sus propios conteos."""
    if modelo.estado != "importando":
        raise ImportacionInvalida("Este modelo ya estaba finalizado.")
    c = modelo.conteos or {}
    modelo.avisos = construir_avisos(
        int(c.get("total", 0)), c.get("sin_cantidades") or {}, int(c.get("sin_nivel", 0)), modelo.ignorados or 0, unidad_propia,
    )
    modelo.estado = "listo"
    try:
        db.commit()
    except (IntegrityError, StaleDataError) as e:
        db.rollback()
        raise ImportacionInvalida(_CANCELADA) from e
    return modelo


def exigir_listo(modelo: ModeloBim) -> None:
    if modelo.estado != "listo":
        raise ModeloEnImportacion("Este modelo todavía se está importando; sus totales aún no son definitivos.")


def listar_modelos(db: Session, proyecto_id: int) -> list[dict]:
    filas = db.execute(
        select(ModeloBim, func.count(ElementoBim.id))
        .outerjoin(ElementoBim, ElementoBim.modelo_id == ModeloBim.id)
        .where(ModeloBim.proyecto_id == proyecto_id)
        .group_by(ModeloBim.id)
        .order_by(ModeloBim.id)
    ).all()
    return [
        {
            "id": m.id, "archivo": m.archivo, "esquema": m.esquema, "unidad_longitud": m.unidad_longitud,
            "elementos": n, "avisos": m.avisos or [], "creado_en": m.creado_en, "estado": m.estado, "origen": m.origen, "huella": m.huella,
        }
        for m, n in filas
    ]


def resumen(db: Session, modelo_id: int) -> list[dict]:
    """Totales por (clase, tipo, nivel). Cada cantidad se suma por separado y dice en cuántos elementos aparece:
    así se ve si, por ejemplo, solo 8 de 10 muros traen «NetSideArea» (nada se completa en silencio)."""
    filas = db.execute(
        select(ElementoBim.clase, ElementoBim.tipo, ElementoBim.nivel, ElementoBim.cantidades).where(ElementoBim.modelo_id == modelo_id)
    ).all()
    grupos: dict[tuple, dict] = {}
    for clase, tipo, nivel, cantidades in filas:
        g = grupos.setdefault((clase, tipo or "", nivel or ""), {"clase": clase, "tipo": tipo, "nivel": nivel, "elementos": 0, "_q": {}})
        g["elementos"] += 1
        for c in cantidades or []:
            q = g["_q"].setdefault((c["conjunto"], c["nombre"]), {
                "conjunto": c["conjunto"], "nombre": c["nombre"], "tipo": c["tipo"], "unidad": c["unidad"],
                "total": Decimal(0), "en_elementos": 0,
            })
            q["total"] += Decimal(str(c["valor"]))
            q["en_elementos"] += 1
    salida = []
    for g in sorted(grupos.values(), key=lambda x: (x["clase"], x["tipo"] or "", x["nivel"] or "")):
        qs = sorted(g.pop("_q").values(), key=lambda x: (x["conjunto"], x["nombre"]))
        for q in qs:
            q["total"] = float(q["total"].quantize(_CUATRO, rounding=ROUND_HALF_UP))
        g["cantidades"] = qs
        g["sin_cantidades"] = g["elementos"] - max((q["en_elementos"] for q in qs), default=0)
        salida.append(g)
    return salida


def elementos(
    db: Session, modelo_id: int, *, clase: Optional[str] = None, nivel: Optional[str] = None, tipo: Optional[str] = None,
    buscar: Optional[str] = None, global_ids: Optional[list[str]] = None, limite: int = 100, desde: int = 0,
) -> tuple[int, list[ElementoBim]]:
    cond = [ElementoBim.modelo_id == modelo_id]
    if clase:
        cond.append(ElementoBim.clase == clase)
    if nivel:
        cond.append(ElementoBim.nivel == nivel)
    if tipo:
        cond.append(ElementoBim.tipo == tipo)
    if global_ids:
        cond.append(ElementoBim.global_id.in_(global_ids))
    if buscar:
        patron = f"%{buscar.strip()}%"
        cond.append(ElementoBim.nombre.ilike(patron) | ElementoBim.tipo.ilike(patron) | (ElementoBim.global_id == buscar.strip()))
    total = db.scalar(select(func.count(ElementoBim.id)).where(*cond)) or 0
    filas = db.scalars(select(ElementoBim).where(*cond).order_by(ElementoBim.id).limit(limite).offset(desde)).all()
    return total, list(filas)


def aviso_al_copiar(db: Session, proyecto_id: int, destino: str) -> Optional[str]:
    """Aviso de lo que NO viaja cuando el proyecto se guarda como .rino (destino «rino») o se duplica (destino «duplicado»).

    El .rino y el duplicado no llevan los modelos BIM ni sus vínculos con ítems (un modelo puede tener cientos de miles de elementos).
    En vez de perderlos en silencio, se avisa. Devuelve None si el proyecto no tiene modelos listos (no hay nada que avisar)."""
    archivos = list(db.scalars(select(ModeloBim.archivo).where(ModeloBim.proyecto_id == proyecto_id, ModeloBim.estado == "listo").order_by(ModeloBim.id)))
    if not archivos:
        return None
    vinculos = db.scalar(select(func.count(VinculoBim.id)).where(VinculoBim.proyecto_id == proyecto_id)) or 0
    nombres = ", ".join(f"«{a}»" for a in archivos[:3]) + (f" y {len(archivos) - 3} más" if len(archivos) > 3 else "")
    modelos = f"{len(archivos)} modelo BIM ({nombres})" if len(archivos) == 1 else f"{len(archivos)} modelos BIM ({nombres})"
    con = f" y {vinculos} {'vínculo' if vinculos == 1 else 'vínculos'} con ítems" if vinculos else ""
    que_hacer = ("volver a importar los modelos" if len(archivos) > 1 else "volver a importar el modelo") + (" y vincular de nuevo" if vinculos else "")
    lo = "lo" if len(archivos) == 1 and not vinculos else "los"  # «NO lo incluye» (un modelo) / «NO los incluye»
    if destino == "rino":
        return f"Este proyecto tiene {modelos}{con}. El archivo .rino NO {lo} incluye: al abrirlo habrá que {que_hacer}."
    if destino == "duplicado":
        return f"El original tiene {modelos}{con}. La copia NO {lo} incluye: habrá que {que_hacer} en la copia."
    raise ValueError(f"Destino desconocido: {destino}")
