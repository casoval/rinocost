"""Pasa los datos técnicos que el lector de especificaciones extrajo del pliego (texto) a valores que las calculadoras pueden precargar."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Optional

from . import mezclas


def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _numero(t: str) -> Optional[Decimal]:
    try:
        return Decimal(t.replace(",", "."))
    except InvalidOperation:
        return None


def interpretar(datos: list[dict]) -> dict:
    """`datos`: [{tipo, valor, pagina, fragmento}] de un ítem. Devuelve lo que se pudo interpretar; lo demás se ignora."""
    out: dict = {"dosificaciones": [], "espesores": [], "cemento_minimo": None, "rendimientos": [], "resistencias": []}
    vistos: set = set()
    for d in datos:
        tipo, valor, pagina = d.get("tipo"), str(d.get("valor") or ""), d.get("pagina")
        if not isinstance(tipo, str):   # un dato mal formado se ignora, no rompe la petición
            continue
        pagina = pagina if isinstance(pagina, int) and not isinstance(pagina, bool) else None
        if (tipo, valor) in vistos:
            continue
        vistos.add((tipo, valor))
        if tipo == "dosificacion":
            try:
                partes = mezclas.parsear_dosificacion(valor)
            except ValueError:
                continue
            out["dosificaciones"].append({"valor": valor, "partes": [str(x) for x in partes], "pagina": pagina})
        elif tipo == "espesor":
            m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*(cm|mm)\s*$", valor, re.IGNORECASE)
            n = _numero(m.group(1)) if m else None
            if n is not None:
                metros = n / (Decimal(100) if m.group(2).lower() == "cm" else Decimal(1000))
                out["espesores"].append({"valor": valor, "metros": str(metros), "pagina": pagina})
        elif tipo == "resistencia":
            m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*(kg/cm2|mpa)\s*$", valor, re.IGNORECASE)
            n = _numero(m.group(1)) if m else None
            if n is not None:
                mpa = m.group(2).lower() == "mpa"
                kgcm2 = n * Decimal("10.19716") if mpa else n
                out["resistencias"].append({"valor": valor, "kg_cm2": str(kgcm2.quantize(Decimal("0.1"))), "mpa": str((n if mpa else n / Decimal("10.19716")).quantize(Decimal("0.1"))), "pagina": pagina})
        elif tipo == "cemento_minimo" and out["cemento_minimo"] is None:
            m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*kg", valor, re.IGNORECASE)
            n = _numero(m.group(1)) if m else None
            if n is not None:
                out["cemento_minimo"] = {"kg_m3": str(n), "pagina": pagina}
        elif tipo == "rendimiento_declarado":
            m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*(m2|m²|m3|m³|ml|m)\s+por\s+(.+)$", valor, re.IGNORECASE)
            n = _numero(m.group(1)) if m else None
            if n is None:
                continue
            por = _sin_tildes(m.group(3))
            clase = ("jornada" if re.search(r"dia|jornada|jornal", por) else "hora" if "hora" in por else "galon" if "galon" in por
                     else "litro" if re.search(r"\blitro|\blt\b|\bl\b", por) else "kg" if re.search(r"\bkg|kilo", por) else "bolsa" if "bolsa" in por else "otro")
            out["rendimientos"].append({"valor": valor, "cantidad": str(n), "unidad": m.group(2).lower().replace("²", "2").replace("³", "3"), "por": clase,
                                        "pagina": pagina})
    return out
