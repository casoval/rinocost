"""Cálculo del precio de una suscripción. Funciones puras (sin base de datos), con Decimal y UN solo redondeo al final.

    lista  = precio mensual × meses
    acumular (por defecto): total = lista × (1 − descuento por duración) y luego la promoción sobre ese resultado
                            (si es un % se multiplica; si es un monto fijo se resta)
    mayor:                  se aplica solo el descuento que más ahorra (el de duración o la promoción), no los dos

El total nunca baja de 0. Los descuentos que se muestran se obtienen por RESTA, así que siempre suman exacto:
    lista − descuento_duracion − descuento_promocion == total
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

CENT = Decimal("0.01")
CIEN = Decimal(100)
COMBINAR = ("acumular", "mayor")
TIPOS_PROMO = ("porcentaje", "monto")


class ErrorPrecio(ValueError):
    pass


def dec(x) -> Decimal:
    """Convierte sin pasar por float (así 0.1 + 0.2 no ensucia los centavos)."""
    return x if isinstance(x, Decimal) else Decimal(str(x))


def redondear(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Promo:
    tipo: str  # porcentaje | monto
    valor: Decimal


@dataclass(frozen=True)
class Cotizacion:
    meses: int
    lista: Decimal
    descuento_duracion: Decimal
    descuento_promocion: Decimal
    total: Decimal

    @property
    def ahorro(self) -> Decimal:
        return self.lista - self.total


def _validar(precio_mensual: Decimal, meses: int, pct: Decimal, promo: Optional[Promo], combinar: str) -> None:
    if meses < 1:
        raise ErrorPrecio("Los meses deben ser al menos 1.")
    if precio_mensual < 0:
        raise ErrorPrecio("El precio no puede ser negativo.")
    if not (0 <= pct <= 100):
        raise ErrorPrecio("El descuento por duración debe estar entre 0 y 100.")
    if combinar not in COMBINAR:
        raise ErrorPrecio("combinar debe ser «acumular» o «mayor».")
    if promo is not None:
        if promo.tipo not in TIPOS_PROMO:
            raise ErrorPrecio("El tipo de promoción debe ser «porcentaje» o «monto».")
        if promo.valor < 0 or (promo.tipo == "porcentaje" and promo.valor > 100):
            raise ErrorPrecio("El valor de la promoción no es válido.")


def cotizar(precio_mensual, meses: int, descuento_duracion_pct=0, promo: Optional[Promo] = None, combinar: str = "acumular") -> Cotizacion:
    precio, pct = dec(precio_mensual), dec(descuento_duracion_pct)
    _validar(precio, meses, pct, promo, combinar)
    lista = redondear(precio * meses)
    tras_duracion = lista * (CIEN - pct) / CIEN

    if promo is None:
        crudo, usar_duracion = tras_duracion, True
    elif combinar == "acumular":
        crudo, usar_duracion = _con_promo(tras_duracion, promo), True
    else:  # mayor: se compara cuánto ahorra cada una sobre la lista y gana la que más
        ahorro_dur = lista - tras_duracion
        ahorro_promo = lista - _con_promo(lista, promo)
        if ahorro_dur >= ahorro_promo:
            crudo, usar_duracion = tras_duracion, True
            promo = None
        else:
            crudo, usar_duracion = _con_promo(lista, promo), False

    total = redondear(max(crudo, Decimal(0)))
    ahorro_total = lista - total
    desc_dur = min(redondear(lista - tras_duracion), ahorro_total) if usar_duracion else Decimal("0.00")
    return Cotizacion(meses, lista, desc_dur, ahorro_total - desc_dur if promo is not None else Decimal("0.00"), total)


def _con_promo(base: Decimal, promo: Promo) -> Decimal:
    if promo.tipo == "porcentaje":
        return base * (CIEN - promo.valor) / CIEN
    return max(base - promo.valor, Decimal(0))


def sumar_meses(d: datetime, n: int) -> datetime:
    """Suma n meses de calendario; si el día no existe en el mes destino se usa el último (31 ene + 1 mes = 28 feb)."""
    m = d.month - 1 + n
    anio, mes = d.year + m // 12, m % 12 + 1
    ultimo = (datetime(anio + (mes == 12), mes % 12 + 1, 1) - datetime(anio, mes, 1)).days
    return d.replace(year=anio, month=mes, day=min(d.day, ultimo))
