"""Libro de créditos. Solo se agregan filas; el saldo (credito_cuenta) es la suma del libro y se mueve en la MISMA transacción.

  * Un descuento es una resta CONDICIONAL en SQL (`saldo >= monto`): dos tareas a la vez no pueden gastar el mismo saldo
    y el saldo no puede quedar negativo, sin depender de bloqueos de filas (sirve igual en SQLite y PostgreSQL).
  * Cada movimiento puede llevar una `clave` única: repetir la misma operación (un reintento) devuelve el movimiento ya hecho
    en lugar de cobrar o acreditar dos veces.
  * Quien llama confirma (commit). Estas funciones solo hacen flush.
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db.models import ConfiguracionIa, CreditoCuenta, CreditoMovimiento
from .costos import dec

_CRED = Decimal("0.0001")
TIPOS = ("recarga", "bono", "reserva", "consumo", "liberacion", "reembolso", "ajuste")


class SaldoInsuficiente(Exception):
    def __init__(self, necesario: Decimal, disponible: Decimal):
        super().__init__(f"Saldo insuficiente: se necesitan {necesario} créditos y hay {disponible}.")
        self.necesario, self.disponible = necesario, disponible


def _q(v) -> Decimal:
    return dec(v).quantize(_CRED, ROUND_HALF_UP)


def asegurar_cuenta(db: Session, usuario_id: int) -> CreditoCuenta:
    """Crea la cuenta de créditos la primera vez y le da el bono de bienvenida (una sola vez, por clave)."""
    c = db.scalar(select(CreditoCuenta).where(CreditoCuenta.usuario_id == usuario_id))
    if c is not None:
        return c
    c = CreditoCuenta(usuario_id=usuario_id, saldo=0)
    db.add(c)
    db.flush()
    cfg = db.get(ConfiguracionIa, 1)
    bono = _q(cfg.bono_bienvenida_creditos) if cfg else Decimal(0)
    if bono > 0:
        mover(db, usuario_id, bono, "bono", referencia="Bono de bienvenida", clave=f"bono:{usuario_id}")
    return c


def saldo(db: Session, usuario_id: int) -> Decimal:
    v = db.scalar(select(CreditoCuenta.saldo).where(CreditoCuenta.usuario_id == usuario_id))  # columna, no objeto: siempre el valor fresco
    return _q(v) if v is not None else Decimal(0)


def mover(db: Session, usuario_id: int, delta, tipo: str, *, uso_id: Optional[int] = None, referencia: Optional[str] = None,
          clave: Optional[str] = None, creado_por: Optional[int] = None) -> CreditoMovimiento:
    """Suma (delta > 0) o resta (delta < 0) créditos y deja el movimiento en el libro. Con `clave` repetida devuelve el ya hecho."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de movimiento desconocido: {tipo}")
    delta = _q(delta)
    if clave:
        previo = db.scalar(select(CreditoMovimiento).where(CreditoMovimiento.clave == clave))
        if previo is not None:
            return previo
    asegurar = db.scalar(select(CreditoCuenta).where(CreditoCuenta.usuario_id == usuario_id))
    if asegurar is None:
        asegurar_cuenta(db, usuario_id)
        if clave and (previo := db.scalar(select(CreditoMovimiento).where(CreditoMovimiento.clave == clave))) is not None:
            return previo  # el bono de bienvenida se acreditó al crear la cuenta
    cond = CreditoCuenta.usuario_id == usuario_id
    if delta < 0:
        cond = cond & (CreditoCuenta.saldo >= -delta)
    res = db.execute(update(CreditoCuenta).where(cond).values(saldo=CreditoCuenta.saldo + delta).execution_options(synchronize_session=False))
    if res.rowcount == 0:
        raise SaldoInsuficiente(-delta, saldo(db, usuario_id))
    despues = saldo(db, usuario_id)
    m = CreditoMovimiento(usuario_id=usuario_id, tipo=tipo, creditos=delta, saldo_despues=despues, uso_id=uso_id, referencia=referencia, clave=clave,
                          creado_por=creado_por)
    db.add(m)
    db.flush()
    return m
