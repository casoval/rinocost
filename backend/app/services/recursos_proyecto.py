"""Edición en lista de los recursos de un proyecto: renombrar, cambiar unidad o tipo, unificar y quitar.

Un recurso es el conjunto de líneas de APU con la misma clave (tipo + nombre). Todo o nada: se valida antes de tocar."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.orm import Session

from ..db.models import Proyecto
from . import apu as apu_srv, unidades

_SEIS, _CUATRO = Decimal("0.000001"), Decimal("0.0001")


def editar(db: Session, proyecto: Proyecto, claves: list[str], nombre: Optional[str] = None, unidad: Optional[str] = None,
           tipo: Optional[str] = None, precio_de: Optional[str] = None, factores: Optional[dict[str, str]] = None,
           quitar: bool = False) -> None:
    """`factores[clave] = F`: 1 unidad anterior de ese recurso son F unidades nuevas (cantidad × F, precio ÷ F)."""
    elegidas = set(claves)
    todas = apu_srv._lineas_del_proyecto(db, proyecto.id)
    clave_de = {l.id: apu_srv.clave_recurso(l.tipo, l.descripcion) for l in todas}
    lineas = [l for l in todas if clave_de[l.id] in elegidas]
    if not elegidas or elegidas - {clave_de[l.id] for l in lineas}:
        raise LookupError("Alguno de esos recursos ya no está en los APU del proyecto.")
    apu_ids = {l.apu_id for l in lineas}

    if quitar:
        for l in lineas:
            l.apu.lineas.remove(l)
    else:
        if nombre is not None:
            nombre = " ".join(nombre.split())
            if not nombre or len(nombre) > 300:
                raise ValueError("Escribe un nombre de hasta 300 letras.")
        if tipo is not None and tipo not in apu_srv._TIPOS:
            raise ValueError("Tipo de recurso no válido.")
        if unidad is not None and len(unidad.strip()) > 20:
            raise ValueError("La unidad admite hasta 20 letras.")
        ajenas = {clave_de[l.id] for l in todas if clave_de[l.id] not in elegidas}
        for l in lineas:
            if apu_srv.clave_recurso(tipo or l.tipo, nombre or l.descripcion) in ajenas:
                raise ValueError(f"Ya existe «{nombre or l.descripcion}». Márcalo junto con este y usa «Unificar».")

        escala = {}
        for clave, texto in (factores or {}).items():
            f = apu_srv._num(texto, _SEIS, "La equivalencia")
            if f is None or f <= 0:
                raise ValueError("La equivalencia debe ser mayor que cero.")
            escala[clave] = f

        # El precio elegido se lee antes de convertir nada.
        precio = None
        if precio_de is not None:
            origen = [l for l in lineas if clave_de[l.id] == precio_de and l.precio_unitario is not None]
            if len({Decimal(l.precio_unitario) for l in origen}) != 1:
                raise ValueError("Ese recurso no tiene un precio único: fíjalo primero en la lista.")
            f = escala.get(precio_de, Decimal(1))
            precio = ((Decimal(origen[0].precio_unitario) / f).quantize(_CUATRO, rounding=ROUND_HALF_UP),
                      origen[0].moneda_origen if f == 1 else None, origen[0].monto_origen if f == 1 else None)

        for l in lineas:
            f = escala.get(clave_de[l.id], Decimal(1))
            if f != 1:
                if l.cantidad is not None:
                    l.cantidad = (Decimal(l.cantidad) * f).quantize(_SEIS, rounding=ROUND_HALF_UP)
                if l.precio_unitario is not None:
                    l.precio_unitario = (Decimal(l.precio_unitario) / f).quantize(_CUATRO, rounding=ROUND_HALF_UP)
                l.moneda_origen = l.monto_origen = None
                l.valores_base = None  # los valores por defecto estaban en la unidad anterior
            if precio is not None:
                if f == 1:
                    apu_srv._guardar_base(l)
                l.precio_unitario, l.moneda_origen, l.monto_origen = precio
                apu_srv._dato_de_la_persona(l, "precio")
            if tipo is not None and tipo != l.tipo:
                l.tipo, l.recurso_id = tipo, None
            if nombre is not None:
                l.descripcion = nombre
            if unidad is not None:
                unidades.registrar(db, l.tipo, unidad)
                l.unidad = unidad.strip()  # tal como se escribió: sin pasarla a la forma del catálogo
            apu_srv._estado_linea(l)

    db.flush()
    apu_srv._recalcular_apus(db, apu_ids)
    db.commit()


def proponer_precios(db: Session, proyecto: Proyecto) -> list[dict]:
    """Vista previa de «Unificar precios»: qué precio quedaría en cada recurso. No guarda nada."""
    def leer() -> dict[str, list]:
        grupos: dict[str, list] = {}
        for l in apu_srv._lineas_del_proyecto(db, proyecto.id):
            grupos.setdefault(apu_srv.clave_recurso(l.tipo, l.descripcion), []).append(l)
        return grupos

    def precio(l):
        return None if l.precio_unitario is None else Decimal(l.precio_unitario)

    def texto(v: Decimal) -> str:
        return format(v.normalize(), "f")

    grupos = leer()
    antes = {l.id: precio(l) for lineas in grupos.values() for l in lineas}
    salida = []
    try:
        apu_srv.unificar_precios_recursos(db, proyecto, confirmar=False)
        for clave, lineas in grupos.items():
            actuales = {antes[l.id] for l in lineas}
            cambiadas = [l for l in lineas if antes[l.id] != precio(l)]
            if len(actuales) == 1 and None not in actuales and not cambiadas:
                continue
            despues = {precio(l) for l in lineas} - {None}
            nota = next((t for l in cambiadas for t in (l.fuente or "").split(" · ") if t.startswith("Precio unificado")), "")
            salida.append({
                "clave": clave, "nombre": lineas[0].descripcion, "unidad": lineas[0].unidad or "",
                "actuales": [texto(v) for v in sorted(actuales - {None})], "faltan": None in actuales,
                "propuesto": texto(next(iter(despues))) if len(despues) == 1 else None,
                "motivo": nota or "Sin propuesta segura: escribe el precio.",
            })
    finally:
        db.rollback()
    return salida


def aplicar_precios(db: Session, proyecto: Proyecto, precios: dict[str, str]) -> None:
    """Guarda solo los precios que la persona aprobó (en Bs). Todo o nada."""
    for clave, valor in precios.items():
        if not valor.strip():
            raise ValueError("Hay un precio vacío.")
        apu_srv.fijar_precio_recurso(db, proyecto, clave, valor, confirmar=False)
    db.commit()
