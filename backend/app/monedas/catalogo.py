"""Monedas que ofrece la app. Son datos casi fijos, por eso viven aquí y no en una tabla."""
from dataclasses import dataclass
from typing import Optional

BASE = "BOB"
DOLAR = "USD"


@dataclass(frozen=True)
class MonedaDef:
    codigo: str
    nombre: str
    simbolo: str
    decimales: int
    letras: str  # cómo se escribe en el importe en letras: «Doce 50/100 Dólares Americanos»
    pais: str


CATALOGO: tuple[MonedaDef, ...] = (
    MonedaDef("BOB", "Boliviano", "Bs", 2, "Bolivianos", "Bolivia"),
    MonedaDef("USD", "Dólar estadounidense", "US$", 2, "Dólares Americanos", "Estados Unidos"),
    MonedaDef("EUR", "Euro", "€", 2, "Euros", "Eurozona"),
    MonedaDef("PEN", "Sol", "S/", 2, "Soles", "Perú"),
    MonedaDef("CLP", "Peso chileno", "CLP$", 0, "Pesos Chilenos", "Chile"),
    MonedaDef("ARS", "Peso argentino", "AR$", 2, "Pesos Argentinos", "Argentina"),
    MonedaDef("BRL", "Real", "R$", 2, "Reales", "Brasil"),
    MonedaDef("PYG", "Guaraní", "₲", 0, "Guaraníes", "Paraguay"),
    MonedaDef("COP", "Peso colombiano", "COL$", 2, "Pesos Colombianos", "Colombia"),
    MonedaDef("MXN", "Peso mexicano", "MX$", 2, "Pesos Mexicanos", "México"),
    MonedaDef("VES", "Bolívar", "Bs.S", 2, "Bolívares", "Venezuela"),
)
_POR_CODIGO = {m.codigo: m for m in CATALOGO}


def obtener(codigo: Optional[str]) -> MonedaDef:
    c = (codigo or BASE).strip().upper()
    if c not in _POR_CODIGO:
        raise ValueError(f"Moneda no disponible: «{codigo}». Elige una de: {', '.join(_POR_CODIGO)}.")
    return _POR_CODIGO[c]


def existe(codigo: Optional[str]) -> bool:
    return (codigo or "").strip().upper() in _POR_CODIGO
