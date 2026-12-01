"""Motor de coincidencia: sugiere qué APU o recurso de la biblioteca corresponde a un ítem o requisito.

Reglas acordadas:
- La unidad del B-1 filtra: un APU en otra unidad nunca pasa de confianza "baja".
- Una especificación crítica distinta (espesor, DN...) impide la confianza "alta".
- Las equivalencias que el usuario ya confirmó tienen prioridad (confianza "alta").
- Solo la confianza "alta" se aplica sola; el resto lo confirma la persona.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence

from . import conocimiento
from .texto import Texto, preparar, puntaje

UMBRAL_ALTA, UMBRAL_MEDIA, UMBRAL_BAJA = 0.88, 0.62, 0.40
ORDEN_CONFIANZA = {"baja": 0, "media": 1, "alta": 2}


@dataclass(frozen=True)
class ApuRef:
    id: int
    nombre: str
    unidad_normalizada: str


@dataclass
class Candidato:
    apu_id: int
    nombre: str
    unidad_normalizada: str
    puntaje: float
    confianza: str  # alta | media | baja
    motivo: str  # equivalencia | texto
    compatible_unidad: bool
    avisos: list[str] = field(default_factory=list)
    # Los rellena ranking.ordenar_candidatos: por qué este APU es mejor o peor que otro igual de parecido.
    biblioteca_id: Optional[int] = None
    prioridad: int = 100  # prioridad de su biblioteca (1 = la primera que se consulta)
    cubiertos: int = 0  # recursos del pliego que el APU trae
    pedidos: int = 0  # recursos que pide el pliego para el ítem
    completitud: float = 0.0  # parte de sus líneas con cantidad y precio (0 a 1)
    lineas: int = 0
    criterios: list[str] = field(default_factory=list)


def clave_equivalencia(nombre: str, unidad_normalizada: str) -> str:
    """Identifica un ítem para recordar el vínculo confirmado (incluye specs y unidad)."""
    t = preparar(nombre)
    specs = ";".join(f"{k}={v}" for k, v in t.specs)
    return f"{' '.join(t.tokens)}|{specs}|{unidad_normalizada}"


def _confianza(valor: float, conflictos: list[str], compatible: bool, equivalencia: bool) -> str:
    if equivalencia and compatible and not conflictos:
        return "alta"
    if not compatible:
        return "baja" if valor >= UMBRAL_BAJA else "ninguna"
    if valor >= UMBRAL_ALTA and not conflictos:
        return "alta"
    if valor >= UMBRAL_MEDIA:
        return "media"
    return "baja" if valor >= UMBRAL_BAJA else "ninguna"


def sugerir(
    nombre: str,
    unidad_normalizada: str,
    apus: Sequence[ApuRef],
    equivalencias: Optional[Mapping[str, int]] = None,
    maximo: int = 5,
) -> list[Candidato]:
    """Devuelve los mejores candidatos, ordenados: primero los que tienen la unidad del ítem."""
    buscado = preparar(nombre)
    apu_conocido = (equivalencias or {}).get(clave_equivalencia(nombre, unidad_normalizada))
    candidatos: list[Candidato] = []
    for apu in apus:
        p = puntaje(buscado, preparar(apu.nombre))
        compatible = (not apu.unidad_normalizada) or apu.unidad_normalizada == unidad_normalizada
        es_equiv = apu_conocido == apu.id
        valor = 1.0 if es_equiv and not p.conflictos else p.valor
        confianza = _confianza(valor, p.conflictos, compatible, es_equiv)
        if confianza == "ninguna":
            continue
        avisos = list(p.conflictos) + list(p.faltantes)
        if not compatible:
            avisos.insert(0, f"El APU está en '{apu.unidad_normalizada}' y el ítem pide '{unidad_normalizada}'.")
        candidatos.append(Candidato(apu.id, apu.nombre, apu.unidad_normalizada, valor, confianza,
                                    "equivalencia" if es_equiv else "texto", compatible, avisos))

    candidatos.sort(key=lambda c: (not c.compatible_unidad, -c.puntaje))
    # Si dos APU compatibles son casi idénticos, no se decide solo: pasa a "media".
    compat = [c for c in candidatos if c.compatible_unidad]
    if len(compat) >= 2 and compat[0].confianza == "alta" and compat[0].motivo == "texto":
        if compat[1].confianza == "alta" and compat[0].puntaje - compat[1].puntaje < 0.03:
            compat[0].confianza = "media"
            compat[0].avisos.append(f"Hay otro APU casi igual: '{compat[1].nombre}'. Confirma cuál usar.")
    return candidatos[:maximo]


# ---- recursos (requisitos del pliego <-> líneas/recursos de la biblioteca) -------------------------


@dataclass(frozen=True)
class RecursoRef:
    clave: int  # posición o id que identifica al candidato en quien llama
    tipo: str  # material | mano_obra | equipo
    nombre: str
    unidad_normalizada: Optional[str] = None


def _puntaje_recurso(buscado: Texto, cand: Texto, tipo_igual_materiales: bool) -> Optional[float]:
    p = puntaje(buscado, cand)
    if p.conflictos:
        return None
    valor = p.valor
    # Un material con más detalle sigue siendo el mismo ("Cemento portland" ~ "Cemento portland IP-30"),
    # pero solo si el nombre corto tiene al menos 2 palabras ("Cemento" no es "Cemento blanco").
    if tipo_igual_materiales:
        a, b = set(buscado.tokens), set(cand.tokens)
        corto, largo = (a, b) if len(a) <= len(b) else (b, a)
        if len(corto) >= 2 and corto <= largo:
            valor = max(valor, 0.80)
    return valor


def emparejar_recurso(
    nombre: str, tipo: str, candidatos: Sequence[RecursoRef], umbral: float = 0.70, excluidos: frozenset[int] = frozenset()
) -> Optional[tuple[RecursoRef, float]]:
    """El mejor candidato del mismo tipo, o None si ninguno supera el umbral."""
    buscado = preparar(nombre)
    mejor: Optional[tuple[RecursoRef, float]] = None
    for c in candidatos:
        if c.tipo != tipo or c.clave in excluidos:
            continue
        v = _puntaje_recurso(buscado, preparar(c.nombre), tipo == "material")
        if v is not None and v >= umbral and (mejor is None or v > mejor[1]):
            mejor = (c, v)
    return mejor


# ---- búsqueda de recursos con grado de confianza ---------------------------------------------------

CLASES = {"por_defecto": 0, "estimada": 1, "supuesta": 2, "equivalente": 3, "exacta": 4}  # de menos a más confiable


def peor_clase(a: Optional[str], b: Optional[str]) -> Optional[str]:
    """La menos confiable de dos clases (None = sin dato: no cuenta)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if CLASES[a] <= CLASES[b] else b


def clave_nombre(nombre: str) -> str:
    """Nombre normalizado (sin tildes, mayúsculas ni palabras vacías): «Peón» y «PEON» dan la misma clave."""
    return " ".join(preparar(nombre).tokens)


def indice_equivalencias(pares: Iterable[tuple[str, str, str]]) -> dict[tuple[str, str], frozenset[str]]:
    """[(tipo, clave_a, clave_b)] -> {(tipo, clave): claves equivalentes}. Vale en los dos sentidos."""
    idx: dict[tuple[str, str], set[str]] = {}
    for tipo, a, b in pares:
        idx.setdefault((tipo, a), set()).add(b)
        idx.setdefault((tipo, b), set()).add(a)
    return {k: frozenset(v) for k, v in idx.items()}


@dataclass(frozen=True)
class Coincidencia:
    ref: RecursoRef
    puntaje: float
    clase: str  # exacta | equivalente | supuesta
    nota: str = ""  # qué se hizo, para avisarlo a la persona


def _por_conocimiento(
    nombre: str, tipo: str, q: str, buscado: Texto, pool: Sequence[RecursoRef], afin: bool,
) -> Optional[tuple[RecursoRef, bool, bool]]:
    """Busca en `pool` un recurso que el conocimiento del rubro da por lo mismo (o por afín) que `nombre`.
    Devuelve (recurso, el pedido es miembro exacto del grupo, el recurso es solo una variante del miembro). Nunca devuelve
    un candidato con especificaciones en conflicto (medidas, diámetros…). Si dos candidatos distintos empatan, no elige."""
    g = conocimiento.grupo(tipo, nombre, afin)
    if g is None:
        return None
    claves, pedido_exacto = g
    es_material = tipo == "material"
    for k in claves:  # 1) un miembro del grupo, tal cual
        if k == q:
            continue
        for c in pool:
            if clave_nombre(c.nombre) == k and _puntaje_recurso(buscado, preparar(c.nombre), es_material) is not None:
                return c, pedido_exacto, False
    variantes = []  # 2) una variante de un miembro: hasta una palabra de más
    for c in pool:
        extra = conocimiento.palabras_de_mas(set(preparar(c.nombre).tokens), claves)
        if extra is not None and extra <= 1 and clave_nombre(c.nombre) != q \
                and _puntaje_recurso(buscado, preparar(c.nombre), es_material) is not None:
            variantes.append((extra, clave_nombre(c.nombre), c))
    if variantes:
        variantes.sort(key=lambda x: (x[0], x[1]))
        empatados = {k for e, k, _ in variantes if e == variantes[0][0]}
        if len(empatados) == 1:
            return variantes[0][2], pedido_exacto, True
    return None


def buscar_recurso(
    nombre: str, tipo: str, candidatos: Sequence[RecursoRef],
    equivalencias: Optional[Mapping[tuple[str, str], frozenset[str]]] = None,
    excluidos: frozenset[int] = frozenset(), umbral: float = 0.70,
) -> Optional[Coincidencia]:
    """El recurso de `candidatos` que corresponde a `nombre`, diciendo con qué seguridad:
    - exacta:      el mismo recurso (mismo nombre, o con una errata).
    - equivalente: la persona confirmó que son lo mismo (p. ej. «Plomero» = «Plomero certificado»).
    - equivalente también: sinónimos del rubro (hormigonera = mezcladora; ver conocimiento.py).
    - supuesta:    solo se parecen: nombre parecido, uno es el otro con más palabras (mano de obra y equipo), recurso de la misma
                   familia, o un oficio que la biblioteca no trae tomado de su nivel (Pintor → Especialista). Hay que revisarla.
    Si varios candidatos servirían por igual, no elige ninguno (no adivina)."""
    q = clave_nombre(nombre)
    buscado = preparar(nombre)
    pool = [c for c in candidatos if c.tipo == tipo and c.clave not in excluidos]
    if not q or not pool:
        return None

    mejor: Optional[tuple[RecursoRef, float]] = None
    for c in pool:
        v = _puntaje_recurso(buscado, preparar(c.nombre), tipo == "material")
        if v is None:
            continue
        if clave_nombre(c.nombre) == q:
            v = 1.0
        if mejor is None or v > mejor[1]:
            mejor = (c, v)
    if mejor and mejor[1] >= UMBRAL_ALTA:
        return Coincidencia(mejor[0], mejor[1], "exacta")

    iguales = (equivalencias or {}).get((tipo, q), frozenset())
    if iguales:
        for c in pool:
            if clave_nombre(c.nombre) in iguales:
                return Coincidencia(c, 1.0, "equivalente", f"Equivalencia confirmada: «{nombre}» = «{c.nombre}».")

    c_sin = _por_conocimiento(nombre, tipo, q, buscado, pool, afin=False)
    if c_sin is not None:
        c, pedido_exacto, variante = c_sin
        if pedido_exacto and not variante:
            return Coincidencia(c, 0.95, "equivalente", f"Sinónimo del rubro: «{nombre}» = «{c.nombre}».")
        return Coincidencia(c, 0.85, "supuesta", f"Variante de un sinónimo del rubro: «{nombre}» ≈ «{c.nombre}».")

    if mejor and mejor[1] >= umbral:
        return Coincidencia(mejor[0], mejor[1], "supuesta", f"Nombre parecido: «{nombre}» ≈ «{mejor[0].nombre}».")

    if tipo in ("mano_obra", "equipo"):
        a = set(buscado.tokens)
        contenidos = []
        for c in pool:
            b = set(preparar(c.nombre).tokens)
            if a and b and (a < b or b < a):
                contenidos.append((abs(len(a) - len(b)), clave_nombre(c.nombre), c))
        if contenidos:
            contenidos.sort(key=lambda x: (x[0], x[1]))
            empatados = [x for x in contenidos if x[0] == contenidos[0][0]]
            if len({k for _, k, _ in empatados}) > 1:  # empate: gana el único que nombra un oficio («Electricista» sobre «Especialista»)
                empatados = [x for x in empatados if conocimiento.oficios_en(preparar(x[2].nombre).tokens)] or empatados
            if len({k for _, k, _ in empatados}) == 1:  # si sigue el empate («Plomero certificado» y «Especialista plomero») no se adivina
                c = empatados[0][2]
                return Coincidencia(c, 0.75, "supuesta", f"«{nombre}» se tomó como «{c.nombre}» (nombre más completo).")

    c_afin = _por_conocimiento(nombre, tipo, q, buscado, pool, afin=True)
    if c_afin is not None:
        return Coincidencia(c_afin[0], 0.60, "supuesta", f"Recurso afín (misma familia): «{nombre}» ≈ «{c_afin[0].nombre}».")

    if tipo == "mano_obra" and conocimiento.es_oficio(nombre):
        genericos = sorted((c for c in pool if conocimiento.es_nivel_generico(c.nombre)),
                           key=lambda c: (conocimiento.prioridad_nivel(c.nombre), clave_nombre(c.nombre)))
        if genericos:
            c = genericos[0]
            return Coincidencia(c, 0.55, "supuesta",
                                f"No hay «{nombre}» en la biblioteca: se tomó «{c.nombre}» (oficial especializado, mismo nivel).")
    return None
