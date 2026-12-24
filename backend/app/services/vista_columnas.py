"""Vista de columnas de la tabla del presupuesto: cuáles se ven y en qué orden. Es POR PROYECTO.

La tabla tiene tres clases de columnas, todas en una sola lista ordenada:
  * las del presupuesto de siempre (N°, Descripción, Unidad, Cantidad, Precio unitario, Total),
  * las de costos que salen del APU (por unidad y parciales = × cantidad), ocultas hasta que la persona las pida,
  * las columnas propias (ver `columnas.py`), con id «x:<clave>».

Dónde vive cada dato (una sola fuente de verdad):
  * `Proyecto.vista_columnas`: la lista [{id, visible}] con el ORDEN de todas y la visibilidad de las integradas. De las propias solo guarda
    su lugar: si se ven o no sigue en `config.visible` de cada columna (así lo leen también los filtros, los totales y los conjuntos).
  * `ColumnaProyecto.orden`: se mantiene al día con el orden relativo de las propias, para quien las lea sin pasar por la vista (Excel).
La lista guardada puede quedar vieja (una columna propia borrada, una integrada nueva en otra versión): `normalizar` la deja siempre completa
y sin ids sobrantes, así la pantalla nunca tiene que adivinar.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

from sqlalchemy.orm import Session

from ..db.models import ColumnaProyecto, Proyecto

PREFIJO_PROPIA = "x:"

FIJAS = ("n", "descripcion", "unidad", "cantidad", "precio", "total")
# Costos por UNIDAD del ítem. Materiales, mano de obra, equipo y costo directo son los DIRECTOS del APU (sin cargas sociales ni impuestos de mano de obra:
# esos viven dentro de la sección «Mano de obra» de la hoja B-2). Gastos generales, utilidad e impuestos salen de las secciones del modelo de costos del proyecto.
COSTOS_UNIDAD = ("materiales", "mano_obra", "equipo", "costo_directo", "b2_materiales", "b2_mano_obra", "b2_equipo", "gastos_generales", "utilidad", "impuestos")
# Costos PARCIALES: lo anterior × la cantidad del ítem. Estos sí se suman por módulo y en todo el proyecto.
COSTOS_PARCIALES = ("parcial_materiales", "parcial_mano_obra", "parcial_equipo", "parcial_directo", "parcial_b2_materiales", "parcial_b2_mano_obra",
                    "parcial_b2_equipo", "parcial_gastos_generales", "parcial_utilidad", "parcial_impuestos")
# Incidencia y Pareto (costos/incidencia.py): salen de los totales, no del APU.
ANALISIS = ("inc_modulo", "inc_proyecto", "inc_acumulada", "abc")
# Datos de obra (costos/obra.py)
OBRA = ("horas_hombre", "parcial_horas_hombre", "estado_apu")
TITULOS_OBRA = {"horas_hombre": "Horas-hombre por unidad", "parcial_horas_hombre": "Horas-hombre (parcial)", "estado_apu": "Estado del APU"}
CAMPO_DE_OBRA = {"horas_hombre": "horas_hombre", "parcial_horas_hombre": "horas_hombre_parcial", "estado_apu": "estado_apu"}
INTEGRADAS = FIJAS + COSTOS_UNIDAD + COSTOS_PARCIALES + ANALISIS + OBRA
TITULOS_ANALISIS = {"inc_modulo": "Incidencia en el módulo", "inc_proyecto": "Incidencia en el proyecto",
                    "inc_acumulada": "Acumulado (Pareto)", "abc": "Clase ABC"}

# La descripción es el «asa» de la fila (ahí están ver detalle, editar, quitar…): sin ella no habría cómo operar un ítem.
SIEMPRE_VISIBLES = frozenset({"descripcion"})
VISIBLES_POR_DEFECTO = frozenset(FIJAS)

# Clave de cada columna de costos en `ItemOut.costos_unitarios` / `costos_parciales` (y en los totales por módulo y proyecto).
CLAVE_DE_COSTO = {
    "materiales": "materiales", "mano_obra": "mano_obra", "equipo": "equipo", "costo_directo": "directo",
    "b2_materiales": "b2_materiales", "b2_mano_obra": "b2_mano_obra", "b2_equipo": "b2_equipo",
    "gastos_generales": "gastos_generales", "utilidad": "utilidad", "impuestos": "impuestos",
    "parcial_materiales": "materiales", "parcial_mano_obra": "mano_obra", "parcial_equipo": "equipo", "parcial_directo": "directo",
    "parcial_b2_materiales": "b2_materiales", "parcial_b2_mano_obra": "b2_mano_obra", "parcial_b2_equipo": "b2_equipo",
    "parcial_gastos_generales": "gastos_generales", "parcial_utilidad": "utilidad", "parcial_impuestos": "impuestos",
}

# Rótulos de las columnas de costos: los mismos en la tabla y en el encabezado de «Mi presupuesto» de Excel (la pantalla los repite en vistaColumnas.ts
# y una prueba compara ambas listas). Las «directas» son los jornales y recursos del APU; las «(B-2)» son las secciones como las imprime esa hoja.
TITULOS_COSTOS = {
    "materiales": "Materiales (directos)", "mano_obra": "Mano de obra (directa)", "equipo": "Equipo (directo)", "costo_directo": "Costo directo",
    "b2_materiales": "Total materiales (B-2)", "b2_mano_obra": "Total mano de obra (B-2)", "b2_equipo": "Total equipo (B-2)",
    "gastos_generales": "Gastos generales", "utilidad": "Utilidad", "impuestos": "Impuestos",
    "parcial_materiales": "Materiales directos (parcial)", "parcial_mano_obra": "Mano de obra directa (parcial)", "parcial_equipo": "Equipo directo (parcial)",
    "parcial_directo": "Costo directo (parcial)", "parcial_b2_materiales": "Total materiales B-2 (parcial)",
    "parcial_b2_mano_obra": "Total mano de obra B-2 (parcial)", "parcial_b2_equipo": "Total equipo B-2 (parcial)",
    "parcial_gastos_generales": "Gastos generales (parcial)", "parcial_utilidad": "Utilidad (parcial)", "parcial_impuestos": "Impuestos (parcial)",
}

MAX_ENTRADAS = 120
# Ancho (px) que se puede pedir arrastrando el borde de un encabezado. Las propias no bajan de 60 (lo exige `columnas.py`).
ANCHO_MIN, ANCHO_MAX, ANCHO_MIN_PROPIA = 40, 600, 60


def _ancho_valido(v: Any, minimo: int = ANCHO_MIN) -> Optional[int]:
    """El ancho pedido, dentro de los límites; None si no es un número (= ancho automático)."""
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return max(minimo, min(ANCHO_MAX, v))


def id_de_propia(c: ColumnaProyecto) -> str:
    return PREFIJO_PROPIA + c.clave


def _se_ve(c: ColumnaProyecto) -> bool:
    return (c.config or {}).get("visible") is not False


def _entrada_integrada(i: str, visible: Optional[bool] = None) -> dict[str, Any]:
    if i in SIEMPRE_VISIBLES:
        return {"id": i, "visible": True}
    return {"id": i, "visible": (i in VISIBLES_POR_DEFECTO) if visible is None else bool(visible)}


def normalizar(guardada: Optional[Iterable[Any]], columnas: Iterable[ColumnaProyecto], *, pedida: bool = False) -> list[dict[str, Any]]:
    """La lista completa y válida: todas las integradas y todas las propias, una vez cada una, sin ids que ya no existen.

    Respeta el orden de `guardada` y pone lo que falta así: las integradas que faltan, tras las integradas que ya estaban (un proyecto
    sin vista guardada queda con las seis de siempre y luego las de costos ocultas); las propias que faltan, al final y en su orden.
    La visibilidad de una propia sale de su `config`; con `pedida=True` (al guardar) sale de lo que se pidió."""
    propias = sorted(columnas, key=lambda c: (c.orden, c.id))
    por_id = {id_de_propia(c): c for c in propias}
    salida: list[dict[str, Any]] = []
    vistos: set[str] = set()
    for e in guardada or []:
        i = e.get("id") if isinstance(e, dict) else None
        if not isinstance(i, str) or i in vistos:
            continue
        if i in INTEGRADAS:
            entrada = _entrada_integrada(i, e.get("visible"))
            ancho = _ancho_valido(e.get("ancho"))
            if ancho is not None:
                entrada["ancho"] = ancho
            salida.append(entrada)
        elif i in por_id:
            visible = bool(e.get("visible", True)) if pedida and "visible" in e else _se_ve(por_id[i])
            salida.append({"id": i, "visible": visible})
        else:
            continue  # una columna propia que ya no existe, o un id desconocido
        vistos.add(i)
    faltan = [i for i in INTEGRADAS if i not in vistos]
    if faltan:
        lugar = max((k + 1 for k, e in enumerate(salida) if not e["id"].startswith(PREFIJO_PROPIA)), default=0)
        salida[lugar:lugar] = [_entrada_integrada(i) for i in faltan]
        vistos.update(faltan)
    for c in propias:
        if id_de_propia(c) not in vistos:
            salida.append({"id": id_de_propia(c), "visible": _se_ve(c)})
    return salida


def vista_de(p: Proyecto) -> list[dict[str, Any]]:
    """La vista del proyecto lista para mostrar."""
    return normalizar(p.vista_columnas, p.columnas)


def vista_de_salida(p: dict) -> list[dict]:
    """La vista de columnas de un proyecto YA armado (diccionario de `ProyectoOut`), completa: [{id, visible, ancho?}] en el orden de la tabla.
    La usan los documentos (Excel y PDF). Sin ella (un proyecto que no la trae), la de siempre."""
    propias = sorted(p.get("columnas", []), key=lambda c: (c.get("orden", 0), c.get("id", 0)))
    por_id = {PREFIJO_PROPIA + c["clave"]: c for c in propias}
    visible_propia = lambda c: c["config"].get("visible", True) is not False  # noqa: E731
    salida, vistos = [], set()
    for e in p.get("vista_columnas") or []:
        i = e.get("id")
        if i in vistos:
            continue
        if i in INTEGRADAS:
            salida.append({"id": i, "visible": True if i == "descripcion" else bool(e.get("visible")), "ancho": e.get("ancho")})
        elif i in por_id:
            salida.append({"id": i, "visible": visible_propia(por_id[i])})
        else:
            continue
        vistos.add(i)
    faltan = [{"id": i, "visible": i in FIJAS} for i in INTEGRADAS if i not in vistos]
    lugar = max((k + 1 for k, e in enumerate(salida) if not e["id"].startswith(PREFIJO_PROPIA)), default=0)
    salida[lugar:lugar] = faltan
    vistos.update(e["id"] for e in faltan)
    salida += [{"id": i, "visible": visible_propia(c)} for i, c in por_id.items() if i not in vistos]
    return salida


def guardar(db: Session, p: Proyecto, entradas: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Guarda el orden y la visibilidad pedidos. Lo que no se nombra queda como estaba (con lista vacía: la vista de siempre en las integradas,
    y las propias conservan lo suyo). Ids desconocidos se ignoran: la pantalla pudo quedar vieja tras borrar una columna en otra ventana."""
    pedidas = list(entradas)[:MAX_ENTRADAS]
    vista = normalizar(pedidas, p.columnas, pedida=True)
    pedido = {e["id"]: e for e in pedidas}
    if pedidas:  # quien no dice nada del ancho lo conserva; `ancho: null` lo quita; con la lista vacía (restablecer) se quitan todos
        anchos = {e.get("id"): e.get("ancho") for e in p.vista_columnas or [] if isinstance(e, dict)}
        for e in vista:
            if e["id"] in INTEGRADAS and "ancho" not in pedido.get(e["id"], {}):
                previo = _ancho_valido(anchos.get(e["id"]))
                if previo is not None:
                    e["ancho"] = previo
    por_id = {id_de_propia(c): c for c in p.columnas}
    orden = 0
    for e in vista:
        c = por_id.get(e["id"])
        if c is None:
            continue
        orden += 1
        if c.orden != orden:
            c.orden = orden
        if _se_ve(c) != e["visible"]:
            c.config = {**(c.config or {}), "visible": e["visible"]}  # un dict NUEVO: así SQLAlchemy nota el cambio
        pide = pedido.get(e["id"], {})
        if "ancho" in pide:  # el ancho de una propia vive en su config, como siempre
            ancho = _ancho_valido(pide["ancho"], ANCHO_MIN_PROPIA)
            config = {k: v for k, v in (c.config or {}).items() if k != "ancho"}
            if ancho is not None:
                config["ancho"] = ancho
            if config != (c.config or {}):
                c.config = config
    # De las propias solo se guarda el lugar: si se ven o no lo dice su config.
    p.vista_columnas = [{"id": e["id"]} if e["id"] in por_id else dict(e) for e in vista]
    db.commit()
    return vista_de(p)


def colocar(p: Proyecto, clave: str, junto_a: str, despues: bool) -> None:
    """Pone la columna propia `clave` al lado de la columna `junto_a` (un id de la vista). Si esa ya no existe, queda donde estaba.
    No confirma la transacción."""
    vista = normalizar(p.vista_columnas, p.columnas)
    nueva = PREFIJO_PROPIA + clave
    movida = next((e for e in vista if e["id"] == nueva), None)
    resto = [e for e in vista if e["id"] != nueva]
    k = next((k for k, e in enumerate(resto) if e["id"] == junto_a), None)
    if movida is None or k is None:
        return
    resto.insert(k + 1 if despues else k, movida)
    por_id = {id_de_propia(c): c for c in p.columnas}
    for orden, c in enumerate((por_id[e["id"]] for e in resto if e["id"] in por_id), start=1):
        c.orden = orden
    p.vista_columnas = [{"id": e["id"]} if e["id"] in por_id else dict(e) for e in resto]


def intercambiar_propias(p: Proyecto, clave_a: str, clave_b: str) -> None:
    """Cuando se mueve una columna propia con el servicio antiguo (`columnas.mover`), la vista guardada acompaña el cambio.
    Sin vista guardada no hay nada que hacer: el orden sale de `orden`."""
    if not p.vista_columnas:
        return
    lista = [dict(e) for e in p.vista_columnas if isinstance(e, dict)]
    pos = {e.get("id"): k for k, e in enumerate(lista)}
    a, b = PREFIJO_PROPIA + clave_a, PREFIJO_PROPIA + clave_b
    if a in pos and b in pos:
        lista[pos[a]], lista[pos[b]] = lista[pos[b]], lista[pos[a]]
        p.vista_columnas = lista
