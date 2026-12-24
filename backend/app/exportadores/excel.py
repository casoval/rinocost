"""Exporta el proyecto a Excel: Formulario B-1 con precios y literal, resumen por módulo, análisis de precios
unitarios (con el semáforo de confianza de cada línea), hoja de supuestos y estimaciones, lista consolidada de recursos y
(opcional) cronograma con diagrama de barras.

Los totales son FÓRMULAS vivas de Excel: si cambias una cantidad o un precio en el archivo, se recalculan.
Recibe diccionarios (la salida JSON del proyecto y del cronograma), no objetos de base de datos.
"""
from __future__ import annotations

import io
import math
from copy import copy
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.cell.cell import MergedCell
from openpyxl.drawing.image import Image as ImagenXlsx
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..importers.b1_parser import normalizar_unidad
from ..matching import preparar
from ..services.columnas import NUEVAS, SISTEMA
from ..services.formulas import ErrorFormula, SinTraduccion, a_excel, leer_formula, referencias
from ..services.vista_columnas import ANALISIS, CAMPO_DE_OBRA, OBRA, TITULOS_OBRA, TITULOS_ANALISIS, CLAVE_DE_COSTO, COSTOS_PARCIALES, FIJAS, INTEGRADAS, PREFIJO_PROPIA, TITULOS_COSTOS, vista_de_salida
from .letras import numero_a_letras
from .diseno import FUENTES, DisenoDef, contexto_texto, hex_sin_almohadilla, predefinido, rellenar
from .papel import CODIGO_EXCEL, validar_excel

AZUL, AZUL_SUAVE, GRIS = "1D4F91", "E4ECF6", "F2F2F2"
_LADO = Side(style="thin", color="BFBFBF")
_BORDE = Border(left=_LADO, right=_LADO, top=_LADO, bottom=_LADO)
_DINERO = "#,##0.00"
_TIPO = {"material": "Material", "mano_obra": "Mano de obra", "equipo": "Equipo"}
_ORDEN_TIPO = {"material": 0, "mano_obra": 1, "equipo": 2}
_ORIGEN_DATO = {"pliego": "Pliego", "biblioteca": "Mi biblioteca", "ambos": "Pliego + biblioteca", "manual": "Agregado manualmente"}
_SEMAFORO = {"verde": ("Confiable", "C6EFCE"), "amarillo": ("Suposición", "FFEB9C"), "naranja": ("Estimado", "F8CBAD"),
             "rojo": ("Sin respaldo: revisar", "FFC7CE")}
_ORIGEN_REND = {"manual": "Manual", "medido": "Medido en obra", "calculado": "Calculado", "similar": "De un ítem similar",
                "referencial": "Referencial", "biblioteca": "Mi biblioteca", "comunitario": "Comunitario",
                "pendiente": "Pendiente"}


def _f(v: Optional[str]) -> Optional[float]:
    return None if v is None else float(v)


def _cabecera(ws, fila: int, titulos: list[str]) -> None:
    for i, t in enumerate(titulos, start=1):
        c = ws.cell(fila, i, t)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BORDE


def _banda(ws, fila: int, texto: str, columnas: int) -> None:
    ws.cell(fila, 1, texto)
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=columnas)
    c = ws.cell(fila, 1)
    c.font = Font(bold=True, color=AZUL)
    c.fill = PatternFill("solid", fgColor=AZUL_SUAVE)


def _anchos(ws, anchos: list[float]) -> None:
    for i, a in enumerate(anchos, start=1):
        ws.column_dimensions[get_column_letter(i)].width = a


from .moneda_doc import codigo_moneda, nombre_moneda, nota_cambio, simbolo_moneda  # noqa: E402


def _hoja_b1(wb: Workbook, p: dict) -> dict[int, tuple[int, int]]:
    ws = wb.active
    ws.title = "Formulario B-1"
    ws["A1"] = "FORMULARIO B-1"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"PRESUPUESTO POR ÍTEMS Y GENERAL DE LA OBRA (En {nombre_moneda(p)})"
    ws["A3"] = f"Proyecto: {p['nombre']}"
    _cabecera(ws, 5, ["Ítem", "Descripción", "Unidad", "Cantidad", "Precio Unitario (Numeral)",
                      "Precio Unitario (Literal)", "Precio Total (Numeral)"])
    ws.row_dimensions[5].height = 32
    r, rangos = 6, {}
    for m in p["modulos"]:
        if not (p.get("numeracion", {}).get("ocultar_modulos") and len(p["modulos"]) == 1):
            _banda(ws, r, f"> {m['codigo']} - {m['nombre']}", 7)
            r += 1
        primera = r
        for it in m["items"]:
            ws.cell(r, 1, it.get("etiqueta", it["numero"]))
            ws.cell(r, 2, it["descripcion"]).alignment = Alignment(wrap_text=True, vertical="top")
            ws.cell(r, 3, it["unidad"])
            cantidad = _f(it.get("cantidad"))
            ws.cell(r, 4, cantidad if cantidad is not None else it["cantidad_texto"]).number_format = _DINERO
            pu = _f(it.get("precio_unitario"))
            if pu is not None:
                ws.cell(r, 5, pu)
                ws.cell(r, 6, numero_a_letras(Decimal(it["precio_unitario"]), codigo_moneda(p))).alignment = Alignment(wrap_text=True, vertical="top")
            ws.cell(r, 5).number_format = _DINERO
            ws.cell(r, 7, f'=IF(ISNUMBER(E{r}),ROUND(D{r}*E{r},2),"")').number_format = _DINERO
            for c in range(1, 8):
                ws.cell(r, c).border = _BORDE
            r += 1
        rangos[m["id"]] = (primera, r - 1)
    ws.cell(r + 1, 6, "PRECIO TOTAL (Numeral)").font = Font(bold=True)
    total = ws.cell(r + 1, 7, f"=SUM(G6:G{max(r - 1, 6)})")  # hasta la última fila de ítems
    total.font, total.number_format = Font(bold=True), _DINERO
    ws.cell(r + 3, 1, "El precio en letras se genera al exportar: si cambias un precio en Excel, actualiza su literal.").font = Font(italic=True, color="7F7F7F")
    if nota_cambio(p):
        ws.cell(r + 4, 1, nota_cambio(p)).font = Font(italic=True, color="7F7F7F")
    _anchos(ws, [7, 62, 10, 12, 18, 34, 18])
    ws.freeze_panes = "A6"
    return rangos


# Valores del APU por unidad que las fórmulas pueden citar: van en columnas auxiliares OCULTAS (con los números exactos de la aplicación, sin redondear),
# aunque la misma cifra se vea redondeada en otra columna de la hoja: así el Excel calcula lo mismo que la aplicación.
_COSTOS = ("Costo directo", "Materiales", "Mano de obra", "Equipo", "Gastos generales", "Utilidad", "Impuestos")
_TITULO_FIJA = {"n": "Ítem", "descripcion": "Descripción", "unidad": "Unidad", "cantidad": "Cantidad", "precio": "Precio Unitario", "total": "Precio Total"}
_ANCHO_FIJA = {"n": 7, "descripcion": 48, "unidad": 10, "cantidad": 12, "precio": 16, "total": 16}
_VARIABLE_FIJA = {"descripción": "descripcion", "descripcion": "descripcion", "unidad": "unidad", "cantidad": "cantidad", "precio unitario": "precio", "total": "total"}


_PORCIENTO = '0.00" %"'  # en puntos, como en la aplicación


def _hoja_propia(wb: Workbook, p: dict) -> None:
    """«Mi presupuesto»: las columnas de la tabla tal como la persona las tiene en ESTE proyecto (las que ve y en su orden: las del presupuesto, las de costos
    y las propias), con subtotales y total vivos. Con la vista de siempre y sin columnas propias visibles no hay hoja.
    Las columnas FÓRMULA se escriben como fórmulas de Excel (se recalculan al editar la hoja); si una usa algo que Excel no tiene, esa
    columna sale con sus valores y una nota en el encabezado. Es una hoja de trabajo: el Formulario B-1, que va a la entidad, NO lleva columnas propias."""
    todas = p.get("columnas", [])
    vista = vista_de_salida(p)
    if [e["id"] for e in vista if e["visible"]] == list(FIJAS):
        return
    ws = wb.create_sheet("Mi presupuesto", 1)
    ws["A1"] = "MI PRESUPUESTO"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Proyecto: {p['nombre']}"
    ws["A3"] = "Hoja de trabajo: sus columnas propias no forman parte del Formulario B-1 ni de ningún precio."
    ws["A3"].font = Font(italic=True, color="7F7F7F")

    nombre = lambda t: " ".join(t.split()).casefold()  # noqa: E731
    por_titulo = {nombre(c["titulo"]): c for c in todas}
    por_clave = {c["clave"]: c for c in todas}
    # Una columna propia que ya se llamaba como una variable nueva (Utilidad…) conserva su significado, igual que en la aplicación.
    es_variable = lambda k: k in SISTEMA and not (k in NUEVAS and k in por_titulo)  # noqa: E731
    arboles: dict[str, Any] = {}
    for c in todas:
        if c["tipo"] == "formula":
            try:
                arboles[c["clave"]] = leer_formula(c["config"]["formula"])
            except (ErrorFormula, KeyError):
                arboles[c["clave"]] = None
    # Se escriben las visibles y las (ocultas) que sus fórmulas necesitan para calcular
    incluidas = {i[len(PREFIJO_PROPIA):] for i in (e["id"] for e in vista if e["visible"]) if i.startswith(PREFIJO_PROPIA)}
    fuera = {c["clave"] for c in todas if c["config"].get("exportar", True) is False}  # «no sale en Excel ni PDF»
    incluidas -= fuera
    pendientes = [por_clave[k] for k in incluidas]
    while pendientes:
        c = pendientes.pop()
        if arboles.get(c["clave"]) is None:
            continue
        for n, _ in referencias(arboles[c["clave"]]):
            dep = por_titulo.get(nombre(n))
            if dep is not None and dep["clave"] not in incluidas:
                incluidas.add(dep["clave"])
                pendientes.append(dep)
    usados = {nombre(n) for k in incluidas if arboles.get(k) is not None for n, _ in referencias(arboles[k])}
    fijas_necesarias = {_VARIABLE_FIJA[k] for k in usados if es_variable(k) and k in _VARIABLE_FIJA}
    if any(e["id"] == "total" and e["visible"] for e in vista):
        fijas_necesarias |= {"cantidad", "precio"}  # el total se calcula con ellas
    aux = [v for v in _COSTOS if nombre(v) in usados and es_variable(nombre(v))]

    # Las columnas de la hoja, en orden: las que se ven, y en su lugar (ocultas) las propias y fijas que alguna fórmula o el total necesitan; al final, las auxiliares
    hoja: list[dict] = []
    for e in vista:
        i = e["id"]
        propia = i.startswith(PREFIJO_PROPIA)
        if propia and i[len(PREFIJO_PROPIA):] in incluidas:
            hoja.append({"id": i, "oculta": not e["visible"] or i[len(PREFIJO_PROPIA):] in fuera})
        elif not propia and (e["visible"] or i in fijas_necesarias):
            hoja.append({"id": i, "oculta": not e["visible"], "ancho": e.get("ancho")})
    hoja += [{"id": "aux:" + nombre(v), "oculta": True, "titulo": v} for v in aux]
    columna = {e["id"]: k for k, e in enumerate(hoja, start=1)}
    letra = {i: get_column_letter(k) for i, k in columna.items()}
    ncol = len(hoja)
    variables = p.get("variables_filas", {})
    propias_hoja = [por_clave[e["id"][len(PREFIJO_PROPIA):]] for e in hoja if e["id"].startswith(PREFIJO_PROPIA)]
    letra_de = {c["clave"]: letra[PREFIJO_PROPIA + c["clave"]] for c in propias_hoja}
    letra_aux = {nombre(v): letra["aux:" + nombre(v)] for v in aux}
    letra_sistema = {**{k: letra[i] for k, i in _VARIABLE_FIJA.items() if i in letra}, **letra_aux}
    numericas_fijas = {"cantidad", "precio unitario", "total"}

    # Disposición de las filas ANTES de escribir: las fórmulas de una fila citan el rango completo de su módulo y del proyecto
    fila, plan = 6, []
    for m in p["modulos"]:
        banda = fila
        primera = fila + 1
        ultima = fila + len(m["items"])
        plan.append((m, banda, primera, ultima))
        fila = ultima + (2 if m["items"] else 1)
    items_con_filas = [(a, b) for _, _, a, b in plan if a <= b]
    primera_total = items_con_filas[0][0] if items_con_filas else 6
    ultima_total = items_con_filas[-1][1] if items_con_filas else 6

    def traducir(c: dict, r: int, rango_modulo: tuple[int, int]) -> Optional[str]:
        """Fórmula de Excel de la columna c en la fila r, o None si no se puede traducir (entonces se escriben sus valores)."""
        arbol = arboles.get(c["clave"])
        if arbol is None:
            return None

        def celda(n: str, numerico: bool, resultado: bool) -> str:
            k = nombre(n)
            if es_variable(k):
                crudo = ref = f"{letra_sistema[k]}{r}"
                if numerico and (k in numericas_fijas or k in letra_aux):
                    ref = f"N({ref})"
                puede_estar_vacia = k in ("precio unitario", "unidad", "descripción", "descripcion") or k in letra_aux
            else:
                dep = por_titulo[k]
                crudo = ref = f"{letra_de[dep['clave']]}{r}"
                if dep["tipo"] == "porcentaje":
                    ref = f"({ref}*100)"  # en Excel el porcentaje es una fracción (0,4); en la app son puntos (40)
                elif dep["tipo"] == "casilla":
                    ref = f'({ref}="Sí")'
                elif dep["tipo"] == "fecha":
                    raise SinTraduccion("fecha")
                elif dep["tipo"] == "formula" and numerico:
                    ref = f"N({ref})"
                puede_estar_vacia = dep["tipo"] not in ("casilla", "formula")
            # Si la referencia es el resultado y su celda puede estar vacía: Excel mostraría 0 y la aplicación deja la celda vacía
            return f'IF(ISBLANK({crudo}),"",{ref})' if resultado and puede_estar_vacia else ref

        def rango(n: str, ambito: str) -> str:
            k = nombre(n)
            col = letra_sistema[k] if es_variable(k) else letra_de[por_titulo[k]["clave"]]
            if not es_variable(k) and por_titulo[k]["tipo"] == "fecha":
                raise SinTraduccion("fecha")
            if not es_variable(k) and por_titulo[k]["tipo"] in ("porcentaje", "casilla"):
                raise SinTraduccion("el rango guarda 0,4 y «Sí», no lo que ve la aplicación")
            if ambito == "modulo":
                return f"{col}{rango_modulo[0]}:{col}{rango_modulo[1]}"
            if len(items_con_filas) > 100:
                raise SinTraduccion("demasiados módulos")
            # el proyecto = la unión de los rangos de ítems de cada módulo (sin las filas de subtotal, que Excel contaría dos veces)
            return ",".join(f"{col}{a}:{col}{b}" for a, b in items_con_filas)
        try:
            return "=" + a_excel(arbol, celda, rango)
        except (SinTraduccion, KeyError):
            return None

    def titulo_de(e: dict) -> str:
        i = e["id"]
        if i.startswith("aux:"):
            return f"{e['titulo']} (por unidad, auxiliar)"
        if i.startswith(PREFIJO_PROPIA):
            return por_clave[i[len(PREFIJO_PROPIA):]]["titulo"]
        base = _TITULO_FIJA.get(i) or TITULOS_ANALISIS.get(i) or TITULOS_OBRA.get(i) or TITULOS_COSTOS[i]
        return f"{base} (auxiliar)" if e["oculta"] else base

    _cabecera(ws, 5, [titulo_de(e) for e in hoja])
    ws.row_dimensions[5].height = 32
    # ¿qué columnas fórmula se escribirán como valores? Se sabe al traducir la primera fila
    # En otra moneda las fórmulas salen como valores: sus números fijos están en bolivianos y en la hoja darían otro resultado.
    otra_moneda = bool(p.get("moneda_doc"))
    como_valores: set[str] = {c["clave"] for c in propias_hoja if otra_moneda and c["tipo"] == "formula"}
    for c in propias_hoja:
        if c["tipo"] == "formula" and not otra_moneda and plan and traducir(c, plan[0][2], (plan[0][2], plan[0][3])) is None:
            como_valores.add(c["clave"])
    for c in propias_hoja:
        if c["clave"] in como_valores:
            motivo = ("se exportó en otra moneda y las fórmulas trabajan en bolivianos" if otra_moneda
                      else "su fórmula usa algo que Excel no puede calcular (por ejemplo una fecha)")
            ws.cell(5, columna[PREFIJO_PROPIA + c["clave"]]).comment = Comment(f"Esta columna se exportó como valores: {motivo}. Para recalcularla, cámbiala en la aplicación.", "RinoCost")
    for c in propias_hoja:
        cabeza = ws.cell(5, columna[PREFIJO_PROPIA + c["clave"]])
        if c["config"].get("color"):
            cabeza.fill = PatternFill("solid", fgColor=_RELLENOS[c["config"]["color"]])
            cabeza.font = Font(bold=True, color="000000")
        if c["config"].get("descripcion"):
            previo = f"\n\n{cabeza.comment.text}" if cabeza.comment else ""
            cabeza.comment = Comment(c["config"]["descripcion"] + previo, "RinoCost")

    def con_total(c: dict) -> Optional[int]:
        modo = c["config"].get("total", "ninguno") if c["tipo"] in ("numero", "moneda", "porcentaje", "formula") else "ninguno"
        return {"suma": 9, "promedio": 1, "minimo": 5, "maximo": 4, "contar": 2}.get(modo)

    # Las que se suman en el subtotal de cada módulo y en el total: el Total y los costos parciales (los «por unidad» no se suman)
    con_suma = [e["id"] for e in hoja if e["id"] in ("total", "inc_proyecto", "parcial_horas_hombre") or e["id"] in COSTOS_PARCIALES]

    def fila_total(r: int, etiqueta: str, a: int, b: int) -> None:
        ws.cell(r, columna["descripcion"], etiqueta).font = Font(bold=True)
        for i in con_suma:
            ws[f"{letra[i]}{r}"] = f"=SUBTOTAL(9,{letra[i]}{a}:{letra[i]}{b})"
            ws[f"{letra[i]}{r}"].number_format = _PORCIENTO if i == "inc_proyecto" else _DINERO
        for c in propias_hoja:
            codigo = con_total(c)
            if codigo:
                col = letra_de[c["clave"]]
                total = f"SUBTOTAL({codigo},{col}{a}:{col}{b})"
                # una columna calculada con un error NO se tapa: Excel muestra el error (igual que la aplicación); en las demás, sin datos queda vacío
                if codigo in (4, 5):  # sin ningún número Excel daría 0: la aplicación lo deja vacío
                    total = f'IF({total}=0,IF(SUBTOTAL(2,{col}{a}:{col}{b})=0,"",0),{total})'
                elif codigo == 2:  # contar ignora los errores: que no se tapen
                    suma = f"SUBTOTAL(9,{col}{a}:{col}{b})"
                    total = f"IF(ISERROR({suma}),{suma},{total})"
                ws[f"{col}{r}"] = "=" + total if c["tipo"] == "formula" or codigo != 9 and codigo != 1 else f'=IFERROR({total},"")'
                ws[f"{col}{r}"].number_format = "0" if codigo == 2 else _formato_extra(c)
        for k in range(1, ncol + 1):
            ws.cell(r, k).font = Font(bold=True)
            ws.cell(r, k).fill = PatternFill("solid", fgColor=AZUL_SUAVE)
            ws.cell(r, k).border = _BORDE

    def escribir(i: str, r: int, it: dict, rango_modulo: tuple[int, int]) -> None:
        celda_i = ws.cell(r, columna[i])
        if i == "n":
            celda_i.value = it["numero"]
        elif i == "descripcion":
            celda_i.value = it["descripcion"]
            celda_i.alignment = Alignment(wrap_text=True, vertical="top")
        elif i == "unidad":
            celda_i.value = it["unidad"]
        elif i == "cantidad":
            cantidad = _f(it.get("cantidad"))
            celda_i.value = cantidad if cantidad is not None else it["cantidad_texto"]
            celda_i.number_format = _DINERO
        elif i == "precio":
            pu = _f(it.get("precio_unitario"))
            if pu is not None:
                celda_i.value = pu
            celda_i.number_format = _DINERO
        elif i == "total":
            celda_i.value = f'=IF(ISNUMBER({letra["precio"]}{r}),ROUND({letra["cantidad"]}{r}*{letra["precio"]}{r},2),"")'
            celda_i.number_format = _DINERO
        elif i in CLAVE_DE_COSTO:  # columnas de costos: lo que calculó la aplicación (nunca se inventa un número: sin dato, vacía)
            origen = it.get("costos_parciales" if i in COSTOS_PARCIALES else "costos_unitarios") or {}
            v = origen.get(CLAVE_DE_COSTO[i])
            if v is not None:
                celda_i.value = float(Decimal(v))
            celda_i.number_format = _DINERO
        elif i in OBRA:
            v = it.get(CAMPO_DE_OBRA[i])
            if i == "estado_apu":
                celda_i.value = v
            else:
                celda_i.value = None if v is None else float(Decimal(v))
                celda_i.number_format = _DINERO
        elif i in ANALISIS:  # lo que calculó la aplicación
            v = (it.get("analisis") or {}).get(i)
            if i == "abc":
                celda_i.value = v
                celda_i.alignment = Alignment(horizontal="center", vertical="top")
            else:
                celda_i.value = None if v is None else float(Decimal(v))
                celda_i.number_format = _PORCIENTO
        elif i.startswith("aux:"):
            valor = (variables.get(str(it["id"])) or variables.get(it["id"]) or {}).get(i[4:])
            if valor is not None:
                celda_i.value = float(Decimal(valor))
            celda_i.number_format = _DINERO
        else:
            c = por_clave[i[len(PREFIJO_PROPIA):]]
            if c["tipo"] != "formula":
                _celda_extra(celda_i, c, (it.get("extras") or {}).get(c["clave"]))
                return
            texto = None if c["clave"] in como_valores else traducir(c, r, rango_modulo)
            if texto is not None:
                celda_i.value = texto
            else:  # sin traducción: el valor que calculó la aplicación
                v = (it.get("calculados") or {}).get(c["clave"])
                celda_i.value = (v.get("error") or v.get("texto")) if isinstance(v, dict) else (float(Decimal(v)) if isinstance(v, str) else v)
            celda_i.number_format = _formato_extra(c)

    for m, banda, primera, ultima in plan:
        _banda(ws, banda, f"> {m['codigo']} - {m['nombre']}", ncol)
        for r, it in zip(range(primera, ultima + 1), m["items"]):
            for e in hoja:
                escribir(e["id"], r, it, (primera, ultima))
            for k in range(1, ncol + 1):
                ws.cell(r, k).border = _BORDE
        if primera <= ultima:
            fila_total(ultima + 1, f"Subtotal {m['codigo']}", primera, ultima)
    if items_con_filas:
        fila_total(fila + 1, "TOTAL GENERAL", primera_total, ultima_total)

    def ancho(e: dict) -> float:
        i = e["id"]
        if i.startswith(PREFIJO_PROPIA):
            return round(por_clave[i[len(PREFIJO_PROPIA):]]["config"].get("ancho", 140) / 7, 1)
        if e.get("ancho"):
            return round(e["ancho"] / 7, 1)
        return _ANCHO_FIJA.get(i, 14 if i.startswith("aux:") else 16)
    _anchos(ws, [ancho(e) for e in hoja])
    for e in hoja:
        if e["oculta"]:
            ws.column_dimensions[letra[e["id"]]].hidden = True  # la usa una fórmula o el total, pero no está a la vista en la aplicación
    for c in propias_hoja:
        _colorear(ws, c, letra_de[c["clave"]], items_con_filas)
    # Como en la tabla: N° y Descripción quedan fijos solo si abren la hoja (en ese orden); si otra columna va primero no se inmoviliza nada
    fijadas = 0
    for k, e in enumerate((e for e in hoja if not e["oculta"]), start=1):
        if e["id"] == "n":
            fijadas = columna[e["id"]]
            continue
        if e["id"] == "descripcion":
            fijadas = columna[e["id"]]
        break
    ws.freeze_panes = f"{get_column_letter(fijadas + 1)}6" if fijadas else "A6"


_RELLENOS = {"rojo": "F8CBC6", "naranja": "FBD9B5", "amarillo": "FFEF9E", "verde": "C9E9C0", "azul": "C5DDF7", "gris": "DDDDDD"}


def _condicion_excel(c: dict, regla: dict, x: str) -> str:
    """La regla de color de la aplicación escrita como condición de Excel sobre la celda x."""
    tipo, op = c["tipo"], regla["op"]
    texto = lambda t: '"' + t.replace('"', '""') + '"'  # noqa: E731
    if op == "vacio":
        return f'LEN({x}&"")=0'
    if op == "no_vacio":
        return f'LEN({x}&"")>0'
    if tipo == "casilla":
        return f'{x}="Sí"' if regla["valor"] == "si" else f'{x}<>"Sí"'
    if op == "contiene":
        patron = regla["valor"].replace("~", "~~").replace("*", "~*").replace("?", "~?")
        return f'ISNUMBER(SEARCH({texto(patron)},{x}&""))'

    def numero(v: str) -> str:
        if tipo == "fecha":
            a, m, d = v.split("-")
            return f"DATE({int(a)},{int(m)},{int(d)})"
        return str(Decimal(v) / 100) if tipo == "porcentaje" else v  # en Excel un porcentaje es una fracción

    es_numero = tipo in ("numero", "moneda", "porcentaje", "fecha", "formula")
    if op == "igual":
        if es_numero:
            try:
                return f"AND(ISNUMBER({x}),{x}={numero(regla['valor'])})"
            except ArithmeticError:  # fórmula comparada con un texto
                pass
        return f"{x}={texto(regla['valor'])}"
    if op == "entre":
        return f"AND(ISNUMBER({x}),{x}>={numero(regla['valor'])},{x}<={numero(regla['valor2'])})"
    return f"AND(ISNUMBER({x}),{x}{'>' if op == 'mayor' else '<'}{numero(regla['valor'])})"


def _colorear(ws, c: dict, letra: str, tramos: list[tuple[int, int]]) -> None:
    for a, b in tramos:
        for regla in c["config"].get("reglas", []):
            relleno = PatternFill("solid", start_color=_RELLENOS[regla["color"]], end_color=_RELLENOS[regla["color"]])
            ws.conditional_formatting.add(f"{letra}{a}:{letra}{b}",
                                          FormulaRule(formula=[_condicion_excel(c, regla, f"{letra}{a}")], fill=relleno, stopIfTrue=True))


def _formato_extra(c: dict) -> str:
    dec = c["config"].get("decimales", 2)
    base = "#,##0" + (("." + "0" * dec) if dec else "")
    unidad = c["config"].get("unidad", "").replace('"', "")
    if unidad and c["config"].get("formato") != "porcentaje":
        base += f'" {unidad}"'
    if c["tipo"] == "formula":
        # el resultado de una fórmula está en PUNTOS (12,5 = 12,5 %), igual que en la app: se muestra con un « %» literal, sin dividir
        return base + '" %"' if c["config"].get("formato") == "porcentaje" else base
    return base + "%" if c["tipo"] == "porcentaje" else base


def _celda_extra(celda, c: dict, valor: Any) -> None:
    """Escribe el valor de una columna propia con el tipo que corresponde (número real, fecha real…), no como texto."""
    if valor is None:
        return
    tipo = c["tipo"]
    if tipo in ("numero", "moneda", "porcentaje"):
        celda.value = float(Decimal(valor)) / (100 if tipo == "porcentaje" else 1)  # el porcentaje se guarda como 12 = 12 %
        celda.number_format = _formato_extra(c)
    elif tipo == "fecha":
        celda.value = date.fromisoformat(valor)
        celda.number_format = "dd/mm/yyyy"
        celda.alignment = Alignment(horizontal="center", vertical="top")
    elif tipo == "casilla":
        celda.value = "Sí" if valor else None
        celda.alignment = Alignment(horizontal="center", vertical="top")
    else:
        celda.value = valor
        celda.alignment = Alignment(wrap_text=True, vertical="top")
        if tipo == "enlace":
            celda.hyperlink = valor
            celda.font = Font(color="0563C1", underline="single")


def _hoja_resumen(wb: Workbook, p: dict, rangos: dict[int, tuple[int, int]]) -> None:
    ws = wb.create_sheet("Resumen")
    ws["A1"] = "RESUMEN POR MÓDULO"
    ws["A1"].font = Font(bold=True, size=14)
    _cabecera(ws, 3, ["Módulo", "Nombre", "Ítems", "Ítems con precio", f"Total ({simbolo_moneda(p)})"])
    r = 4
    for m in p["modulos"]:
        a, b = rangos[m["id"]]
        ws.cell(r, 1, m["codigo"])
        ws.cell(r, 2, m["nombre"])
        ws.cell(r, 3, len(m["items"]))
        ws.cell(r, 4, f"=COUNT('Formulario B-1'!E{a}:E{b})" if a <= b else 0)
        ws.cell(r, 5, f"=SUM('Formulario B-1'!G{a}:G{b})" if a <= b else 0).number_format = _DINERO
        for c in range(1, 6):
            ws.cell(r, c).border = _BORDE
        r += 1
    ws.cell(r, 2, "TOTAL").font = Font(bold=True)
    ws.cell(r, 3, f"=SUM(C4:C{r - 1})").font = Font(bold=True)
    ws.cell(r, 4, f"=SUM(D4:D{r - 1})").font = Font(bold=True)
    t = ws.cell(r, 5, f"=SUM(E4:E{r - 1})")
    t.font, t.number_format = Font(bold=True), _DINERO
    ws.cell(r + 2, 1, "Los precios unitarios incluyen los costos indirectos del modelo de cálculo del proyecto (ver «Análisis de precios»).").font = Font(italic=True, color="7F7F7F")
    _anchos(ws, [10, 46, 10, 16, 18])


def _hoja_apu(wb: Workbook, p: dict) -> None:
    ws = wb.create_sheet("Análisis de precios")
    ws["A1"] = "ANÁLISIS DE PRECIOS UNITARIOS"
    ws["A1"].font = Font(bold=True, size=14)
    r = 3
    for m in p["modulos"]:
        for it in m["items"]:
            apu = it.get("apu")
            if not apu:
                continue
            _banda(ws, r, f"ÍTEM {it.get('etiqueta', it['numero'])} — {it['descripcion']}   [{it['unidad']}]", 9)
            r += 1
            _cabecera(ws, r, ["Tipo", "Recurso", "Unidad", "Cantidad por unidad del ítem", f"Precio ({simbolo_moneda(p)})", f"Parcial ({simbolo_moneda(p)})",
                              "Origen del rendimiento", "Origen del recurso", "Confianza"])
            ws.row_dimensions[r].height = 32
            r += 1
            primera = r
            for l in apu["lineas"]:
                ws.cell(r, 1, _TIPO.get(l["tipo"], l["tipo"]))
                ws.cell(r, 2, l["descripcion"])
                ws.cell(r, 3, l["unidad"])
                cant, pre = _f(l["cantidad"]), _f(l["precio_unitario"])
                ws.cell(r, 4, cant if cant is not None else "pendiente").number_format = "#,##0.0000"
                ws.cell(r, 5, pre if pre is not None else "pendiente").number_format = _DINERO
                ws.cell(r, 6, f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(E{r})),D{r}*E{r},"")').number_format = _DINERO
                ws.cell(r, 7, _ORIGEN_REND.get(l["origen_rendimiento"], l["origen_rendimiento"]))
                ws.cell(r, 8, _ORIGEN_DATO.get(l["origen_dato"], l["origen_dato"]) + (" (lo pide el pliego)" if l["requerido_por_pliego"] else ""))
                sem = l.get("semaforo")
                if sem in _SEMAFORO:
                    ws.cell(r, 9, _SEMAFORO[sem][0]).fill = PatternFill("solid", fgColor=_SEMAFORO[sem][1])
                for c in range(1, 10):
                    ws.cell(r, c).border = _BORDE
                    if l["estado"] == "pendiente" and c < 9:
                        ws.cell(r, c).fill = PatternFill("solid", fgColor="FFF2CC")
                r += 1
            ultima = r - 1
            ws.cell(r, 5, "Costo unitario").font = Font(bold=True)
            if apu["lineas"]:
                c = ws.cell(r, 6, f"=SUM(F{primera}:F{ultima})")
                c.font, c.number_format = Font(bold=True), _DINERO
            if apu["pendientes"]:
                ws.cell(r, 7, f"Incompleto: faltan {apu['pendientes']} línea(s)").font = Font(italic=True, color="C00000")
            if apu.get("desglose"):  # costos indirectos y precio final según el modelo de cálculo del proyecto
                r += 1
                for d in apu["desglose"]:
                    if d["codigo"].endswith(".directo"):
                        continue
                    ws.cell(r, 2, d["etiqueta"])
                    ws.cell(r, 6, _f(d["valor"])).number_format = _DINERO
                    r += 1
                ws.cell(r, 5, "PRECIO UNITARIO").font = Font(bold=True)
                c = ws.cell(r, 6, _f(apu["precio"]))
                c.font, c.number_format = Font(bold=True), _DINERO
                r += 1
            r += 2
    _anchos(ws, [14, 40, 10, 18, 14, 14, 22, 30, 22])


def _hoja_supuestos(wb: Workbook, p: dict) -> None:
    """Todo lo que NO es un dato confiable: suposiciones, estimaciones y valores sin respaldo, con su explicación y su rango.
    Arriba, cuánto del presupuesto es sólido (monto de los ítems por color del semáforo)."""
    ws = wb.create_sheet("Supuestos")
    ws["A1"] = "SUPUESTOS Y ESTIMACIONES DEL MÉTODO AUTOMÁTICO"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = ("Verde = dato real · Amarillo = suposición · Naranja = estimación estadística (mediana de tus APU) · "
                "Rojo = sin respaldo (valor general): revísalo.")
    ws["A2"].font = Font(italic=True)
    r = 4
    res = p.get("resumen_confianza")
    if res:
        _cabecera(ws, r, ["Confianza del precio del ítem", "Ítems", f"Monto ({simbolo_moneda(p)})"])
        r += 1
        for clave, (rotulo, color) in _SEMAFORO.items():
            ws.cell(r, 1, rotulo).fill = PatternFill("solid", fgColor=color)
            ws.cell(r, 2, res["items"].get(clave, 0))
            ws.cell(r, 3, _f(res["montos"].get(clave))).number_format = _DINERO
            for c in range(1, 4):
                ws.cell(r, c).border = _BORDE
            r += 1
        ws.cell(r, 1, "Sin precio")
        ws.cell(r, 2, res["items"].get("sin_precio", 0))
        r += 2
    _cabecera(ws, r, ["Ítem", "Descripción del ítem", "Recurso", "Dato", "Valor", "Unidad", "Confianza", "Rango", "Muestras", "Explicación"])
    ws.row_dimensions[r].height = 30
    r += 1
    for m in p["modulos"]:
        for it in m["items"]:
            for l in (it.get("apu") or {}).get("lineas", []):
                sem = l.get("semaforo")
                if sem in (None, "verde"):
                    continue
                est = l.get("estimacion") or {}
                campos = [(c, est[c]) for c in ("cantidad", "precio") if c in est] or [("vínculo", None)]
                for campo, e in campos:
                    valor = l["cantidad"] if campo == "cantidad" else (l["precio_unitario"] if campo == "precio" else None)
                    fila = [it.get("etiqueta", it["numero"]), it["descripcion"], l["descripcion"],
                            {"cantidad": "Cantidad", "precio": "Precio"}.get(campo, "Nombre o APU parecido"),
                            _f(valor), l["unidad"], _SEMAFORO[sem][0],
                            f"{e['minimo']} a {e['maximo']}" if e else "", e["n"] if e else "", (e["nota"] if e else l.get("fuente")) or ""]
                    for c, v in enumerate(fila, start=1):
                        ws.cell(r, c, v).border = _BORDE
                    ws.cell(r, 7).fill = PatternFill("solid", fgColor=_SEMAFORO[sem][1])
                    ws.cell(r, 10).alignment = Alignment(wrap_text=True, vertical="top")
                    r += 1
    _anchos(ws, [30, 44, 28, 20, 12, 9, 22, 18, 10, 80])


def _hoja_materiales(wb: Workbook, p: dict) -> None:
    ws = wb.create_sheet("Materiales y recursos")
    ws["A1"] = "LISTA CONSOLIDADA DE RECURSOS (cantidad del ítem × cantidad por unidad)"
    ws["A1"].font = Font(bold=True, size=14)
    grupos: dict[tuple, dict] = {}
    pendientes = 0
    for m in p["modulos"]:
        for it in m["items"]:
            apu, cant_item = it.get("apu"), _f(it.get("cantidad"))
            if not apu or cant_item is None:
                continue
            for l in apu["lineas"]:
                if l["cantidad"] is None:
                    pendientes += 1
                    continue
                nombre = " ".join(preparar(l["descripcion"]).tokens) or l["descripcion"].lower()
                g = grupos.setdefault((l["tipo"], nombre, normalizar_unidad(l["unidad"])), {
                    "tipo": l["tipo"], "nombre": l["descripcion"], "unidad": l["unidad"], "cantidad": Decimal(0),
                    "precios": set(), "items": set()})
                g["cantidad"] += Decimal(it["cantidad"]) * Decimal(l["cantidad"])
                g["items"].add(it["id"])
                if l["precio_unitario"] is not None:
                    g["precios"].add(Decimal(l["precio_unitario"]))
    _cabecera(ws, 3, ["Tipo", "Recurso", "Unidad", "Cantidad total", f"Precio ({simbolo_moneda(p)})", f"Costo ({simbolo_moneda(p)})", "Usado en"])
    r = 4
    for g in sorted(grupos.values(), key=lambda g: (_ORDEN_TIPO.get(g["tipo"], 9), g["nombre"].lower())):
        ws.cell(r, 1, _TIPO.get(g["tipo"], g["tipo"]))
        ws.cell(r, 2, g["nombre"])
        ws.cell(r, 3, g["unidad"])
        ws.cell(r, 4, float(round(g["cantidad"], 4))).number_format = "#,##0.00##"
        if len(g["precios"]) == 1:
            ws.cell(r, 5, float(next(iter(g["precios"])))).number_format = _DINERO
        elif len(g["precios"]) > 1:
            ws.cell(r, 5, "varios")
        ws.cell(r, 6, f'=IF(ISNUMBER(E{r}),ROUND(D{r}*E{r},2),"")').number_format = _DINERO
        ws.cell(r, 7, f"{len(g['items'])} ítem(s)")
        for c in range(1, 8):
            ws.cell(r, c).border = _BORDE
        r += 1
    ws.cell(r + 1, 5, "TOTAL").font = Font(bold=True)
    t = ws.cell(r + 1, 6, f"=SUM(F4:F{max(r - 1, 4)})")
    t.font, t.number_format = Font(bold=True), _DINERO
    if pendientes:
        ws.cell(r + 3, 1, f"No se incluyen {pendientes} línea(s) de APU que aún no tienen cantidad.").font = Font(italic=True, color="C00000")
    _anchos(ws, [14, 42, 10, 16, 14, 16, 12])


def _fecha(s: Optional[str]) -> Optional[date]:
    return date.fromisoformat(s) if s else None


def _hoja_cronograma(wb: Workbook, c: dict) -> None:
    ws = wb.create_sheet("Cronograma")
    ws["A1"] = "CRONOGRAMA DE EJECUCIÓN"
    ws["A1"].font = Font(bold=True, size=14)
    fin = _fecha(c.get("fecha_fin"))
    sin_f = bool(c.get("sin_fecha"))
    ref = _fecha(c["fecha_inicio"])
    dia = lambda d: (d - ref).days + 1 if d else None  # noqa: E731  (sin fecha de inicio: «Día N»)
    if not fin:
        ws["A2"] = "No hay ítems que se puedan programar todavía."
    else:
        cal = c.get("calendario") == "corridos"  # en días calendario no se habla de días hábiles
        hab = "" if cal else f" · {c['dias_habiles']} días hábiles"
        ws["A2"] = (f"Plazo: {dia(fin)} días calendario{hab} (sin fecha de inicio: Día 1 = inicio de obra)" if sin_f
                    else f"Inicio: {ref:%d/%m/%Y} · Fin: {fin:%d/%m/%Y}{hab}")
    titulos = ["Ítem", "Actividad", "Personas", "Horas-hombre", "Días" if c.get("calendario") == "corridos" else "Días háb.", "Inicio", "Fin", "Holgura", "Crítica", "Nota"]
    _cabecera(ws, 4, titulos)
    inicio_g = len(titulos) + 1
    lunes0 = None
    n_sem = 0
    if fin:
        ini = _fecha(c["fecha_inicio"])
        lunes0 = ini - timedelta(days=ini.weekday())
        n_sem = min(104, math.ceil(((fin - lunes0).days + 1) / 7))
        for w in range(n_sem):
            cel = ws.cell(4, inicio_g + w, f"S{w + 1}" if sin_f else lunes0 + timedelta(days=7 * w))
            cel.number_format = "dd/mm"
            cel.font = Font(bold=True, color="FFFFFF", size=8)
            cel.fill = PatternFill("solid", fgColor=AZUL)
            cel.alignment = Alignment(textRotation=90, horizontal="center")
            ws.column_dimensions[get_column_letter(inicio_g + w)].width = 3.2
    ws.row_dimensions[4].height = 40
    r = 5
    for m in c["modulos"]:
        acts = [a for a in c["actividades"] if a["modulo_id"] == m["id"]]
        if not acts:
            continue
        hito = f" · hito {_fecha(m['hito']):%d/%m/%Y}" if m.get("hito") and not sin_f else ""
        atraso = f" · ATRASO de {m['atraso_dias']} días{'' if c.get('calendario') == 'corridos' else ' hábiles'}" if m.get("atraso_dias") else ""
        _banda(ws, r, f"{m['codigo']} {m['nombre']}{hito}{atraso}", len(titulos))
        r += 1
        for a in acts:
            ini, fi = _fecha(a["inicio"]), _fecha(a.get("fin_total") or a["fin"])  # el ítem incluye su espera de curado
            valores = [a.get("etiqueta") or a["numero"], a["nombre"], a["personas"], float(a["horas_hombre"]), a.get("duracion_total") or a["duracion_dias"],
                       dia(ini) if sin_f else ini, dia(fi) if sin_f else fi,
                       a["holgura_dias"], "Sí" if a["critica"] else "", a["nota"]]
            for i, v in enumerate(valores, start=1):
                cel = ws.cell(r, i, v)
                cel.border = _BORDE
                if isinstance(v, date):
                    cel.number_format = "dd/mm/yyyy"
            ws.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top")
            if lunes0:
                for w in range(n_sem):
                    s, e = lunes0 + timedelta(days=7 * w), lunes0 + timedelta(days=7 * w + 6)
                    if ini <= e and fi >= s:
                        ws.cell(r, inicio_g + w).fill = PatternFill("solid", fgColor="E57373" if a["critica"] else "64B5F6")
            r += 1
    r += 1
    for aviso in c.get("avisos", []):
        ws.cell(r, 1, aviso).font = Font(color="C00000")
        r += 1
    if c.get("sin_programar"):
        r += 1
        ws.cell(r, 1, "Ítems que no se pudieron programar:").font = Font(bold=True)
        r += 1
        for s in c["sin_programar"]:
            ws.cell(r, 1, f"Ítem {s['numero']}: {s['nombre']} — {s['motivo']}")
            r += 1
    _anchos(ws, [7, 52, 9, 13, 10, 12, 12, 9, 8, 40])
    ws.freeze_panes = "C5"


_FAMILIA_XLSX = {k: v[1] for k, v in FUENTES.items()}


def _argb(color: str) -> str:
    return "00" + hex_sin_almohadilla(color)


def _codigos_excel(texto: str) -> str:
    """Texto de encabezado/pie de impresión de Excel: el «&» se escribe «&&» y {pagina}/{paginas} son los códigos &P y &N."""
    return texto.replace("&", "&&").replace("{pagina}", "&P").replace("{paginas}", "&N")


def _aplicar_diseno(wb: Workbook, d: DisenoDef, empresa: Optional[dict], proyecto: dict, formulario: str) -> None:
    """Letra, tamaños y colores del diseño en todas las hojas; con un diseño propio también encabezado y pie de impresión,
    logo y datos de la empresa arriba a la derecha. Solo cambia lo que el diseño cambia respecto del Clásico: con el Clásico el
    libro sale como siempre. Reconoce los colores fijos de este módulo (AZUL, AZUL_SUAVE, GRIS, borde) para cambiarlos.
    En Excel «Sans» es la letra de siempre del libro (Calibri); no hay marca de agua ni filas alternas."""
    clasico = predefinido("clasico")
    escala, familia = d.tamano / 8, _FAMILIA_XLSX[d.letra]
    cambia = lambda campo: getattr(d, campo) != getattr(clasico, campo)  # noqa: E731
    mapa_fondo = {}
    if cambia("color_principal"):
        mapa_fondo[_argb(AZUL)] = _argb(d.color_principal)
    if cambia("color_cabecera_tabla"):
        mapa_fondo[_argb(AZUL_SUAVE)] = _argb(d.color_cabecera_tabla)
    if cambia("color_modulo"):
        mapa_fondo[_argb(GRIS)] = _argb(d.color_modulo)
    if cambia("color_barra"):  # barras de las tareas en la hoja Cronograma (las críticas siguen en rojo)
        mapa_fondo[_argb("64B5F6")] = _argb(d.color_barra)
    blancos = {"00FFFFFF", "FFFFFFFF"}
    estilo_borde = "medium" if d.grosor_lineas > 1.2 else "thin"
    cambia_borde = cambia("color_lineas") or cambia("grosor_lineas")
    for ws in wb.worksheets:
        for fila in ws.iter_rows():
            for c in fila:
                if c.value is None and not c.has_style:
                    continue
                f = copy(c.font)
                rgb = f.color.rgb if f.color is not None and isinstance(f.color.rgb, str) else None
                if rgb in blancos:
                    if cambia("color_texto_banda"):
                        f.color = _argb(d.color_texto_banda)
                elif rgb == _argb(AZUL):
                    if cambia("color_principal"):
                        f.color = _argb(d.color_principal)
                elif rgb is None and cambia("color_texto"):
                    f.color = _argb(d.color_texto)
                f.name, f.sz = familia, round((f.sz or 11) * escala * 2) / 2
                c.font = f
                if mapa_fondo and c.fill is not None and c.fill.fill_type == "solid" and isinstance(c.fill.fgColor.rgb, str):
                    nuevo_fondo = mapa_fondo.get(c.fill.fgColor.rgb)
                    if nuevo_fondo:
                        c.fill = PatternFill("solid", fgColor=nuevo_fondo)
                b = c.border
                if cambia_borde and b is not None and (b.left.style or b.top.style):
                    lado = Side(style=estilo_borde, color=_argb(d.color_lineas))
                    c.border = Border(left=lado, right=lado, top=lado, bottom=lado)
    if d == clasico:
        return
    ctx = contexto_texto(empresa, proyecto, formulario)
    for ws in wb.worksheets:
        for zona, pagina in ((d.encabezado, ws.oddHeader), (d.pie, ws.oddFooter)):
            if zona.mostrar:
                for destino, texto in ((pagina.left, zona.izquierda), (pagina.center, zona.centro), (pagina.right, zona.derecha)):
                    destino.text = _codigos_excel(rellenar(texto, {**ctx, "pagina": "{pagina}", "paginas": "{paginas}"}))
                    destino.font = f"{familia},Regular"
                    destino.size = max(7, round(8 * escala))
        if ws.title in ("Formulario B-1", "Análisis de precios") and d.encabezado.mostrar and empresa:
            _bloque_empresa(ws, d, empresa, ctx)


def _bloque_empresa(ws, d: DisenoDef, empresa: dict, ctx: dict) -> None:
    """Nombre, teléfonos y correo de la empresa en la última columna de las filas 1 a 3, y el logo si el diseño lo pide."""
    col = get_column_letter(ws.max_column)
    img = None
    if d.logo != "ninguno" and empresa.get("logo"):
        try:
            img = ImagenXlsx(io.BytesIO(empresa["logo"]))
        except Exception:  # imagen dañada: la hoja sale sin logo
            img = None
    # Con logo, el logo ocupa la última columna y el texto va en la anterior (alineado a la derecha, termina donde empieza el logo);
    # sin logo, el texto va en la última columna.
    col_texto = get_column_letter(ws.max_column - 1) if img is not None and ws.max_column > 1 else col
    lineas = [ctx["empresa"], " / ".join(x for x in (f"NIT {ctx['nit']}" if ctx["nit"] else "", ctx["telefonos"]) if x), ctx["correo"]]
    for i, texto in enumerate(lineas, start=1):
        c = ws[f"{col_texto}{i}"]
        if texto and not isinstance(c, MergedCell) and c.value is None:
            c.value = texto
            c.alignment = Alignment(horizontal="right")
            c.font = Font(name=_FAMILIA_XLSX[d.letra], size=10 if i > 1 else 11, bold=(i == 1), color=_argb(d.color_principal))
    if img is not None:
        alto_px = d.logo_alto_mm * 96 / 25.4
        ancho_px = img.width * alto_px / img.height
        ancho_columna = (ws.column_dimensions[col].width or 8.43) * 7 + 5  # px aproximados de la última columna
        if ancho_px > ancho_columna:  # que no se salga de la tabla: se reduce conservando la proporción
            alto_px, ancho_px = alto_px * ancho_columna / ancho_px, ancho_columna
        img.width, img.height = ancho_px, alto_px
        for r in (1, 2, 3):
            ws.row_dimensions[r].height = max(15, alto_px * 0.75 / 3 + 2)
        ws.add_image(img, f"{col}1")


def _preparar_impresion(wb: Workbook, papel: Optional[str] = None, orientacion: Optional[str] = None,
                        pie_propio: bool = False) -> None:
    """Que al imprimir no se corten columnas: todas las hojas a UN ancho de página (alto libre), márgenes angostos y, en las tablas
    largas, el encabezado repetido en cada hoja. `papel` (carta si no se indica) vale para todas las hojas. Sin `orientacion`,
    Cronograma, análisis de precios y recursos van apaisados y el resto en vertical; con ella, todas las hojas la siguen."""
    codigo = CODIGO_EXCEL[papel or "carta"]
    for ws in wb.worksheets:
        ws.page_setup.paperSize = codigo
        if orientacion is not None:
            ws.page_setup.orientation = "landscape" if orientacion == "horizontal" else "portrait"
        else:
            ws.page_setup.orientation = "landscape" if ws.title in ("Cronograma", "Análisis de precios", "Materiales y recursos", "Mi presupuesto") else "portrait"
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0  # 0 = tantas hojas de alto como hagan falta
        ws.page_margins.left = ws.page_margins.right = 0.4
        ws.page_margins.top = ws.page_margins.bottom = 0.5
        ws.print_options.horizontalCentered = True
        if ws.title == "Cronograma":
            ws.print_title_rows = "4:4"
        if not pie_propio:  # con un diseño propio, el pie lo manda el diseño
            ws.oddFooter.center.text = "Hoja &P de &N"


def exportar_xlsx(proyecto: dict, cronograma: Optional[dict] = None, solo: Optional[str] = None,
                  papel: Optional[str] = None, orientacion: Optional[str] = None,
                  diseno: Optional[DisenoDef] = None, empresa: Optional[dict] = None) -> bytes:
    """`solo`: None = libro completo (con «Mi presupuesto» si hay columnas propias); 'b1' = solo el Formulario B-1; 'b2' = solo el análisis de precios (B-2).
    `papel` (carta | a4 | oficio | doble_carta) y `orientacion` (vertical | horizontal) configuran la impresión de las hojas;
    sin ellos: carta y la orientación habitual de cada hoja. `diseno` (sin él, el Clásico) y `empresa` (con el logo en bytes)
    dan la letra, los colores, el encabezado y pie de impresión y el logo."""
    if solo not in (None, "b1", "b2"):
        raise ValueError("El formulario debe ser 'b1' o 'b2'.")
    validar_excel(papel, orientacion)
    wb = Workbook()
    if solo == "b2":
        wb.remove(wb.active)  # el libro nuevo trae una hoja vacía
        _hoja_apu(wb, proyecto)
    else:
        rangos = _hoja_b1(wb, proyecto)
        if solo is None:
            _hoja_propia(wb, proyecto)
            _hoja_resumen(wb, proyecto, rangos)
            _hoja_apu(wb, proyecto)
            _hoja_supuestos(wb, proyecto)
            _hoja_materiales(wb, proyecto)
            if cronograma:
                _hoja_cronograma(wb, cronograma)
    diseno = diseno or predefinido("clasico")
    _aplicar_diseno(wb, diseno, empresa, proyecto, solo or "b1")
    _preparar_impresion(wb, papel, orientacion, pie_propio=diseno != predefinido("clasico") and diseno.pie.mostrar)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
