"""Cálculo de costos de la IA. Funciones puras con Decimal: el modelo nunca hace aritmética, y aquí tampoco hay base de datos.

  costo real (USD) = tokens_entrada × precio_entrada / 1M  +  tokens_salida × precio_salida / 1M
  créditos         = costo real × tipo de cambio × margen ÷ bs_por_credito      (se redondea UNA sola vez, hacia arriba)
"""
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

D = Decimal
MILLON = D(1_000_000)
_CRED = D("0.0001")
_USD = D("0.000001")


def dec(v) -> Decimal:
    return v if isinstance(v, Decimal) else D(str(v))


def costo_usd(tokens_entrada: int, tokens_salida: int, precio_entrada: object, precio_salida: object) -> Decimal:
    bruto = (D(tokens_entrada) * dec(precio_entrada) + D(tokens_salida) * dec(precio_salida)) / MILLON
    return bruto.quantize(_USD, ROUND_HALF_UP)


def creditos(costo: Decimal, tipo_cambio: object, margen: object, bs_por_credito: object) -> Decimal:
    """Se redondea hacia arriba a 4 decimales: nunca se cobra de menos por el redondeo."""
    bs = dec(costo) * dec(tipo_cambio) * dec(margen)
    return (bs / dec(bs_por_credito)).quantize(_CRED, ROUND_CEILING)


def estimar_tokens(texto: str) -> int:
    """Estimación prudente (sobreestima) para reservar saldo ANTES de llamar: ~3 caracteres por token en español técnico."""
    return len(texto) // 3 + 8
