"""Conversión entre bolivianos y otra moneda, siempre con Decimal (el navegador solo muestra).

`tc` es SIEMPRE «bolivianos por 1 unidad de la otra moneda» (USD: 11,91). Así:  bolivianos = monto × tc   y   monto = bolivianos ÷ tc.
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Optional, Union

Numero = Union[Decimal, int, float, str]

# Un cambio fuera de esto casi seguro es un error de tipeo (o de lectura de una página). El guaraní vale ~0,0015 Bs; el dólar, ~12.
TC_MINIMO = Decimal("0.0000001")
TC_MAXIMO = Decimal("100000")


def a_decimal(valor: Numero) -> Decimal:
    """Texto, número o Decimal -> Decimal. Acepta coma decimal («11,91») y espacios; «1.234,56» se entiende como 1234,56."""
    if isinstance(valor, Decimal):
        return valor
    t = str(valor).strip().replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ValueError(f"«{valor}» no es un número.") from None


def validar_tc(valor: Numero) -> Decimal:
    """El cambio que escribe la persona (o lee la app): número finito y razonable."""
    v = a_decimal(valor)
    if not v.is_finite() or v <= 0:
        raise ValueError("El tipo de cambio debe ser un número mayor que cero.")
    if not (TC_MINIMO <= v <= TC_MAXIMO):
        raise ValueError("El tipo de cambio está fuera de lo razonable: revisa que sean bolivianos por 1 unidad de la moneda (p. ej. 11,91 por dólar).")
    return v


def redondear(valor: Decimal, decimales: int) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def bob_a_moneda(monto_bob: Numero, tc: Numero, decimales: Optional[int] = None) -> Decimal:
    """Bolivianos -> otra moneda. Sin `decimales` no se redondea (para seguir calculando sin perder precisión)."""
    r = a_decimal(monto_bob) / validar_tc(tc)
    return r if decimales is None else redondear(r, decimales)


def moneda_a_bob(monto: Numero, tc: Numero, decimales: Optional[int] = 4) -> Decimal:
    """Otra moneda -> bolivianos (por defecto a 4 decimales, que es como se guardan los precios)."""
    r = a_decimal(monto) * validar_tc(tc)
    return r if decimales is None else redondear(r, decimales)
