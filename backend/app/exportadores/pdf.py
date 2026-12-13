"""PDF listo para imprimir de los formularios B-1 y B-2, con el formato del DBC (Documento Base de Contratación).

- Formulario B-1: Presupuesto por ítems y general de la obra (ítem, descripción, unidad, cantidad, precio unitario en
  numeral y literal, precio total, y precio total de la obra en numeral y literal).
- Formulario B-2: Análisis de precios unitarios, UNO POR ÍTEM (una hoja por ítem), con las secciones del modelo de
  cálculo del proyecto (materiales, mano de obra, equipo, gastos generales, utilidad, impuestos...).

Igual que el Excel, recibe diccionarios (la salida JSON del proyecto), no objetos de base de datos. Nunca inventa
datos: lo que falta se imprime como «—» y se avisa al pie.
"""
from __future__ import annotations

import io
import math
import os
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Union

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as lienzo
from reportlab.platypus import (HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from ..costos import ModeloCostos, calcular, obtener_predefinido
from .diseno import FUENTES, DisenoDef, contexto_texto, predefinido, rellenar
from .letras import numero_a_letras
from .moneda_doc import codigo_moneda, nombre_moneda, nota_cambio
from .papel import tamano_pagina

ROJO = colors.HexColor("#B3261E")
MM = 72 / 25.4

# Las tablas están pensadas sobre 540 pt útiles (carta vertical); en otro papel u orientación sus columnas se reparten
# proporcionalmente en el ancho disponible (ver `_ajustar`), con la misma letra: en papel grande entra más, no se agranda.
ANCHO_BASE = 540

# ---- Fuentes -----------------------------------------------------------------------------------------------
# Por familia (sans = Arial, serif = Times, mono = Courier) se prefiere una fuente Unicode (Windows, Liberation o DejaVu en Linux,
# macOS). Si no hay ninguna se usa la fuente estándar del PDF, que cubre el español pero no símbolos raros: en ese caso se
# reemplazan por «?» en vez de dibujar cuadros.
_CANDIDATAS = {
    "sans": [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf", "/Library/Fonts/Arial Italic.ttf"),
    ],
    "serif": [
        ("C:/Windows/Fonts/times.ttf", "C:/Windows/Fonts/timesbd.ttf", "C:/Windows/Fonts/timesi.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"),
        ("/Library/Fonts/Times New Roman.ttf", "/Library/Fonts/Times New Roman Bold.ttf", "/Library/Fonts/Times New Roman Italic.ttf"),
    ],
    "mono": [
        ("C:/Windows/Fonts/cour.ttf", "C:/Windows/Fonts/courbd.ttf", "C:/Windows/Fonts/couri.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationMono-Italic.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Oblique.ttf"),
        ("/Library/Fonts/Courier New.ttf", "/Library/Fonts/Courier New Bold.ttf", "/Library/Fonts/Courier New Italic.ttf"),
    ],
}
def _win(*nombres: str) -> tuple[str, str, str]:
    return tuple(f"C:/Windows/Fonts/{n}" for n in nombres)  # type: ignore[return-value]


# Más letras (las de Windows/Office). Donde existe un equivalente libre y estático en Linux se usa; si no, cae a la familia de reserva.
_CANDIDATAS.update({
    "calibri": [_win("calibri.ttf", "calibrib.ttf", "calibrii.ttf"),
                ("/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf",
                 "/usr/share/fonts/truetype/crosextra/Carlito-Italic.ttf")],
    "segoe": [_win("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf")],
    "verdana": [_win("verdana.ttf", "verdanab.ttf", "verdanai.ttf"),
                ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf")],
    "trebuchet": [_win("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf")],
    "estrecha": [_win("arialn.ttf", "arialnb.ttf", "arialni.ttf"),
                 ("/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Regular.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Italic.ttf")],
    "georgia": [_win("georgia.ttf", "georgiab.ttf", "georgiai.ttf")],
    "palatino": [_win("pala.ttf", "palab.ttf", "palai.ttf")],
    "consolas": [_win("consola.ttf", "consolab.ttf", "consolai.ttf"),
                 ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Oblique.ttf")],
})
_ESTANDAR = {"sans": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"),
             "serif": ("Times-Roman", "Times-Bold", "Times-Italic"),
             "mono": ("Courier", "Courier-Bold", "Courier-Oblique")}
_NOMBRES_ESTANDAR = {n for fam in _ESTANDAR.values() for n in fam}
_FUENTES: dict[str, tuple[str, str, str, bool]] = {}


def _fuentes(familia: str = "sans") -> tuple[str, str, str, bool]:
    """(normal, negrita, cursiva, es_unicode) de la familia."""
    if familia in _FUENTES:
        return _FUENTES[familia]
    for normal, negrita, cursiva in _CANDIDATAS[familia]:
        if all(os.path.exists(r) for r in (normal, negrita, cursiva)):
            try:
                nombres = tuple(f"RC-{familia}-{v}" for v in ("Normal", "Negrita", "Cursiva"))
                for nombre, ruta in zip(nombres, (normal, negrita, cursiva)):
                    pdfmetrics.registerFont(TTFont(nombre, ruta))
                _FUENTES[familia] = (*nombres, True)
                return _FUENTES[familia]
            except Exception:  # fuente dañada: se prueba la siguiente
                continue
    if familia not in _ESTANDAR:  # una letra que este equipo no tiene: se usa su familia de reserva
        _FUENTES[familia] = _fuentes(FUENTES[familia][2])
    else:
        _FUENTES[familia] = (*_ESTANDAR[familia], False)
    return _FUENTES[familia]


def _limpio(texto: object, fuente: Optional[str] = None) -> str:
    """Texto seguro para la fuente en uso (con una fuente estándar, lo que no es Latin-1/cp1252 se reemplaza)."""
    s = "" if texto is None else str(texto)
    estandar = fuente in _NOMBRES_ESTANDAR if fuente else not _fuentes("sans")[3]
    return s.encode("cp1252", errors="replace").decode("cp1252") if estandar else s


def _esc(texto: object, fuente: Optional[str] = None) -> str:
    return _limpio(texto, fuente).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _mezclar(a: str, b: str, parte_b: float) -> colors.Color:
    ca, cb = colors.HexColor(a), colors.HexColor(b)
    return colors.Color(*(x + (y - x) * parte_b for x, y in zip((ca.red, ca.green, ca.blue), (cb.red, cb.green, cb.blue))))


def _mezclar_color(a: colors.Color, b: colors.Color, parte_b: float) -> colors.Color:
    return colors.Color(*(x + (y - x) * parte_b for x, y in zip((a.red, a.green, a.blue), (b.red, b.green, b.blue))))


@dataclass
class Tema:
    """El diseño ya resuelto para reportlab: colores, fuentes y medidas en puntos."""

    d: DisenoDef
    normal: str
    negrita: str
    cursiva: str
    principal: colors.Color
    texto_banda: colors.Color
    cabecera: colors.Color
    cabecera_suave: colors.Color
    texto: colors.Color
    lineas: colors.Color
    modulo: colors.Color
    alterna: colors.Color
    margen: float

    @classmethod
    def de(cls, diseno: Union[DisenoDef, dict, None]) -> "Tema":
        d = diseno if isinstance(diseno, DisenoDef) else DisenoDef.model_validate(diseno) if diseno else predefinido("clasico")
        n, b, i, _ = _fuentes(d.letra)
        h = colors.HexColor
        return cls(d, n, b, i, h(d.color_principal), h(d.color_texto_banda), h(d.color_cabecera_tabla),
                   _mezclar(d.color_cabecera_tabla, "#FFFFFF", 0.5), h(d.color_texto), h(d.color_lineas), h(d.color_modulo),
                   h(d.color_fila_alterna), d.margen_mm * MM)

    @property
    def texto_zona(self) -> colors.Color:
        """Color del texto de encabezado y pie: el de las líneas, salvo que sea tan claro que no se lea (entonces, el del texto atenuado)."""
        l = self.lineas
        return self.lineas if 0.299 * l.red + 0.587 * l.green + 0.114 * l.blue < 0.55 else _mezclar_color(self.texto, colors.white, 0.35)

    @property
    def g(self) -> float:
        """Grosor base de las líneas de las tablas."""
        return self.d.grosor_lineas


def _estilos(t: Tema) -> dict[str, ParagraphStyle]:
    s = t.d.tamano
    base = ParagraphStyle("base", fontName=t.normal, fontSize=s, leading=s * 1.2, textColor=t.texto)
    return {
        "celda": base,
        "celda_c": ParagraphStyle("celda_c", parent=base, alignment=TA_CENTER),
        "celda_d": ParagraphStyle("celda_d", parent=base, alignment=TA_RIGHT),
        "cab": ParagraphStyle("cab", parent=base, fontName=t.negrita, alignment=TA_CENTER),
        "negrita": ParagraphStyle("negrita", parent=base, fontName=t.negrita),
        "negrita_d": ParagraphStyle("negrita_d", parent=base, fontName=t.negrita, alignment=TA_RIGHT),
        "banda": ParagraphStyle("banda", parent=base, fontName=t.negrita, textColor=t.texto_banda, fontSize=s + 0.5),
        "modulo": ParagraphStyle("modulo", parent=base, fontName=t.negrita),
        "titulo": ParagraphStyle("titulo", parent=base, fontName=t.negrita, fontSize=t.d.tamano_titulo,
                                 leading=t.d.tamano_titulo * 1.27, alignment=TA_CENTER),
        "nota": ParagraphStyle("nota", parent=base, fontName=t.cursiva, fontSize=s - 0.5, leading=(s - 0.5) * 1.2, alignment=TA_LEFT),
        "aviso": ParagraphStyle("aviso", parent=base, textColor=ROJO),
    }


# ---- Formato de números (Bolivia: punto de miles, coma decimal) ----------------------------------------------

def _num(valor: Optional[str | Decimal], dec: int = 2) -> str:
    if valor is None or valor == "":
        return "—"
    d = Decimal(str(valor)).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)
    entero, _, frac = f"{abs(d):.{dec}f}".partition(".")
    entero = f"{int(entero):,}".replace(",", ".")
    texto = entero + ("," + frac if dec else "")
    return ("-" if d < 0 else "") + texto


def _cant(valor: Optional[str], texto_original: str = "") -> str:
    """Cantidad de un ítem: hasta 4 decimales sin ceros sobrantes (mínimo 2)."""
    if valor is None:
        return texto_original or "—"
    d = Decimal(valor)
    dec = 2
    for k in (2, 3, 4):
        if d == d.quantize(Decimal(1).scaleb(-k)):
            dec = k
            break
        dec = 4
    return _num(d, dec)


# ---- Página -------------------------------------------------------------------------------------------------

def _ajustar(anchos: list[float], ancho: float) -> list[float]:
    """Reparte `ancho` entre las columnas en la misma proporción que `anchos`."""
    factor = ancho / sum(anchos)
    return [a * factor for a in anchos]


def _p(texto: object, estilo: ParagraphStyle) -> Paragraph:
    return Paragraph(_esc(texto, estilo.fontName), estilo)


def _cargar_logo(empresa: Optional[dict]) -> Optional[ImageReader]:
    datos = (empresa or {}).get("logo")
    if not datos:
        return None
    try:
        lector = ImageReader(io.BytesIO(datos))
        lector.getSize()
        return lector
    except Exception:  # imagen dañada: el formulario sale igual, sin logo
        return None


def _recortar(texto: str, fuente: str, tam: float, maximo: float) -> str:
    if maximo <= 0:
        return ""
    if stringWidth(texto, fuente, tam) <= maximo:
        return texto
    while texto and stringWidth(texto + "…", fuente, tam) > maximo:
        texto = texto[:-1]
    return texto.rstrip() + "…" if texto else ""


def _dibujar_fondo(c, pag: tuple[float, float], t: Tema, ctx: dict, logo: Optional[ImageReader]) -> None:
    """Fondo de la hoja y marca de agua: se pintan ANTES del contenido, para quedar detrás."""
    ancho, alto = pag
    d = t.d
    if d.color_fondo_pagina.upper() != "#FFFFFF":
        c.saveState()
        c.setFillColor(colors.HexColor(d.color_fondo_pagina))
        c.rect(0, 0, ancho, alto, stroke=0, fill=1)
        c.restoreState()
    m = d.marca_agua
    if m.tipo == "ninguna":
        return
    angulo = math.degrees(math.atan2(alto, ancho)) if m.orientacion == "diagonal" else 0
    c.saveState()
    c.setFillAlpha(m.opacidad)
    c.translate(ancho / 2, alto / 2)
    c.rotate(angulo)
    if m.tipo == "texto" and m.texto.strip():
        texto = _limpio(rellenar(m.texto, ctx), t.negrita)
        tam = m.tamano
        largo = math.hypot(ancho, alto) * 0.8 if angulo else ancho - 2 * t.margen
        if stringWidth(texto, t.negrita, tam) > largo:  # que no se salga de la hoja
            tam = tam * largo / stringWidth(texto, t.negrita, tam)
        c.setFillColor(colors.HexColor(m.color))
        c.setFillAlpha(m.opacidad)  # después del color: setFillColor vuelve la transparencia a 1
        c.setFont(t.negrita, tam)
        c.drawCentredString(0, -tam * 0.35, texto)
    elif m.tipo == "logo" and logo is not None:
        w, h = logo.getSize()
        lw = ancho * m.tamano / 200 * 0.9
        c.drawImage(logo, -lw / 2, -lw * h / w / 2, lw, lw * h / w, mask="auto")
    c.restoreState()


def _dibujar_zonas(c, num: int, total: int, pag: tuple[float, float], t: Tema, ctx: dict, logo: Optional[ImageReader],
                   margen: Optional[float] = None, y_pie: float = 22, y_linea_pie: Optional[float] = 32) -> None:
    """Encabezado (con el logo) y pie de la hoja `num` de `total`. `margen`, `y_pie` y `y_linea_pie` los usa el cronograma, que
    tiene su propio margen y su propia altura de pie (sin `y_linea_pie` no dibuja la línea del pie)."""
    d, (ancho, alto) = t.d, pag
    M = t.margen if margen is None else margen
    ctx = {**ctx, "pagina": str(num), "paginas": str(total)}
    tam = max(6.5, d.tamano - 0.5)
    c.saveState()
    c.setFillColor(t.texto_zona)
    c.setStrokeColor(t.lineas)
    c.setLineWidth(0.6)

    def textos(zona, y: float, x_izq: float, x_der: float) -> None:
        disp = x_der - x_izq
        izq = _limpio(rellenar(zona.izquierda, ctx), t.normal).strip()
        der = _limpio(rellenar(zona.derecha, ctx), t.normal).strip()
        izq, der = _recortar(izq, t.normal, tam, disp * 0.45), _recortar(der, t.normal, tam, disp * 0.45)
        c.setFont(t.normal, tam)
        if izq:
            c.drawString(x_izq, y, izq)
        if der:
            c.drawRightString(x_der, y, der)
        cen = _limpio(rellenar(zona.centro, ctx), t.normal).strip()
        if cen:
            lado = max(stringWidth(izq, t.normal, tam), stringWidth(der, t.normal, tam))
            cen = _recortar(cen, t.normal, tam, disp - 2 * lado - 16)
            if cen:
                c.drawCentredString((x_izq + x_der) / 2, y, cen)

    if d.encabezado.mostrar:
        alto_logo = d.logo_alto_mm * MM if (logo is not None and d.logo != "ninguno") else 0
        x_izq, x_der = M, ancho - M
        if alto_logo:
            w, h = logo.getSize()
            lw, y_logo = alto_logo * w / h, alto - 12 - alto_logo
            x_logo = {"izquierda": M, "centro": (ancho - lw) / 2, "derecha": ancho - M - lw}[d.logo]
            c.drawImage(logo, x_logo, y_logo, lw, alto_logo, mask="auto")
            if d.logo == "izquierda":
                x_izq = M + lw + 8
            elif d.logo == "derecha":
                x_der = ancho - M - lw - 8
            y_texto, y_linea = alto - 12 - alto_logo / 2 - tam / 3, y_logo - 4
        else:
            y_texto, y_linea = alto - 24, alto - 28
        zona = d.encabezado if d.logo != "centro" or not alto_logo else d.encabezado.model_copy(update={"centro": ""})
        textos(zona, y_texto, x_izq, x_der)
        if d.encabezado.linea:
            c.line(M, y_linea, ancho - M, y_linea)
    if d.pie.mostrar:
        if d.pie.linea and y_linea_pie is not None:
            c.line(M, y_linea_pie, ancho - M, y_linea_pie)
        textos(d.pie, y_pie, M, ancho - M)
    c.restoreState()


def _lienzo_numerado(pag: tuple[float, float], t: Tema, ctx: dict, logo: Optional[ImageReader]):
    """Lienzo que guarda las hojas y dibuja encabezado y pie al final, cuando ya se sabe cuántas hojas son ({paginas})."""

    class Numerado(lienzo.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._estados: list[dict] = []

        def showPage(self):
            self._estados.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._estados)
            for num, estado in enumerate(self._estados, start=1):
                self.__dict__.update(estado)
                _dibujar_zonas(self, num, total, pag, t, ctx, logo)
                super().showPage()
            super().save()

    return Numerado


def _generar(titulo: str, pag: tuple[float, float], t: Tema, ctx: dict, empresa: Optional[dict], historia_de) -> bytes:
    """Arma el PDF: `historia_de(ancho_util)` devuelve los elementos del documento para el ancho que queda entre márgenes."""
    d, logo = t.d, _cargar_logo(empresa)
    alto_logo = d.logo_alto_mm * MM if (logo is not None and d.logo != "ninguno" and d.encabezado.mostrar) else 0
    arriba = max(44, t.margen + 8, 12 + alto_logo + 4 + 10 if alto_logo else 0)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=pag, leftMargin=t.margen, rightMargin=t.margen, topMargin=arriba,
                            bottomMargin=max(40, t.margen + 4), title=_limpio(titulo, t.normal), author="RinoCost")

    def fondo(c, _doc):
        _dibujar_fondo(c, pag, t, ctx, logo)

    doc.build(historia_de(pag[0] - 2 * t.margen), onFirstPage=fondo, onLaterPages=fondo,
              canvasmaker=_lienzo_numerado(pag, t, ctx, logo))
    return buf.getvalue()


# ---- Formulario B-1 -----------------------------------------------------------------------------------------

NOTA_B1 = ("NOTA.- La empresa proponente declara de forma expresa que el presente Formulario contiene los mismos "
           "precios unitarios que los señalados en el Formulario B-2.")


def _bloque_firma(t: Tema, est: dict, ctx: dict, ancho: float) -> KeepTogether:
    """Datos del proponente (de Configuración) y espacio para la firma y el sello."""
    izq: list = [_p("DATOS DEL PROPONENTE", est["negrita"])]
    for etiqueta, clave in (("", "empresa"), ("NIT: ", "nit"), ("", "direccion"), ("", "ciudad"), ("Tel.: ", "telefonos"),
                            ("Correo: ", "correo"), ("Web: ", "web")):
        if ctx.get(clave):
            izq.append(_p(f"{etiqueta}{ctx[clave]}", est["negrita"] if clave == "empresa" else est["celda"]))
    if len(izq) == 1:
        izq.append(_p("(Complete los datos de la empresa en Configuración.)", est["nota"]))
    der: list = [Spacer(1, 34), HRFlowable(width="75%", thickness=t.g, color=t.lineas, hAlign="CENTER", spaceBefore=0, spaceAfter=3)]
    if ctx.get("profesional"):
        der.append(_p(ctx["profesional"], ParagraphStyle("firma_n", parent=est["celda_c"], fontName=t.negrita)))
    for clave, etiqueta in (("cargo", ""), ("registro", "Reg. prof.: ")):
        if ctx.get(clave):
            der.append(_p(f"{etiqueta}{ctx[clave]}", est["celda_c"]))
    der.append(_p("Firma y sello del proponente", ParagraphStyle("firma_pie", parent=est["nota"], alignment=TA_CENTER)))
    tabla = Table([[izq, der]], colWidths=[ancho * 0.55, ancho * 0.45])
    tabla.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), t.g, t.lineas), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return KeepTogether([Spacer(1, 14), tabla])


def exportar_b1_pdf(proyecto: dict, papel: str = "carta", orientacion: str = "vertical",
                    diseno: Union[DisenoDef, dict, None] = None, empresa: Optional[dict] = None) -> bytes:
    """Formulario B-1 del proyecto, en el formato del DBC. `papel`: carta | a4 | oficio | doble_carta;
    `orientacion`: vertical | horizontal. `diseno` (sin él, el Clásico) y `empresa` (datos de Configuración, con el logo
    en bytes) personalizan letra, colores, encabezado, pie, marca de agua y firma."""
    pag = tamano_pagina(papel, orientacion)
    t = Tema.de(diseno)
    est = _estilos(t)
    ctx = contexto_texto(empresa, proyecto, "b1")

    def historia_de(ancho: float) -> list:
        historia: list = [
            _p("FORMULARIO B-1", est["titulo"]),
            _p("PRESUPUESTO POR ÍTEMS Y GENERAL DE LA OBRA", est["titulo"]),
            _p(f"(En {nombre_moneda(proyecto)})", est["titulo"]),
            Spacer(1, 4),
            Paragraph(f"<b>Proyecto:</b> {_esc(proyecto['nombre'], t.normal)}", est["celda"]),
            Spacer(1, 6),
        ]
        anchos = _ajustar([30, 182, 38, 48, 56, 118, 68], ancho)
        filas: list[list] = [[
            _p("Ítem", est["cab"]), _p("Descripción", est["cab"]), _p("Unidad", est["cab"]), _p("Cantidad", est["cab"]),
            _p("Precio Unitario (Numeral)", est["cab"]), _p("Precio Unitario (Literal)", est["cab"]),
            _p("Precio Total (Numeral)", est["cab"]),
        ]]
        estilo = [
            ("GRID", (0, 0), (-1, -1), t.g, t.lineas), ("BACKGROUND", (0, 0), (-1, 0), t.cabecera),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]
        sin_precio = 0
        for m in proyecto["modulos"]:
            if not m["items"]:
                continue
            if not (proyecto.get("numeracion", {}).get("ocultar_modulos") and len(proyecto["modulos"]) == 1):
                filas.append([_p(f"{m['codigo']}  {m['nombre']}", est["modulo"])] + [""] * 6)
                r = len(filas) - 1
                estilo += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), t.modulo)]
            for k, it in enumerate(m["items"]):
                pu = it.get("precio_unitario")
                if pu is None:
                    sin_precio += 1
                filas.append([
                    _p(it.get("etiqueta", it["numero"]), est["celda_c"]), _p(it["descripcion"], est["celda"]), _p(it["unidad"], est["celda_c"]),
                    _p(_cant(it.get("cantidad"), it.get("cantidad_texto", "")), est["celda_d"]),
                    _p(_num(pu), est["celda_d"]),
                    _p(numero_a_letras(Decimal(pu), codigo_moneda(proyecto)) if pu is not None else "—", est["celda"]),
                    _p(_num(it.get("total")), est["celda_d"]),
                ])
                if t.d.filas_alternas and k % 2 == 1:
                    estilo.append(("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1), t.alterna))
        total = proyecto.get("total")
        filas.append([_p("PRECIO TOTAL (Numeral)", est["negrita_d"])] + [""] * 5 + [_p(_num(total), est["negrita_d"])])
        r = len(filas) - 1
        estilo += [("SPAN", (0, r), (5, r)), ("BACKGROUND", (0, r), (5, r), t.cabecera)]
        filas.append([_p("PRECIO TOTAL (Literal)", est["negrita_d"])] + [""] * 4
                     + [_p(numero_a_letras(Decimal(total), codigo_moneda(proyecto)) if total is not None else "—", est["celda"]), ""])
        r = len(filas) - 1  # el literal ocupa las dos últimas columnas para que no quede apretado
        estilo += [("SPAN", (0, r), (4, r)), ("SPAN", (5, r), (6, r)), ("BACKGROUND", (0, r), (4, r), t.cabecera)]
        tabla = Table(filas, colWidths=anchos, repeatRows=1)
        tabla.setStyle(TableStyle(estilo))
        historia.append(tabla)
        historia += [Spacer(1, 6), _p(NOTA_B1, est["nota"])]
        if nota_cambio(proyecto):
            historia += [Spacer(1, 4), _p(nota_cambio(proyecto), est["nota"])]
        if sin_precio:
            historia += [Spacer(1, 4), _p(
                f"Atención: {sin_precio} ítem(s) todavía no tienen precio unitario; el precio total es parcial. "
                "Complete los análisis de precios antes de presentar este formulario.", est["aviso"])]
        if t.d.firma:
            historia.append(_bloque_firma(t, est, ctx, ancho))
        return historia

    return _generar(f"Formulario B-1 – {proyecto['nombre']}", pag, t, ctx, empresa, historia_de)


# ---- Formulario B-2 -----------------------------------------------------------------------------------------

NOTA_B2 = ("NOTA.- El Proponente declara que el presente Formulario ha sido llenado de acuerdo con las "
           "especificaciones técnicas, aplicando las leyes sociales y tributarias vigentes, y es consistente con el "
           "Formulario B-3.")
_ANCHOS_B2 = [22, 238, 55, 70, 80, 75]  # N°, descripción, unidad, cantidad, precio productivo, costo total (sobre 540 pt)


def _costo_linea(l: dict) -> Optional[Decimal]:
    if l.get("cantidad") is None or l.get("precio_unitario") is None:
        return None
    return (Decimal(l["cantidad"]) * Decimal(l["precio_unitario"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _bloque_b2(p: dict, it: dict, modelo: dict, est: dict, ancho: float, t: Tema) -> list:
    """Una hoja del B-2: el análisis de precios de un ítem. `ancho`: espacio útil entre márgenes de la hoja."""
    apu = it["apu"]
    resultado = _calcular_exacto(modelo, apu)  # None si el análisis está incompleto: nunca se inventa un precio
    desglose = {l.codigo: l.valor for l in resultado.lineas} if resultado else {}
    decimales = int(modelo.get("decimales", 2))
    out: list = [_p("FORMULARIO B-2", est["titulo"]), _p("ANÁLISIS DE PRECIOS UNITARIOS", est["titulo"]), Spacer(1, 6)]

    # DATOS GENERALES
    datos = Table(
        [[_p("DATOS GENERALES", est["banda"]), ""]]
        + [[_p(k + " :", est["negrita_d"]), _p(v, est["celda"])] for k, v in (
            ("Proyecto", p["nombre"]), ("Actividad", f"{it.get('etiqueta', it['numero'])}. {it['descripcion']}"),
            ("Cantidad", _cant(it.get("cantidad"), it.get("cantidad_texto", ""))), ("Unidad", it["unidad"]),
            ("Moneda", (p.get("moneda_doc") or {}).get("letras") or "Bolivianos"))],
        colWidths=[110, ancho - 110])
    datos.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)), ("BACKGROUND", (0, 0), (1, 0), t.principal),
        ("BACKGROUND", (1, 1), (1, -1), t.cabecera_suave), ("BOX", (1, 1), (1, -1), t.g, t.lineas),
        ("INNERGRID", (1, 1), (1, -1), t.g, t.lineas), ("BOX", (0, 0), (-1, -1), t.g * 1.6, t.principal),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    out += [datos, Spacer(1, 2)]

    secciones = [s for s in modelo["secciones"] if s.get("activo", True)]
    hay_pendientes = False
    for n, s in enumerate(secciones, start=1):
        tipo = s.get("tipo_recurso")
        lineas = [l for l in apu["lineas"] if tipo and l["tipo"] == tipo]
        pasos = [q for q in s.get("pasos", []) if q.get("activo", True)]
        filas: list[list] = [[_p(f"{n}.   {s['titulo']}", est["banda"])] + [""] * 5]
        estilo = [("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 0), t.principal),
                  ("BOX", (0, 0), (-1, -1), t.g * 1.6, t.principal)]
        if tipo:
            filas.append([_p("DESCRIPCIÓN", est["cab"]), "", _p("UNIDAD", est["cab"]), _p("CANTIDAD", est["cab"]),
                          _p("PRECIO PRODUCTIVO", est["cab"]), _p("COSTO TOTAL", est["cab"])])
            estilo += [("SPAN", (0, 1), (1, 1))]
        else:
            filas.append([""] * 5 + [_p("COSTO TOTAL", est["cab"])])
            estilo += [("SPAN", (0, 1), (4, 1))]
        estilo += [("BACKGROUND", (0, 1), (-1, 1), t.cabecera)]
        if tipo:
            for k, l in enumerate(lineas, start=1):
                pend = l.get("cantidad") is None or l.get("precio_unitario") is None
                hay_pendientes = hay_pendientes or pend
                filas.append([
                    _p(k, est["celda_c"]), _p(l["descripcion"], est["celda"]), _p(l["unidad"], est["celda_c"]),
                    _p(_num(l.get("cantidad"), 4) if l.get("cantidad") is not None else "—", est["celda_d"]),
                    _p(_num(l.get("precio_unitario")), est["celda_d"]), _p(_num(_costo_linea(l)), est["celda_d"]),
                ])
                if t.d.filas_alternas and k % 2 == 0:
                    estilo.append(("BACKGROUND", (0, len(filas) - 1), (-1, len(filas) - 1), t.alterna))
            if not lineas:
                filas.append([_p("—", est["celda_c"]), _p("(sin recursos de este tipo)", est["celda"]), "", "", "", ""])
        directo = desglose.get(f"{s['codigo']}.directo")
        if pasos:
            if tipo == "mano_obra":  # como en el DBC, solo la mano de obra muestra subtotal antes de cargas e IVA
                filas.append([_p(f"SUBTOTAL {s['titulo']}", est["negrita_d"])] + [""] * 4 + [_p(_num(directo), est["negrita_d"])])
                r = len(filas) - 1
                estilo += [("SPAN", (0, r), (4, r))]
            for q in pasos:
                etiqueta = q["etiqueta"].replace("{pct}", _pct(q["porcentaje"]))
                filas.append([_p("*", est["celda_c"]), _p(etiqueta, est["celda_c"]), "", "", "", _p(_num(desglose.get(q["codigo"])), est["celda_d"])])
                r = len(filas) - 1
                estilo += [("SPAN", (1, r), (4, r))]
        total_seccion = resultado.secciones.get(s["codigo"]) if resultado else None
        filas.append([_p(s.get("etiqueta_total") or f"TOTAL {s['titulo']}", est["negrita_d"])] + [""] * 4 + [_p(_num(total_seccion), est["negrita_d"])])
        r = len(filas) - 1
        estilo += [("SPAN", (0, r), (4, r)), ("BACKGROUND", (0, r), (-1, r), t.cabecera)]
        tabla = Table(filas, colWidths=_ajustar(_ANCHOS_B2, ancho), repeatRows=0)
        tabla.setStyle(TableStyle(estilo + [
            ("INNERGRID", (0, 1), (-1, -1), t.g * 0.8, t.lineas), ("BOX", (0, 1), (-1, -1), t.g, t.lineas),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 1.8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]))
        out += [Spacer(1, 3), tabla]

    suma = " + ".join(str(i) for i in range(1, len(secciones) + 1))
    precio = resultado.precio if resultado else None
    total_sin_redondeo = resultado.total if resultado else None
    cierre = Table([
        [_p(f"TOTAL PRECIO UNITARIO ({suma})", est["negrita_d"]), _p(_num(total_sin_redondeo, decimales + 2), est["negrita_d"])],
        [_p(f"TOTAL PRECIO UNITARIO ADOPTADO (Con {_palabra_decimales(decimales)} decimales)", est["negrita_d"]), _p(_num(precio, decimales), est["negrita_d"])],
    ], colWidths=[ancho - 75, 75])
    cierre.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), t.g * 1.6, t.principal), ("INNERGRID", (0, 0), (-1, -1), t.g, t.lineas),
        ("BACKGROUND", (0, 0), (-1, -1), t.cabecera), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    out += [Spacer(1, 3), cierre, Spacer(1, 4),
            _p("(*) El proponente deberá señalar los porcentajes pertinentes a cada rubro", est["nota"]), _p(NOTA_B2, est["nota"])]
    if nota_cambio(p):
        out += [Spacer(1, 3), _p(nota_cambio(p), est["nota"])]
    if hay_pendientes or precio is None:
        out += [Spacer(1, 4), _p("Atención: este análisis tiene líneas sin cantidad o sin precio (—); el precio unitario "
                                  "no se puede calcular hasta completarlas.", est["aviso"])]
    return out


def _calcular_exacto(modelo: dict, apu: dict):
    """Precio del análisis con el mismo motor que usa la app (Decimal, sin redondeos intermedios)."""
    lineas = apu.get("lineas") or []
    if not lineas or any(l.get("cantidad") is None or l.get("precio_unitario") is None for l in lineas):
        return None
    directos = {"material": Decimal(0), "mano_obra": Decimal(0), "equipo": Decimal(0)}
    for l in lineas:
        directos[l["tipo"]] = directos.get(l["tipo"], Decimal(0)) + Decimal(l["cantidad"]) * Decimal(l["precio_unitario"])
    return calcular(ModeloCostos.desde_dict(modelo), directos["material"], directos["mano_obra"], directos["equipo"])


def _pct(texto: Optional[str]) -> str:
    if texto is None:
        return ""
    return _num(texto, 2)


def _palabra_decimales(n: int) -> str:
    return {0: "cero (0)", 1: "un (1)", 2: "dos (2)", 3: "tres (3)", 4: "cuatro (4)"}.get(n, f"({n})")


def exportar_b2_pdf(proyecto: dict, papel: str = "carta", orientacion: str = "vertical",
                    diseno: Union[DisenoDef, dict, None] = None, empresa: Optional[dict] = None) -> bytes:
    """Formulario B-2 de cada ítem que tiene análisis de precios (una hoja por ítem), en el formato del DBC.
    En horizontal el análisis de un ítem puede ocupar más de una hoja si tiene muchas líneas."""
    pag = tamano_pagina(papel, orientacion)
    t = Tema.de(diseno)
    est = _estilos(t)
    modelo = proyecto.get("modelo_costos") or obtener_predefinido("costo_directo").a_dict()
    ctx = contexto_texto(empresa, proyecto, "b2")

    def historia_de(ancho: float) -> list:
        historia: list = []
        omitidos: list[str] = []
        for m in proyecto["modulos"]:
            for it in m["items"]:
                if not it.get("apu") or not it["apu"].get("lineas"):
                    omitidos.append(f"{it.get('etiqueta', it['numero'])}. {it['descripcion']}")
                    continue
                if historia:
                    historia.append(PageBreak())
                historia += _bloque_b2(proyecto, it, modelo, est, ancho, t)
        if not historia:
            historia = [_p("FORMULARIO B-2", est["titulo"]), _p("ANÁLISIS DE PRECIOS UNITARIOS", est["titulo"]), Spacer(1, 12),
                        _p("Todavía no hay ítems con análisis de precios. Vincula un APU o agrega recursos a los ítems y vuelve a descargar.", est["celda"])]
        if omitidos:
            historia += [PageBreak(), _p("ÍTEMS SIN ANÁLISIS DE PRECIOS", est["titulo"]), Spacer(1, 6),
                         _p(f"Estos {len(omitidos)} ítem(s) no tienen recursos y no se incluyeron en este documento:", est["celda"]), Spacer(1, 4)]
            historia += [_p(x, est["celda"]) for x in omitidos]
        return historia

    return _generar(f"Formulario B-2 – {proyecto['nombre']}", pag, t, ctx, empresa, historia_de)


def exportar_b2_item_pdf(proyecto: dict, item: dict, papel: str = "carta", orientacion: str = "vertical",
                         diseno: Union[DisenoDef, dict, None] = None, empresa: Optional[dict] = None) -> bytes:
    """Hoja B-2 de un solo ítem (la misma que ve el usuario en la ventana), en el formato del DBC."""
    pag = tamano_pagina(papel, orientacion)
    t = Tema.de(diseno)
    est = _estilos(t)
    modelo = proyecto.get("modelo_costos") or obtener_predefinido("costo_directo").a_dict()
    ctx = contexto_texto(empresa, {**proyecto, "nombre": f"{proyecto['nombre']} · ítem {item.get('etiqueta', item['numero'])}"}, "b2")

    def historia_de(ancho: float) -> list:
        if item.get("apu") and item["apu"].get("lineas"):
            return _bloque_b2(proyecto, item, modelo, est, ancho, t)
        return [_p("FORMULARIO B-2", est["titulo"]), _p("ANÁLISIS DE PRECIOS UNITARIOS", est["titulo"]), Spacer(1, 12),
                _p(f"El ítem {item.get('etiqueta', item['numero'])}. {item['descripcion']} todavía no tiene recursos. "
                   "Vincula un APU o agrega recursos y vuelve a abrir la hoja.", est["celda"])]

    return _generar(f"Formulario B-2 – ítem {item.get('etiqueta', item['numero'])} – {proyecto['nombre']}", pag, t, ctx, empresa, historia_de)
