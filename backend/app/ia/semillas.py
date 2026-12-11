"""Valores de arranque de la IA. Solo se siembra lo que falta: nunca pisa lo que edite el administrador.

Los modelos arrancan APAGADOS a propósito: los precios de los proveedores cambian seguido y un precio viejo significa cobrar mal.
El administrador verifica la lista de precios vigente, ajusta y recién entonces activa cada nivel.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import ConfiguracionIa, ModeloIa

NIVELES = ("rapido", "estandar", "experto")
_NOTA = "Valor de ejemplo: verifica el modelo y su precio vigente antes de activar."
MODELOS_INICIALES = [
    dict(nivel="rapido", modelo_id="gemini-3.5-flash-lite", precio_entrada_usd="0.30", precio_salida_usd="2.50", nota="Precios tomados de Medic Bolivia. " + _NOTA),
    dict(nivel="estandar", modelo_id="gemini-3.5-flash", precio_entrada_usd="1.50", precio_salida_usd="9.00", nota="Precios tomados de Medic Bolivia. " + _NOTA),
    dict(nivel="experto", modelo_id="(definir)", precio_entrada_usd="0", precio_salida_usd="0", nota="Elige el modelo más capaz de la lista vigente."),
]


def sembrar(db: Session) -> int:
    n = 0
    if db.get(ConfiguracionIa, 1) is None:
        db.add(ConfiguracionIa(id=1))
        n += 1
    for datos in MODELOS_INICIALES:
        if db.scalar(select(ModeloIa).where(ModeloIa.nivel == datos["nivel"])) is None:
            db.add(ModeloIa(**datos, activo=False))
            n += 1
    if n:
        db.commit()
    return n
