"""Llevar y traer entre bibliotecas: exportar a Excel, fusionar un Excel en una biblioteca existente, copiar ítems de una
biblioteca a otra, ordenar por prioridad y ver el precio de un ítem con el modelo de cálculo elegido.

Reglas (las mismas del resto de la app):
- Nada se pisa en silencio: un ítem que ya existe (mismo nombre y unidad) se OMITE y se informa.
- Un recurso que ya existe en la biblioteca de destino (mismo tipo, nombre y unidad) se reutiliza; si no, se crea con su precio.
- Copiar es COPIAR: el ítem queda independiente del original (como el APU que se copia a un proyecto).
"""
import io
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import set_committed_value

from ..costos import ModeloCostos
from . import editor_biblioteca
from . import excel_biblioteca
from ..db.models import Apu, ApuLinea, Biblioteca, Recurso
from ..importers.biblioteca_excel import COLUMNAS, ResultadoBiblioteca, hoja_recursos
from ..importers.b1_parser import normalizar_unidad
from ..importers.simbolos import clave_nombre as _clave_nombre
from ..matching import LineaApuNueva, costos_directos
from .bibliotecas import costo_apu as costos_directos_apu
from ..matching.apu_modos import unidad_por_defecto
from . import costos as costos_srv
from . import unidades
from .bibliotecas import _nombre_normalizado, mismo_nombre, precio_mas_usado

NOMBRE_TIPO = {"material": "Material", "mano_obra": "Mano de obra", "equipo": "Equipo"}


# ------------------------------------------------------------------ exportar
def exportar_excel(b: Biblioteca, db: Session, modelo) -> bytes:
    """Excel en el MISMO formato que importa la app (una fila por recurso de cada ítem): lo que se lleva se puede traer de vuelta."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    # Precarga en bloque: después, b.apus / a.lineas / l.recurso ya no consultan la base una vez por ítem
    apus = list(db.scalars(select(Apu).where(Apu.biblioteca_id == b.id).order_by(Apu.id)
                           .options(selectinload(Apu.lineas).selectinload(ApuLinea.recurso))))
    set_committed_value(b, "apus", apus)

    wb = Workbook()
    ws = wb.active
    ws.title = "Biblioteca"
    ws.append(COLUMNAS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D4F91")
    for a in b.apus:
        if not a.lineas:
            ws.append([a.nombre, a.unidad, None, None, None, None, None, None, a.codigo, excel_biblioteca.ruta_grupo(db, a.grupo_id), a.fecha,
                       None, None, None, 1])
            continue
        for i, l in enumerate(a.lineas):
            ws.append([
                a.nombre if i == 0 else None, a.unidad if i == 0 else None, NOMBRE_TIPO.get(l.tipo, l.tipo), l.descripcion, l.unidad,
                None if l.cantidad is None else float(l.cantidad), None if l.precio_unitario is None else float(l.precio_unitario),
                l.origen_rendimiento, a.codigo if i == 0 else None,
                excel_biblioteca.ruta_grupo(db, a.grupo_id) if i == 0 else None, a.fecha if i == 0 else None,
                l.recurso.codigo if l.recurso else None, l.recurso.grupo if l.recurso else None, l.fecha_del_precio(),
                1 if i == 0 else None,
            ])
    for i, ancho in enumerate([46, 14, 16, 30, 10, 12, 16, 22, 12, 24, 12, 16, 18, 16, 18, 22], start=1):
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = "A2"
    excel_biblioteca.hojas_b1_b2(db, wb, b, modelo, calculo_item)
    usados = {l.recurso_id for a in b.apus for l in a.lineas}
    hoja_recursos(wb, [(r.codigo, NOMBRE_TIPO.get(r.tipo, r.tipo), r.nombre, r.grupo, r.unidad,
                        None if r.precio_referencia is None else float(r.precio_referencia), r.fecha_cotizacion)
                       for r in b.recursos if r.id not in usados])
    info = wb.create_sheet("Instrucciones")
    for linea in [
        f"Biblioteca «{b.nombre}» exportada de RinoCost.",
        "Para traerla a otra base: Bibliotecas → «Importar biblioteca (Excel)», o dentro de otra biblioteca → «Traer de un Excel».",
        "Una fila por cada recurso de cada ítem; si la celda APU está vacía, la fila sigue en el ítem de arriba.",
        "La hoja «Recursos» lleva los materiales, mano de obra y equipo que ningún ítem usa todavía.",
        "Solo está el costo directo (materiales, mano de obra y equipo): los indirectos los pone el modelo de cálculo de quien la use.",
    ]:
        info.append([linea])
    info.column_dimensions["A"].width = 110
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ recursos y copias
def _recurso_en(destino: Biblioteca, tipo: str, nombre: str, unidad: str) -> Optional[Recurso]:
    nn, uk = _nombre_normalizado(nombre) or nombre.lower(), normalizar_unidad(unidad)
    for r in destino.recursos:
        if r.tipo == tipo and r.nombre_normalizado == nn and normalizar_unidad(r.unidad) == uk and mismo_nombre(r.nombre, nombre):
            return r
    return None


def _existe_apu(destino: Biblioteca, nombre: str, unidad: str) -> bool:
    nn, uk = _nombre_normalizado(nombre), normalizar_unidad(unidad)
    return any(a.nombre_normalizado == nn and a.unidad_normalizada == uk and mismo_nombre(a.nombre, nombre) for a in destino.apus)


def fusionar_excel(db: Session, destino: Biblioteca, resultado: ResultadoBiblioteca) -> tuple[int, list[str]]:
    """Agrega a `destino` los ítems del Excel. Devuelve (ítems agregados, avisos de los omitidos)."""
    agregados, omitidos = 0, []
    precios: dict[int, list] = {}
    nuevos: list[Recurso] = []
    for a in resultado.apus:
        if _existe_apu(destino, a.nombre, a.unidad):
            omitidos.append(f"«{a.nombre}» ({a.unidad or 'sin unidad'}) ya estaba en esta biblioteca: no se tocó.")
            continue
        apu = Apu(codigo=a.codigo, nombre=a.nombre, nombre_normalizado=_nombre_normalizado(a.nombre), unidad=a.unidad,
                  unidad_normalizada=a.unidad_normalizada)
        for l in a.lineas:
            unidad_l = l.unidad or unidad_por_defecto(l.tipo)
            r = _recurso_en(destino, l.tipo, l.recurso, unidad_l)
            if r is None:
                r = Recurso(tipo=l.tipo, nombre=l.recurso, nombre_normalizado=_nombre_normalizado(l.recurso) or l.recurso.lower(), unidad=unidad_l)
                destino.recursos.append(r)
                nuevos.append(r)
            if r in nuevos:
                precios.setdefault(id(r), []).append(l.precio_unitario)
            apu.lineas.append(ApuLinea(
                tipo=l.tipo, descripcion=r.nombre, unidad=r.unidad, cantidad=l.cantidad, precio_unitario=l.precio_unitario,
                origen_dato="biblioteca", origen_rendimiento=l.origen_rendimiento,
                estado="completo" if l.cantidad is not None and l.precio_unitario is not None else "pendiente", recurso=r))
        destino.apus.append(apu)
        unidades.registrar(db, "item", a.unidad)
        for l in a.lineas:
            unidades.registrar(db, l.tipo, l.unidad or unidad_por_defecto(l.tipo))
        agregados += 1
    for r in nuevos:
        r.precio_referencia = precio_mas_usado(precios.get(id(r), []))
    db.commit()
    return agregados, omitidos


def agregar_recursos(db: Session, destino: Biblioteca, resultado: ResultadoBiblioteca, previos=frozenset()) -> tuple[int, list[str]]:
    """Hoja «Recursos»: crea los que faltan y completa los datos vacíos. A un recurso que YA estaba (`previos`) no se le cambia
    el precio ni la fecha. Devuelve (recursos nuevos sin ítem, avisos)."""
    agregados, avisos = 0, []
    # Índice por (tipo, nombre exacto): antes se recorría TODA la lista de recursos por cada fila (cuadrático) y se consultaba la
    # unidad a la base una vez por recurso.
    indice: dict[tuple[str, str], list[Recurso]] = {}
    for y in destino.recursos:
        indice.setdefault((y.tipo, _clave_nombre(y.nombre)), []).append(y)
    unidades_vistas: set[tuple[str, str]] = set()
    for x in resultado.recursos:
        unidad = x.unidad or unidad_por_defecto(x.tipo)
        nn = _nombre_normalizado(x.nombre) or x.nombre.lower()
        candidatos = indice.get((x.tipo, _clave_nombre(x.nombre)), ())
        if x.unidad:
            uk = normalizar_unidad(unidad)
            r = next((y for y in candidatos if y.nombre_normalizado == (_nombre_normalizado(x.nombre) or x.nombre.lower()) and normalizar_unidad(y.unidad) == uk), None)
        else:
            r = next((y for y in candidatos if y.nombre_normalizado == nn), None)
        if r is None:
            r = Recurso(tipo=x.tipo, nombre=x.nombre[:200], nombre_normalizado=_nombre_normalizado(x.nombre) or x.nombre.lower(), unidad=unidad)
            destino.recursos.append(r)
            indice.setdefault((r.tipo, _clave_nombre(r.nombre)), []).append(r)
            if (x.tipo, unidad) not in unidades_vistas:
                unidades_vistas.add((x.tipo, unidad))
                unidades.registrar(db, x.tipo, unidad)
            agregados += 1
        r.codigo, r.grupo = r.codigo or x.codigo, r.grupo or x.grupo
        precio = None if x.precio_unitario is None else float(x.precio_unitario)
        if r.id is not None and r.id in previos:
            if precio is not None and (r.precio_referencia is None or float(r.precio_referencia) != precio):
                avisos.append(f"«{r.nombre}» ya estaba en esta biblioteca: no se cambió su precio.")
            continue
        if precio is not None:
            if r.precio_referencia is not None and float(r.precio_referencia) != precio:
                avisos.append(f"«{r.nombre}»: en los ítems tiene otro precio; como precio del recurso queda el de la hoja «Recursos».")
            r.precio_referencia, r.fecha_cotizacion = x.precio_unitario, x.fecha
        r.fecha_cotizacion = r.fecha_cotizacion or x.fecha
    db.commit()
    return agregados, avisos


def copiar_apus(db: Session, destino: Biblioteca, apu_ids: Sequence[int]) -> tuple[list[Apu], list[str]]:
    """Copia ítems (con sus líneas) de otras bibliotecas a `destino`. Los recursos se reutilizan o se crean con su precio."""
    copiados: list[Apu] = []
    omitidos: list[str] = []
    for aid in dict.fromkeys(apu_ids):  # sin repetir, en orden
        o = db.get(Apu, aid)
        if o is None or o.biblioteca_id is None:
            omitidos.append("Un ítem ya no existe: se omitió.")
            continue
        if o.biblioteca_id == destino.id:
            omitidos.append(f"«{o.nombre}» ya está en esta biblioteca.")
            continue
        if _existe_apu(destino, o.nombre, o.unidad):
            omitidos.append(f"«{o.nombre}» ({o.unidad or 'sin unidad'}) ya estaba en esta biblioteca: no se tocó.")
            continue
        copia = Apu(biblioteca_id=destino.id, fecha=o.fecha, codigo=editor_biblioteca.codigo_item(db, destino.id) or o.codigo, nombre=o.nombre, nombre_normalizado=o.nombre_normalizado, unidad=o.unidad,
                    unidad_normalizada=o.unidad_normalizada, origen_apu_id=o.id)
        for l in o.lineas:
            r = _recurso_en(destino, l.tipo, l.descripcion, l.unidad)
            if r is None:
                origen = db.get(Recurso, l.recurso_id) if l.recurso_id else None
                r = Recurso(tipo=l.tipo, nombre=l.descripcion, nombre_normalizado=_nombre_normalizado(l.descripcion) or l.descripcion.lower(),
                            unidad=l.unidad, precio_referencia=(origen.precio_referencia if origen is not None and origen.precio_referencia is not None
                                                                else l.precio_unitario))
                destino.recursos.append(r)
                db.flush()
            copia.lineas.append(ApuLinea(
                recurso_id=r.id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad, cantidad=l.cantidad, precio_unitario=l.precio_unitario,
                origen_dato="biblioteca", origen_rendimiento=l.origen_rendimiento, estado=l.estado, fuente=l.fuente))
        db.add(copia)
        copiados.append(copia)
        unidades.registrar(db, "item", o.unidad)
    db.commit()
    return copiados, omitidos


def buscar_apus_otras(db: Session, q: str, excluir: int, limite: int = 30) -> list[tuple[Apu, str]]:
    qn = _nombre_normalizado(q) if q and q.strip() else ""
    if len(qn) < 2:
        return []
    cons = (select(Apu, Biblioteca.nombre).join(Biblioteca, Biblioteca.id == Apu.biblioteca_id)
            .where(Apu.biblioteca_id != excluir, Apu.nombre_normalizado.contains(qn)).order_by(Biblioteca.prioridad, Apu.nombre).limit(limite))
    return [(a, n) for a, n in db.execute(cons).all()]


# ------------------------------------------------------------------ prioridad
def ordenar_bibliotecas(db: Session, ids: Sequence[int]) -> None:
    """La primera de la lista queda con prioridad 1, la siguiente con 2… Las que no se nombran siguen detrás, en su orden."""
    todas = db.scalars(select(Biblioteca).order_by(Biblioteca.prioridad, Biblioteca.id)).all()
    por_id = {b.id: b for b in todas}
    pedidas = [i for i in dict.fromkeys(ids) if i in por_id]
    if len(pedidas) != len(list(dict.fromkeys(ids))):
        raise LookupError("Una de las bibliotecas ya no existe. Recarga la pantalla.")
    resto = [b.id for b in todas if b.id not in pedidas]
    for n, bid in enumerate(pedidas + resto, start=1):
        por_id[bid].prioridad = n
    db.commit()


# ------------------------------------------------------------------ precio con modelo de cálculo
def _lineas_nuevas(a: Apu) -> list[LineaApuNueva]:
    return [LineaApuNueva(l.tipo, l.descripcion, l.unidad, None if l.cantidad is None else Decimal(l.cantidad),
                          None if l.precio_unitario is None else Decimal(l.precio_unitario), l.origen_dato, l.origen_rendimiento,
                          l.requerido_por_pliego, l.estado) for l in a.lineas]


def precio_con_modelo(modelo: ModeloCostos, a: Apu) -> Optional[Decimal]:
    return costos_srv.precio_unitario(modelo, _lineas_nuevas(a))


def calculo_item(modelo: ModeloCostos, a: Apu) -> Optional[dict]:
    """Costo directo por tipo, cada paso del modelo y el precio. None si al ítem le faltan cantidades o precios (no se inventa)."""
    res = costos_srv.calcular_apu(modelo, _lineas_nuevas(a))
    if res is None:
        return None
    dos = lambda v: None if v is None else f"{Decimal(v).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}"
    pct = lambda v: None if v is None else format(Decimal(v).normalize(), "f")
    return {
        "directos": {k: dos(v) for k, v in res.directos.items()},
        "desglose": [{"codigo": l.codigo, "etiqueta": l.etiqueta, "porcentaje": pct(l.porcentaje), "base": dos(l.base), "valor": dos(l.valor),
                      "seccion": l.seccion} for l in res.lineas],
        "precio": dos(res.precio),
    }


def conteo_por_tipo(b: Biblioteca) -> Counter:
    return Counter(r.tipo for r in b.recursos)


# ------------------------------------------------------------------ dónde se usa cada recurso y búsqueda en bibliotecas
TIPOS_BUSQUEDA = ("item", "material", "mano_obra", "equipo")


def items_por_recurso(db: Session, b: Biblioteca) -> dict[int, list[tuple[int, str]]]:
    """Para cada recurso de la biblioteca, los ítems (distintos, en orden) que lo usan: así se sabe de dónde viene."""
    filas = db.execute(select(ApuLinea.recurso_id, Apu.id, Apu.nombre).join(Apu, Apu.id == ApuLinea.apu_id)
                       .where(Apu.biblioteca_id == b.id, ApuLinea.recurso_id.is_not(None)).distinct().order_by(Apu.id)).all()
    out: dict[int, list[tuple[int, str]]] = {}
    for rid, aid, nombre in filas:
        out.setdefault(rid, []).append((aid, nombre))
    return out


def _numero(v) -> Optional[str]:
    return None if v is None else format(Decimal(v).normalize(), "f")


def buscar(db: Session, destino: Biblioteca, q: str, tipo: str, alcance: Optional[int] = None, limite: int = 30) -> list[dict]:
    """Busca ítems (`tipo="item"`) o recursos de un tipo en todas las bibliotecas, o solo en la `alcance`. Marca cuáles ya están en `destino`."""
    if tipo not in TIPOS_BUSQUEDA:
        raise ValueError("Busca «item», «material», «mano_obra» o «equipo».")
    qn = _nombre_normalizado(q) if q and q.strip() else ""
    if len(qn) < 2:
        return []
    out: list[dict] = []
    if tipo == "item":
        cons = (select(Apu, Biblioteca).join(Biblioteca, Biblioteca.id == Apu.biblioteca_id).where(Apu.nombre_normalizado.contains(qn)))
        if alcance is not None:
            cons = cons.where(Apu.biblioteca_id == alcance)
        for a, b in db.execute(cons.order_by(Biblioteca.prioridad, Biblioteca.id, Apu.nombre).limit(limite)).all():
            c = costos_directos_apu(a)
            out.append({"tipo": "item", "id": a.id, "nombre": a.nombre, "unidad": a.unidad, "biblioteca_id": b.id, "biblioteca_nombre": b.nombre,
                        "es_de_esta": b.id == destino.id, "ya_esta": b.id == destino.id or _existe_apu(destino, a.nombre, a.unidad),
                        "valor": None if c is None else f"{c:.2f}", "detalle": f"{len(a.lineas)} {'línea' if len(a.lineas) == 1 else 'líneas'}"})
        return out
    cons = (select(Recurso, Biblioteca).join(Biblioteca, Biblioteca.id == Recurso.biblioteca_id)
            .where(Recurso.tipo == tipo, Recurso.nombre_normalizado.contains(qn)))
    if alcance is not None:
        cons = cons.where(Recurso.biblioteca_id == alcance)
    filas = db.execute(cons.order_by(Biblioteca.prioridad, Biblioteca.id, Recurso.nombre).limit(limite)).all()
    usos = dict(db.execute(select(ApuLinea.recurso_id, func.count(func.distinct(ApuLinea.apu_id))).where(ApuLinea.recurso_id.in_([r.id for r, _ in filas]))
                           .group_by(ApuLinea.recurso_id)).all()) if filas else {}
    for r, b in filas:
        n = int(usos.get(r.id, 0))
        out.append({"tipo": r.tipo, "id": r.id, "nombre": r.nombre, "unidad": r.unidad, "biblioteca_id": b.id, "biblioteca_nombre": b.nombre,
                    "es_de_esta": b.id == destino.id, "ya_esta": b.id == destino.id or _recurso_en(destino, r.tipo, r.nombre, r.unidad) is not None,
                    "valor": _numero(r.precio_referencia), "detalle": "sin usar en ítems" if n == 0 else f"usado en {n} {'ítem' if n == 1 else 'ítems'}"})
    return out


def items_de_recurso(db: Session, recurso_id: int) -> list[dict]:
    """TODOS los ítems que usan un recurso (sin límite), con cuánto de ese recurso lleva cada uno. Para la lista completa de «Se usa en»."""
    r = db.get(Recurso, recurso_id)
    if r is None:
        raise LookupError("Ese recurso ya no existe.")
    filas = db.execute(select(Apu, ApuLinea.cantidad).join(ApuLinea, ApuLinea.apu_id == Apu.id)
                       .where(ApuLinea.recurso_id == recurso_id, Apu.biblioteca_id == r.biblioteca_id).order_by(Apu.id, ApuLinea.id)).all()
    por_item: dict[int, dict] = {}
    for a, cant in filas:
        d = por_item.setdefault(a.id, {"id": a.id, "nombre": a.nombre, "codigo": a.codigo, "unidad": a.unidad, "lineas": 0, "_suma": Decimal(0), "_falta": False})
        d["lineas"] += 1
        if cant is None:
            d["_falta"] = True
        else:
            d["_suma"] += Decimal(cant)
    return [{**{k: v for k, v in d.items() if not k.startswith("_")}, "cantidad": None if d["_falta"] else _numero(d["_suma"])} for d in por_item.values()]
