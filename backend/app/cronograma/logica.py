"""Lógica constructiva: en qué ETAPA de la obra cae cada ítem y qué ítems deben terminar antes de que empiece.

Orden habitual de una obra de refacción o construcción:
    demolición y preliminares → obra gruesa → instalaciones → revoques, cielos y pisos → carpintería → pintura
    → artefactos y accesorios → limpieza y entrega.

La etapa se deduce del NOMBRE del ítem (palabras clave). Un ítem sin ninguna palabra clave hereda la etapa del ítem
anterior de la lista. Cada ítem tiene como predecesoras a TODOS los ítems de la etapa anterior que tenga ítems; los de una
misma etapa pueden hacerse a la vez. Es una propuesta: el usuario puede cambiar las predecesoras de cualquier ítem.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Sequence

from .motor import Actividad

FASES = (
    "Demolición y preliminares",
    "Obra gruesa",
    "Instalaciones",
    "Revoques, cielos y pisos",
    "Carpintería",
    "Pintura",
    "Artefactos y accesorios",
    "Limpieza y entrega",
)
_GRUESA = 1
_ACABADOS = 6  # etapa de los acabados finales (artefactos y accesorios)

# Acabados que dependen SOLO de otro ítem y se hacen al final: (palabras del ítem, palabras del ítem del que depende).
# Ej.: instalar la cajonería es colocar puertas o la estructura de madera sobre el mesón ya terminado.
_SOLO_DE = (
    (("cajoneria", "gabinete", "mueble bajo", "mueble alto"), ("meson", "mesada")),
)

# «Limpieza general y retiro de escombros» es del FINAL de la obra, aunque diga «retiro» (que en otro ítem es demolición).
_FINAL = ("limpieza general", "limpieza final", "limpieza y retiro", "limpieza de obra", "entrega de obra", "entrega final")

# Elementos de hormigón: aunque lleven un acabado en el nombre («mesón de H°A° con revestimiento de cerámica»), se vacían
# primero (obra gruesa) y el acabado va sobre ellos. «H°A°», «Hº. Aº.», «H.A.» o la palabra hormigón.
_HORMIGON = re.compile(r"(?<![a-z])(hormigon|h[°º.o]{1,2}\s*a[°º.o]{0,2}(?![a-z]))")
_ELEMENTO_HORMIGON = ("meson", "mesada", "losa", "viga", "columna", "zapata", "cimiento", "escalera", "gradas", "dintel", "muro")

# Redes de instalaciones: «accesorios de sistema de desagüe» es instalación, no un artefacto de baño.
_RED = ("desague", "tuberia", "caneria", "conductor", "ducteado", "tubo corrugado", "cableado")

# (etapa, palabras clave). Se prueba en este orden: el primer grupo que coincide gana. Por eso «retiro de cielo raso»
# cae en demolición (retiro) y no en cielos, y «instalación de artefactos» en artefactos y no en instalaciones.
_REGLAS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (0, ("retiro", "demol", "desmont", "desarm", "picado", "remocion", "extraccion", "desinstal", "escombro", "faena",
         "replanteo", "trazado", "desbroce", "campamento", "cerco provisional", "letrero", "obras preliminares")),
    (7, ("limpieza", "entrega", "aseo")),
    (6, ("artefacto", "lavamanos", "inodoro", "lavaplato", "lavadero", "griferia", "luminaria", "lampara", "interruptor",
         "tomacorriente", "espejo", "accesorio", "ducha", "bide", "urinario", "toallero", "jabonera", "campana", "extractor")),
    (5, ("pintura", "pintado", "latex", "barniz", "laca", "sellador", "empaste", "esmalte")),
    (4, ("puerta", "ventana", "carpinteria", "marco", "baranda", "reja", "vidrio", "cerradura", "chapa", "aluminio",
         "metalica", "closet", "mueble", "cajoneria", "gabinete")),
    (3, ("revoque", "enlucido", "revestimiento", "estuco", "yeso", "cielo raso", "cielo falso", "tumbado", "piso",
         "ceramica", "porcelanato", "zocalo", "azulejo", "carpeta", "alfombra", "parquet", "pared falsa", "tabique")),
    (2, ("instalacion", "electric", "sanitari", "agua potable", "caneria", "tuberia", "desague", "cableado", "tablero",
         "canaleta", "bajante", "punto de", "red de", "inst.")),
    (1, ("excav", "cimien", "zapata", "hormigon", "muro", "mamposteria", "ladrillo", "columna", "viga", "losa",
         "estructura", "relleno", "sobrecimiento", "cubierta", "techo", "cercha", "impermeabil", "acero", "encofrado",
         "bloque", "cerramiento", "obra gruesa")),
)


def _normal(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin_tildes.lower()).strip()


def _coincide(texto: str, claves: Sequence[str]) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(c), texto) for c in claves)


def _es_elemento_de_hormigon(t: str) -> bool:
    return bool(_HORMIGON.search(t)) and _coincide(t, _ELEMENTO_HORMIGON)


def fase_por_nombre(nombre: str) -> int | None:
    """Etapa (0..7) según las palabras clave del nombre; None si no reconoce ninguna."""
    t = _normal(nombre)
    if _coincide(t, _FINAL):
        return 7
    for fase, claves in _REGLAS:
        if fase == 6 and _coincide(t, _RED) and not _coincide(t, ("artefacto", "lavamanos", "inodoro", "lavaplato", "ducha")):
            return 2
        if fase == 4 and _es_elemento_de_hormigon(t):  # antes de los acabados, después de demolición/limpieza/artefactos/pintura
            return _GRUESA
        if _coincide(t, claves):
            return fase
    return None


# Qué se construye SOBRE qué: (palabras del ítem que se apoya, palabras del ítem elemento-base). Solo importa cuando el
# elemento-base tiene una espera obligatoria en el pliego (curado, fraguado, secado): ese ítem espera a que termine.
# Los demás ítems no esperan el curado: corre en paralelo con el resto de la obra.
_APOYOS = (
    (("cajoneria", "gabinete", "mueble bajo", "mueble alto"), ("meson", "mesada")),
    (("piso", "ceramica", "porcelanato", "zocalo", "parquet", "alfombra", "baldosa", "cubrepiso", "pulido"),
     ("contrapiso", "losa", "radier", "carpeta")),
    (("pintura", "pintado", "latex", "empaste", "barniz", "esmalte", "sellador"), ("revoque", "enlucido", "estuco", "yeso", "cielo raso")),
    (("revestimiento", "azulejo", "ceramica", "porcelanato"), ("revoque", "enlucido", "mamposteria", "muro")),
    (("impermeabil", "cubierta", "contrapiso", "carpeta", "piso"), ("losa", "radier")),
    (("columna", "viga", "losa", "muro", "mamposteria", "sobrecimiento", "relleno"), ("zapata", "cimiento", "sobrecimiento")),
    (("encofrado", "viga", "losa", "columna"), ("columna", "muro", "zapata")),
)


def apoyos(actividades: Sequence[Actividad], fases: dict[int, int]) -> dict[int, list[int]]:
    """{id: ids de los ítems con espera obligatoria sobre los que se apoya}. Un ítem se apoya en otro solo si viene después en
    la obra (etapa posterior, o la misma etapa y número mayor) y su nombre dice que va sobre ese elemento."""
    out: dict[int, list[int]] = {}
    bases = [a for a in actividades if a.espera_calendario > 0]
    for a in actividades:
        t = _normal(a.nombre)
        if _es_elemento_de_hormigon(t):
            continue  # un elemento de hormigón no espera el fraguado de otro: se vacía en la obra gruesa
        for propios, de in _APOYOS:
            if not _coincide(t, propios):
                continue
            for b in bases:
                if b.id == a.id or b.id in out.get(a.id, []) or not _coincide(_normal(b.nombre), de):
                    continue
                if (fases[b.id], b.numero) < (fases[a.id], a.numero) and fases[b.id] <= fases[a.id]:
                    out.setdefault(a.id, []).append(b.id)
    return out


def dependen_de(actividades: Sequence[Actividad]) -> dict[int, list[int]]:
    """{id: ids de los ítems de los que depende DIRECTAMENTE}: los anclados (cajonería → mesón) y los que se apoyan sobre un
    elemento con espera obligatoria (piso sobre contrapiso curado). Solo estos esperan el curado del otro ítem."""
    fases = asignar_fases(actividades)
    out = {i: list(v) for i, v in _anclas(actividades).items()}
    for i, v in apoyos(actividades, fases).items():
        out[i] = list(dict.fromkeys(out.get(i, []) + v))
    return out


def _anclas(actividades: Sequence[Actividad]) -> dict[int, list[int]]:
    """{id del acabado: ids de los ítems de los que depende SOLO}; solo si esos ítems existen en el proyecto."""
    out: dict[int, list[int]] = {}
    for propios, de in _SOLO_DE:
        esta = [a for a in actividades if _coincide(_normal(a.nombre), propios)]
        ancla = [a.id for a in actividades if _coincide(_normal(a.nombre), de) and a not in esta]
        if ancla:
            out.update({a.id: list(ancla) for a in esta})
    return out


def asignar_fases(actividades_en_orden: Sequence[Actividad]) -> dict[int, int]:
    """{id de actividad: etapa}. Orden de criterios: nombre del ítem, luego nombre del módulo y, si ninguno dice nada, la
    etapa del ítem anterior (el primero: obra gruesa). Los acabados que dependen solo de otro ítem van a la etapa final."""
    anclas = _anclas(actividades_en_orden)
    out: dict[int, int] = {}
    previa = _GRUESA
    for a in actividades_en_orden:
        f = fase_por_nombre(a.nombre)
        if f is None:
            f = fase_por_nombre(a.grupo)
        previa = out[a.id] = previa if f is None else f
        if a.id in anclas:
            out[a.id] = _ACABADOS  # no arrastra la herencia: «previa» sigue siendo la del ítem anterior
    return out


def predecesoras_constructivas(actividades_en_orden: Sequence[Actividad]) -> dict[int, list[int]]:
    """{id: ids de sus predecesoras}: todos los ítems de la etapa anterior que tenga ítems; la primera etapa no tiene.
    Excepción: un acabado que depende solo de otro ítem (cajonería → mesón) espera únicamente a ese."""
    fases = asignar_fases(actividades_en_orden)
    anclas = _anclas(actividades_en_orden)
    por_fase: dict[int, list[int]] = {}
    for a in actividades_en_orden:
        por_fase.setdefault(fases[a.id], []).append(a.id)
    orden = sorted(por_fase)
    anterior = {f: (por_fase[orden[i - 1]] if i else []) for i, f in enumerate(orden)}
    sobre = apoyos(actividades_en_orden, fases)
    out = {}
    for a in actividades_en_orden:
        base = list(anclas[a.id]) if a.id in anclas else list(anterior[fases[a.id]])
        out[a.id] = list(dict.fromkeys(base + sobre.get(a.id, [])))
    return out
