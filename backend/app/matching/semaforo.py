"""Semáforo único de confianza.

Antes había dos escalas: el vínculo con la biblioteca (alta | media | baja) y las líneas (exacta | equivalente | supuesta).
Ahora ambas se muestran con UN solo semáforo, de más a menos confiable:

- verde:    dato real: el mismo recurso, una equivalencia confirmada, o lo escribió la persona.
- amarillo: suposición razonable: nombre parecido, APU parecido, o cantidad tomada de otro APU de tu biblioteca.
- naranja:  estimación estadística (mediana de tus APU, con rango).
- rojo:     sin respaldo suficiente: se usó un valor general (otra unidad, o solo el tipo de recurso). Revísalo.

Internamente las clases siguen existiendo (exacta, equivalente, supuesta, estimada, por_defecto); este módulo solo las traduce.
"""
from __future__ import annotations

from typing import Iterable, Optional

VERDE, AMARILLO, NARANJA, ROJO = "verde", "amarillo", "naranja", "rojo"
SEMAFOROS = (VERDE, AMARILLO, NARANJA, ROJO)  # de más a menos confiable
_RANGO = {VERDE: 3, AMARILLO: 2, NARANJA: 1, ROJO: 0}

ETIQUETAS = {
    VERDE: "Confiable",
    AMARILLO: "Suposición razonable",
    NARANJA: "Estimación estadística",
    ROJO: "Sin respaldo: revisar",
}

_DE_CLASE = {"exacta": VERDE, "equivalente": VERDE, "supuesta": AMARILLO, "estimada": NARANJA, "por_defecto": ROJO}
_DE_VINCULO = {"alta": VERDE, "media": AMARILLO, "baja": NARANJA}


def de_clase(clase: Optional[str]) -> Optional[str]:
    """Clase de una línea (exacta | equivalente | supuesta | estimada | por_defecto) -> semáforo. None si no hay clase."""
    return _DE_CLASE.get(clase) if clase else None


def de_vinculo(confianza: Optional[str]) -> Optional[str]:
    """Confianza del vínculo ítem-APU (alta | media | baja) -> semáforo."""
    return _DE_VINCULO.get(confianza) if confianza else None


def peor(*semaforos: Optional[str]) -> Optional[str]:
    """El menos confiable de varios semáforos (None = sin dato: no cuenta)."""
    validos = [s for s in semaforos if s in _RANGO]
    return min(validos, key=_RANGO.__getitem__) if validos else None


def peor_de(semaforos: Iterable[Optional[str]]) -> Optional[str]:
    return peor(*semaforos)
