"""Vínculos entre los elementos de un modelo IFC y los ítems del presupuesto, y comparación con el B-1.

Principios (los mismos del resto de la app):
  * El B-1 manda: un vínculo NUNCA modifica Item.cantidad. Se calcula la cantidad que sale del modelo y se COMPARA.
    La única excepción es «usar la cantidad del modelo», y solo en ítems propios (no bloqueados) y por pedido expreso.
  * Se guarda la regla (el filtro), no el número: si se vuelve a importar el modelo, la cantidad se recalcula.
  * Nada se completa ni se convierte en silencio: si la unidad del ítem no es comparable con la de la cantidad (m² vs m³,
    por ejemplo), no se calcula diferencia y se dice por qué. Si faltan cantidades en algunos elementos, se dice cuántos.
  * Todo con Decimal, redondeado a 4 decimales half-up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db.models import ElementoBim, Item, ModeloBim, Modulo, Proyecto, VinculoBim

CONTAR = "__elementos__"  # «cantidad» especial: cuenta los elementos que cumplen el filtro (para ítems en pza o u)
MAX_GLOBAL_IDS = 5000
UMBRAL_COINCIDE = Decimal("2")  # % de diferencia respecto al B-1 hasta el cual se dice «coincide»
UMBRAL_POCO = Decimal("10")  # % hasta el cual se dice «difiere poco»; más que eso, «difiere mucho»
_CUATRO = Decimal("0.0001")

# tipo de cantidad del IFC -> unidades de ítem (normalizadas) con las que se puede comparar, y factor para pasar a ellas
_COMPATIBLES: dict[str, dict[str, Decimal]] = {
    "longitud": {"m": Decimal(1)},
    "area": {"m2": Decimal(1)},
    "volumen": {"m3": Decimal(1)},
    "peso": {"kg": Decimal(1), "tn": Decimal("0.001"), "tonelada": Decimal("0.001")},
    "conteo": {"u": Decimal(1), "pza": Decimal(1)},
}
_NOMBRE_TIPO = {"longitud": "longitud (m)", "area": "área (m²)", "volumen": "volumen (m³)", "peso": "peso (kg)", "conteo": "conteo"}
ESTADOS = ("coincide", "difiere_poco", "difiere_mucho", "revisar", "sin_b1", "sin_vinculo")
_PEOR = {"coincide": 0, "sin_b1": 1, "difiere_poco": 2, "difiere_mucho": 3, "revisar": 4}  # para pintar un elemento con varios vínculos


class VinculoError(ValueError):
    """Error de uso del vínculo. `codigo` es el estado HTTP que le corresponde."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.codigo = codigo


def redondear(x: Decimal) -> Decimal:
    return x.quantize(_CUATRO, rounding=ROUND_HALF_UP)


def a_float(x: Optional[Decimal]) -> Optional[float]:
    return None if x is None else float(redondear(x))


# --- Filtro -----------------------------------------------------------------------------------------------------------------

_CAMPOS_FILTRO = ("clases", "tipos", "niveles", "materiales", "global_ids")


def normalizar_filtro(filtro: Optional[dict]) -> dict:
    """Listas sin repetidos y en el mismo orden. Falta un campo = «cualquiera»."""
    f = filtro or {}
    salida = {}
    for campo in _CAMPOS_FILTRO:
        vistos: list[str] = []
        for v in f.get(campo) or []:
            v = str(v)
            if v not in vistos:
                vistos.append(v)
        salida[campo] = vistos
    if len(salida["global_ids"]) > MAX_GLOBAL_IDS:
        raise VinculoError(f"Se pueden vincular hasta {MAX_GLOBAL_IDS:,} elementos sueltos; para más, usa filtros por clase, tipo o nivel.".replace(",", "."))
    return salida


def filtro_vacio(filtro: dict) -> bool:
    return not any(filtro[c] for c in _CAMPOS_FILTRO)


def _filas(db: Session, modelo_id: int, filtro: dict) -> list:
    """Elementos del modelo que cumplen el filtro: (global_id, clase, materiales, cantidades)."""
    base = select(ElementoBim.global_id, ElementoBim.clase, ElementoBim.materiales, ElementoBim.cantidades).where(ElementoBim.modelo_id == modelo_id)
    if filtro["clases"]:
        base = base.where(ElementoBim.clase.in_(filtro["clases"]))
    for campo, col in (("tipos", ElementoBim.tipo), ("niveles", ElementoBim.nivel)):
        valores = filtro[campo]
        if valores:  # "" significa «sin tipo» / «sin nivel»
            cond = col.in_([v for v in valores if v != ""])
            if "" in valores:
                cond = or_(cond, col.is_(None))
            base = base.where(cond)
    ids = filtro["global_ids"]
    if ids:
        filas: list = []
        for i in range(0, len(ids), 500):  # SQLite limita las variables de una consulta
            filas += db.execute(base.where(ElementoBim.global_id.in_(ids[i:i + 500]))).all()
    else:
        filas = db.execute(base).all()
    if filtro["materiales"]:
        quiere = set(filtro["materiales"])
        filas = [f for f in filas if quiere & set(f.materiales or [])]
    return filas


# --- Cálculo ----------------------------------------------------------------------------------------------------------------


@dataclass
class Resultado:
    """Lo que sale de aplicar un vínculo."""

    elementos: int = 0
    con_cantidad: int = 0
    sin_cantidad: int = 0
    cantidad: Optional[Decimal] = None  # en la unidad del ítem; None = no se pudo calcular
    tipo: Optional[str] = None
    aviso: Optional[str] = None
    ids: list[str] = field(default_factory=list)


def factor_a_unidad(tipo: str, unidad_item: str) -> Optional[Decimal]:
    return _COMPATIBLES.get(tipo, {}).get(unidad_item)


def _buscar(cantidades: list, nombre: str, conjunto: Optional[str]) -> Optional[dict]:
    for q in cantidades or []:
        if q["nombre"] == nombre and (conjunto is None or q["conjunto"] == conjunto):
            return q
    return None


def calcular(filas: list, nombre: str, conjunto: Optional[str], factor: Decimal, unidad_item: Optional[str]) -> Resultado:
    """Suma `nombre` en los elementos, multiplica por `factor` y lo pasa a la unidad del ítem (si es compatible)."""
    r = Resultado(elementos=len(filas), ids=[f.global_id for f in filas])
    if not filas:
        r.cantidad = Decimal(0)
        r.aviso = "Ningún elemento del modelo cumple este filtro."
        return r
    total = Decimal(0)
    tipos: set[str] = set()
    if nombre == CONTAR:
        total, r.con_cantidad, tipos = Decimal(len(filas)), len(filas), {"conteo"}
    else:
        for f in filas:
            q = _buscar(f.cantidades, nombre, conjunto)
            if q is None:
                r.sin_cantidad += 1
                continue
            r.con_cantidad += 1
            tipos.add(q["tipo"])
            total += Decimal(str(q["valor"]))
    if r.con_cantidad == 0:
        r.aviso = f"Ningún elemento trae la cantidad «{nombre}»: no se puede calcular."
        return r
    if len(tipos) > 1:
        r.aviso = f"La cantidad «{nombre}» mezcla tipos distintos ({', '.join(sorted(tipos))}) según el elemento: no se puede sumar."
        return r
    r.tipo = next(iter(tipos))
    avisos = []
    if r.sin_cantidad:
        avisos.append(f"{r.sin_cantidad} de {r.elementos} elementos no traen «{nombre}» y no suman.")
    if unidad_item is not None:
        f_unidad = factor_a_unidad(r.tipo, unidad_item)
        if f_unidad is None:
            avisos.append(f"El ítem está en «{unidad_item}» y la cantidad es de {_NOMBRE_TIPO.get(r.tipo, r.tipo)}: no se pueden comparar.")
            r.aviso = " ".join(avisos)
            return r
        total *= f_unidad
    r.cantidad = redondear(total * factor)
    r.aviso = " ".join(avisos) or None
    return r


def cantidades_disponibles(filas: list, unidad_item: Optional[str] = None) -> list[dict]:
    """Qué cantidades traen los elementos del filtro (para elegir cuál sumar), con cuántos elementos la tienen.
    Si se conoce la unidad del ítem, cada una dice si es comparable con ella (`compatible`); si no, queda en None."""
    acumulado: dict[tuple, dict] = {}
    for f in filas:
        for q in f.cantidades or []:
            a = acumulado.setdefault((q["conjunto"], q["nombre"]), {
                "conjunto": q["conjunto"], "nombre": q["nombre"], "tipo": q["tipo"], "unidad": q["unidad"], "total": Decimal(0), "en_elementos": 0})
            a["total"] += Decimal(str(q["valor"]))
            a["en_elementos"] += 1
    lista = sorted(acumulado.values(), key=lambda a: (-a["en_elementos"], a["conjunto"], a["nombre"]))
    for a in lista:
        a["total"] = a["total"].quantize(_CUATRO, rounding=ROUND_HALF_UP)
    if filas:
        lista.append({"conjunto": None, "nombre": CONTAR, "tipo": "conteo", "unidad": "u", "total": Decimal(len(filas)), "en_elementos": len(filas)})
    for a in lista:
        a["compatible"] = None if unidad_item is None else factor_a_unidad(a["tipo"], unidad_item) is not None
    return lista


# --- Estado de comparación ---------------------------------------------------------------------------------------------------


def estado_de(b1: Optional[Decimal], modelo: Optional[Decimal]) -> tuple[str, Optional[Decimal], Optional[Decimal]]:
    """(estado, diferencia, porcentaje) del modelo respecto al B-1. Diferencia = modelo − B-1."""
    if modelo is None:
        return "revisar", None, None
    if b1 is None or b1 == 0:
        return "sin_b1", None, None
    dif = redondear(modelo - b1)
    pct = ((modelo - b1) / b1 * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    p = abs(pct)
    return ("coincide" if p <= UMBRAL_COINCIDE else "difiere_poco" if p <= UMBRAL_POCO else "difiere_mucho"), dif, pct


# --- Acceso a datos ---------------------------------------------------------------------------------------------------------


def _item_del_proyecto(db: Session, proyecto_id: int, item_id: int) -> Item:
    it = db.get(Item, item_id)
    if it is None or it.modulo.proyecto_id != proyecto_id:
        raise VinculoError("Ítem no encontrado en este proyecto.", 404)
    return it


def _modelo_listo(db: Session, proyecto_id: int, modelo_id: int) -> ModeloBim:
    m = db.get(ModeloBim, modelo_id)
    if m is None or m.proyecto_id != proyecto_id:
        raise VinculoError("Modelo no encontrado en este proyecto.", 404)
    if m.estado != "listo":
        raise VinculoError("Este modelo todavía se está importando.", 409)
    return m


def _decimal_factor(factor) -> Decimal:
    f = Decimal(str(factor if factor is not None else 1))
    if f <= 0:
        raise VinculoError("El factor debe ser mayor que cero.")
    return f


def previsualizar(db: Session, proyecto_id: int, modelo_id: int, filtro: dict, conjunto: Optional[str] = None,
                  nombre: Optional[str] = None, factor=1, item_id: Optional[int] = None) -> dict:
    """Lo que daría un vínculo, sin guardarlo: cuántos elementos, qué cantidades traen y (si ya se eligió una) el resultado."""
    _modelo_listo(db, proyecto_id, modelo_id)
    f = normalizar_filtro(filtro)
    filas = _filas(db, modelo_id, f)
    item = _item_del_proyecto(db, proyecto_id, item_id) if item_id is not None else None
    salida = {"elementos": len(filas), "cantidades": cantidades_disponibles(filas, item.unidad_normalizada if item else None), "resultado": None, "b1": None}
    if nombre:
        res = calcular(filas, nombre, conjunto, _decimal_factor(factor), item.unidad_normalizada if item else None)
        salida["resultado"] = res
        if item is not None:
            b1 = None if item.cantidad is None else Decimal(str(item.cantidad))
            salida["b1"] = {"unidad": item.unidad, "cantidad": b1, "bloqueado": item.bloqueado}
            salida["comparacion"] = estado_de(b1, res.cantidad)
    return salida


def _validar(db: Session, proyecto_id: int, datos: dict) -> tuple[Item, ModeloBim, dict, Decimal]:
    item = _item_del_proyecto(db, proyecto_id, datos["item_id"])
    modelo = _modelo_listo(db, proyecto_id, datos["modelo_id"])
    filtro = normalizar_filtro(datos.get("filtro"))
    if filtro_vacio(filtro):
        raise VinculoError("Elige al menos un criterio (clase, tipo, nivel, material o elementos): sin ninguno se vincularía todo el modelo.")
    if not (datos.get("nombre") or "").strip():
        raise VinculoError("Elige qué cantidad sumar.")
    return item, modelo, filtro, _decimal_factor(datos.get("factor"))


def crear_vinculo(db: Session, proyecto_id: int, datos: dict) -> VinculoBim:
    item, modelo, filtro, factor = _validar(db, proyecto_id, datos)
    v = VinculoBim(proyecto_id=proyecto_id, item_id=item.id, modelo_id=modelo.id, filtro=filtro, conjunto=datos.get("conjunto") or None,
                   nombre=datos["nombre"].strip(), factor=factor, nota=(datos.get("nota") or None))
    db.add(v)
    db.commit()
    return v


def editar_vinculo(db: Session, proyecto_id: int, vinculo_id: int, datos: dict) -> VinculoBim:
    v = _vinculo(db, proyecto_id, vinculo_id)
    item, modelo, filtro, factor = _validar(db, proyecto_id, {**datos, "item_id": datos.get("item_id", v.item_id)})
    v.item_id, v.modelo_id, v.filtro, v.factor = item.id, modelo.id, filtro, factor
    v.conjunto, v.nombre, v.nota = datos.get("conjunto") or None, datos["nombre"].strip(), datos.get("nota") or None
    db.commit()
    return v


def borrar_vinculo(db: Session, proyecto_id: int, vinculo_id: int) -> None:
    db.delete(_vinculo(db, proyecto_id, vinculo_id))
    db.commit()


def _vinculo(db: Session, proyecto_id: int, vinculo_id: int) -> VinculoBim:
    v = db.get(VinculoBim, vinculo_id)
    if v is None or v.proyecto_id != proyecto_id:
        raise VinculoError("Vínculo no encontrado en este proyecto.", 404)
    return v


# --- Comparación del proyecto -----------------------------------------------------------------------------------------------


def _calcular_vinculos(db: Session, proyecto_id: int) -> tuple[dict[int, list[tuple[VinculoBim, Resultado]]], dict[int, str]]:
    """Cada vínculo calculado, agrupado por ítem. Dos vínculos con el mismo filtro comparten la consulta."""
    vinculos = list(db.scalars(select(VinculoBim).where(VinculoBim.proyecto_id == proyecto_id).order_by(VinculoBim.id)))
    items = {i.id: i for i in db.scalars(select(Item).join(Modulo).where(Modulo.proyecto_id == proyecto_id))}
    archivos = {m.id: m.archivo for m in db.scalars(select(ModeloBim).where(ModeloBim.proyecto_id == proyecto_id))}
    cache: dict[tuple, list] = {}
    por_item: dict[int, list[tuple[VinculoBim, Resultado]]] = {}
    for v in vinculos:
        clave = (v.modelo_id, repr(sorted(v.filtro.items())))
        if clave not in cache:
            cache[clave] = _filas(db, v.modelo_id, v.filtro)
        it = items.get(v.item_id)
        res = calcular(cache[clave], v.nombre, v.conjunto, Decimal(str(v.factor)), it.unidad_normalizada if it else None)
        por_item.setdefault(v.item_id, []).append((v, res))
    return por_item, archivos


def comparar(db: Session, proyecto_id: int) -> dict:
    """Todos los ítems del proyecto con la cantidad del B-1, la que sale del modelo y su diferencia."""
    por_item, archivos = _calcular_vinculos(db, proyecto_id)
    modulos = list(db.scalars(select(Modulo).where(Modulo.proyecto_id == proyecto_id).order_by(Modulo.orden, Modulo.id)))
    filas, conteo = [], {e: 0 for e in ESTADOS}
    for mod in modulos:
        for it in sorted(mod.items, key=lambda i: (i.orden, i.id)):
            b1 = None if it.cantidad is None else Decimal(str(it.cantidad))
            lista = por_item.get(it.id, [])
            total: Optional[Decimal] = None
            partes = [res.cantidad for _, res in lista if res.cantidad is not None]
            if partes:
                total = redondear(sum(partes, Decimal(0)))
            incompleto = any(res.cantidad is None for _, res in lista)
            if not lista:
                estado, dif, pct = "sin_vinculo", None, None
            elif incompleto:  # algún vínculo no se pudo calcular: el total no es confiable
                estado, dif, pct = "revisar", None, None
            else:
                estado, dif, pct = estado_de(b1, total)
            conteo[estado] += 1
            filas.append({
                "item_id": it.id, "numero": it.numero, "modulo": mod.nombre, "descripcion": it.descripcion, "unidad": it.unidad,
                "bloqueado": it.bloqueado, "origen": it.origen or "b1", "cantidad_b1": a_float(b1), "cantidad_modelo": a_float(total),
                "diferencia": a_float(dif), "porcentaje": None if pct is None else float(pct), "estado": estado,
                "vinculos": [{
                    "id": v.id, "modelo_id": v.modelo_id, "modelo": archivos.get(v.modelo_id, "?"), "filtro": v.filtro, "conjunto": v.conjunto,
                    "nombre": v.nombre, "factor": float(v.factor), "nota": v.nota, "elementos": res.elementos, "con_cantidad": res.con_cantidad,
                    "sin_cantidad": res.sin_cantidad, "cantidad": a_float(res.cantidad), "aviso": res.aviso,
                } for v, res in lista],
            })
    vinculados = len(filas) - conteo["sin_vinculo"]
    return {
        "umbrales": {"coincide": float(UMBRAL_COINCIDE), "poco": float(UMBRAL_POCO)},
        "resumen": {"items": len(filas), "vinculados": vinculados, **conteo},
        "items": filas,
    }


def aplicar_cantidad(db: Session, proyecto_id: int, item_id: int) -> dict:
    """Pone en el ítem la cantidad que sale del modelo. SOLO ítems propios (no bloqueados): el B-1 manda."""
    from . import proyectos as srv_proyectos  # evita un ciclo de importación

    item = _item_del_proyecto(db, proyecto_id, item_id)
    if item.bloqueado:
        raise VinculoError("Este ítem viene del Formulario B-1: el B-1 manda y su cantidad no se modifica. Solo se compara.", 409)
    fila = next((f for f in comparar(db, proyecto_id)["items"] if f["item_id"] == item_id), None)
    if fila is None or not fila["vinculos"]:
        raise VinculoError("Este ítem no tiene vínculos con el modelo.", 409)
    if fila["estado"] == "revisar" or fila["cantidad_modelo"] is None:
        motivos = " ".join(v["aviso"] for v in fila["vinculos"] if v["aviso"]) or "Un vínculo no se pudo calcular."
        raise VinculoError(f"No se puede usar la cantidad del modelo todavía: {motivos}", 409)
    texto = f"{Decimal(str(fila['cantidad_modelo'])).quantize(_CUATRO):f}".rstrip("0").rstrip(".").replace(".", ",") or "0"
    srv_proyectos.editar_item(db, item_id, {"cantidad": texto})
    if item.origen == "manual":
        item.origen = "ifc"
        db.commit()
    return {"item_id": item_id, "cantidad": texto}


# --- Para el visor y la cobertura -------------------------------------------------------------------------------------------


def estados_por_elemento(db: Session, proyecto_id: int, modelo_id: int) -> dict[str, list[str]]:
    """GlobalId de los elementos vinculados, agrupados por el estado de su ítem (con varios vínculos, el peor)."""
    _modelo_listo(db, proyecto_id, modelo_id)
    comp = comparar(db, proyecto_id)
    estado_item = {f["item_id"]: f["estado"] for f in comp["items"]}
    por_item, _ = _calcular_vinculos(db, proyecto_id)
    peor: dict[str, str] = {}
    for item_id, lista in por_item.items():
        e = estado_item.get(item_id, "revisar")
        for v, res in lista:
            if v.modelo_id != modelo_id:
                continue
            for gid in res.ids:
                if gid not in peor or _PEOR[e] > _PEOR[peor[gid]]:
                    peor[gid] = e
    salida: dict[str, list[str]] = {}
    for gid, e in peor.items():
        salida.setdefault(e, []).append(gid)
    return salida


def cobertura(db: Session, proyecto_id: int, modelo_id: int) -> dict:
    """Cuántos elementos del modelo están vinculados a algún ítem y cuáles faltan, por clase: sirve para no olvidar partidas."""
    _modelo_listo(db, proyecto_id, modelo_id)
    total_por_clase: dict[str, int] = {}
    for clase in db.scalars(select(ElementoBim.clase).where(ElementoBim.modelo_id == modelo_id)):
        total_por_clase[clase] = total_por_clase.get(clase, 0) + 1
    vinculados: dict[str, str] = {}
    cache: dict[tuple, list] = {}
    for v in db.scalars(select(VinculoBim).where(VinculoBim.proyecto_id == proyecto_id, VinculoBim.modelo_id == modelo_id)):
        clave = repr(sorted(v.filtro.items()))
        if clave not in cache:
            cache[clave] = _filas(db, modelo_id, v.filtro)
        for f in cache[clave]:
            vinculados[f.global_id] = f.clase
    por_clase_vinc: dict[str, int] = {}
    for clase in vinculados.values():
        por_clase_vinc[clase] = por_clase_vinc.get(clase, 0) + 1
    clases = sorted(({"clase": c, "total": n, "vinculados": por_clase_vinc.get(c, 0), "sin_vincular": n - por_clase_vinc.get(c, 0)}
                     for c, n in total_por_clase.items()), key=lambda x: (-x["sin_vincular"], x["clase"]))
    total = sum(total_por_clase.values())
    return {"total": total, "vinculados": len(vinculados), "sin_vincular": total - len(vinculados), "clases": clases}


def opciones_filtro(db: Session, proyecto_id: int, modelo_id: int) -> dict:
    """Valores que se pueden elegir en un filtro (con cuántos elementos tiene cada uno)."""
    _modelo_listo(db, proyecto_id, modelo_id)
    conteos: dict[str, dict[str, int]] = {"clases": {}, "tipos": {}, "niveles": {}, "materiales": {}}
    sin_tipo = sin_nivel = 0
    for clase, tipo, nivel, materiales in db.execute(select(ElementoBim.clase, ElementoBim.tipo, ElementoBim.nivel, ElementoBim.materiales).where(ElementoBim.modelo_id == modelo_id)):
        conteos["clases"][clase] = conteos["clases"].get(clase, 0) + 1
        if tipo:
            conteos["tipos"][tipo] = conteos["tipos"].get(tipo, 0) + 1
        else:
            sin_tipo += 1
        if nivel:
            conteos["niveles"][nivel] = conteos["niveles"].get(nivel, 0) + 1
        else:
            sin_nivel += 1
        for m in set(materiales or []):
            conteos["materiales"][m] = conteos["materiales"].get(m, 0) + 1
    salida = {}
    for campo, d in conteos.items():
        orden = sorted(d.items(), key=(lambda kv: kv[0].lower()) if campo != "niveles" else (lambda kv: [int(t) if t.isdigit() else t.lower() for t in __import__("re").split(r"(\d+)", kv[0])]))
        salida[campo] = [{"valor": k, "elementos": n} for k, n in orden]
    if sin_tipo:  # "" es el valor que el filtro entiende como «sin tipo» / «sin nivel»
        salida["tipos"].insert(0, {"valor": "", "elementos": sin_tipo})
    if sin_nivel:
        salida["niveles"].insert(0, {"valor": "", "elementos": sin_nivel})
    return salida
