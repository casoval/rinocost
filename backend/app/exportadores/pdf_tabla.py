"""PDF «Mi presupuesto»: la tabla del proyecto con las columnas que la persona ve y en su orden (las del presupuesto, las de costos y las propias).

No es un formulario oficial (el B-1 y el B-2 no cambian): es la versión imprimible de la pantalla. No calcula nada: escribe lo que la aplicación ya
calculó, así las cifras son las de la tabla. Si las columnas no caben a lo ancho, la tabla sigue en otra sección que repite N° y Descripción.
No aplica los filtros ni el orden de filas de la pantalla (son de quien mira, no del proyecto)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Optional, Union

from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import CondPageBreak, Paragraph, Spacer, Table, TableStyle

from ..services.vista_columnas import ANALISIS, CAMPO_DE_OBRA, OBRA, TITULOS_OBRA, TITULOS_ANALISIS, CLAVE_DE_COSTO, COSTOS_PARCIALES, PREFIJO_PROPIA, TITULOS_COSTOS, vista_de_salida
from .diseno import DisenoDef
from .moneda_doc import nombre_moneda, nota_cambio
from .papel import tamano_pagina
from .pdf import Tema, _ajustar, _cant, _esc, _estilos, _generar, _num, _p, contexto_texto

# rótulo y ancho natural (pt) de las columnas del presupuesto; las de costos usan ANCHO_COSTO
_FIJAS = {"n": ("Ítem", 30), "descripcion": ("Descripción", 180), "unidad": ("Unidad", 40), "cantidad": ("Cantidad", 52),
          "precio": ("Precio unitario", 62), "total": ("Total", 68)}
ANCHO_COSTO = 64
_REPETIDAS = ("n", "descripcion")  # las que se repiten en cada sección
_PX_A_PT = 0.75


def _titulo(i: str, propias: dict) -> str:
    if i in _FIJAS:
        return _FIJAS[i][0]
    return TITULOS_COSTOS.get(i) or TITULOS_ANALISIS.get(i) or TITULOS_OBRA.get(i) or propias[i]["titulo"]


def _ancho(e: dict, propias: dict) -> float:
    i = e["id"]
    if i in propias:
        return max(54.0, min(220.0, propias[i].get("config", {}).get("ancho", 130) * _PX_A_PT * 0.75))
    if e.get("ancho"):
        return max(30.0, e["ancho"] * _PX_A_PT)
    return float(_FIJAS[i][1]) if i in _FIJAS else float(ANCHO_COSTO)


def _es_numerica(i: str, propias: dict) -> bool:
    if i in propias:
        return propias[i]["tipo"] in ("numero", "moneda", "porcentaje", "formula")
    return i not in ("descripcion", "unidad", "estado_apu")


def _decimales(c: dict) -> int:
    return c.get("config", {}).get("decimales", 2)


def _valor_propio(c: dict, v: Any) -> str:
    """El valor de una columna propia como se ve en la tabla."""
    if v is None or v == "":
        return ""
    if isinstance(v, dict):
        return v.get("error") or v.get("texto") or ""
    if isinstance(v, bool):
        return "Sí" if v else ("No" if c["tipo"] == "formula" else "")
    tipo = c["tipo"]
    if tipo in ("numero", "moneda", "porcentaje", "formula"):
        sufijo = " %" if tipo == "porcentaje" or (tipo == "formula" and c.get("config", {}).get("formato") == "porcentaje") else ""
        if not sufijo and c.get("config", {}).get("unidad"):
            sufijo = " " + c["config"]["unidad"]
        return _num(v, _decimales(c)) + sufijo
    if tipo == "fecha":
        return date.fromisoformat(v).strftime("%d/%m/%Y")
    return str(v)


def _celda(i: str, it: dict, propias: dict) -> str:
    if i == "n":
        return str(it.get("etiqueta", it["numero"]))
    if i == "descripcion":
        return it["descripcion"]
    if i == "unidad":
        return it["unidad"]
    if i == "cantidad":
        return _cant(it.get("cantidad"), it.get("cantidad_texto", ""))
    if i == "precio":
        return _num(it.get("precio_unitario"))
    if i == "total":
        return _num(it.get("total"))
    if i in CLAVE_DE_COSTO:  # sin dato queda vacía: nunca un cero inventado
        v = (it.get("costos_parciales" if i in COSTOS_PARCIALES else "costos_unitarios") or {}).get(CLAVE_DE_COSTO[i])
        return "" if v is None else _num(v)
    if i in OBRA:
        v = it.get(CAMPO_DE_OBRA[i])
        return "" if v is None else v if i == "estado_apu" else _num(v)
    if i in ANALISIS:
        v = (it.get("analisis") or {}).get(i)
        return "" if v is None else v if i == "abc" else _num(v) + " %"
    c = propias[i]
    origen = "calculados" if c["tipo"] == "formula" else "extras"
    return _valor_propio(c, (it.get(origen) or {}).get(c["clave"]))


def _total_de(i: str, totales: dict, propias: dict) -> str:
    """El total de una columna en una fila de módulo o en la del proyecto. `totales`: {total, costos, extras} que trae la aplicación."""
    if i == "total":
        return _num(totales.get("total"))
    if i in COSTOS_PARCIALES:
        v = (totales.get("costos") or {}).get(CLAVE_DE_COSTO[i])
        return "" if v is None else _num(v)
    if i == "parcial_horas_hombre":
        v = totales.get("horas_hombre")
        return "" if v is None else _num(v)
    if i == "inc_proyecto":
        v = totales.get("incidencia")
        return "" if v is None else _num(v) + " %"
    c = propias.get(i)
    if c is None or c.get("config", {}).get("total", "ninguno") == "ninguno":
        return ""
    modo, v = c["config"]["total"], (totales.get("extras") or {}).get(c["clave"])
    if modo == "contar" and isinstance(v, str):
        return f"Cant. {v}"
    texto = _valor_propio(c, v)
    return {"minimo": "Mín. ", "maximo": "Máx. "}.get(modo, "") + texto if texto else ""


def _lleva_total(i: str, propias: dict) -> bool:
    if i in ("total", "inc_proyecto", "parcial_horas_hombre") or i in COSTOS_PARCIALES:
        return True
    return i in propias and propias[i].get("config", {}).get("total", "ninguno") != "ninguno"


def _secciones(columnas: list[dict], propias: dict, disponible: float) -> list[list[dict]]:
    """Reparte las columnas en secciones que quepan a lo ancho (admitiendo encogerlas hasta un 80 %); cada una repite N° y Descripción."""
    limite = disponible / 0.8
    fijas = [e for e in columnas if e["id"] in _REPETIDAS]
    resto = [e for e in columnas if e["id"] not in _REPETIDAS]
    base = sum(_ancho(e, propias) for e in fijas)
    if sum(_ancho(e, propias) for e in columnas) <= limite:
        return [columnas]
    grupos: list[list[dict]] = [[]]
    usado = base
    for e in resto:
        w = _ancho(e, propias)
        if grupos[-1] and usado + w > limite:
            grupos.append([])
            usado = base
        grupos[-1].append(e)
        usado += w
    # en cada sección las repetidas van primero, para saber de qué ítem es cada fila
    return [fijas + g for g in grupos]


def exportar_tabla_pdf(proyecto: dict, papel: str = "carta", orientacion: str = "horizontal",
                       diseno: Union[DisenoDef, dict, None] = None, empresa: Optional[dict] = None) -> bytes:
    pag = tamano_pagina(papel, orientacion)
    t = Tema.de(diseno)
    est = _estilos(t)
    ctx = contexto_texto(empresa, proyecto, "tabla")
    propias = {PREFIJO_PROPIA + c["clave"]: c for c in proyecto.get("columnas", [])}
    visibles = [e for e in vista_de_salida(proyecto) if e["visible"] and propias.get(e["id"], {}).get("config", {}).get("exportar", True) is not False]
    ocultar_modulos = bool(proyecto.get("numeracion", {}).get("ocultar_modulos")) and len(proyecto["modulos"]) == 1

    def historia_de(ancho: float) -> list:
        secciones = _secciones(visibles, propias, ancho)
        historia: list = [
            _p("PRESUPUESTO", est["titulo"]),
            _p(f"(En {nombre_moneda(proyecto)})", est["titulo"]),
            Spacer(1, 4),
            Paragraph(f"<b>Proyecto:</b> {_esc(proyecto['nombre'], t.normal)}", est["celda"]),
            Spacer(1, 6),
        ]
        for n, seccion in enumerate(secciones, start=1):
            naturales = [_ancho(e, propias) for e in seccion]
            suma = sum(naturales)
            # Pocas columnas: no se estiran más de lo razonable; muchas: se encogen, y la letra con ellas
            factor = min(ancho / suma, 1.35)
            anchos = _ajustar(naturales, suma * factor)
            letra = t.d.tamano * (1 if factor >= 1 else max(0.8, factor))
            chico = {k: ParagraphStyle(f"{k}_{n}", parent=v, fontSize=letra, leading=letra * 1.2) for k, v in est.items() if k != "titulo"}
            ids = [e["id"] for e in seccion]
            if n > 1:
                historia += [Spacer(1, 10), CondPageBreak(90)]
            if len(secciones) > 1:
                historia += [_p(f"Columnas: sección {n} de {len(secciones)}", est["nota"]), Spacer(1, 3)]

            filas: list[list] = [[_p(_titulo(i, propias), chico["cab"]) for i in ids]]
            estilo = [
                ("GRID", (0, 0), (-1, -1), t.g, t.lineas), ("BACKGROUND", (0, 0), (-1, 0), t.cabecera),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
            ]

            def fila_total(rotulo: str, totales: dict, color) -> None:
                celdas = [_p(_total_de(i, totales, propias), chico["negrita_d"]) for i in ids]
                k = ids.index("descripcion")
                celdas[k] = _p(rotulo, chico["negrita"])
                filas.append(celdas)
                estilo.append(("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1), color))

            for m in proyecto["modulos"]:
                if not m["items"]:
                    continue
                if not ocultar_modulos:
                    filas.append([_p(f"{m['codigo']}  {m['nombre']}", chico["modulo"])] + [""] * (len(ids) - 1))
                    r = len(filas) - 1
                    estilo += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), t.modulo)]
                for k, it in enumerate(m["items"]):
                    fila = []
                    for i in ids:
                        clave = "celda" if i == "descripcion" else "celda_c" if i in ("n", "unidad") else "celda_d" if _es_numerica(i, propias) else "celda"
                        fila.append(_p(_celda(i, it, propias), chico[clave]))
                    filas.append(fila)
                    if t.d.filas_alternas and k % 2 == 1:
                        estilo.append(("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1), t.alterna))
                if not ocultar_modulos and any(_lleva_total(i, propias) for i in ids):
                    fila_total(f"Subtotal {m['codigo']}", {"total": m.get("total"), "costos": m.get("totales_costos"), "extras": m.get("totales_extras"), "incidencia": m.get("incidencia"), "horas_hombre": m.get("horas_hombre")}, t.cabecera_suave)
            if any(_lleva_total(i, propias) for i in ids):
                fila_total("TOTAL GENERAL", {"total": proyecto.get("total"), "horas_hombre": proyecto.get("horas_hombre"), "costos": proyecto.get("totales_costos"), "extras": proyecto.get("totales_extras"),
                                             "incidencia": "100" if proyecto.get("total") and Decimal(proyecto["total"]) > 0 else None}, t.cabecera)
            tabla = Table(filas, colWidths=anchos, repeatRows=1)
            tabla.setStyle(TableStyle(estilo))
            historia.append(tabla)

        notas = ["Hoja de trabajo: no es el Formulario B-1. Las columnas propias no forman parte de ningún precio."]
        if any(e["id"] in CLAVE_DE_COSTO for e in visibles):
            notas.append("Una celda de costos vacía significa que el ítem no tiene ese dato; los totales de costos suman solo los ítems que lo tienen.")
        sin_precio = sum(1 for m in proyecto["modulos"] for it in m["items"] if it.get("precio_unitario") is None)
        for texto in notas:
            historia += [Spacer(1, 4), _p(texto, est["nota"])]
        if nota_cambio(proyecto):
            historia += [Spacer(1, 4), _p(nota_cambio(proyecto), est["nota"])]
        if sin_precio:
            historia += [Spacer(1, 4), _p(f"Atención: {sin_precio} ítem(s) todavía no tienen precio unitario; el total es parcial.", est["aviso"])]
        return historia

    return _generar(f"Presupuesto – {proyecto['nombre']}", pag, t, ctx, empresa, historia_de)
