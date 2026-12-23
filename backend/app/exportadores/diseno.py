"""Diseño de los formularios B-1 y B-2: letra, colores, tablas, encabezado, pie, logo, marca de agua y firma.

Es solo DATOS (sin reportlab ni openpyxl), para que se guarde en la base, viaje por la API y lo usen igual el PDF y el
Excel. El diseño «Clásico» reproduce exactamente el formato del DBC que la app siempre imprimió.

Los textos del encabezado y del pie admiten variables entre llaves, p. ej. «{empresa} · {proyecto}» (ver VARIABLES).
Una variable desconocida se deja tal cual; una conocida pero vacía (la empresa sin NIT) se imprime vacía.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

Color = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Texto = Annotated[str, StringConstraints(max_length=160)]

# Variables que se pueden usar en los textos del encabezado, del pie y de la marca de agua: (nombre, qué es).
VARIABLES: list[tuple[str, str]] = [
    ("empresa", "Nombre de la empresa"), ("nit", "NIT"), ("direccion", "Dirección"), ("ciudad", "Ciudad y país"),
    ("telefonos", "Teléfonos"), ("correo", "Correo"), ("web", "Sitio web"), ("eslogan", "Eslogan"),
    ("profesional", "Profesional o representante"), ("cargo", "Cargo o título"), ("registro", "Registro profesional"),
    ("proyecto", "Nombre del proyecto"), ("formulario", "Formulario B-1 / B-2"), ("fecha", "Fecha de hoy"),
    ("pagina", "Número de página"), ("paginas", "Total de páginas"),
]


# Tipos de letra: clave -> (nombre en la lista, nombre que usa Excel, familia de reserva si el PDF no encuentra la fuente en el equipo).
# Son las que traen Windows y Office; en un equipo que no las tenga el PDF usa la familia de reserva (sans, serif o mono).
FUENTES: dict[str, tuple[str, str, str]] = {
    "sans": ("Arial · limpia (la de siempre)", "Calibri", "sans"),
    "calibri": ("Calibri · moderna y compacta", "Calibri", "sans"),
    "segoe": ("Segoe UI · clara de pantalla", "Segoe UI", "sans"),
    "verdana": ("Verdana · ancha, muy legible", "Verdana", "sans"),
    "trebuchet": ("Trebuchet · humanista", "Trebuchet MS", "sans"),
    "estrecha": ("Arial Narrow · estrecha, cabe más texto", "Arial Narrow", "sans"),
    "serif": ("Times New Roman · de imprenta", "Times New Roman", "serif"),
    "georgia": ("Georgia · serif elegante", "Georgia", "serif"),
    "palatino": ("Palatino · serif clásica", "Palatino Linotype", "serif"),
    "mono": ("Courier New · de máquina de escribir", "Courier New", "mono"),
    "consolas": ("Consolas · técnica, cifras alineadas", "Consolas", "mono"),
}
Letra = Literal["sans", "calibri", "segoe", "verdana", "trebuchet", "estrecha", "serif", "georgia", "palatino", "mono", "consolas"]


class ZonaPagina(BaseModel):
    """Encabezado o pie: tres textos (izquierda, centro, derecha) y una línea separadora."""

    mostrar: bool = True
    izquierda: Texto = ""
    centro: Texto = ""
    derecha: Texto = ""
    linea: bool = True


class MarcaAgua(BaseModel):
    """Texto o logo grande y tenue detrás del contenido. `tamano`: puntos de la letra (texto) o, en el logo, 200 = ancho de la hoja."""

    tipo: Literal["ninguna", "texto", "logo"] = "ninguna"
    texto: Annotated[str, StringConstraints(max_length=40)] = "BORRADOR"
    color: Color = "#999999"
    opacidad: float = Field(0.15, ge=0.03, le=0.6)
    orientacion: Literal["diagonal", "horizontal"] = "diagonal"
    tamano: float = Field(90, ge=20, le=220)


class DisenoDef(BaseModel):
    letra: Letra = "sans"                                       # ver FUENTES (sans = Arial, serif = Times, mono = Courier)
    tamano: float = Field(8, ge=6, le=14)                       # texto de las tablas (pt); el Excel lo escala
    tamano_titulo: float = Field(11, ge=8, le=22)
    color_principal: Color = "#1F3864"                          # bandas de sección, bordes de bloque
    color_texto_banda: Color = "#FFFFFF"
    color_cabecera_tabla: Color = "#DCE6F1"
    color_texto: Color = "#000000"
    color_lineas: Color = "#7F7F7F"
    color_barra: Color = "#2E75B6"                              # barras de las tareas del cronograma (la ruta crítica sigue en rojo)
    color_modulo: Color = "#F0F0F0"                             # fila de módulo del B-1
    color_fondo_pagina: Color = "#FFFFFF"                       # blanco = sin fondo
    filas_alternas: bool = False
    color_fila_alterna: Color = "#F3F6FA"
    grosor_lineas: float = Field(0.5, ge=0.2, le=2.0)
    margen_mm: float = Field(12.7, ge=6, le=30)
    encabezado: ZonaPagina = Field(default_factory=lambda: ZonaPagina(izquierda="{formulario} · {proyecto}"))
    pie: ZonaPagina = Field(default_factory=lambda: ZonaPagina(derecha="Página {pagina}", linea=False))
    logo: Literal["ninguno", "izquierda", "centro", "derecha"] = "ninguno"  # en el encabezado; pide el logo en Configuración
    logo_alto_mm: float = Field(14, ge=6, le=30)
    marca_agua: MarcaAgua = Field(default_factory=MarcaAgua)
    firma: bool = False                                         # al final del B-1: datos del proponente y espacio de firma


def _con(base: DisenoDef, **cambios) -> DisenoDef:
    return base.model_copy(update=cambios, deep=True)


_CLASICO = DisenoDef()

_PIE_COMPLETO = ZonaPagina(izquierda="{direccion} · Tel. {telefonos}", derecha="Página {pagina} de {paginas}")

# Cada diseño es una combinación pensada: letra + color principal (bandas) + celeste/tono suave en cabeceras + color de las barras
# del cronograma. Las bandas llevan texto blanco (contraste ≥ 7:1 en todos), y los tonos suaves de cabecera y módulo son claros.
PREDEFINIDOS: dict[str, tuple[str, str, DisenoDef]] = {
    "clasico": ("Clásico (DBC)", "El formato de siempre: azul oscuro y celeste, letra Arial.", _CLASICO),
    "licitacion": ("Licitación (con firma)", "El clásico en letra estrecha (cabe más), con datos de la empresa al pie, «Página x de y» y espacio de firma y sello.", _con(
        _CLASICO, letra="estrecha", tamano=8.5, firma=True,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "sobrio": ("Sobrio", "Blanco y negro con letra de imprenta (serif), con los datos de la empresa y espacio de firma.", _con(
        _CLASICO, letra="serif", tamano=8.5, color_principal="#222222", color_cabecera_tabla="#E6E6E6", color_modulo="#F2F2F2",
        color_lineas="#555555", color_barra="#404040", firma=True,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "ejecutivo": ("Ejecutivo", "Azul marino con tonos arena y letra Georgia: serio y de buena presencia, con logo a la derecha y firma.", _con(
        _CLASICO, letra="georgia", tamano=8.5, tamano_titulo=12, color_principal="#1B2A49", color_cabecera_tabla="#EADFC0",
        color_modulo="#F6F1E2", color_lineas="#8A8D91", color_barra="#3B5B92", logo="derecha", firma=True,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "elegante": ("Elegante", "Vino tinto sobre fondo crema con letra Palatino: para presentar a clientes particulares.", _con(
        _CLASICO, letra="palatino", tamano=8.5, tamano_titulo=12, color_principal="#6B1A2B", color_cabecera_tabla="#F1DDDF",
        color_modulo="#F9EEEF", color_lineas="#A8A29E", color_fondo_pagina="#FFFCF5", color_barra="#5B6B8C", firma=True,
        encabezado=ZonaPagina(izquierda="{empresa}", centro="{eslogan}", derecha="{proyecto}"),
        pie=ZonaPagina(izquierda="{telefonos} · {correo}", derecha="Página {pagina} de {paginas}"))),
    "moderno": ("Moderno", "Verde azulado, filas alternadas y el logo de la empresa a la izquierda.", _con(
        _CLASICO, letra="calibri", tamano=9, color_principal="#0F766E", color_cabecera_tabla="#CCFBF1", color_modulo="#ECFDF5",
        color_lineas="#94A3B8", color_barra="#0F766E", filas_alternas=True, color_fila_alterna="#F0FDFA", logo="izquierda", logo_alto_mm=12,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{proyecto}", linea=True),
        pie=ZonaPagina(izquierda="{telefonos} · {correo}", derecha="Página {pagina} de {paginas}", linea=True))),
    "ingenieria": ("Ingeniería", "Gris carbón con acento naranja de obra y letra Calibri: técnico, ordenado y con filas alternas.", _con(
        _CLASICO, letra="calibri", tamano=9, color_principal="#3F3F46", color_cabecera_tabla="#FCDCC2", color_modulo="#FFF1E5",
        color_lineas="#A1A1AA", color_barra="#52627A", filas_alternas=True, color_fila_alterna="#FAFAFA", logo="izquierda", logo_alto_mm=12,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "obra_verde": ("Obra verde", "Verde bosque con tonos suaves y letra Trebuchet: fresco, para obras civiles y de paisaje.", _con(
        _CLASICO, letra="trebuchet", tamano=8.5, color_principal="#2F5D3A", color_cabecera_tabla="#DCEBD3", color_modulo="#F0F6EB",
        color_lineas="#8CA38F", color_barra="#2F7D4A", filas_alternas=True, color_fila_alterna="#F6FAF3",
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{proyecto}"),
        pie=ZonaPagina(izquierda="{telefonos}", derecha="Página {pagina} de {paginas}"))),
    "tecnico": ("Técnico", "Azul acero y letra Consolas, con las cifras bien alineadas: para análisis de precios con muchos números.", _con(
        _CLASICO, letra="consolas", tamano=8, color_principal="#0B3C5D", color_cabecera_tabla="#D4E4F2", color_modulo="#EAF2F9",
        color_lineas="#7B8FA1", color_barra="#1F6FA5", filas_alternas=True, color_fila_alterna="#F4F8FB",
        encabezado=ZonaPagina(izquierda="{formulario} · {proyecto}", derecha="{fecha}"),
        pie=ZonaPagina(izquierda="{empresa}", derecha="Página {pagina} de {paginas}"))),
    "minimalista": ("Minimalista", "Gris suave, líneas finas y letra Segoe UI: mucho aire y poca tinta.", _con(
        _CLASICO, letra="segoe", tamano=8.5, color_principal="#374151", color_cabecera_tabla="#F3F4F6", color_modulo="#F9FAFB",
        color_lineas="#D1D5DB", color_barra="#4B5563", grosor_lineas=0.4, margen_mm=15,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{proyecto}", linea=False),
        pie=ZonaPagina(centro="{pagina} / {paginas}", linea=False))),
    "alto_contraste": ("Alto contraste (fotocopia)", "Solo negro, gris y blanco con líneas firmes: se lee bien al fotocopiar o imprimir en blanco y negro.", _con(
        _CLASICO, letra="verdana", tamano=8, color_principal="#000000", color_cabecera_tabla="#D0D0D0", color_modulo="#E8E8E8",
        color_lineas="#000000", color_barra="#000000", grosor_lineas=0.8,
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "confidencial": ("Confidencial", "Gris azulado sobrio con «CONFIDENCIAL» muy tenue al fondo de cada hoja.", _con(
        _CLASICO, letra="calibri", tamano=9, color_principal="#334155", color_cabecera_tabla="#E2E8F0", color_modulo="#F1F5F9",
        color_lineas="#94A3B8", color_barra="#475569",
        marca_agua=MarcaAgua(tipo="texto", texto="CONFIDENCIAL", color="#64748B", opacidad=0.06, tamano=80),
        encabezado=ZonaPagina(izquierda="{empresa}", derecha="{formulario} · {proyecto}"), pie=_PIE_COMPLETO)),
    "borrador": ("Borrador (marca de agua)", "El formato clásico con «BORRADOR» muy tenue al fondo de cada hoja.", _con(
        _CLASICO, marca_agua=MarcaAgua(tipo="texto", texto="BORRADOR", color="#808080", opacidad=0.07))),
}


def predefinido(codigo: str) -> DisenoDef:
    try:
        return PREDEFINIDOS[codigo][2].model_copy(deep=True)
    except KeyError as e:
        raise KeyError(f"No existe el diseño predefinido «{codigo}».") from e


def contexto_texto(empresa: Optional[dict], proyecto: dict, formulario: str, hoy: Optional[date] = None) -> dict[str, str]:
    """Valores de las variables (menos {pagina} y {paginas}, que pone el PDF al dibujar cada hoja)."""
    e = empresa or {}
    tels = e.get("telefonos") or []
    return {
        "empresa": e.get("nombre") or "", "nit": e.get("nit") or "", "direccion": e.get("direccion") or "",
        "ciudad": e.get("ciudad") or "", "telefonos": " / ".join(t for t in tels if t), "correo": e.get("correo") or "",
        "web": e.get("sitio_web") or "", "eslogan": e.get("eslogan") or "", "profesional": e.get("representante") or "",
        "cargo": e.get("cargo") or "", "registro": e.get("registro_profesional") or "",
        "proyecto": str(proyecto.get("nombre") or ""), "formulario": {"cronograma": "Cronograma", "tabla": "Presupuesto"}.get(formulario) or f"Formulario B-{formulario[-1]}",
        "fecha": (hoy or date.today()).strftime("%d/%m/%Y"),
    }


_VAR = re.compile(r"\{(\w+)\}")


def rellenar(plantilla: str, contexto: dict[str, str]) -> str:
    """Reemplaza {variable} por su valor. No usa str.format: solo nombres conocidos, nada de atributos ni índices."""
    return _VAR.sub(lambda m: contexto.get(m.group(1), m.group(0)), plantilla or "")


def hex_sin_almohadilla(color: str) -> str:
    return color.lstrip("#").upper()
