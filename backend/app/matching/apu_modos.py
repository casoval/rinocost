"""Arma las líneas de un APU según el modo de recursos elegido.

- pliego:     los recursos que pide la especificación (cantidades pendientes; si la biblioteca tiene el
              mismo recurso, se toma su cantidad y precio).
- biblioteca: el APU del usuario tal cual; se avisa de lo que el pliego pide y el APU no incluye.
- hibrido:    el APU del usuario + lo que el pliego pide y falta (pendiente).
Sin estimador (modos semi y manual) nunca se inventa un rendimiento: lo que no tiene fuente queda 'pendiente'.
Con estimador (modo automático) lo que falta se completa con una estimación de tus bibliotecas, siempre marcada (ver estimacion.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping, Optional, Sequence

from . import conocimiento
from .estimacion import Estimador
from .motor import Coincidencia, RecursoRef, _puntaje_recurso, buscar_recurso, peor_clase
from .texto import preparar

MODOS = ("pliego", "biblioteca", "hibrido")

# La especificación casi nunca dice la unidad de la mano de obra ni del equipo: se mide en horas.
UNIDAD_POR_DEFECTO = {"mano_obra": "Hr", "equipo": "Hr"}


def unidad_por_defecto(tipo: str) -> str:
    return UNIDAD_POR_DEFECTO.get(tipo, "")


@dataclass
class RequisitoRef:
    tipo: str
    nombre: str
    unidad: Optional[str]
    pagina: int
    detalle: Optional[str] = None


@dataclass(frozen=True)
class RecursoCat:
    """Un recurso del catálogo de la biblioteca (Peón, Albañil, Cemento portland…) con su unidad y precio de referencia."""
    id: int
    tipo: str
    nombre: str
    unidad: str
    precio: Optional[Decimal]
    biblioteca: str = ""  # nombre de la biblioteca de donde viene (para decirle a la persona de dónde sale cada dato)


@dataclass(frozen=True)
class ApuSimilar:
    """Otro APU de la biblioteca parecido al ítem. Se consulta para tomar la cantidad de un recurso que el APU elegido no trae."""
    nombre: str
    puntaje: float
    lineas: Sequence["LineaBib"]
    biblioteca: str = ""


@dataclass
class LineaBib:
    tipo: str
    descripcion: str
    unidad: str
    cantidad: Optional[Decimal]
    precio_unitario: Optional[Decimal]
    origen_rendimiento: str = "biblioteca"
    recurso_id: Optional[int] = None


@dataclass
class LineaApuNueva:
    tipo: str
    descripcion: str
    unidad: str
    cantidad: Optional[Decimal]
    precio_unitario: Optional[Decimal]
    origen_dato: str  # pliego | biblioteca | ambos | manual
    origen_rendimiento: str  # biblioteca | pendiente | ...
    requerido_por_pliego: bool
    estado: str  # completo | pendiente
    fuente: Optional[str] = None
    recurso_id: Optional[int] = None
    confianza: Optional[str] = None  # exacta | equivalente | supuesta | estimada | por_defecto | None (pendiente o puesta a mano)
    estimacion: Optional[dict] = None  # qué campos se estimaron: {"cantidad": {...}, "precio": {...}} (ver estimacion.py)


@dataclass
class ResultadoModo:
    modo: str
    lineas: list[LineaApuNueva] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _estado(cantidad: Optional[Decimal], precio: Optional[Decimal]) -> str:
    return "completo" if cantidad is not None and precio is not None else "pendiente"


def costo_unitario(lineas: Sequence[LineaApuNueva]) -> tuple[Optional[Decimal], int]:
    """(costo, pendientes). El costo solo se da si TODAS las líneas están completas."""
    pendientes = sum(1 for l in lineas if l.cantidad is None or l.precio_unitario is None)
    if not lineas or pendientes:
        return None, pendientes
    total = sum((l.cantidad * l.precio_unitario for l in lineas), Decimal("0"))  # type: ignore[operator]
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), 0


def costos_directos(lineas: Sequence[LineaApuNueva], decimales: Optional[int] = None) -> Optional[dict[str, Decimal]]:
    """Costo directo por tipo (material | mano_obra | equipo), sin redondear; con `decimales`, el importe de cada línea
    (cantidad × precio) se redondea a esos decimales antes de sumar (como PRESCOM). None si falta algo (misma regla que costo_unitario)."""
    if not lineas or any(l.cantidad is None or l.precio_unitario is None for l in lineas):
        return None
    out = {"material": Decimal("0"), "mano_obra": Decimal("0"), "equipo": Decimal("0")}
    for l in lineas:
        importe = l.cantidad * l.precio_unitario  # type: ignore[operator]
        if decimales is not None:
            importe = importe.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
        out[l.tipo] = out.get(l.tipo, Decimal("0")) + importe
    return out


def _fuente(pagina: Optional[int], notas: Sequence[str]) -> Optional[str]:
    base = f"Especificaciones, p. {pagina}" if pagina is not None else None
    texto = " · ".join(([base] if base else []) + list(notas))
    return texto[:300] or None


def _emparejar_sobrantes(
    requisitos: Sequence[RequisitoRef], bib: Sequence[LineaBib], pareja: dict[int, Coincidencia], usadas: set[int],
    nombre_apu: Optional[str],
) -> None:
    """Segunda pasada, con CONTEXTO: lo que el pliego pide y no se emparejó, contra lo que el APU trae y nadie pidió, del mismo
    tipo. Si en un APU de pintura sobra un «Especialista» y el pliego pide un «Pintor», es el pintor. Solo se empareja si hay
    una opción clara; todo queda como suposición."""
    donde = f"el APU «{nombre_apu}»" if nombre_apu else "el APU"
    for tipo in ("mano_obra", "equipo", "material"):
        libres = [j for j, b in enumerate(bib) if j not in usadas and b.tipo == tipo]
        for i, r in enumerate(requisitos):
            if not libres:
                break
            if i in pareja or r.tipo != tipo:
                continue
            elegido: Optional[tuple[int, float]] = None
            if tipo == "mano_obra" and conocimiento.es_oficio(r.nombre):
                genericos = sorted((j for j in libres if conocimiento.es_nivel_generico(bib[j].descripcion)),
                                   key=lambda j: (conocimiento.prioridad_nivel(bib[j].descripcion), j))
                if genericos:
                    elegido = (genericos[0], 0.60)
            if elegido is None:
                a = preparar(r.nombre)
                puntos = sorted(((v, j) for j in libres
                                 if (v := _puntaje_recurso(a, preparar(bib[j].descripcion), tipo == "material")) is not None and v >= 0.35),
                                reverse=True)
                if puntos and (len(puntos) == 1 or puntos[0][0] - puntos[1][0] >= 0.15):
                    elegido = (puntos[0][1], puntos[0][0])
            if elegido is None:
                continue
            j, v = elegido
            pareja[i] = Coincidencia(
                RecursoRef(j, tipo, bib[j].descripcion), v, "supuesta",
                f"Por contexto: {donde} trae «{bib[j].descripcion}» y el pliego pide «{r.nombre}»; se tomaron como lo mismo.",
            )
            usadas.add(j)
            libres.remove(j)


def completar_linea(l: LineaApuNueva, estimador: Estimador, unidad_item: str, clave_item: str = "") -> list[str]:
    """Completa UNA línea con lo que la persona confirmó antes (verde) y, si el estimador estima, con medianas de la biblioteca
    (naranja o rojo). Lo que ya tiene dato no se toca. Devuelve los avisos (vacío si no hubo nada que hacer)."""
    if l.cantidad is not None and l.precio_unitario is not None:
        return []
    est: dict = dict(l.estimacion or {})
    notas: list[str] = []
    recordado: list[str] = []
    if not l.unidad and not estimador.solo_confirmado:
        l.unidad = estimador.unidad_de(l.tipo, l.descripcion) or unidad_por_defecto(l.tipo)
    if l.cantidad is None:
        d = estimador.cantidad(l.tipo, l.descripcion, l.recurso_id, l.unidad, unidad_item, clave_item)
        if d is not None and d.clase == "exacta":
            l.cantidad, l.origen_rendimiento = d.valor, "manual"
            recordado.append("la cantidad")
        elif d is not None:
            l.cantidad, l.origen_rendimiento = d.valor, "referencial"
            est["cantidad"] = d.a_dict()
            l.confianza = peor_clase(l.confianza, d.clase)
            notas.append(f"la cantidad: {d.nota}")
    if l.precio_unitario is None:
        d = estimador.precio(l.tipo, l.descripcion, l.recurso_id, l.unidad)
        if d is not None and d.clase == "exacta":
            l.precio_unitario = d.valor
            recordado.append("el precio")
        elif d is not None:
            l.precio_unitario = d.valor
            est["precio"] = d.a_dict()
            l.confianza = peor_clase(l.confianza, d.clase)
            notas.append(f"el precio: {d.nota}")
    avisos: list[str] = []
    rotulo = f"{_rotulo(l.tipo).capitalize()} «{l.descripcion}»"
    if est:
        l.estimacion = est
    if est or recordado:
        l.estado = _estado(l.cantidad, l.precio_unitario)
    if recordado:
        avisos.append(f"{rotulo}: usé {' y '.join(recordado)} que confirmaste antes.")
    if notas:
        avisos.append(f"{rotulo}: se estimó " + " Se estimó ".join(notas))
    if not est and not recordado and not estimador.solo_confirmado and (l.cantidad is None or l.precio_unitario is None):
        avisos.append(f"{rotulo}: no hay ninguna base en tus bibliotecas para estimarlo; queda pendiente.")
    return avisos


def _estimar_faltantes(res: ResultadoModo, estimador: Optional[Estimador], unidad_item: str, clave_item: str = "") -> None:
    """Completa las líneas armadas: con lo confirmado antes y, en modo automático, con estimaciones marcadas.
    Si el estimador no encuentra ninguna base (biblioteca vacía), la línea sigue pendiente."""
    if estimador is None:
        return
    for l in res.lineas:
        res.avisos.extend(completar_linea(l, estimador, unidad_item, clave_item))


def armar_lineas(
    modo: str,
    requisitos: Sequence[RequisitoRef],
    lineas_biblioteca: Optional[Sequence[LineaBib]],
    tomar_de_biblioteca: bool = True,
    catalogo: Optional[Sequence[RecursoCat]] = None,
    equivalencias: Optional[Mapping[tuple[str, str], frozenset[str]]] = None,
    similares: Optional[Sequence[ApuSimilar]] = None,
    confianza_apu: str = "exacta",
    nombre_apu: Optional[str] = None,
    estimador: Optional[Estimador] = None,
    unidad_item: str = "",
    clave_item: str = "",
) -> ResultadoModo:
    """Arma las líneas del APU. Todo dato que sale de la biblioteca lleva su `confianza`:
    - exacta:      el mismo recurso (en el APU elegido o en el catálogo de la biblioteca).
    - equivalente: la persona confirmó que dos nombres son lo mismo.
    - supuesta:    nombre solo parecido, cantidad tomada de OTRO APU similar, o APU elegido con confianza no alta.
    `confianza_apu` es la confianza del vínculo con el APU elegido. La cantidad de un recurso que el APU elegido no trae se
    toma de los `similares`; si tampoco está ahí, queda pendiente, salvo que haya `estimador` (modo automático): entonces se estima
    con las medianas de la biblioteca y la línea queda marcada «estimada» o «por_defecto». Cada cosa no exacta genera un aviso."""
    if modo not in MODOS:
        raise ValueError(f"Modo de recursos no válido: {modo!r}. Usa uno de {MODOS}.")
    res = ResultadoModo(modo=modo)
    bib = list(lineas_biblioteca or [])

    # Emparejar cada requisito del pliego con a lo sumo una línea del APU de la biblioteca.
    refs = [RecursoRef(i, l.tipo, l.descripcion) for i, l in enumerate(bib)]
    usadas: set[int] = set()
    pareja: dict[int, Coincidencia] = {}
    for idx, r in enumerate(requisitos):
        m = buscar_recurso(r.nombre, r.tipo, refs, equivalencias, excluidos=frozenset(usadas))
        if m:
            pareja[idx] = m
            usadas.add(m.ref.clave)
    if bib and tomar_de_biblioteca:
        _emparejar_sobrantes(requisitos, bib, pareja, usadas, nombre_apu)

    cat = list(catalogo or []) if tomar_de_biblioteca else []
    cat_refs = [RecursoRef(i, c.tipo, c.nombre) for i, c in enumerate(cat)]
    donantes = [(s, [RecursoRef(i, l.tipo, l.descripcion) for i, l in enumerate(s.lineas)])
                for s in (similares or [])] if tomar_de_biblioteca else []

    def del_catalogo(r: RequisitoRef) -> Optional[tuple[RecursoCat, Coincidencia]]:
        m = buscar_recurso(r.nombre, r.tipo, cat_refs, equivalencias)
        return (cat[m.ref.clave], m) if m else None

    def de_similares(r: RequisitoRef) -> Optional[tuple[LineaBib, ApuSimilar]]:
        for s, srefs in donantes:
            m = buscar_recurso(r.nombre, r.tipo, srefs, equivalencias)
            if m and s.lineas[m.ref.clave].cantidad is not None:
                return s.lineas[m.ref.clave], s
        return None

    def avisar(r: RequisitoRef, clase: Optional[str], notas: Sequence[str]) -> None:
        if clase in ("equivalente", "supuesta") and notas:
            res.avisos.append(f"{_rotulo(r.tipo).capitalize()} «{r.nombre}» (p. {r.pagina}): {' '.join(notas)}")

    def linea_de_pliego(r: RequisitoRef, m_bib: Optional[Coincidencia]) -> LineaApuNueva:
        """Un recurso que pide el pliego: sus datos salen del APU de la biblioteca si lo trae; lo que falte (unidad, precio) del
        catálogo de la biblioteca; y la cantidad, de un APU similar (como suposición). Si nada la trae: pendiente."""
        notas: list[str] = []
        clase: Optional[str] = None
        cantidad: Optional[Decimal] = None
        precio: Optional[Decimal] = None
        unidad, recurso_id, origen_rend = "", None, "pendiente"
        if m_bib is not None:
            b = bib[m_bib.ref.clave]
            cantidad, precio, unidad = b.cantidad, b.precio_unitario, b.unidad
            recurso_id, origen_rend = b.recurso_id, b.origen_rendimiento
            clase = peor_clase(m_bib.clase, confianza_apu)
            if m_bib.nota and m_bib.clase != "exacta":
                notas.append(m_bib.nota)
        if precio is None or not unidad:
            c = del_catalogo(r)
            if c is not None:
                rc, mc = c
                if precio is None and rc.precio is not None:
                    precio, recurso_id = rc.precio, recurso_id or rc.id
                    clase = peor_clase(clase, mc.clase)
                    if mc.nota and mc.clase != "exacta":
                        notas.append(mc.nota)
                unidad = unidad or rc.unidad
        if cantidad is None:
            d = de_similares(r)
            if d is not None:
                dl, ds = d
                cantidad, origen_rend, clase = dl.cantidad, "similar", "supuesta"
                donde = f"de la biblioteca «{ds.biblioteca}»" if ds.biblioteca else "de tu biblioteca"
                notas.append(f"Cantidad tomada del APU «{ds.nombre}» {donde}: es una suposición, revísala.")
                if precio is None and dl.precio_unitario is not None:
                    precio = dl.precio_unitario
                unidad = unidad or dl.unidad
                recurso_id = recurso_id or dl.recurso_id
        avisar(r, clase, notas)
        return LineaApuNueva(
            tipo=r.tipo, descripcion=r.nombre, unidad=unidad or r.unidad or unidad_por_defecto(r.tipo),
            cantidad=cantidad, precio_unitario=precio, origen_dato="pliego", origen_rendimiento=origen_rend,
            requerido_por_pliego=True, estado=_estado(cantidad, precio), fuente=_fuente(r.pagina, notas),
            recurso_id=recurso_id, confianza=clase,
        )

    def linea_de_biblioteca(b: LineaBib, r: Optional[RequisitoRef], m: Optional[Coincidencia]) -> LineaApuNueva:
        clase = peor_clase(m.clase, confianza_apu) if m else confianza_apu
        notas = [m.nota] if (m and m.nota and m.clase != "exacta") else []
        if r is not None:
            avisar(r, clase, notas)
        return LineaApuNueva(
            tipo=b.tipo, descripcion=b.descripcion, unidad=b.unidad or unidad_por_defecto(b.tipo), cantidad=b.cantidad,
            precio_unitario=b.precio_unitario, origen_dato="ambos" if r is not None else "biblioteca",
            origen_rendimiento=b.origen_rendimiento, requerido_por_pliego=r is not None,
            estado=_estado(b.cantidad, b.precio_unitario), fuente=_fuente(r.pagina if r else None, notas),
            recurso_id=b.recurso_id, confianza=clase,
        )

    sin_apu = lineas_biblioteca is None
    if sin_apu and modo != "pliego":
        res.avisos.append("No hay APU en la biblioteca para este ítem: se usaron los recursos del pliego.")
        modo_efectivo = "pliego"
    else:
        modo_efectivo = modo
    if not requisitos and modo_efectivo == "pliego":
        res.avisos.append("La especificación no lista recursos para este ítem: el APU queda vacío.")

    if modo_efectivo == "pliego":
        for idx, r in enumerate(requisitos):
            res.lineas.append(linea_de_pliego(r, pareja.get(idx) if tomar_de_biblioteca else None))
        _estimar_faltantes(res, estimador, unidad_item, clave_item)
        return res

    pliego_de = {m.ref.clave: (requisitos[i], m) for i, m in pareja.items()}
    for j, b in enumerate(bib):
        r, m = pliego_de.get(j, (None, None))
        res.lineas.append(linea_de_biblioteca(b, r, m))

    for i, r in enumerate(requisitos):
        if i in pareja:
            continue
        if modo_efectivo == "hibrido":
            res.lineas.append(linea_de_pliego(r, None))
        else:  # biblioteca: solo se informa, no se agrega nada
            res.avisos.append(
                f"El pliego pide {_rotulo(r.tipo)} '{r.nombre}' (p. {r.pagina}) y el APU de tu biblioteca no lo incluye."
            )
    _estimar_faltantes(res, estimador, unidad_item, clave_item)
    return res


def _rotulo(tipo: str) -> str:
    return {"material": "el material", "mano_obra": "la mano de obra", "equipo": "el equipo"}.get(tipo, tipo)
