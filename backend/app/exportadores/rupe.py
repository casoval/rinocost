"""Presupuesto en los formatos del RUPE (propuesta virtual del SICOES).

En una propuesta virtual el proponente NO sube el B-1 ni el B-2 impresos: los registra en la plataforma del RUPE y el sistema arma
el B-1 solo (DBC, «Documentos de la Propuesta Económica»). Lo que el RUPE deja descargar e importar son estos Excel:

    B3-MATERIALES.xlsx · B3-MANO_DE_OBRA.xlsx · B3-MAQUINARIA_Y_EQUIPO.xlsx   Formulario B-3: precios unitarios elementales
    FORM_CANTIDADES.xlsx                                                       cantidad de cada recurso en cada ítem (B-2)

Este módulo arma esos cuatro archivos desde un proyecto, con la misma estructura que los ejemplos del RUPE, y además una hoja de
control con los factores de incidencia y el precio de cada ítem para comparar contra lo que el RUPE calcule al importar.

Reglas:
- Un ítem se identifica por su **código del SICOES** (el del Formulario 100). Sin código no se exporta.
- El DBC exige que el precio de un mismo recurso sea idéntico en todos los ítems: si no lo es, se informa como error.
- Nada se corrige en silencio: lo que se redondea, se renombra (unidad) o falta queda en la lista de problemas.
- Cantidades y precios van como **valores**, no como fórmulas (el importador del RUPE lee valores) y con 5 decimales, como los ejemplos.
"""
from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from ..costos import ModeloCostos, calcular
from ..importers.b1_parser import normalizar_unidad
from ..matching.estimacion import clave_de_recurso

D5 = Decimal("0.00001")
TIPOS = ("material", "mano_obra", "equipo")
FORMATO_5 = "#,##0.00000"

NOTA_B3 = ("Nota.- El presente Formulario es una declaración jurada que asegura que lo señalado en cada rubro como Costo Directo "
           "(Sin que este afectado por alguna incidencia). corresponde a los Análisis de Precios Unitarios{b2}.")

# Cómo se llama cada tipo de recurso en los archivos del RUPE: (título B-3, nombre del archivo B-3, título y hoja de cantidades, texto «desarrollados en…»)
_RUPE = {
    "material": ("MATERIALES", "B3-MATERIALES.xlsx", "B3-MATERIALES", "PPTO. MATERIALES", "MATERIALES-INSUMOS", " desarrollados en los Formularios B-2"),
    "mano_obra": ("MANO DE OBRA", "B3-MANO_DE_OBRA.xlsx", "Hoja1", "PPTO. MANO DE OBRA", "MANO DE OBRA-INSUMOS", ""),
    "equipo": ("EQUIPO, MAQUINARIA Y HERRAMIENTAS", "B3-MAQUINARIA_Y_EQUIPO.xlsx", "Hoja1", "PPTO. MAQUINARIA Y EQUIPO",
               "EQUIPO, MAQUINARIA Y HERRAMIENTAS-INSUMOS", ""),
}
NOMBRE_CANTIDADES = "FORM_CANTIDADES.xlsx"
NOMBRE_RESUMEN = "CONTROL_PRESUPUESTO.xlsx"
NOMBRES_ARCHIVOS = {"b3_materiales": _RUPE["material"][1], "b3_mano_obra": _RUPE["mano_obra"][1], "b3_equipo": _RUPE["equipo"][1],
                    "cantidades": NOMBRE_CANTIDADES, "control": NOMBRE_RESUMEN}

# Nombres de unidad que se ven en los ejemplos del RUPE. Solo se convierte lo que esos ejemplos prueban; el resto se deja como está y se avisa.
_UNIDAD_RUPE = {"h": "Hora", "kg": "Kilogramo", "glb": "Global", "pie2": "Pie cuadrado"}
_UNIDADES_VISTAS = ("Hora", "Kilogramo", "Global", "Gramos", "Pie cuadrado")


# ------------------------------------------------------------------ datos
@dataclass
class Problema:
    nivel: str  # error | advertencia | info
    codigo: str
    mensaje: str
    item_numero: Optional[int] = None
    datos: Optional[dict] = None  # detalle para que la pantalla ofrezca la corrección (p. ej. los precios en conflicto)

    def a_dict(self) -> dict:
        return {"nivel": self.nivel, "codigo": self.codigo, "mensaje": self.mensaje, "item_numero": self.item_numero, "datos": self.datos}


@dataclass
class Recurso:
    tipo: str
    nombre: str
    unidad: str
    precio: Decimal
    usado_en: list[int] = field(default_factory=list)  # números de ítem


@dataclass
class LineaRupe:
    nombre: str
    unidad: str
    cantidad: Decimal
    precio: Decimal

    @property
    def total(self) -> Decimal:
        return (self.cantidad * self.precio).quantize(D5, rounding=ROUND_HALF_UP)


@dataclass
class ItemRupe:
    numero: int
    codigo: str
    descripcion: str
    unidad: str
    cantidad: Optional[Decimal]
    lineas: dict[str, list[LineaRupe]] = field(default_factory=lambda: {t: [] for t in TIPOS})
    precio_app: Optional[Decimal] = None  # precio unitario que la app calculó con su modelo


@dataclass
class PaqueteRupe:
    nombre: str
    cuce: Optional[str]
    items: list[ItemRupe]
    recursos: dict[str, list[Recurso]]
    problemas: list[Problema]
    modelo: Optional[ModeloCostos]

    @property
    def errores(self) -> list[Problema]:
        return [p for p in self.problemas if p.nivel == "error"]

    def a_dict(self) -> dict:
        n = {t: len(self.recursos[t]) for t in TIPOS}
        return {
            "listo": not self.errores, "total_items": len(self.items), "recursos": n,
            "errores": sum(1 for p in self.problemas if p.nivel == "error"),
            "advertencias": sum(1 for p in self.problemas if p.nivel == "advertencia"),
            "problemas": [p.a_dict() for p in self.problemas],
            "archivos": [{"clave": k, "nombre": v} for k, v in NOMBRES_ARCHIVOS.items()],
        }


# ------------------------------------------------------------------ preparación y comprobaciones
def _k(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "")
    return re.sub(r"\s+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn").lower()).strip()


def _dec(valor) -> Optional[Decimal]:
    return None if valor is None else Decimal(str(valor))


def _q5(valor: Decimal, que: str, numero: Optional[int], problemas: list[Problema], vistos: set) -> Decimal:
    r = valor.quantize(D5, rounding=ROUND_HALF_UP)
    if r != valor and (que, numero) not in vistos:
        vistos.add((que, numero))
        problemas.append(Problema("advertencia", "redondeo", f"{que}: el valor {valor.normalize():f} se redondea a 5 decimales ({r}), que es lo que admite el formato del RUPE.", numero))
    return r


def _nombre_unidad(unidad: str, cambios: dict[str, str]) -> str:
    nueva = _UNIDAD_RUPE.get(normalizar_unidad(unidad))
    if nueva and nueva != unidad:
        cambios[unidad] = nueva
    return nueva or unidad


def preparar(proyecto: dict) -> PaqueteRupe:
    """Arma lo que se exporta y revisa todo lo que el RUPE rechazaría. `proyecto` es el `ProyectoOut` como diccionario."""
    problemas: list[Problema] = []
    items: list[ItemRupe] = []
    vistos_redondeo: set = set()
    cambios_unidad: dict[str, str] = {}
    try:
        modelo = ModeloCostos.desde_dict(proyecto["modelo_costos"]) if proyecto.get("modelo_costos") else None
    except Exception:  # un modelo roto no debe impedir exportar los formatos; solo la hoja de control queda sin porcentajes
        modelo = None

    if proyecto.get("modalidad") != "virtual":
        problemas.append(Problema("advertencia", "no_es_virtual", "Este proyecto no es una propuesta virtual: no trae el código del SICOES de cada ítem."))
    if not proyecto.get("cuce"):
        problemas.append(Problema("info", "sin_cuce", "El proyecto no tiene el CUCE de la convocatoria."))

    codigos: dict[str, int] = {}
    for m in proyecto["modulos"]:
        for it in m["items"]:
            numero = it["numero"]
            codigo = (it.get("codigo") or "").strip()
            cantidad = _dec(it.get("cantidad"))
            item = ItemRupe(numero, codigo, it["descripcion"], it["unidad"], cantidad)
            items.append(item)
            if not codigo:
                problemas.append(Problema("error", "item_sin_codigo", f"El ítem {numero} no tiene el código del SICOES; el RUPE identifica los ítems por él.", numero))
            elif codigo in codigos:
                problemas.append(Problema("error", "codigo_duplicado", f"El código {codigo} está en los ítems {codigos[codigo]} y {numero}.", numero))
            else:
                codigos[codigo] = numero
            apu = it.get("apu")
            if not apu or not apu.get("lineas"):
                que = "tiene un precio directo, sin análisis" if it.get("modo_precio") == "directo" else "no tiene análisis de precio (APU)"
                problemas.append(Problema("error", "item_sin_apu", f"El ítem {numero} {que}: el RUPE pide el análisis de todos los ítems.", numero))
                continue
            for l in apu["lineas"]:
                cant, precio = _dec(l.get("cantidad")), _dec(l.get("precio_unitario"))
                if cant is None or precio is None:
                    falta = "la cantidad" if cant is None else "el precio"
                    problemas.append(Problema("error", "linea_pendiente", f"Ítem {numero}: a «{l['descripcion']}» le falta {falta}.", numero))
                    continue
                if l["tipo"] not in item.lineas:
                    problemas.append(Problema("error", "tipo_desconocido", f"Ítem {numero}: «{l['descripcion']}» tiene un tipo de recurso que el RUPE no tiene ({l['tipo']}).", numero))
                    continue
                if cant < 0 or precio < 0:
                    problemas.append(Problema("error", "valor_negativo", f"Ítem {numero}: «{l['descripcion']}» tiene un valor negativo.", numero))
                    continue
                unidad = _nombre_unidad(l["unidad"], cambios_unidad)
                item.lineas[l["tipo"]].append(LineaRupe(
                    l["descripcion"].strip(), unidad,
                    _q5(cant, f"Cantidad de «{l['descripcion']}»", numero, problemas, vistos_redondeo),
                    _q5(precio, f"Precio de «{l['descripcion']}»", numero, problemas, vistos_redondeo)))
            if not any(item.lineas.values()) and not any(p.item_numero == numero for p in problemas):
                problemas.append(Problema("error", "apu_vacio", f"El análisis del ítem {numero} no tiene ningún recurso.", numero))
            precio_app = apu.get("precio")
            item.precio_app = _dec(precio_app) if precio_app is not None else None

    # --- Formulario B-3: un precio por recurso
    recursos: dict[str, list[Recurso]] = {t: [] for t in TIPOS}
    for tipo in TIPOS:
        por_clave: dict[tuple, Recurso] = {}
        precios: dict[tuple, dict[Decimal, list[int]]] = {}
        for item in items:
            for l in item.lineas[tipo]:
                clave = (_k(l.nombre), _k(l.unidad))
                r = por_clave.get(clave)
                if r is None:
                    r = por_clave[clave] = Recurso(tipo, l.nombre, l.unidad, l.precio)
                if item.numero not in r.usado_en:
                    r.usado_en.append(item.numero)
                precios.setdefault(clave, {}).setdefault(l.precio, []).append(item.numero)
        for clave, por_precio in precios.items():
            if len(por_precio) > 1:
                r = por_clave[clave]
                detalle = "; ".join(f"{p.normalize():f} en el ítem {', '.join(map(str, sorted(set(n))[:4]))}{'…' if len(set(n)) > 4 else ''}" for p, n in por_precio.items())
                problemas.append(Problema(
                    "error", "precio_distinto",
                    f"«{r.nombre}» ({r.unidad}) tiene más de un precio: {detalle}. En una licitación el precio de un recurso debe ser el mismo en todos los ítems.",
                    datos={"clave": clave_de_recurso(tipo, r.nombre), "tipo": tipo, "nombre": r.nombre, "unidad": r.unidad,
                           "precios": [{"precio": f"{p:f}", "items": sorted(set(n))} for p, n in sorted(por_precio.items())]}))
        nombres: dict[str, list[Recurso]] = {}
        for (nom, uni), r in por_clave.items():
            nombres.setdefault(nom, []).append(r)
        for nom, rs in nombres.items():
            if len(rs) > 1:
                unis = sorted(r.unidad for r in rs)
                problemas.append(Problema(
                    "error", "recurso_repetido",
                    f"«{rs[0].nombre}» está repetido en {len(rs)} unidades ({', '.join(unis)}): en una licitación cada recurso va una sola vez. Usa la misma unidad en todos los ítems.",
                    datos={"tipo": tipo, "nombre": rs[0].nombre, "unidades": unis, "items": sorted({n for r in rs for n in r.usado_en})}))
        # el nombre de cada línea es el del B-3: el RUPE enlaza cantidades y precios por descripción
        for item in items:
            for l in item.lineas[tipo]:
                canon = por_clave[(_k(l.nombre), _k(l.unidad))].nombre
                if canon != l.nombre:
                    l.nombre = canon
        recursos[tipo] = sorted(por_clave.values(), key=lambda r: _k(r.nombre))

    if cambios_unidad:
        problemas.append(Problema("info", "unidad_renombrada", "Unidades escritas con el nombre del RUPE: " + "; ".join(f"«{a}» → «{b}»" for a, b in sorted(cambios_unidad.items())) + "."))
    usadas = {r.unidad for t in TIPOS for r in recursos[t]}
    raras = sorted(u for u in usadas if u not in _UNIDADES_VISTAS)
    if raras:
        problemas.append(Problema(
            "info", "unidad_sin_verificar",
            "Estas unidades se escribieron tal como están en tu proyecto y no se pudieron comparar con el catálogo del RUPE (los ejemplos solo traen "
            + ", ".join(_UNIDADES_VISTAS) + f"): {', '.join(raras)}. Si el RUPE las rechaza al importar, cámbialas por las suyas."))
    if not items:
        problemas.append(Problema("error", "sin_items", "El proyecto no tiene ítems."))
    return PaqueteRupe(proyecto["nombre"], proyecto.get("cuce"), items, recursos, problemas, modelo)


# ------------------------------------------------------------------ hojas de Excel
_FINA = Side(style="thin")
_BORDE = Border(left=_FINA, right=_FINA, top=_FINA, bottom=_FINA)
_GRIS = PatternFill("solid", fgColor="BFBFBF")
_GRIS_CLARO = PatternFill("solid", fgColor="D9D9D9")
_NEGRITA = Font(name="Calibri", size=11, bold=True)
_NORMAL = Font(name="Calibri", size=11)


def _celda(ws, fila: int, col: int, valor=None, *, negrita=False, relleno=None, formato=None, alinear="left", borde=True):
    c = ws.cell(fila, col, valor)
    c.font = _NEGRITA if negrita else _NORMAL
    c.alignment = Alignment(horizontal=alinear, vertical="center")
    if borde:
        c.border = _BORDE
    if relleno:
        c.fill = relleno
    if formato:
        c.number_format = formato
    return c


def _anchos(ws, anchos: list[float]) -> None:
    for i, a in enumerate(anchos, start=1):
        ws.column_dimensions[chr(64 + i)].width = a


def _hoja_b3(wb: Workbook, paquete: PaqueteRupe, tipo: str, primera: bool) -> None:
    titulo, _, hoja, _, _, desarrollados = _RUPE[tipo]
    ws = wb.active if primera else wb.create_sheet()
    ws.title = hoja
    c = _celda(ws, 1, 2, titulo, negrita=True, relleno=_GRIS, borde=False, alinear="center")
    for col, texto in enumerate(("Nº", "DESCRIPCIÓN", "UNIDAD", "PRECIO UNITARIO"), start=1):
        _celda(ws, 2, col, texto, negrita=True, relleno=_GRIS, alinear="center")
    fila = 3
    for n, r in enumerate(paquete.recursos[tipo], start=1):
        _celda(ws, fila, 1, n)
        _celda(ws, fila, 2, r.nombre)
        _celda(ws, fila, 3, r.unidad)
        _celda(ws, fila, 4, float(r.precio), formato=FORMATO_5, alinear="right")
        fila += 1
    _celda(ws, fila, 1, "*", negrita=True, relleno=_GRIS_CLARO)  # el RUPE cierra la lista con un asterisco
    for col in range(2, 5):
        _celda(ws, fila, col, None, relleno=_GRIS_CLARO)
    fila += 1
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=4)
    n = ws.cell(fila, 1, NOTA_B3.format(b2=desarrollados))
    n.font, n.alignment = _NORMAL, Alignment(wrap_text=True, vertical="center", horizontal="left")
    ws.row_dimensions[fila].height = 45
    _anchos(ws, [6, 47, 16, 18])


def _hoja_cantidades(wb: Workbook, paquete: PaqueteRupe, tipo: str, primera: bool) -> None:
    _, _, _, hoja, titulo, _ = _RUPE[tipo]
    ws = wb.active if primera else wb.create_sheet()
    ws.title = hoja
    _celda(ws, 1, 2, titulo, negrita=True, relleno=_GRIS, borde=False, alinear="center")
    for col, texto in enumerate(("Código", "Descripción", "Unidad", "Cantidad", "Precio Unitario", "Precio Total (Bs)"), start=1):
        _celda(ws, 2, col, texto, negrita=True, alinear="center")
    fila = 3
    for item in paquete.items:
        lineas = item.lineas[tipo]
        if not lineas:
            continue
        _celda(ws, fila, 1, f">{item.codigo}", negrita=True, relleno=_GRIS_CLARO)
        _celda(ws, fila, 2, item.descripcion, negrita=True, relleno=_GRIS_CLARO)
        for col in range(3, 7):
            _celda(ws, fila, col, None, negrita=True, relleno=_GRIS_CLARO)
        fila += 1
        for n, l in enumerate(lineas, start=1):
            _celda(ws, fila, 1, n)
            _celda(ws, fila, 2, l.nombre)
            _celda(ws, fila, 3, l.unidad)
            _celda(ws, fila, 4, float(l.cantidad), formato=FORMATO_5, alinear="right")
            _celda(ws, fila, 5, float(l.precio), formato=FORMATO_5, alinear="right")
            _celda(ws, fila, 6, float(l.total), formato=FORMATO_5, alinear="right")
            fila += 1
    _celda(ws, fila, 1, "*", negrita=True, relleno=_GRIS_CLARO)
    for col in range(2, 7):
        _celda(ws, fila, col, None, relleno=_GRIS_CLARO)
    _anchos(ws, [11, 60, 18, 12, 16, 18])


def _bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def libro_b3(paquete: PaqueteRupe, tipo: str) -> bytes:
    wb = Workbook()
    _hoja_b3(wb, paquete, tipo, True)
    return _bytes(wb)


def libro_cantidades(paquete: PaqueteRupe) -> bytes:
    wb = Workbook()
    for i, tipo in enumerate(TIPOS):
        _hoja_cantidades(wb, paquete, tipo, i == 0)
    return _bytes(wb)


# ------------------------------------------------------------------ hoja de control
_COLUMNAS_RUPE = (("materiales", "Materiales"), ("mano_obra", "Mano de Obra"), ("equipo", "Maquinaria"),
                  ("gastos_generales", "Gastos"), ("utilidad", "Utilidad"), ("impuestos", "Impuestos"))


def libro_control(paquete: PaqueteRupe) -> bytes:
    """Una hoja con los factores de incidencia (para escribirlos en el RUPE) y otra con el precio de cada ítem desglosado
    como lo muestra la pantalla «Presupuesto» del RUPE, para comparar. NO es un archivo para importar."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Factores de incidencia"
    ws["A1"] = "FACTORES DE INCIDENCIA — para escribirlos en la pestaña «Factores de Incidencias» del RUPE"
    ws["A1"].font = Font(bold=True, size=12)
    for col, t in enumerate(("Concepto", "%", "Se aplica sobre"), start=1):
        _celda(ws, 3, col, t, negrita=True, relleno=_GRIS, alinear="center")
    fila = 4
    if paquete.modelo is None:
        ws.cell(fila, 1, "El proyecto no tiene un modelo de cálculo válido.")
    else:
        for s in paquete.modelo.secciones:
            for p in s.pasos:
                if not p.activo:
                    continue
                _celda(ws, fila, 1, re.sub(r"\s*=\s*\{pct\}%.*$", "", p.etiqueta).strip() or p.codigo)
                _celda(ws, fila, 2, float(p.porcentaje), formato="0.00##", alinear="right")
                _celda(ws, fila, 3, ", ".join(p.base))
                fila += 1
    ws.cell(fila + 1, 1, "Los porcentajes salen del modelo de cálculo del proyecto. Compáralos con lo que pide el DBC de la convocatoria.").font = Font(italic=True)
    _anchos(ws, [46, 10, 60])

    ws = wb.create_sheet("Precios por ítem")
    ws["A1"] = "PRECIO UNITARIO POR ÍTEM — para comparar con la pantalla «Presupuesto» del RUPE después de importar"
    ws["A1"].font = Font(bold=True, size=12)
    cab = ["Código", "Descripción"] + [t for _, t in _COLUMNAS_RUPE] + ["Unidad", "Cantidad", "Precio Unitario", "Precio Total", "Precio en la app", "Diferencia"]
    for col, t in enumerate(cab, start=1):
        _celda(ws, 3, col, t, negrita=True, relleno=_GRIS, alinear="center")
    fila, total = 4, Decimal(0)
    for item in paquete.items:
        _celda(ws, fila, 1, item.codigo)
        _celda(ws, fila, 2, item.descripcion)
        directos = {t: sum((l.cantidad * l.precio for l in item.lineas[t]), Decimal(0)) for t in TIPOS}
        completo = any(item.lineas.values())
        res = None
        if completo and paquete.modelo is not None:
            if paquete.modelo.decimales_lineas is not None:
                q = Decimal(1).scaleb(-paquete.modelo.decimales_lineas)
                directos = {t: sum(((l.cantidad * l.precio).quantize(q, rounding=ROUND_HALF_UP) for l in item.lineas[t]), Decimal(0)) for t in TIPOS}
            res = calcular(paquete.modelo, directos["material"], directos["mano_obra"], directos["equipo"])
        for col, (cod, _) in enumerate(_COLUMNAS_RUPE, start=3):
            v = res.secciones.get(cod) if res is not None else None
            _celda(ws, fila, col, None if v is None else float(v.quantize(D5, rounding=ROUND_HALF_UP)), formato=FORMATO_5, alinear="right")
        _celda(ws, fila, 9, item.unidad)
        _celda(ws, fila, 10, None if item.cantidad is None else float(item.cantidad), formato=FORMATO_5, alinear="right")
        _celda(ws, fila, 11, None if res is None else float(res.precio), formato="#,##0.00", alinear="right")
        if res is not None and item.cantidad is not None:
            t = (res.precio * item.cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total += t
            _celda(ws, fila, 12, float(t), formato="#,##0.00", alinear="right")
        else:
            _celda(ws, fila, 12, None)
        _celda(ws, fila, 13, None if item.precio_app is None else float(item.precio_app), formato="#,##0.00", alinear="right")
        _celda(ws, fila, 14, None if res is None or item.precio_app is None else float(res.precio - item.precio_app), formato="#,##0.00", alinear="right")
        fila += 1
    _celda(ws, fila + 1, 11, "TOTAL", negrita=True, borde=False, alinear="right")
    _celda(ws, fila + 1, 12, float(total), negrita=True, formato="#,##0.00", alinear="right", borde=False)
    ws.cell(fila + 3, 1, "Las columnas Materiales … Impuestos son el desglose del precio con el modelo de cálculo del proyecto; el RUPE las calcula con sus propios "
                          "factores y su propio redondeo, así que una diferencia de centavos es posible.").font = Font(italic=True)
    _anchos(ws, [10, 52, 13, 13, 13, 13, 13, 13, 9, 12, 14, 15, 15, 12])
    ws.freeze_panes = "C4"

    ws = wb.create_sheet("Revisión")
    ws["A1"] = "LO QUE HAY QUE REVISAR ANTES DE IMPORTAR"
    ws["A1"].font = Font(bold=True, size=12)
    for col, t in enumerate(("Nivel", "Ítem", "Mensaje"), start=1):
        _celda(ws, 3, col, t, negrita=True, relleno=_GRIS, alinear="center")
    orden = {"error": 0, "advertencia": 1, "info": 2}
    fila = 4
    for p in sorted(paquete.problemas, key=lambda p: (orden.get(p.nivel, 3), p.item_numero or 0)):
        _celda(ws, fila, 1, {"error": "Error", "advertencia": "Advertencia", "info": "Información"}.get(p.nivel, p.nivel))
        _celda(ws, fila, 2, p.item_numero)
        c = _celda(ws, fila, 3, p.mensaje)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        fila += 1
    if fila == 4:
        ws.cell(4, 1, "Sin observaciones.")
    _anchos(ws, [14, 8, 120])
    return _bytes(wb)


# ------------------------------------------------------------------ paquete completo
def _nombre_seguro(texto: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()).strip("_")[:60] or "proyecto"


def generar(paquete: PaqueteRupe, clave: str) -> tuple[str, bytes]:
    """(nombre de archivo, contenido) de uno de los archivos: b3_materiales | b3_mano_obra | b3_equipo | cantidades | control."""
    if clave == "b3_materiales":
        return NOMBRES_ARCHIVOS[clave], libro_b3(paquete, "material")
    if clave == "b3_mano_obra":
        return NOMBRES_ARCHIVOS[clave], libro_b3(paquete, "mano_obra")
    if clave == "b3_equipo":
        return NOMBRES_ARCHIVOS[clave], libro_b3(paquete, "equipo")
    if clave == "cantidades":
        return NOMBRE_CANTIDADES, libro_cantidades(paquete)
    if clave == "control":
        return NOMBRE_RESUMEN, libro_control(paquete)
    raise LookupError(f"No existe el archivo «{clave}».")


def generar_zip(paquete: PaqueteRupe) -> bytes:
    """Los cuatro archivos del RUPE más la hoja de control, con los mismos nombres que los ejemplos."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for clave in NOMBRES_ARCHIVOS:
            nombre, contenido = generar(paquete, clave)
            z.writestr(nombre, contenido)
    return buf.getvalue()
