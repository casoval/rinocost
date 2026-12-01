"""Conocimiento del rubro de la construcción (Bolivia): lo que una persona del oficio sabe y una comparación de palabras no.

Tres capas, de más a menos segura:
- SINONIMOS: nombres distintos de EXACTAMENTE lo mismo (hormigonera = mezcladora). Un dato que sale de aquí se marca «equivalente».
- AFINES:    cosas de la misma familia que cumplen la misma función pero no son idénticas (tubo corrugado ~ tubo conduit).
             Se marcan «suposición».
- OFICIOS / NIVELES: un oficio que la biblioteca no trae (Pintor) se puede tomar del nivel de oficial especializado que sí trae
             («Especialista»). Se marca «suposición».
Todo se compara con los nombres ya normalizados (sin tildes, mayúsculas ni palabras vacías), por igualdad de palabras: «cemento
blanco» NO es «cemento portland» aunque comparta una palabra. Para agregar conocimiento basta una línea en las listas de abajo;
lo que la persona confirma en la app (tabla de equivalencias) se suma a esto y tiene prioridad.
"""
from __future__ import annotations

from typing import Optional

from .texto import preparar


def _clave(nombre: str) -> str:
    return " ".join(preparar(nombre).tokens)


# Cada grupo: nombres de lo mismo. El orden importa: si la biblioteca trae varios, se prefiere el primero.
SINONIMOS: dict[str, list[list[str]]] = {
    "equipo": [
        ["mezcladora", "hormigonera", "mezcladora de hormigon", "mezcladora de cemento", "concretera"],
        ["vibradora de hormigon", "vibrador de hormigon", "vibradora", "vibrador", "vibrador de inmersion"],
        ["volqueta", "volquete", "camion volqueta", "camion volquete"],
        ["retroexcavadora", "retro excavadora"],
        ["motoniveladora", "moto niveladora"],
        ["cargador frontal", "cargadora frontal", "pala cargadora"],
        ["camion cisterna", "cisterna"],
        ["andamio", "andamiaje"],
        ["herramientas menores", "herramienta menor", "herramientas", "herramienta"],
        ["compresora", "compresor", "compresor de aire"],
        ["martillo neumatico", "martillo demoledor", "martillo rompedor", "rompedora"],
        ["equipo de soldadura", "maquina de soldar", "soldadora", "equipo de soldar"],
    ],
    "material": [
        ["fierro corrugado", "acero corrugado", "acero estructural", "acero de refuerzo", "fierro de construccion",
         "barra corrugada", "acero en barra", "fierro estructural", "acero para hormigon armado"],
        ["pintura sintetica", "pintura al oleo", "esmalte sintetico", "pintura esmalte", "pintura de aceite"],
        ["pintura latex", "latex", "pintura al agua"],
        ["grava", "ripio", "grava comun", "ripio comun", "agregado grueso"],
        ["arena comun", "arena corriente", "arena natural"],
        ["alambre de amarre", "alambre negro", "alambre recocido"],
        ["madera de construccion", "madera para encofrado", "madera de encofrado"],
        ["teflon", "cinta teflon", "cinta de teflon", "cinta sellante teflon"],
        ["cemento portland", "cemento"],
        ["agua", "agua potable"],
    ],
    "mano_obra": [
        ["electricista", "oficial electricista", "tecnico electricista", "instalador electrico"],
        ["plomero", "oficial plomero", "tecnico plomero", "gasfitero", "instalador sanitario"],
        ["carpintero", "oficial carpintero", "carpintero de obra"],
        ["pintor", "oficial pintor", "pintor de obra"],
        ["albanil", "oficial albanil", "oficial de albanileria"],
        ["fierrista", "armador", "armador de fierro", "armador de acero"],
        ["soldador", "oficial soldador"],
        ["ceramista", "colocador de ceramica", "colocador de revestimiento ceramico"],
        ["chofer", "conductor"],
        ["topografo", "oficial topografo"],
    ],
}

# Familias: misma función, no idénticos. Siempre «suposición».
AFINES: dict[str, list[list[str]]] = {
    "equipo": [
        ["plancha compactadora", "compactadora vibratoria", "placa vibratoria", "rana compactadora", "compactadora"],
        ["rodillo compactador", "rodillo vibratorio", "compactador de rodillo"],
    ],
    "material": [
        ["tubo conduit", "tubo pvc conduit", "tubo corrugado", "ducto corrugado", "manguera corrugada"],
        ["masilla", "masilla para madera", "masa corrida", "masilla para pared"],
        ["barniz para madera", "barniz cristal", "barniz"],
        ["porcelanato", "ceramica esmaltada", "ceramica esmaltada nacional", "ceramica esmaltada nacional para pared pei ii",
         "ceramica nacional", "ceramica", "gres porcelanico"],
    ],
    "mano_obra": [],
}

# Oficios: quien hace un trabajo concreto (ya sin tildes ni «ñ» tal como los deja la normalización).
OFICIOS = {
    "pintor", "plomero", "gasfitero", "electricista", "carpintero", "soldador", "fierrista", "armador", "ceramista",
    "yesero", "encofrador", "albanil", "albanile", "instalador", "colocador", "liniero", "topografo", "chofer", "mecanico",
    "perforista", "operador", "cañero", "canero", "vidriero", "cerrajero", "techador", "impermeabilizador", "pavimentador",
}
# Palabras del nivel «oficial especializado»: sirven para un oficio que la biblioteca no trae, si no nombran otro oficio.
NIVEL_ESPECIALIZADO = {"especialista", "tecnico", "oficial", "maestro", "calificado", "certificado"}
# Si hay varios del nivel, se prefiere por este orden de nombre exacto.
PREFERENCIA_NIVEL = ["especialista", "oficial", "especialista calificado", "tecnico especialista", "tecnico", "maestro"]


def _indice(grupos: dict[str, list[list[str]]]) -> tuple[dict[tuple[str, str], int], dict[str, list[list[str]]]]:
    por_nombre: dict[tuple[str, str], int] = {}
    claves: dict[str, list[list[str]]] = {}
    for tipo, lista in grupos.items():
        claves[tipo] = []
        for i, grupo in enumerate(lista):
            ks = []
            for nombre in grupo:
                k = _clave(nombre)
                if k and k not in ks:
                    ks.append(k)
                    por_nombre.setdefault((tipo, k), i)
            claves[tipo].append(ks)
    return por_nombre, claves


_SIN_POR_NOMBRE, _SIN_CLAVES = _indice(SINONIMOS)
_AFIN_POR_NOMBRE, _AFIN_CLAVES = _indice(AFINES)


def grupo(tipo: str, nombre: str, afin: bool = False) -> Optional[tuple[list[str], bool]]:
    """El grupo de sinónimos (o de afines) al que pertenece `nombre`, y si pertenece EXACTO o solo es una variante.
    Variante = el nombre contiene un miembro de 2 o más palabras y hasta 2 palabras de más («pintura al óleo brillante»)."""
    por_nombre, claves = (_AFIN_POR_NOMBRE, _AFIN_CLAVES) if afin else (_SIN_POR_NOMBRE, _SIN_CLAVES)
    tokens = set(preparar(nombre).tokens)
    i = por_nombre.get((tipo, _clave(nombre)))
    if i is not None:
        return list(claves[tipo][i]), True
    mejor: Optional[tuple[int, int]] = None  # (palabras del miembro, grupo): gana el miembro más largo
    for (tp, k), gi in por_nombre.items():
        kt = set(k.split())
        if tp == tipo and len(kt) >= 2 and kt < tokens and len(tokens - kt) <= 2 and (mejor is None or len(kt) > mejor[0]):
            mejor = (len(kt), gi)
    return (list(claves[tipo][mejor[1]]), False) if mejor else None


def palabras_de_mas(tokens: set[str], claves_del_grupo: list[str]) -> Optional[int]:
    """Cuántas palabras de más tiene `tokens` sobre el miembro más cercano del grupo (miembros de 2 o más palabras). None si ninguno cabe."""
    mejor: Optional[int] = None
    for k in claves_del_grupo:
        kt = set(k.split())
        if len(kt) >= 2 and kt <= tokens:
            extra = len(tokens - kt)
            mejor = extra if mejor is None else min(mejor, extra)
    return mejor


def sinonimos_de(tipo: str, clave: str) -> list[str]:
    """Las claves (en orden de preferencia) que son lo mismo que `clave`, incluida ella. Vacío si el rubro no la conoce."""
    i = _SIN_POR_NOMBRE.get((tipo, clave))
    return list(_SIN_CLAVES[tipo][i]) if i is not None else []


def afines_de(tipo: str, clave: str) -> list[str]:
    i = _AFIN_POR_NOMBRE.get((tipo, clave))
    return list(_AFIN_CLAVES[tipo][i]) if i is not None else []


def oficios_en(tokens) -> set[str]:
    return set(tokens) & OFICIOS


# Quien ayuda no es un oficial: «Ayudante de pintor» no se toma como «Especialista».
AYUDA = {"ayudante", "peon", "auxiliar"}


def es_oficio(nombre: str) -> bool:
    """¿El nombre dice un oficio concreto (Pintor, Plomero, Especialista electricista)? Un ayudante no cuenta."""
    t = set(preparar(nombre).tokens)
    return bool(t & OFICIOS) and not (t & AYUDA)


def es_nivel_generico(nombre: str) -> bool:
    """¿Es un oficial especializado SIN oficio (Especialista, Técnico especialista…)? Ese sirve para cualquier oficio."""
    t = set(preparar(nombre).tokens)
    return bool(t & NIVEL_ESPECIALIZADO) and not (t & OFICIOS)


def prioridad_nivel(nombre: str) -> int:
    """Menor = más preferido entre los de nivel genérico."""
    k = _clave(nombre)
    return PREFERENCIA_NIVEL.index(k) if k in PREFERENCIA_NIVEL else len(PREFERENCIA_NIVEL)
