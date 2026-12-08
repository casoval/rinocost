"""Encofrado: madera (m³ y pies tablares) y puntillas por m² de molde, o por m³ de hormigón según la forma del elemento.

Base: las «normas de consumo para encofrado» (madera por m² para un uso y para tres usos, y puntilla por m²). La madera para N usos es la de un uso
dividida entre N (la columna de tres usos de la norma es el consumo de un uso ÷ 3). Esas normas ya incluyen sus desperdicios.
Por m³ de hormigón: m² de molde en contacto por m³, que sale de la geometría (columna 2(b+h)/(b·h), viga (b+2h)/(b·h), losa 1/e, muro 2/e, zapata 2(a+b)/(a·b)).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, Param, aviso, fmt, valor_positivo
from ..matching.estimacion import normalizar_unidad

D = Decimal
PIES_TABLARES_POR_M3 = D(1) / D("0.002359737")   # 1 pie tablar = 144 pulg³ = 2.359,737 cm³
_NORMA = ("Normas de consumo de encofrado (madera por m² y puntilla)", "https://es.scribd.com/document/615530206/Libro")
_USOS = ("Tablero de encofrado: número de puestas (catálogo de fabricante)", "https://www.interempresas.net/FeriaVirtual/Catalogos_y_documentos/84988/CATALOGO_VIGAS-y-TABLEROS_ES.pdf")

# clave: (nombre, madera m³/m² con un uso, puntilla kg/m², dimensiones que pide para pasar a m³ de hormigón)
ELEMENTOS = {
    "cimiento_aislado": ("Cimiento aislado (zapata)", D("0.071"), D("0.69"), ("a", "b")),
    "cimiento_corrido": ("Cimiento corrido", D("0.047"), D("0.46"), ("b",)),
    "columna": ("Columna cuadrada o rectangular", D("0.083"), D("0.81"), ("b", "h")),
    "columna_circular": ("Columna circular o poligonal", D("0.094"), D("0.92"), ("d",)),
    "muro": ("Muro recto", D("0.061"), D("0.60"), ("e",)),
    "muro_curvo": ("Muro curvo", D("0.071"), D("0.69"), ("e",)),
    "viga": ("Viga o cabezal cuadrado o rectangular", D("0.094"), D("0.92"), ("b", "h")),
    "viga_cerramento": ("Viga o cabezal de cerramiento", D("0.047"), D("0.46"), ("b", "h")),
    "losa": ("Losa plana o rampa", D("0.083"), D("0.18"), ("e",)),
}
MATERIALES = {"madera": "Madera (norma de consumo)", "tablero": "Tablero o panel reutilizable"}
ETIQUETAS_DIMS = {"a": "Lado a de la zapata (m)", "b": "Ancho b (m)", "h": "Alto h (m)", "d": "Diámetro (m)", "e": "Espesor (m)"}


def contacto_por_m3(elemento: str, dims: dict) -> Decimal:
    """m² de molde en contacto con el hormigón por cada m³ de hormigón."""
    if elemento not in ELEMENTOS:
        raise ValueError("Elemento no válido para el encofrado.")
    pedidas = ELEMENTOS[elemento][3]
    v = {k: valor_positivo(dims.get(k), ETIQUETAS_DIMS[k].split(" (")[0].lower()) for k in pedidas}
    if elemento == "columna" or elemento == "cimiento_aislado":
        a, b = (v["b"], v["h"]) if elemento == "columna" else (v["a"], v["b"])
        return 2 * (a + b) / (a * b)
    if elemento in ("viga", "viga_cerramento"):
        return (v["b"] + 2 * v["h"]) / (v["b"] * v["h"])   # fondo y dos costados; la losa cierra la cara de arriba
    if elemento == "columna_circular":
        return D(4) / v["d"]
    if elemento in ("muro", "muro_curvo"):
        return D(2) / v["e"]
    if elemento == "losa":
        return D(1) / v["e"]
    return D(2) / v["b"]   # cimiento corrido: dos costados


def definiciones(elemento: str, material: str) -> list[Param]:
    if elemento not in ELEMENTOS:
        raise ValueError("Elemento no válido para el encofrado.")
    if material not in MATERIALES:
        raise ValueError("Material no válido: usa madera o tablero.")
    nombre, madera, puntilla, _ = ELEMENTOS[elemento]
    if material == "tablero":
        return [Param("usos_tablero", "Número de usos del tablero", D(15), D(5), D(30), "usos",
                      "Los catálogos dan de 5 a 15, de 15 a 30 y de 20 a 80 puestas según el tablero: usa el de tu proveedor.", (_USOS,))]
    return [
        Param("madera_un_uso", f"Madera por m² de {nombre.lower()} con un solo uso", madera, madera, madera, "m³/m²", "De las normas de consumo; ya incluye desperdicios.", (_NORMA,)),
        Param("usos", "Número de usos de la madera", D(3), D(1), D(5), "usos", "La norma da la columna de tres usos; con más usos baja el consumo de madera.", (_NORMA,)),
        Param("puntilla", "Puntilla por m² de encofrado", puntilla, puntilla, puntilla, "kg/m²", "De las normas de consumo.", (_NORMA,)),
    ]


def calcular(*, elemento: str, material: str, unidad_item: str, dims: dict, p: dict, desperdicio_pct=D(0), descripcion: str = "") -> Calculo:
    u = normalizar_unidad(unidad_item)
    if u == "m2":
        contacto, base = D(1), "1 m² de molde"
    elif u == "m3":
        contacto = contacto_por_m3(elemento, dims)
        base = f"{fmt(contacto, 3)} m² de molde por m³ de hormigón"
    else:
        raise ValueError("Este cálculo es para ítems en m² de encofrado o en m³ de hormigón.")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    mult = 1 + Decimal(desperdicio_pct) / 100
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    nombre = ELEMENTOS[elemento][0]
    resumen = [("Molde en contacto por unidad del ítem", f"{fmt(contacto, 3)} m²")]
    if material == "tablero":
        usos = valor_positivo(p["usos_tablero"], "los usos del tablero")
        m2 = contacto * mult / usos
        return ([Linea("tablero", "material", descripcion.strip() or f"Tablero de encofrado ({nombre.lower()})", "m2", {"m2": m2},
                       f"{fmt(contacto, 3)} m² de molde{desp} ÷ {fmt(usos, 0)} usos = {fmt(m2, 4)} m² de tablero por {unidad_item}")], resumen, [])
    usos = valor_positivo(p["usos"], "los usos de la madera")
    madera = valor_positivo(p["madera_un_uso"], "el consumo de madera")
    puntilla = valor_positivo(p["puntilla"], "la puntilla", permitir_cero=True)
    m3 = contacto * madera / usos * mult
    pt = m3 * PIES_TABLARES_POR_M3
    kg = contacto * puntilla * mult
    resumen.append(("Madera por m² con estos usos", f"{fmt(madera / usos, 4)} m³ ({fmt(madera / usos * PIES_TABLARES_POR_M3, 2)} pies tablares)"))
    lineas = [Linea("madera", "material", descripcion.strip() or f"Madera para encofrado ({nombre.lower()})", "m3", {"m3": m3, "pt": pt},
                    f"{base} × {fmt(madera, 3)} m³/m² ÷ {fmt(usos, 0)} usos{desp} = {fmt(m3, 5)} m³ = {fmt(pt, 3)} pies tablares por {unidad_item}"),
              Linea("puntilla", "material", "Puntilla (clavos)", "kg", {"kg": kg}, f"{fmt(contacto, 3)} m² × {fmt(puntilla, 2)} kg/m²{desp} = {fmt(kg, 4)} kg por {unidad_item}")]
    return lineas, resumen, []
