"""Aviso cuando la persona FUERZA el tiempo de la obra: qué cambia, qué deja de cumplirse, y qué tiempos conviene usar.

Se considera «forzar» cuando:
  · el rendimiento de la mano de obra no es 100 % (se estiran o se aprietan las duraciones respecto de los APU), o
  · el plazo es más corto que lo que dura la obra con la gente mínima (hay que sumar personas), o no se alcanza.
Solo describe y recomienda: no cambia ningún cálculo.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from ..schemas import AlertaForzadoOut, CambioForzadoOut, ForzadoOut, RecomendacionTiempoOut


def _bs(v: float) -> str:
    return f"Bs {v:,.0f}".replace(",", ".")


def costo_mano_de_obra(proyecto: Any, item_ids: set[int]) -> Optional[Decimal]:
    """Costo directo de mano de obra de los ítems programados (cantidad del ítem × cantidad × precio de cada línea). None si falta algún precio."""
    total = Decimal(0)
    for m in proyecto.modulos:
        for it in m.items:
            if it.id not in item_ids or getattr(it, "apu", None) is None or it.cantidad is None:
                continue
            for l in it.apu.lineas:
                if l.tipo != "mano_obra":
                    continue
                precio = getattr(l, "precio_unitario", None)
                if l.cantidad is None or precio is None:
                    return None
                total += Decimal(str(it.cantidad)) * Decimal(str(l.cantidad)) * Decimal(str(precio))
    return total


def construir_forzado(
    *, datos: Any, unidad: str, dias: int, cumple: Optional[bool], pico: int, personal_total: int, horas_hombre: Decimal,
    plazo_info: Any, dias_al_100: Optional[int], pico_minimo: Optional[int], costo_mo: Optional[Decimal],
    indirecto_dia: float, esperas: list[tuple[int, str, int]], equilibrado: Any, tope: int, texto_esperas: str,
) -> Optional[ForzadoOut]:
    rend = float(datos.rendimiento_pct)
    plazo = datos.plazo_maximo
    acelera_con_gente = plazo is not None and plazo_info is not None and plazo < plazo_info.mas_largo
    no_cumple = cumple is False
    if rend == 100 and not acelera_con_gente and not no_cumple:
        return None

    cambios: list[CambioForzadoOut] = []
    alertas: list[AlertaForzadoOut] = []
    reco: list[RecomendacionTiempoOut] = []
    f = rend / 100

    # ---- rendimiento distinto del de los APU ----
    if rend != 100:
        cambios.append(CambioForzadoOut(concepto="Rendimiento de la mano de obra", antes="100 % (como dicen los APU)", despues=f"{rend:g} %"))
        hh_100 = float(horas_hombre) * f  # las horas del cronograma ya vienen divididas entre el rendimiento
        cambios.append(CambioForzadoOut(
            concepto="Horas-hombre del cronograma", antes=f"{hh_100:,.0f} h".replace(",", "."),
            despues=f"{float(horas_hombre):,.0f} h ({(1 / f - 1) * 100:+.0f} %)".replace(",", ".")))
        if dias_al_100 is not None:
            cambios.append(CambioForzadoOut(concepto="Duración de la obra (1 persona por actividad)", antes=f"{dias_al_100} {unidad}", despues=f"{dias} {unidad}"))
        if rend < 100:
            extra = float(costo_mo) * (1 / f - 1) if costo_mo is not None else None
            if extra is not None:
                cambios.append(CambioForzadoOut(concepto="Mano de obra necesaria vs. la del presupuesto", antes=_bs(float(costo_mo)),
                                                despues=f"{_bs(float(costo_mo) + extra)} ({_bs(extra)} más)"))
            alertas.append(AlertaForzadoOut(
                nivel="alta", titulo="El presupuesto no cubre este rendimiento",
                detalle=(f"Los precios del presupuesto (APU) suponen un rendimiento del 100 %. Con {rend:g} % la mano de obra necesita "
                         f"{(1 / f - 1) * 100:.0f} % más horas por el mismo trabajo"
                         + (f": unos {_bs(extra)} que NO están en el presupuesto." if extra is not None else ": ese costo NO está en el presupuesto.")),
                recomendacion=("Si la obra de verdad va a rendir menos, corrige los APU o el precio. Si solo quieres ocupar el plazo, es más seguro "
                               "dejar el 100 % y tratar el margen como contingencia.")))
            if indirecto_dia > 0 and dias_al_100 is not None and dias > dias_al_100:
                masgg = (dias - dias_al_100) * indirecto_dia
                alertas.append(AlertaForzadoOut(
                    nivel="media", titulo="Mayores gastos generales por una obra más larga",
                    detalle=f"{dias - dias_al_100} {unidad} más a {_bs(indirecto_dia)} por día suman unos {_bs(masgg)} de gastos generales.",
                    recomendacion="Revisa que el presupuesto o el contrato prevean estos gastos."))
            alertas.append(AlertaForzadoOut(
                nivel="info", titulo="Efectos de una obra más larga",
                detalle=("Una obra más larga suele exponerse a subidas de precios de materiales y a más tiempo de supervisión y de personal fijo. "
                         "El cronograma no los calcula."),
                recomendacion="Verifica que el contrato incluya ajuste de precios y que el plazo contractual tenga holgura para lluvias y feriados."))
            reco.append(RecomendacionTiempoOut(
                titulo="Mantener 100 % y usar el margen", rendimiento=100.0,
                detalle=(f"Con 100 % la obra dura {dias_al_100} {unidad}" + (f" y te sobran {plazo - dias_al_100} {unidad} del plazo de {plazo}." if plazo and dias_al_100 and plazo > dias_al_100 else "."))
                if dias_al_100 is not None else "Vuelve al rendimiento que dicen los APU."))
        else:
            alertas.append(AlertaForzadoOut(
                nivel="alta", titulo="Rendimiento superior al de los APU",
                detalle=(f"Se supone que la gente rinde {rend:g} % de lo que dicen los APU. Es una suposición optimista: si no se cumple, "
                         "la obra se atrasa y el costo real de mano de obra sube sobre el presupuesto."),
                recomendacion="Evita pasar de 120 %. Para acortar, es más seguro sumar personas (método «Equilibrado» o «Por velocidad») que confiar en que rindan más."))

    # ---- plazo más corto que lo que dura la obra con la gente mínima ----
    if acelera_con_gente or no_cumple:
        if pico_minimo is not None:
            cambios.append(CambioForzadoOut(concepto="Personas a la vez (máx.)", antes=f"{pico_minimo} (1 por actividad)", despues=str(pico)))
        if plazo_info is not None:
            cambios.append(CambioForzadoOut(concepto="Duración de la obra", antes=f"{plazo_info.mas_largo} {unidad} (gente mínima)", despues=f"{dias} {unidad}"))
        if no_cumple:
            minimo = plazo_info.mas_corto if plazo_info is not None else None
            alertas.append(AlertaForzadoOut(
                nivel="alta", titulo=f"No se alcanza el plazo de {plazo} {unidad}",
                detalle=(f"Lo más corto que da el programa son {minimo} {unidad}" if minimo is not None else "El plazo es más corto de lo que da el programa")
                        + f" (con hasta {tope} personas por actividad y la secuencia constructiva)." + texto_esperas,
                recomendacion=("Amplía el plazo, sube el tope de personas por actividad, alarga la jornada (10 o 12 h con horas extra) o define a mano "
                               "predecesoras para que más ítems corran a la vez.")))
            if minimo is not None:
                reco.append(RecomendacionTiempoOut(
                    titulo="Plazo mínimo realista", plazo=minimo, objetivo="cumplir_plazo",
                    detalle=f"{minimo} {unidad} es lo más corto posible, pero pide muchísima gente: confírmalo con tu equipo antes de comprometerlo."))
        else:
            alertas.append(AlertaForzadoOut(
                nivel="media", titulo="Para llegar al plazo se suma mucha gente",
                detalle=(f"La obra pasa de {pico_minimo or 1} a hasta {pico} personas a la vez ({personal_total} en total). Más gente implica más "
                         "costo de movilización, más riesgo de congestión entre frentes y más exigencia de seguridad, y el rendimiento real "
                         "suele bajar cuando las cuadrillas son grandes."),
                recomendacion="Compara con el método «Equilibrado», que busca el mejor tiempo sin sumar gente de más."))
        if esperas:
            lista = "; ".join(f"ítem {n} ({nombre[:40]}): {d} d" for n, nombre, d in esperas[:4])
            alertas.append(AlertaForzadoOut(
                nivel="alta", titulo="Hay esperas obligatorias que no se acortan",
                detalle=f"El curado o fraguado de estos ítems no baja con más gente ni con más horas: {lista}.",
                recomendacion="Pon esos ítems al inicio de la obra para que curen mientras se hace lo demás; no intentes acortar la espera."))

    if equilibrado is not None and datos.objetivo != "equilibrado":
        reco.append(RecomendacionTiempoOut(
            titulo="Tiempo equilibrado", objetivo="equilibrado",
            plazo=int(equilibrado.dias_calendario) if datos.tipo_plazo == "calendario" else int(equilibrado.dias_habiles),
            detalle=f"El mejor compromiso: {equilibrado.dias_calendario} días calendario con hasta {equilibrado.pico_personas} personas a la vez."))

    titulo = ("Estás forzando el tiempo de la obra" if not no_cumple else "El tiempo pedido no se puede cumplir")
    return ForzadoOut(titulo=titulo, cambios=cambios, alertas=alertas, recomendaciones=reco)
