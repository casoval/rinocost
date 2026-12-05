"""Tamaños de papel y orientación de las hojas de los formularios B-1 y B-2 (PDF y Excel).

Una sola fuente para los dos exportadores, para que «Oficio» o «Doble carta» signifiquen lo mismo en ambos.
"""
from __future__ import annotations

from typing import Literal, Optional

from reportlab.lib.pagesizes import A4, letter

PapelFormulario = Literal["carta", "a4", "oficio", "doble_carta"]
OrientacionPagina = Literal["vertical", "horizontal"]

# Medidas en puntos (1 pulgada = 72 pt), con la hoja en vertical (ancho, alto).
PAPELES: dict[str, tuple[float, float]] = {
    "carta": letter,              # 8,5 × 11 pulg.  (21,6 × 27,9 cm)
    "a4": A4,                     # 21 × 29,7 cm
    "oficio": (612.0, 936.0),     # 8,5 × 13 pulg.  (21,6 × 33 cm)
    "doble_carta": (792.0, 1224.0),  # 11 × 17 pulg. (tabloide)
}

# Código de papel de Excel (hoja de cálculo ECMA-376): 1 Carta, 3 Tabloide 11 × 17, 9 A4, 14 Folio 8,5 × 13 pulg.
CODIGO_EXCEL: dict[str, int] = {"carta": 1, "a4": 9, "oficio": 14, "doble_carta": 3}

ORIENTACIONES = ("vertical", "horizontal")


def _validar(papel: str, orientacion: Optional[str]) -> None:
    if papel not in PAPELES:
        raise ValueError(f"Papel no válido: {papel!r}. Use carta, a4, oficio o doble_carta.")
    if orientacion is not None and orientacion not in ORIENTACIONES:
        raise ValueError(f"Orientación no válida: {orientacion!r}. Use vertical u horizontal.")


def tamano_pagina(papel: str = "carta", orientacion: str = "vertical") -> tuple[float, float]:
    """(ancho, alto) en puntos de la hoja ya girada según la orientación."""
    _validar(papel, orientacion)
    ancho, alto = PAPELES[papel]
    return (alto, ancho) if orientacion == "horizontal" else (ancho, alto)


def validar_excel(papel: Optional[str], orientacion: Optional[str]) -> None:
    """El Excel acepta papel u orientación vacíos (se conserva la configuración de cada hoja)."""
    _validar(papel or "carta", orientacion)
