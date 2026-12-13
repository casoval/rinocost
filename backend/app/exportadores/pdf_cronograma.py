"""PDF del cronograma con el aspecto de MS Project: tabla de tareas a la izquierda y diagrama de Gantt a la derecha.

- Hoja horizontal; el título, el plazo y la ruta crítica van arriba; las columnas se repiten en cada página.
- Tareas azules; ruta crítica (holgura cero) en rojo; resumen de módulo en gris oscuro; hito «Fin de obra» en rombo rojo.
- Flechas de dependencia fin-inicio (solo las que «empujan» el inicio de cada tarea, igual que la ruta crítica).
- Escala por semanas con número de día; si la obra es larga (más de ~8 semanas), meses arriba y semanas abajo.
- Los días no laborables (domingos, sábados si no se trabajan, feriados) se sombrean.
- Duración en días hábiles; Comienzo y Fin son el N° de día calendario desde el inicio de obra (día 1).

Recibe diccionarios (la salida JSON del cronograma), no objetos de base de datos.
"""
from __future__ import annotations

import io
import math
from datetime import date, timedelta
from typing import Iterable, Optional, Union

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape, legal, letter, portrait
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

from .diseno import DisenoDef, contexto_texto
from .pdf import Tema, _cargar_logo, _dibujar_fondo, _dibujar_zonas, _fuentes, _limpio, _mezclar_color, MM

AZUL_TITULO = colors.HexColor("#1F3864")
ROJO = colors.HexColor("#C00000")
ROJO_RELLENO = colors.HexColor("#F4B6B6")
AZUL_BARRA = colors.HexColor("#2E75B6")
AZUL_RELLENO = colors.HexColor("#BDD7EE")
ESPERA_RELLENO = colors.HexColor("#FBE3E1")
ESPERA_BORDE = colors.HexColor("#D98B86")
ESPERA_TEXTO = colors.HexColor("#A33A33")
AZUL_BORDE = colors.HexColor("#5B87BF")
CAB_FONDO = colors.HexColor("#DCE6F2")
BANDA = colors.HexColor("#F2F6FB")
GRIS_TEXTO = colors.HexColor("#595959")
GRIS_RESUMEN = colors.HexColor("#595959")
GRIS_DEP = colors.HexColor("#8C8C8C")
GRIS_GRILLA = colors.HexColor("#E3E8EF")
GRIS_NOLAB = colors.HexColor("#EEF0F3")

PAG = landscape(letter)  # 792 × 612 (valor por defecto; cada PDF usa el papel que se pida)
# Papeles que se pueden elegir (siempre apaisados): el cronograma largo cabe mejor en un papel más grande o repartido en varias hojas.
PAPELES = {"carta": letter, "oficio": legal, "a4": A4, "a3": A3, "tabloide": (792, 1224)}  # 11 × 17 pulg.
ESCALAS = ("auto", "una_hoja", "meses", "semanas", "dias")
ORIENTACIONES = ("auto", "horizontal", "vertical")
DPX_MIN_VERTICAL = 2.2  # una hoja vertical con el Gantt comprimido por debajo de esto ya no se lee: «auto» prefiere horizontal
DPX_MIN_UNA_HOJA = 3.0  # por debajo de ~3 pt por día el Gantt de una sola hoja ya no se lee: «auto» lo reparte en varias hojas
ZOOM_MAX = 2.2  # lo máximo que «todo en una hoja» reduce el contenido para que entre (texto al ~45 %); más allá ya no se lee y se reparte en hojas
ZOOM_ESCALAS = 1.35  # en «por semanas» y «por días» se reduce hasta ~74 % para que todas las filas entren en el ALTO de una hoja (no quedan hojas con 2 filas); más allá se reparten en hojas de alto
ZOOM_AUTO = 1.25  # en «automática» solo se usa una hoja si hace falta reducir como mucho a ~80 % (si no, varias hojas)
DPX_SEMANAS = 10.0  # pt por día con la escala por semanas (cada semana ≈ 70 pt: se rotula «Sem n · dd/mm»); si no cabe, sigue en más hojas
DPX_MESES = 3.0  # pt por día con la escala por meses (≈ 90 pt por mes: una obra de un año cabe en ~3 hojas); cada mes lleva su nombre
DPX_DIAS = 24.0  # pt por día con la escala por días (cada día numerado y con su cuadrícula); si no cabe, sigue en más hojas
M = 28
ANCHO = PAG[0] - 2 * M
ALTO_FILA = 12.6
ALTO_CAB = 26
COLS = [("Id", 22), ("Nombre de tarea", 205), ("Duración", 41), ("Comienzo", 42), ("Fin", 36), ("Predecesoras", 54)]
ANCHO_TABLA = sum(w for _, w in COLS)
ANCHO_GANTT = ANCHO - ANCHO_TABLA
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
ALTO_PIE = 46
ALTO_TITULO_P1 = 96
ALTO_TITULO_PN = 34


def _dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _a_fecha(v) -> Optional[date]:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


def _dias(n: int) -> str:
    return f"{n} {'día' if n == 1 else 'días'}"


def _recortar(texto: str, fuente: str, tam: float, ancho: float) -> str:
    texto = _limpio(texto)
    if stringWidth(texto, fuente, tam) <= ancho:
        return texto
    while texto and stringWidth(texto + "…", fuente, tam) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def _envolver(texto: str, fuente: str, tam: float, ancho: float) -> list[str]:
    """Parte un texto en renglones que quepan en `ancho`."""
    out, actual = [], ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if actual and stringWidth(prueba, fuente, tam) > ancho:
            out.append(actual); actual = palabra
        else:
            actual = prueba
    return out + ([actual] if actual else [])


class _Fila:
    __slots__ = ("id", "tipo", "nombre", "dur", "ini", "fin", "preds", "critica", "item_id", "sangria", "etiqueta", "espera_fin", "fin_trabajo", "dur_trabajo")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


def _armar_filas(crono: dict) -> tuple[list[_Fila], int]:
    """(filas con su Id y predecesoras ya traducidas a Id, total de días calendario)."""
    inicio = _a_fecha(crono["fecha_inicio"])
    dia = lambda d: (_a_fecha(d) - inicio).days + 1  # noqa: E731
    filas: list[_Fila] = []
    fila_de_item: dict[int, _Fila] = {}
    siguiente = 1
    for m in crono["modulos"]:
        acts = [a for a in crono["actividades"] if a["modulo_id"] == m["id"]]
        if not acts:
            continue
        filas.append(_Fila(id=siguiente, tipo="modulo", nombre=f"{m['codigo']} - {m['nombre']}".strip(" -"),
                           dur=m.get("dias_habiles") or max(a["duracion_dias"] for a in acts),
                           ini=dia(m["inicio"]), fin=dia(m["fin"]), preds=[], critica=False, item_id=None, sangria=0))
        siguiente += 1
        for a in acts:
            f = _Fila(id=siguiente, tipo="tarea", nombre=f"{a.get('etiqueta') or a['numero']}. {a['nombre']}", dur=a.get("duracion_total") or a["duracion_dias"],
                      dur_trabajo=a["duracion_dias"], fin_trabajo=dia(a["fin"]),
                      ini=dia(a["inicio"]), fin=dia(a.get("fin_total") or a["fin"]), preds=list(a.get("predecesoras") or []),
                      critica=bool(a["critica"]), item_id=a["item_id"], sangria=1,
                      etiqueta=f"F{a['frente']}" if (crono.get("frentes") or 0) > 1 and a.get("frente") else "",
                      espera_fin=dia(a["espera_fin"]) if a.get("espera_fin") else None)
            fila_de_item[a["item_id"]] = f
            filas.append(f)
            siguiente += 1
    total = (_a_fecha(crono["fecha_fin"]) - inicio).days + 1 if crono.get("fecha_fin") else 1
    ultimas = [f for f in fila_de_item.values() if f.fin == total or f.espera_fin == total]
    filas.append(_Fila(id=siguiente, tipo="hito", nombre="FIN DE OBRA", dur=0, ini=total, fin=total,
                       preds=[f.item_id for f in ultimas], critica=True, item_id=None, sangria=0))
    for f in filas:  # ids de ítem -> Id de fila
        f.preds = [fila_de_item[i].id for i in f.preds if i in fila_de_item]
    return filas, total


def _no_laborables(inicio: date, total: int, sabados: bool, feriados: set[date], dias_laborales: Optional[Iterable[int]] = None) -> set[int]:
    semana = set(dias_laborales) if dias_laborales is not None else set(range(6 if sabados else 5))
    out = set()
    for i in range(total):
        d = inicio + timedelta(days=i)
        if d.weekday() not in semana or d in feriados:
            out.add(i + 1)
    return out


def _ruta_critica(crono: dict, flecha: str, ancho: float, fuente: str, tam: float) -> str:
    crit = sorted((a for a in crono["actividades"] if a["critica"]), key=lambda a: (a["inicio"], a["numero"]))
    if not crit:
        return ""
    nombres = []
    for a in crit:
        n = a["nombre"].split("(")[0].strip().lower()
        nombres.append(n if len(n) <= 26 else n[:25].rstrip() + "…")
    for k in range(len(nombres), 0, -1):
        texto = "Ruta crítica: " + f" {flecha} ".join(nombres[:k]) + (f" {flecha} …" if k < len(nombres) else "")
        if stringWidth(_limpio(texto), fuente, tam) <= ancho:
            return texto
    return _recortar("Ruta crítica: " + nombres[0], fuente, tam, ancho)


def _tramos(total: int, cap_primera: int, cap_resto: int) -> list[tuple[int, int]]:
    """Reparte los días 1..total en hojas sucesivas, lo más parejas posible. La primera hoja lleva la tabla completa (cabe menos
    Gantt) y las siguientes solo Id y nombre (cabe más). Devuelve [(día inicial, día final)]."""
    cap_primera, cap_resto = max(cap_primera, 1), max(cap_resto, 1)
    if total <= cap_primera:
        return [(1, max(total, 1))]
    n = 1 + math.ceil((total - cap_primera) / cap_resto)
    primera = min(cap_primera, math.ceil(total / n))
    resto = total - primera
    largo = math.ceil(resto / (n - 1))
    out, d = [(1, primera)], primera + 1
    while d <= total:
        out.append((d, min(total, d + largo - 1)))
        d += largo
    return out


def _segmentos_mes(inicio: date, total: int, sin_fecha: bool) -> list[tuple[int, int, str, str, Optional[int]]]:
    """Los meses del plazo como (día inicial, día final, rótulo corto, rótulo largo, año). Con fecha de inicio son meses reales;
    sin ella, bloques de 30 días («Mes 1», «Mes 2»…)."""
    out, d = [], 1
    while d <= total:
        if sin_fecha:
            n = (d - 1) // 30 + 1
            out.append((d, min(total, d + 29), f"M{n}", f"Mes {n}", None))
            d += 30
            continue
        f = inicio + timedelta(days=d - 1)
        sig = date(f.year + (f.month == 12), f.month % 12 + 1, 1)
        fin = min(total, (sig - inicio).days)
        out.append((d, fin, MESES[f.month - 1], f"{MESES[f.month - 1]} {f.year}", f.year))
        d = fin + 1
    return out


def _tramos_llenas(total: int, cap_primera: int, cap_resto: int) -> list[tuple[int, int]]:
    """Reparte los días llenando las PRIMERAS hojas con todo lo que cabe (la primera lleva la tabla, así que cabe menos Gantt); lo que
    sobra va a la última, aunque quede con espacio en blanco. Devuelve [(día inicial, día final)]."""
    cap_primera, cap_resto = max(cap_primera, 1), max(cap_resto, 1)
    tramos, d = [], 1
    cap = cap_primera
    while d <= total:
        fin = min(total, d + cap - 1)
        tramos.append((d, fin))
        d, cap = fin + 1, cap_resto
    return tramos or [(1, 1)]


def _disenar(papel: str, orientacion: str, escala: str, total: int, n_filas: int, repetir_nombres: bool = True, extra_top: float = 0) -> dict:
    """Decide cómo se reparte el cronograma en hojas: papel, orientación, escala y cuántas hojas salen. Lo usan el PDF y la vista
    previa, así lo que se anuncia es lo que se imprime. Con orientación «auto» se elige la que use MENOS hojas; en un empate,
    horizontal (el Gantt se lee mejor); y la vertical solo si el Gantt no queda demasiado comprimido."""
    base = PAPELES.get(papel, letter)
    total = max(total, 1)
    modo_pedido = escala if escala in ESCALAS else "auto"

    def con(vertical: bool) -> dict:
        real = portrait(base) if vertical else landscape(base)
        pie = ALTO_PIE + (14 if vertical else 0)  # en vertical la leyenda ocupa dos renglones
        compacta = (COLS[0][1] + COLS[1][1]) if repetir_nombres else 0  # en las hojas de continuación solo se repiten Id y nombre

        def zoom_una_hoja() -> float:
            """Cuánto hay que reducir el contenido para que TODAS las filas entren en una sola hoja (1 = nada)."""
            necesita = n_filas * ALTO_FILA + 2 * M + extra_top + pie + ALTO_TITULO_P1 + ALTO_CAB  # extra_top: el logo del encabezado
            return min(max(1.0, necesita * 1.005 / real[1]), ZOOM_MAX)  # +0,5 %: que un redondeo no deje la última fila fuera

        modo = modo_pedido
        if modo == "auto":
            cabe_ancho = (real[0] - 2 * M - ANCHO_TABLA) / total >= DPX_MIN_UNA_HOJA
            modo = "una_hoja" if cabe_ancho and zoom_una_hoja() <= ZOOM_AUTO else "semanas"
        if modo == "una_hoja":
            zoom = zoom_una_hoja()
        else:  # por semanas / por días: lo justo para que las filas entren en el alto de una hoja (el ancho se reparte en columnas de hojas)
            zoom = min(zoom_una_hoja(), ZOOM_ESCALAS)
        # Se diseña en una hoja «virtual» más grande y luego se reduce todo por igual: texto, barras y tabla quedan proporcionales.
        pag = (real[0] * zoom, real[1] * zoom)
        ancho = pag[0] - 2 * M
        ancho_gantt = ancho - ANCHO_TABLA
        if modo == "una_hoja":
            dpx = ancho_gantt / total
            tramos = [(1, total)]
        else:
            dpx = {"dias": DPX_DIAS, "meses": DPX_MESES}.get(modo, DPX_SEMANAS)
            tramos = _tramos_llenas(total, int(ancho_gantt // dpx), int((ancho - compacta) // dpx))
        disp1 = pag[1] - 2 * M - extra_top - pie - ALTO_TITULO_P1 - ALTO_CAB
        dispn = pag[1] - 2 * M - extra_top - pie - ALTO_TITULO_PN - ALTO_CAB
        cap1, capn = max(int(disp1 // ALTO_FILA), 1), max(int(dispn // ALTO_FILA), 1)
        n_pag = 1 if n_filas <= cap1 else 1 + math.ceil((n_filas - cap1) / capn)
        return {"pag": pag, "pag_real": real, "zoom": zoom, "ancho_gantt": ancho_gantt, "vertical": vertical, "modo": modo, "dpx": dpx, "tramos": tramos, "pie": pie,
                "cap1": cap1, "capn": capn, "n_pag": n_pag, "hojas": n_pag * len(tramos)}

    horizontal, vertical = con(False), con(True)
    if orientacion == "horizontal":
        return horizontal
    if orientacion == "vertical":
        return vertical
    if vertical["hojas"] < horizontal["hojas"] and (vertical["modo"] != "una_hoja" or vertical["dpx"] >= DPX_MIN_VERTICAL):
        return vertical
    if vertical["hojas"] == horizontal["hojas"] and vertical["modo"] == horizontal["modo"] == "una_hoja" and vertical["dpx"] >= DPX_MIN_VERTICAL:
        calidad = lambda d: min(1 / d["zoom"], d["dpx"] / DPX_MIN_UNA_HOJA)  # noqa: E731 — tamaño del texto y legibilidad del Gantt
        if calidad(vertical) > calidad(horizontal) * 1.05:
            return vertical
    return horizontal


class _Paleta:
    """Los colores del cronograma. Sin diseño son los de siempre; con diseño salen de él (el rojo de la ruta crítica no cambia)."""

    def __init__(self, tema: Optional[Tema]):
        if tema is None:
            self.titulo, self.barra, self.relleno, self.borde, self.cab, self.banda = AZUL_TITULO, AZUL_BARRA, AZUL_RELLENO, AZUL_BORDE, CAB_FONDO, BANDA
            self.gris, self.resumen, self.dep, self.grilla, self.nolab = GRIS_TEXTO, GRIS_RESUMEN, GRIS_DEP, GRIS_GRILLA, GRIS_NOLAB
            self.sub, self.negro, self.fondo = colors.HexColor("#A9BEDB"), colors.black, colors.white
            return
        d, blanco, mezcla = tema.d, colors.white, _mezclar_color
        barra = colors.HexColor(d.color_barra)
        self.titulo, self.barra, self.cab, self.negro = tema.principal, barra, tema.cabecera, tema.texto
        self.relleno = mezcla(barra, blanco, 0.7)
        self.borde = mezcla(tema.principal, blanco, 0.2)
        self.banda = tema.alterna if d.filas_alternas else tema.cabecera_suave
        self.gris = self.resumen = mezcla(tema.texto, blanco, 0.35)
        self.dep = mezcla(tema.texto, blanco, 0.55)
        self.grilla = mezcla(tema.lineas, blanco, 0.8)
        self.nolab = mezcla(tema.lineas, blanco, 0.88)
        self.sub = mezcla(tema.lineas, tema.cabecera, 0.35)
        self.fondo = colors.HexColor(d.color_fondo_pagina)


def _paleta(tema: Optional[Tema]) -> _Paleta:
    return _Paleta(tema)


def extra_superior(diseno: Optional[DisenoDef], hay_logo: bool) -> float:
    """Puntos que el logo del encabezado quita al alto útil de cada hoja del cronograma (0 si no lleva logo)."""
    if diseno is None or not hay_logo or diseno.logo == "ninguno" or not diseno.encabezado.mostrar:
        return 0.0
    return max(0.0, diseno.logo_alto_mm * MM - 8)


def plan_cronograma_pdf(crono: dict, papel: str = "carta", orientacion: str = "horizontal", escala: str = "auto", repetir_nombres: bool = True,
                        extra_top: float = 0) -> dict:
    """Cuántas hojas saldrán y cómo (sin generar el PDF). Sirve para mostrar el efecto de cada opción antes de imprimir."""
    filas, total = _armar_filas(crono)
    d = _disenar(papel, orientacion, escala, total, len(filas), repetir_nombres, extra_top)
    columnas, filas_hojas = len(d["tramos"]), d["n_pag"]
    return {
        "hojas": d["hojas"], "columnas": columnas, "filas": filas_hojas, "orientacion": "vertical" if d["vertical"] else "horizontal",
        "escala": d["modo"], "papel": papel if papel in PAPELES else "carta", "dias_totales": total, "filas_tabla": len(filas),
        "dias_por_hoja": max(t[1] - t[0] + 1 for t in d["tramos"]), "puntos_por_dia": round(d["dpx"], 2),
        "filas_por_hoja": d["cap1"], "texto_pct": round(100 / d["zoom"]),
        "gantt_ocupa_pct": min(100, round(100 * total * d["dpx"] / d["ancho_gantt"])) if d["ancho_gantt"] > 0 else 100,
    }


def exportar_cronograma_pdf(
    proyecto: dict, crono: dict, empresa: Optional[str] = None, trabaja_sabados: bool = False,
    feriados: Optional[list] = None, tipo_plazo: Optional[str] = None, dias_laborales: Optional[Iterable[int]] = None,
    papel: str = "carta", escala: str = "auto", orientacion: str = "horizontal", repetir_nombres: bool = True,
    diseno: Union[DisenoDef, dict, None] = None, datos_empresa: Optional[dict] = None,
) -> bytes:
    """`papel`: carta | oficio | a4 | a3 | tabloide (apaisado). `escala`: una_hoja (todo el plazo en el ancho de la hoja, se
    comprime), semanas o dias (cada día/semana con un ancho fijo y legible; si no cabe, el Gantt sigue en las hojas siguientes) o
    auto (una hoja si se lee bien; si no, por semanas).

    `diseno` (el de Configuración → Diseño de formularios) pinta el cronograma con su letra, sus colores (bandas, barras, filas
    alternas), fondo, marca de agua, encabezado, pie y logo; `datos_empresa` son los datos de Configuración (con el logo en bytes) para
    las variables de los textos. Sin `diseno` sale el formato de siempre."""
    tema = Tema.de(diseno) if diseno is not None else None
    if tema:
        normal, negrita, cursiva, unicode_ok = _fuentes(tema.d.letra)
    else:
        normal, negrita, cursiva, unicode_ok = _fuentes()
    P = _paleta(tema)
    L = lambda texto: _limpio(texto, normal)  # noqa: E731
    logo = _cargar_logo(datos_empresa) if tema else None
    espacio_logo = extra_superior(tema.d if tema else None, logo is not None)
    ctx = contexto_texto(datos_empresa if datos_empresa else ({"nombre": empresa} if empresa else None), proyecto, "cronograma") if tema else {}
    flecha = "→" if unicode_ok else ">"
    inicio = _a_fecha(crono["fecha_inicio"])
    sin_fecha = bool(crono.get("sin_fecha"))
    filas, total = _armar_filas(crono)
    tipo = tipo_plazo or crono.get("tipo_plazo") or "calendario"
    plazo_txt = (f"{crono['dias_habiles']} DÍAS HÁBILES" if tipo == "habiles" else f"{total} DÍAS CALENDARIO")
    if not crono.get("actividades"):
        plazo_txt = "SIN ACTIVIDADES PROGRAMABLES"
    nolab = _no_laborables(inicio, total, trabaja_sabados, {_a_fecha(f) for f in (feriados or [])}, dias_laborales)
    dis = _disenar(papel, orientacion if orientacion in ORIENTACIONES else "horizontal", escala, total, len(filas), repetir_nombres, espacio_logo)
    PAG = dis["pag"]
    ANCHO = PAG[0] - 2 * M
    ANCHO_GANTT = ANCHO - ANCHO_TABLA
    dpx, tramos = dis["dpx"], dis["tramos"]
    modo_meses = dis["modo"] == "meses"
    segmentos = _segmentos_mes(inicio, total, sin_fecha) if modo_meses else []
    modo_dias = dis["modo"] == "dias" or (dis["modo"] == "una_hoja" and dpx >= 6.0)  # «semanas» nunca numera cada día, aunque cada día mida más de 6 pt

    # ---- paginación ----
    paginas: list[list[_Fila]] = []
    actual: list[_Fila] = []
    disp = PAG[1] - 2 * M - espacio_logo - dis["pie"] - ALTO_TITULO_P1 - ALTO_CAB
    for f in filas:
        if (len(actual) + 1) * ALTO_FILA > disp:
            paginas.append(actual)
            actual, disp = [], PAG[1] - 2 * M - espacio_logo - dis["pie"] - ALTO_TITULO_PN - ALTO_CAB
        actual.append(f)
    paginas.append(actual)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=dis["pag_real"])
    c.setTitle(_limpio(f"Cronograma - {proyecto.get('nombre', '')}"))
    c.setAuthor("RinoCost")
    # Una «hoja» = un bloque de filas × un tramo de días. Las hojas de un mismo bloque de filas quedan seguidas, para pegarlas de lado.
    hojas = [(i, t) for i in range(len(paginas)) for t in range(len(tramos))]
    gx, d0, d1, cols, ancho_tabla, ancho_g = M + ANCHO_TABLA, 1, max(total, 1), COLS, ANCHO_TABLA, ANCHO_GANTT

    def x_dia(d: float) -> float:  # borde izquierdo del día d (1 = primer día de la hoja actual: d0)
        return gx + (d - d0) * dpx

    for n_pag, (i_fila, i_tr) in enumerate(hojas, 1):
        if dis["zoom"] != 1:
            c.scale(1 / dis["zoom"], 1 / dis["zoom"])  # «todo en una hoja»: se reduce todo por igual para que entre
        pag = paginas[i_fila]
        d0, d1 = tramos[i_tr]
        cols = COLS if i_tr == 0 else (COLS[:2] if repetir_nombres else [])
        ancho_tabla = sum(w for _, w in cols)
        gx, ancho_g = M + ancho_tabla, ANCHO - ancho_tabla
        if tema:
            _dibujar_fondo(c, PAG, tema, ctx, logo)
        y = PAG[1] - M - espacio_logo
        # ---- título ----
        if i_fila == 0 and i_tr == 0:
            c.setFillColor(P.titulo); c.setFont(negrita, 19)
            c.drawCentredString(PAG[0] / 2, y - 18, "CRONOGRAMA DE ACTIVIDADES")
            c.setFillColor(ROJO); c.setFont(negrita, 12.5)
            c.drawCentredString(PAG[0] / 2, y - 36, L(f"PLAZO DE EJECUCIÓN: {plazo_txt}"))
            extra = ""
            if crono.get("plazo_maximo"):
                u = "días hábiles" if tipo == "habiles" else "días calendario"
                extra = f"Plazo máximo fijado: {crono['plazo_maximo']} {u}"
            if (crono.get("frentes") or 0) > 1:
                extra = (extra + "   ·   " if extra else "") + f"{crono['frentes']} frentes · {crono.get('personal_total', 0)} personas"
            ruta = _ruta_critica(crono, flecha, ANCHO * 0.50, cursiva, 7.5)
            c.setFillColor(P.negro); c.setFont(negrita, 9.5)
            ancho_nombre = ANCHO - (stringWidth(L(ruta), cursiva, 7.5) if ruta else 0) - 14
            c.drawString(M, y - 56, _recortar("Proyecto: " + str(proyecto.get("nombre", "")), negrita, 9.5, ancho_nombre))
            if ruta:
                c.setFillColor(ROJO); c.setFont(cursiva, 7.5)
                c.drawRightString(M + ANCHO, y - 56, L(ruta))
            c.setFillColor(P.gris); c.setFont(normal, 8)
            linea2 = []
            if empresa:
                linea2.append(f"Contratista: {empresa}")
            if proyecto.get("entidad"):
                linea2.append(f"Entidad: {proyecto['entidad']}")
            if linea2:
                c.drawString(M, y - 68, _recortar("   ·   ".join(linea2), normal, 8, ANCHO * 0.62))
            fin_txt = _dmy(_a_fecha(crono["fecha_fin"])) if crono.get("fecha_fin") else "—"
            hab = "" if tipo != "habiles" else f"   ·   {crono.get('dias_habiles', 0)} días hábiles"  # en días calendario no se habla de hábiles
            fechas = (f"Duración: {total} días calendario{hab}" if sin_fecha else f"Inicio: {_dmy(inicio)}   ·   Fin: {fin_txt}")
            c.drawRightString(M + ANCHO, y - 68, L(fechas + (f"   ·   {extra}" if extra else "")))
            y -= ALTO_TITULO_P1 - 8
        else:
            c.setFillColor(P.titulo); c.setFont(negrita, 10)
            c.drawString(M, y - 12, "CRONOGRAMA DE ACTIVIDADES")
            c.setFillColor(P.gris); c.setFont(normal, 8)
            c.drawRightString(M + ANCHO, y - 12, _recortar(str(proyecto.get("nombre", "")), normal, 8, ANCHO * 0.7))
            # En la primera fila de hojas, las de la derecha dejan el mismo alto de título que la primera: así las filas y la escala
            # quedan a la misma altura en todas y, pegadas, forman una sola hoja continua.
            y -= (ALTO_TITULO_P1 - 8) if i_fila == 0 else ALTO_TITULO_PN

        # ---- cabecera de la tabla y de la escala ----
        top_cab = y
        base = top_cab - ALTO_CAB
        c.setFillColor(P.cab); c.setStrokeColor(P.borde); c.setLineWidth(0.8)
        c.rect(M, base, ANCHO, ALTO_CAB, stroke=0, fill=1)
        c.setFillColor(P.titulo); c.setFont(negrita, 7.5)
        x = M
        for i, (titulo, w) in enumerate(cols):
            if i == 1:
                c.drawString(x + 4, base + 9, titulo)
            else:
                c.drawCentredString(x + w / 2, base + 9, L(titulo))
            x += w
            c.setStrokeColor(P.sub); c.setLineWidth(0.4)
            c.line(x, base, x, top_cab)
        # escala
        c.setStrokeColor(P.sub); c.setLineWidth(0.4)
        c.line(gx, base + ALTO_CAB / 2, gx + ancho_g, base + ALTO_CAB / 2)
        semanas = math.ceil(total / 7)
        if modo_dias:
            for w in range((d0 - 1) // 7, math.ceil(d1 / 7)):
                x0, x1 = x_dia(max(w * 7 + 1, d0)), x_dia(min((w + 1) * 7, d1) + 1)
                c.setFillColor(P.titulo); c.setFont(negrita, 7.5)
                etq = f"Semana {w + 1}" if x1 - x0 > 34 else f"S{w + 1}"
                c.drawCentredString((x0 + x1) / 2, top_cab - 9.5, etq)
                c.setStrokeColor(P.borde); c.setLineWidth(0.6)
                c.line(x0, base, x0, top_cab)
            c.setFont(normal, 6.3)
            for d in range(d0, d1 + 1):
                c.setFillColor(P.gris)
                c.drawCentredString(x_dia(d) + dpx / 2, base + 3.5, str(d))
        elif modo_meses:
            # arriba el año (o «meses de 30 días» sin fecha) y abajo cada mes con su nombre; recortado a los días de esta hoja
            if sin_fecha:
                c.setFillColor(P.titulo); c.setFont(negrita, 7.2)
                c.drawCentredString(gx + ancho_g / 2, top_cab - 9.5, "Meses de 30 días")
            else:
                años: dict[int, list[int]] = {}
                for a_ini, a_fin, _, _, año in segmentos:
                    if a_fin >= d0 and a_ini <= d1 and año is not None:
                        rango = años.setdefault(año, [max(a_ini, d0), min(a_fin, d1)])
                        rango[0], rango[1] = min(rango[0], max(a_ini, d0)), max(rango[1], min(a_fin, d1))
                for año, (a0, a1) in años.items():
                    x0, x1 = x_dia(a0), x_dia(a1 + 1)
                    c.setFillColor(P.titulo); c.setFont(negrita, 7.2)
                    if x1 - x0 > 26:
                        c.drawCentredString((x0 + x1) / 2, top_cab - 9.5, str(año))
                    c.setStrokeColor(P.borde); c.setLineWidth(0.5)
                    c.line(x0, top_cab - ALTO_CAB / 2, x0, top_cab)
            for m_ini, m_fin, corto, largo, _ in segmentos:
                if m_fin < d0 or m_ini > d1:
                    continue
                x0, x1 = x_dia(max(m_ini, d0)), x_dia(min(m_fin, d1) + 1)
                etq = largo if (x1 - x0 > stringWidth(largo, negrita, 6.8) + 8 and not sin_fecha) or (sin_fecha and x1 - x0 > 40) else corto
                if x1 - x0 > stringWidth(etq, negrita, 6.8) + 3:
                    c.setFillColor(P.gris); c.setFont(negrita, 6.8)
                    c.drawCentredString((x0 + x1) / 2, base + 3.5, etq)
                c.setStrokeColor(P.borde); c.setLineWidth(0.5)
                c.line(x0, base, x0, base + ALTO_CAB / 2)
        else:
            # meses arriba (por fecha real) y semanas abajo; sin fecha de inicio, bloques de 4 semanas
            d = d0
            while sin_fecha and d <= d1:
                d_fin = min(d1, ((d - 1) // 28 + 1) * 28)
                x0, x1 = x_dia(d), x_dia(d_fin + 1)
                if x1 - x0 > 30:
                    c.setFillColor(P.titulo); c.setFont(negrita, 7.2)
                    sem = f"{(d - 1) // 7 + 1}-{(d_fin - 1) // 7 + 1}"
                    a_, b_ = (d - 1) // 7 + 1, (d_fin - 1) // 7 + 1
                    sem = str(a_) if a_ == b_ else f"{a_}-{b_}"  # «Semana 4», no «S4-4»
                    c.drawCentredString((x0 + x1) / 2, top_cab - 9.5, (f"Semana {sem}" if a_ == b_ else f"Semanas {sem}") if x1 - x0 > 60 else f"S{sem}")
                c.setStrokeColor(P.borde); c.setLineWidth(0.5)
                c.line(x0, top_cab - ALTO_CAB / 2, x0, top_cab)
                d = d_fin + 1
            d = d0
            while d <= d1 and not sin_fecha:
                f_ = inicio + timedelta(days=d - 1)
                sig_mes = date(f_.year + (f_.month == 12), f_.month % 12 + 1, 1)
                d_fin = min(d1, (sig_mes - inicio).days)
                x0, x1 = x_dia(d), x_dia(d_fin + 1)
                etq = f"{MESES[f_.month - 1]} {f_.year}" if x1 - x0 > 44 else (MESES[f_.month - 1] if x1 - x0 > 16 else "")
                c.setFillColor(P.titulo); c.setFont(negrita, 7.2)
                if etq:
                    c.drawCentredString((x0 + x1) / 2, top_cab - 9.5, etq)
                c.setStrokeColor(P.borde); c.setLineWidth(0.5)
                c.line(x0, top_cab - ALTO_CAB / 2, x0, top_cab)
                d = d_fin + 1
            paso = max(1, math.ceil(16 / (7 * dpx)))
            c.setFont(normal, 6.3)
            for w in range(((d0 - 1) // 7 // paso) * paso, math.ceil(d1 / 7), paso):
                ancho_sem = 7 * dpx
                if ancho_sem >= 60 and not sin_fecha:
                    etq = f"Sem {w + 1} · {(inicio + timedelta(days=w * 7)).strftime('%d/%m')}"  # semana y fecha en que empieza
                elif ancho_sem >= 80 and sin_fecha:
                    etq = f"Sem {w + 1} · días {w * 7 + 1}-{(w + 1) * 7}"  # sin fecha de inicio: los días de la semana
                elif ancho_sem >= 34:
                    etq = f"Sem {w + 1}"
                else:
                    etq = f"S{w + 1}"
                xw = x_dia(max(w * 7 + 1, d0))
                if w * 7 + 1 < d0:  # semana que empezó en la hoja anterior: solo se rotula si la etiqueta cabe en lo que queda de ella
                    if w != (d0 - 1) // 7:
                        continue
                    sobra = x_dia(min((w + 1) * 7, d1) + 1) - xw
                    if stringWidth(etq, normal, 6.3) + 3 > sobra:
                        etq = f"S{w + 1}"
                    if sobra < 16 or stringWidth(etq, normal, 6.3) + 3 > sobra:
                        continue
                if xw + 1.5 + stringWidth(etq, normal, 6.3) > gx + ancho_g:
                    break
                c.setFillColor(P.gris)
                c.drawString(xw + 1.5, base + 3.5, etq)
        # ---- cuerpo ----
        y0 = base
        alto_cuerpo = len(pag) * ALTO_FILA
        # sombreado de días no laborables y cuadrícula
        for d in range(d0, d1 + 1):
            if d in nolab:
                c.setFillColor(P.nolab)
                c.rect(x_dia(d), y0 - alto_cuerpo, dpx, alto_cuerpo, stroke=0, fill=1)
        c.setStrokeColor(P.grilla); c.setLineWidth(0.3)
        if modo_dias:
            for d in range(d0, d1 + 2):
                c.line(x_dia(d), y0, x_dia(d), y0 - alto_cuerpo)
        elif modo_meses:
            for m_ini, _, _, _, _ in segmentos:
                if d0 <= m_ini <= d1 + 1:
                    c.line(x_dia(m_ini), y0, x_dia(m_ini), y0 - alto_cuerpo)
            c.line(x_dia(d1 + 1), y0, x_dia(d1 + 1), y0 - alto_cuerpo)
        else:
            for w in range((d0 - 1) // 7, math.ceil(d1 / 7) + 1):
                if d0 <= w * 7 + 1 <= d1 + 1:  # nunca fuera del cuadro del Gantt
                    c.line(x_dia(w * 7 + 1), y0, x_dia(w * 7 + 1), y0 - alto_cuerpo)
        pos: dict[int, float] = {}  # Id de fila -> y del centro (solo las de esta página)
        for i, f in enumerate(pag):
            yt = y0 - i * ALTO_FILA
            yc = yt - ALTO_FILA / 2
            pos[f.id] = yc
            if i % 2 == 1:
                c.setFillColor(P.banda)
                c.rect(M, yt - ALTO_FILA, ancho_tabla, ALTO_FILA, stroke=0, fill=1)
            color = ROJO if (f.critica and f.tipo != "modulo") else P.negro
            c.setFillColor(color)
            fuente = negrita if f.tipo == "modulo" else normal
            c.setFont(fuente, 7)
            ty = yc - 2.4
            if not cols:  # hoja de continuación «para pegar»: solo Gantt, sin repetir Id ni nombres
                continue
            x = M
            c.setFillColor(P.gris if not f.critica else ROJO)
            c.drawCentredString(x + COLS[0][1] / 2, ty, str(f.id)); x += COLS[0][1]
            c.setFillColor(color)
            ancho_nombre = COLS[1][1] - 6 - 6 * (f.sangria or 0)
            if f.etiqueta:  # frente de trabajo, a la derecha de la celda
                c.setFont(negrita, 6.3); c.setFillColor(P.barra)
                c.drawRightString(x + COLS[1][1] - 3, ty, f.etiqueta)
                ancho_nombre -= stringWidth(f.etiqueta, negrita, 6.3) + 4
                c.setFont(fuente, 7); c.setFillColor(color)
            c.drawString(x + 3 + 6 * (f.sangria or 0), ty, _recortar(f.nombre, fuente, 7, ancho_nombre)); x += COLS[1][1]
            for texto, w in ((_dias(f.dur), COLS[2][1]), (f"Día {f.ini}", COLS[3][1]), (f"Día {f.fin}", COLS[4][1]),
                             (";".join(str(p) for p in f.preds), COLS[5][1]))[:len(cols) - 2]:
                c.drawCentredString(x + w / 2, ty, _recortar(texto, fuente, 7, w - 3)); x += w
        # marco y líneas de la tabla
        c.setStrokeColor(P.borde); c.setLineWidth(1)
        c.rect(M, y0 - alto_cuerpo, ANCHO, alto_cuerpo + ALTO_CAB, stroke=1, fill=0)
        c.setLineWidth(0.4); c.setStrokeColor(P.sub)
        x = M
        for _, w in cols:
            x += w
            c.line(x, y0 - alto_cuerpo, x, y0)
        c.setStrokeColor(P.borde); c.setLineWidth(1)
        c.line(gx, y0 - alto_cuerpo, gx, top_cab)
        c.line(M, base, M + ANCHO, base)

        # ---- barras (recortadas al cuadro del Gantt: en una hoja de continuación lo que cae fuera de sus días no se dibuja) ----
        c.saveState()
        recorte = c.beginPath(); recorte.rect(gx, y0 - alto_cuerpo, ancho_g, alto_cuerpo); c.clipPath(recorte, stroke=0, fill=0)
        alto_barra = ALTO_FILA - 4.4
        extremos: dict[int, tuple[float, float]] = {}  # Id -> (x inicio, x fin)
        salida: dict[int, float] = {}  # Id -> x desde donde sale la flecha (fin de la espera/curado si la tiene)
        for f in pag:
            yc = pos[f.id]
            fin_obra = f.fin_trabajo if (f.tipo == "tarea" and f.fin_trabajo) else f.fin  # la barra de trabajo termina antes que la espera
            x_i, x_f = x_dia(f.ini), x_dia(fin_obra + 1)
            extremos[f.id] = (x_i, x_f)
            salida[f.id] = x_f
            if f.tipo == "tarea" and f.espera_fin and f.espera_fin > fin_obra:  # espera obligatoria: curado/fraguado, rayada en rojo suave
                x_e = x_dia(f.espera_fin + 1)
                salida[f.id] = x_e
                ancho_e, alto_e, y_e = max(x_e - x_f, 1.2), alto_barra * 0.72, yc - alto_barra * 0.36
                c.saveState()
                clip = c.beginPath(); clip.rect(x_f, y_e, ancho_e, alto_e); c.clipPath(clip, stroke=0, fill=0)
                c.setFillColor(ESPERA_RELLENO); c.rect(x_f, y_e, ancho_e, alto_e, stroke=0, fill=1)
                c.setStrokeColor(ESPERA_BORDE); c.setLineWidth(0.5)
                k = -alto_e
                while k < ancho_e:  # rayado diagonal
                    c.line(x_f + k, y_e, x_f + k + alto_e, y_e + alto_e); k += 3.2
                c.restoreState()
                c.setStrokeColor(ESPERA_BORDE); c.setLineWidth(0.7)
                c.rect(x_f, y_e, ancho_e, alto_e, stroke=1, fill=0)
                txt_e = f"espera {f.espera_fin - fin_obra} d"
                if ancho_e > stringWidth(txt_e, negrita, 6) + 8:
                    c.setFillColor(P.fondo); c.rect((x_f + x_e) / 2 - stringWidth(txt_e, negrita, 6) / 2 - 2, yc - 3.4, stringWidth(txt_e, negrita, 6) + 4, 7, stroke=0, fill=1)
                    c.setFillColor(ESPERA_TEXTO); c.setFont(negrita, 6)
                    c.drawCentredString((x_f + x_e) / 2, yc - 2, txt_e)
            if f.tipo == "tarea":
                c.setFillColor(ROJO_RELLENO if f.critica else P.relleno)
                c.setStrokeColor(ROJO if f.critica else P.barra); c.setLineWidth(0.8)
                c.rect(x_i, yc - alto_barra / 2, max(x_f - x_i, 1.2), alto_barra, stroke=1, fill=1)
            elif f.tipo == "modulo":
                c.setFillColor(P.resumen)
                c.rect(x_i, yc + 1, max(x_f - x_i, 1.2), 3.6, stroke=0, fill=1)
                for xe, signo in ((x_i, 1), (x_f, -1)):  # puntas hacia abajo, como en Project
                    p = c.beginPath()
                    p.moveTo(xe, yc + 1); p.lineTo(xe + signo * 3.6, yc + 1); p.lineTo(xe, yc - 3.2); p.close()
                    c.drawPath(p, stroke=0, fill=1)
            else:  # hito
                cx = x_i + dpx / 2 if modo_dias else x_i
                extremos[f.id] = (cx - 4, cx + 4)
                c.setFillColor(ROJO); c.setStrokeColor(ROJO)
                p = c.beginPath()
                p.moveTo(cx - 4.4, yc); p.lineTo(cx, yc + 4.4); p.lineTo(cx + 4.4, yc); p.lineTo(cx, yc - 4.4); p.close()
                c.drawPath(p, stroke=0, fill=1)
        # ---- dependencias (fin-inicio) ----
        criticas = {g.id: g.critica for g in pag}
        enlaces = [(f, pid) for f in pag for pid in f.preds if pid in pos]  # si el predecesor está en otra página, no se dibuja
        enlaces.sort(key=lambda e: bool(criticas[e[1]] and e[0].critica))  # las rojas al final, para que queden encima
        for f, pid in enlaces:
            if True:
                xp = salida.get(pid, extremos[pid][1])
                xs = extremos[f.id][0]
                yp, ys = pos[pid], pos[f.id]
                roja = criticas[pid] and f.critica
                c.setStrokeColor(ROJO if roja else P.dep); c.setFillColor(ROJO if roja else P.dep)
                c.setLineWidth(0.7)
                xm = xp + min(3.0, max(xs - xp, 0) / 2)
                p = c.beginPath()
                p.moveTo(xp, yp); p.lineTo(xm, yp); p.lineTo(xm, ys); p.lineTo(max(xs - 2.6, xm), ys)
                c.drawPath(p, stroke=1, fill=0)
                fl = c.beginPath()
                fl.moveTo(xs, ys); fl.lineTo(xs - 3.2, ys + 1.8); fl.lineTo(xs - 3.2, ys - 1.8); fl.close()
                c.drawPath(fl, stroke=0, fill=1)
        # ---- etiquetas de duración (después, para que queden por encima de las flechas) ----
        c.setFont(normal, 6.4)
        for f in pag:
            if f.tipo == "modulo":
                continue
            yc = pos[f.id]
            x_i, x_f = extremos[f.id]
            if f.tipo == "hito":
                c.setFillColor(ROJO); c.setFont(negrita, 6.8)
                txt = "Fin de obra"
                if x_i - stringWidth(txt, negrita, 6.8) - 6 > gx:
                    c.drawRightString(x_i - 3, yc - 2.2, txt)
                continue
            txt = _dias(f.dur_trabajo if (f.tipo == "tarea" and f.dur_trabajo) else f.dur)
            w_txt = stringWidth(txt, negrita, 6.4)
            v_i, v_f = max(x_i, gx), min(x_f, gx + ancho_g)
            if x_i < gx or x_f > gx + ancho_g:  # la barra sigue en otra hoja: el rótulo va centrado en la parte visible, o se omite
                if v_f - v_i > w_txt + 5:
                    c.setFillColor(ROJO if f.critica else P.titulo); c.setFont(negrita, 6.4)
                    c.drawCentredString((v_i + v_f) / 2, yc - 2.2, txt)
                continue
            if x_f - x_i > w_txt + 5:
                c.setFillColor(ROJO if f.critica else P.titulo); c.setFont(negrita, 6.4)
                c.drawCentredString((x_i + x_f) / 2, yc - 2.2, txt)
            else:
                c.setFillColor(P.gris); c.setFont(normal, 6.4)
                if x_f + 3 + w_txt <= gx + ancho_g:
                    c.drawString(x_f + 3, yc - 2.2, txt)
                elif x_i - 3 - w_txt >= gx:  # si no cabe a la derecha, a la izquierda; si tampoco, no se parte el texto
                    c.drawRightString(x_i - 3, yc - 2.2, txt)

        c.restoreState()
        c.setFillColor(P.gris); c.setFont(cursiva, 6.5)
        if i_tr > 0:
            c.drawString(gx + 2, y0 - alto_cuerpo - 9, L(f"← Viene de la hoja anterior (días {d0} a {d1})"))
        if i_tr < len(tramos) - 1:
            c.drawRightString(M + ANCHO, y0 - alto_cuerpo - 9, L(f"Continúa en la hoja siguiente (desde el día {tramos[i_tr + 1][0]}) →"))

        # ---- leyenda y pie ----
        yl = M + 30
        c.setFont(normal, 7.5)
        centro = PAG[0] / 2
        items = [("tarea", "Tarea"), ("crit", "Tarea crítica (ruta crítica, holgura 0)"), ("res", "Resumen de módulo"),
                 ("espera", "Espera obligatoria (curado)"), ("hito", "Hito"),
                 ("dep", "Dependencia (fin-inicio)")]
        anchos = [stringWidth(t, normal, 7.5) + 30 for _, t in items]
        renglones, renglon, w_reng = [], [], 0.0
        for par in zip(items, anchos):
            if renglon and w_reng + par[1] + 14 > ANCHO:
                renglones.append(renglon); renglon, w_reng = [], 0.0
            renglon.append(par); w_reng += par[1] + 14
        renglones.append(renglon)
        yl_base = yl
        for n_r, renglon in enumerate(renglones):
            yl = yl_base + 10 * (len(renglones) - 1 - n_r)
            x = centro - (sum(w for _, w in renglon) + 14 * (len(renglon) - 1)) / 2
            for (clave, texto), w in renglon:
                if clave == "tarea":
                    c.setFillColor(P.relleno); c.setStrokeColor(P.barra); c.setLineWidth(0.8); c.rect(x, yl - 2, 20, 8, stroke=1, fill=1)
                elif clave == "crit":
                    c.setFillColor(ROJO_RELLENO); c.setStrokeColor(ROJO); c.setLineWidth(0.8); c.rect(x, yl - 2, 20, 8, stroke=1, fill=1)
                elif clave == "espera":
                    c.saveState(); cl = c.beginPath(); cl.rect(x, yl - 1, 20, 6); c.clipPath(cl, stroke=0, fill=0)
                    c.setFillColor(ESPERA_RELLENO); c.rect(x, yl - 1, 20, 6, stroke=0, fill=1)
                    c.setStrokeColor(ESPERA_BORDE); c.setLineWidth(0.5)
                    for k in range(-6, 22, 3):
                        c.line(x + k, yl - 1, x + k + 6, yl + 5)
                    c.restoreState(); c.setStrokeColor(ESPERA_BORDE); c.setLineWidth(0.7); c.rect(x, yl - 1, 20, 6, stroke=1, fill=0)
                elif clave == "res":
                    c.setFillColor(P.resumen); c.rect(x, yl + 2, 20, 3.6, stroke=0, fill=1)
                elif clave == "hito":
                    c.setFillColor(ROJO); p = c.beginPath()
                    p.moveTo(x + 4, yl + 2); p.lineTo(x + 8.5, yl + 6.5); p.lineTo(x + 13, yl + 2); p.lineTo(x + 8.5, yl - 2.5); p.close()
                    c.drawPath(p, stroke=0, fill=1)
                else:
                    c.setStrokeColor(P.dep); c.setFillColor(P.dep); c.setLineWidth(0.7); c.line(x, yl + 2, x + 17, yl + 2)
                    fl = c.beginPath(); fl.moveTo(x + 20, yl + 2); fl.lineTo(x + 16.8, yl + 3.8); fl.lineTo(x + 16.8, yl + 0.2); fl.close()
                    c.drawPath(fl, stroke=0, fill=1)
                c.setFillColor(P.gris); c.setFont(normal, 7.5)
                c.drawString(x + 25, yl, L(texto))
                x += w + 14

        yl = yl_base
        nota = ("Duración en días calendario (incluye la espera de curado o fraguado). Comienzo y Fin: día desde el inicio de obra (día 1)."
                if tipo != "habiles" else
                "Duración en días hábiles (incluye la espera). Comienzo y Fin: día calendario desde el inicio de obra (día 1). Las zonas grises son días no laborables.")
        nota += " F1, F2…: frente de trabajo (cada frente hace sus tareas en orden)." if (crono.get("frentes") or 0) > 1 else ""
        c.setFillColor(P.gris); c.setFont(cursiva, 6.5)
        for n_l, linea in enumerate(_envolver(L(nota), cursiva, 6.5, ANCHO)[:3]):
            c.drawCentredString(centro, yl - 11 - 7.5 * n_l, linea)
        posicion = f"Página {n_pag} de {len(hojas)}"
        if len(tramos) > 1 or len(paginas) > 1:  # para armar: las hojas se pegan en una cuadrícula de columnas × filas
            posicion += f"   ·   columna {i_tr + 1} de {len(tramos)}   ·   fila {i_fila + 1} de {len(paginas)}"
        if len(tramos) > 1:
            posicion += f"   ·   días {d0}–{d1}"
        if tema:  # pie y encabezado del diseño; abajo, el plazo y (si hay varias hojas) cómo armarlas
            _dibujar_zonas(c, n_pag, len(hojas), PAG, tema, ctx, logo, margen=M, y_pie=M - 4, y_linea_pie=None)
            c.setFillColor(P.gris); c.setFont(normal, 6.8)
            if len(hojas) > 1:
                c.drawString(M, M - 14, L(posicion))
            c.drawRightString(M + ANCHO, M - 14, L(f"Plazo de ejecución: {plazo_txt.lower()}"))
        else:
            c.setFont(normal, 7.5)
            c.drawString(M, M - 4, L(empresa or "RinoCost"))
            c.drawRightString(M + ANCHO, M - 4, L(posicion))
            c.setFillColor(P.gris); c.setFont(normal, 6.8)
            c.drawRightString(M + ANCHO, M - 14, L(f"Plazo de ejecución: {plazo_txt.lower()}"))
        c.showPage()
    c.save()
    return buf.getvalue()
