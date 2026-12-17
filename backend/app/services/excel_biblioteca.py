"""Columnas nuevas (código, grupo, fechas) y hojas B-1 / B-2 del Excel de una biblioteca."""
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..db.models import Apu, ApuLinea, GrupoApu
from ..importers.b1_parser import normalizar_unidad
from ..importers.simbolos import clave_nombre as _clave


def ruta_grupo(db, grupo_id) -> str:
    partes = []
    while grupo_id and len(partes) < 10:
        g = db.get(GrupoApu, grupo_id)
        if g is None:
            break
        partes.insert(0, g.nombre)
        grupo_id = g.padre_id
    return " / ".join(partes)


def _grupo(db, biblioteca_id, ruta, cache=None):
    """`cache` (ruta → id) evita una consulta por ítem cuando muchos comparten el mismo grupo."""
    if cache is not None and ruta in cache:
        return cache[ruta]
    padre = None
    for nombre in [p.strip()[:200] for p in ruta.split("/") if p.strip()]:
        g = db.scalars(select(GrupoApu).where(GrupoApu.biblioteca_id == biblioteca_id, GrupoApu.padre_id == padre,
                                              GrupoApu.nombre == nombre)).first()
        if g is None:
            g = GrupoApu(biblioteca_id=biblioteca_id, padre_id=padre, nombre=nombre)
            db.add(g)
            db.flush()
        padre = g.id
    if cache is not None:
        cache[ruta] = padre
    return padre


def completar(db, b, resultado, previos=frozenset(), recursos_previos=frozenset()) -> None:
    """Tras importar: pone código, grupo y fechas a los ítems NUEVOS (los de `previos` no se tocan) y a sus recursos."""
    apus = db.scalars(select(Apu).where(Apu.biblioteca_id == b.id).order_by(Apu.id)
                      .options(selectinload(Apu.lineas).selectinload(ApuLinea.recurso)))  # en bloque, no uno por uno
    nuevos: dict[tuple[str, str], list[Apu]] = {}
    for a in apus:
        if a.id not in previos:
            nuevos.setdefault((_clave(a.nombre), a.unidad_normalizada), []).append(a)
    grupos_cache: dict[str, int | None] = {}
    for imp in resultado.apus:
        # Si dos ítems tienen el mismo nombre y unidad (duplicado real), el 1.º del Excel va con el 1.º de la base, el 2.º con el 2.º:
        # antes los dos caían en el último y el primero se quedaba sin grupo ni código.
        pendientes = nuevos.get((_clave(imp.nombre), imp.unidad_normalizada))
        a = pendientes.pop(0) if pendientes else None
        if a is None:
            continue
        a.fecha = imp.fecha
        if imp.grupo:
            a.grupo_id = _grupo(db, b.id, imp.grupo, grupos_cache)
        for dato, linea in zip(imp.lineas, a.lineas):
            r = linea.recurso
            linea.fecha_precio = dato.fecha
            if r is None:
                continue
            r.codigo = r.codigo or dato.codigo
            r.grupo = r.grupo or dato.grupo
            if r.id not in recursos_previos:  # a un precio que ya estaba no se le inventa fecha
                r.fecha_cotizacion = r.fecha_cotizacion or dato.fecha
    db.commit()


def hojas_b1_b2(db, wb, b, modelo, calcular) -> None:
    from openpyxl.styles import Font

    negrita = Font(bold=True)
    b1, b2 = wb.create_sheet("B-1", 0), wb.create_sheet("B-2", 1)
    b1.append(["N°", "Código", "Grupo", "Descripción", "Unidad", "Precio unitario (Bs)"])
    for c in b1[1]:
        c.font = negrita

    def fila(valores, fuerte=False):
        b2.append(valores)
        n_fila = b2._current_row  # no usar max_row ni b2[n]: recorren toda la hoja en cada llamada
        if fuerte:
            for col in range(1, 6):
                b2.cell(n_fila, col).font = negrita
        return n_fila

    for n, a in enumerate(b.apus, start=1):
        fila([f"FORMULARIO B-2 · ANÁLISIS DE PRECIOS UNITARIOS · Ítem {n}"], True)
        fila([a.nombre, None, None, f"Unidad: {a.unidad}", f"Código: {a.codigo or ''}"], True)
        for tipo, titulo in (("material", "MATERIALES"), ("mano_obra", "MANO DE OBRA"), ("equipo", "EQUIPO")):
            fila([titulo, "Unidad", "Cantidad", "Precio unitario", "Total"], True)
            inicio = b2._current_row + 1
            for l in (x for x in a.lineas if x.tipo == tipo):
                k = b2._current_row + 1
                fila([l.descripcion, l.unidad, None if l.cantidad is None else float(l.cantidad),
                      None if l.precio_unitario is None else float(l.precio_unitario), f'=IF(COUNT(C{k},D{k})=2,C{k}*D{k},"")'])
            fin = b2._current_row
            fila([f"Subtotal {titulo.lower()}", None, None, None, f"=SUM(E{inicio}:E{fin})" if fin >= inicio else 0], True)
        r = calcular(modelo, a)
        precio = None
        if r is None:
            fila(["Análisis incompleto: faltan cantidades o precios, no se calcula el precio."])
        else:
            fila([f"CÁLCULO ({modelo.nombre}) · valores calculados por RinoCost"], True)
            for p in r["desglose"]:
                fila([p["etiqueta"], None, None, p["porcentaje"], float(p["valor"])])
            precio = fila(["PRECIO UNITARIO", None, None, None, float(r["precio"])], True)
        fila([])
        b1.append([n, a.codigo, ruta_grupo(db, a.grupo_id), a.nombre, a.unidad, f"='B-2'!E{precio}" if precio else None])
        b1.cell(b1._current_row, 6).number_format = "#,##0.00"
    for hoja, anchos in ((b1, [6, 14, 24, 70, 10, 20]), (b2, [60, 12, 14, 16, 16])):
        for letra, ancho in zip("ABCDEF", anchos):
            hoja.column_dimensions[letra].width = ancho
    for f in b2.iter_rows(min_col=5, max_col=5):
        f[0].number_format = "#,##0.00"
