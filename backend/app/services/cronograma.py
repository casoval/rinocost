from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Optional

from ..cronograma import FASES, Parametros, actividades_del_proyecto
from ..cronograma.motor import calcular, personas_necesarias
from ..cronograma.optimizador import Costos, Escenario, Optimizador, Plazo, dias_del_plazo, pico_de_personas, tope_automatico
from ..db.models import Proyecto
from ..matching import estimacion as estimacion_mod
from .cronograma_forzado import construir_forzado, costo_mano_de_obra
from ..schemas import (
    ActividadCronoOut, CronogramaIn, CronogramaOut, EscenarioCronoOut, FrenteCronoOut, ModuloCronoOut, PlazoInfoOut, SinProgramarOut,
)

_TITULOS = {
    "manual": "Manual: con las personas indicadas",
    "cumplir_plazo": "Por tiempo (automático): personas calculadas para cumplir el plazo",
    "equilibrado": "Equilibrado (automático): el mejor tiempo sin sumar gente de más",
    "mas_rapido": "Por velocidad: lo más rápido posible",
    "menor_costo": "Por costo: el más barato (plazo vs. personas)",
}


def _dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _bs(d: Decimal) -> str:
    return f"{d:.2f}"


FECHA_REFERENCIA = date(2001, 1, 1)  # un lunes: sin fecha de inicio, el «Día 1» cae en lunes y se cuentan días, no fechas


def sin_fecha(datos: CronogramaIn) -> bool:
    return datos.fecha_inicio is None


def con_referencia(datos: CronogramaIn) -> CronogramaIn:
    """Sin fecha de inicio se calcula sobre una fecha de referencia (lunes), sin feriados ni hitos con fecha."""
    if datos.fecha_inicio is not None:
        return datos
    return datos.model_copy(update={"fecha_inicio": FECHA_REFERENCIA, "feriados": [], "hitos": {}})


def calendario_de(datos: CronogramaIn) -> tuple[frozenset, frozenset]:
    """(días de la semana trabajados, feriados) según el tipo de calendario.

    «corridos»: todos los días, sin excepción (los feriados no cuentan). «habiles»: los días laborales elegidos
    (por defecto lunes a viernes, o a sábado con `trabaja_sabados`) menos los feriados."""
    if datos.calendario == "corridos":
        return frozenset(range(7)), frozenset()
    if datos.dias_laborales is not None:
        return frozenset(datos.dias_laborales), frozenset(datos.feriados)
    return frozenset(range(6 if datos.trabaja_sabados else 5)), frozenset(datos.feriados)


def _unidad(tipo: str) -> str:
    return "días calendario" if tipo == "calendario" else "días hábiles"


def _esperas_criticas(res) -> str:
    """Esperas obligatorias del pliego que están en la ruta crítica: no se acortan poniendo más gente."""
    e = [c for c in res.actividades if c.critica and c.actividad.espera_calendario > 0]
    if not e:
        return ""
    lista = ", ".join(f"ítem {c.actividad.numero} ({c.actividad.espera_calendario} días)" for c in e)
    return f" En la ruta crítica hay esperas obligatorias del pliego (fraguado, secado) que no se acortan con más gente: {lista}."


def _rendimiento_para_plazo(actividades, datos: CronogramaIn, optimizador_auto, rendimiento_actual: Decimal) -> Optional[float]:
    """Rendimiento (%) con el que la obra, con 1 persona por actividad, ocupa el plazo sin pasarse. None si no se logra (p. ej. si
    el plazo es tan largo que haría falta un rendimiento menor al 10 %)."""
    def duracion(pct: int) -> int:
        f = Decimal(pct) / 100 / rendimiento_actual  # las horas ya vienen ajustadas por el rendimiento actual
        acts = [replace(a, horas_hombre=a.horas_hombre / f) for a in actividades]
        return dias_del_plazo(optimizador_auto(acts).manual().resultado, datos.fecha_inicio, datos.tipo_plazo)

    bajo, alto = 10, 100
    if duracion(bajo) < datos.plazo_maximo:
        return None  # ni con el rendimiento mínimo (10 %) la obra llega al plazo
    # la duración baja al subir el rendimiento: se busca el menor % con el que la obra ya no pasa del plazo
    while alto - bajo > 1:
        medio = (alto + bajo) // 2
        if duracion(medio) > datos.plazo_maximo:
            bajo = medio
        else:
            alto = medio
    return float(alto) if duracion(alto) <= datos.plazo_maximo else None


def _titulo(clave: str, e: Escenario) -> str:
    return _TITULOS[clave]


def _detalle_frentes(e: Escenario) -> list[FrenteCronoOut]:
    out = []
    for f in range(1, e.frentes + 1):
        cs = sorted((c for c in e.resultado.actividades if c.frente == f), key=lambda c: (c.inicio, c.actividad.numero))
        if not cs:
            continue
        out.append(FrenteCronoOut(
            frente=f, personas=max(c.actividad.personas for c in cs), actividades=len(cs),
            numeros=[c.actividad.numero for c in cs], horas_hombre=f"{sum((c.actividad.horas_hombre for c in cs), Decimal(0)):.2f}",
            dias_habiles=sum(c.duracion for c in cs), inicio=min(c.inicio for c in cs), fin=max(c.fin for c in cs)))
    return out


def _ajustada(a, datos: CronogramaIn, horas: Decimal):
    """Aplica lo que la persona escribió en la tabla para esa actividad."""
    hh = Decimal(str(datos.horas_hombre[a.id])) if a.id in datos.horas_hombre else a.horas_hombre
    dias = datos.duraciones.get(a.id)
    personas = personas_necesarias(hh, dias, horas) if dias else a.personas
    espera = datos.esperas.get(a.id, a.espera_calendario if datos.usar_esperas_pliego else 0)
    nota = a.nota
    if espera != a.espera_calendario:  # la nota ya no debe anunciar la espera del pliego
        nota = "; ".join(t for t in nota.split("; ") if not (t.startswith("espera de ") and t.endswith("días (pliego)")))
    return replace(a, espera_calendario=espera, nota=nota, horas_hombre=hh, duracion_fija=dias, personas=max(1, personas), desde=datos.inicios.get(a.id))


def _estirar(res, datos: CronogramaIn, params, modulos_orden, manuales, horas: Decimal, frentes: bool):
    """Plazo exacto: alarga todas las actividades en la misma proporción y completa lo que falte en la ruta crítica.
    Las horas-hombre no cambian. Nunca se pasa del plazo ni toca los días que la persona fijó a mano."""
    acts = {c.actividad.id: c.actividad for c in res.actividades}
    base = {c.actividad.id: c.duracion for c in res.actividades}
    bloqueadas: set[int] = set(datos.duraciones)
    alargadas: set[int] = set()
    paso_uno = False

    def con_dias(a, dias: int):
        gente = a.personas if frentes or a.id in datos.personas else min(a.personas, max(1, personas_necesarias(a.horas_hombre, dias, horas)))
        return replace(a, duracion_fija=dias, personas=gente)

    # 1) todas en la misma proporción: así una obra larga no deja una sola actividad enorme y el resto igual
    usado = dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo)
    factor = datos.plazo_maximo / usado if usado else 1
    for _ in range(25):
        prueba = {i: a if i in bloqueadas else con_dias(a, max(base[i], int(base[i] * factor))) for i, a in acts.items()}
        nuevo = calcular(list(prueba.values()), modulos_orden, params, datos.hitos, manuales)
        if dias_del_plazo(nuevo, datos.fecha_inicio, datos.tipo_plazo) <= datos.plazo_maximo:
            alargadas.update(i for i, a in prueba.items() if i not in bloqueadas and int(base[i] * factor) > base[i])
            acts, res = prueba, nuevo
            break
        factor = 1 + (factor - 1) * 0.85  # las esperas y los redondeos pueden pasarse: se afloja un poco

    # 2) los días que todavía falten, en la ruta crítica
    for _ in range(600):
        falta = datos.plazo_maximo - dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo)
        criticas = [c for c in res.actividades if c.critica and c.actividad.id not in bloqueadas]
        if falta <= 0 or not criticas:
            break
        c = min(criticas, key=lambda x: (x.duracion / base[x.actividad.id], x.actividad.numero))
        a = c.actividad
        dias = c.duracion + (1 if paso_uno else max(1, falta // 10))
        prueba = {**acts, a.id: con_dias(a, dias)}
        nuevo = calcular(list(prueba.values()), modulos_orden, params, datos.hitos, manuales)
        if dias_del_plazo(nuevo, datos.fecha_inicio, datos.tipo_plazo) > datos.plazo_maximo:
            if paso_uno:
                bloqueadas.add(a.id)
            paso_uno = True
            continue
        acts, res = prueba, nuevo
        alargadas.add(a.id)
    return res, len(alargadas)


def calcular_cronograma(proyecto: Proyecto, datos: CronogramaIn) -> CronogramaOut:
    """Cronograma a partir de la mano de obra de los APU del proyecto (no se guarda: se calcula al pedirlo).

    Objetivo «cumplir_plazo» = modo AUTOMÁTICO: el programa decide solo las personas de cada actividad y el tope, con la
    lógica constructiva (cada etapa espera a la anterior; las predecesoras se pueden editar). En los demás objetivos se
    respetan las personas y el tope que indica el usuario."""
    sin_f = sin_fecha(datos)
    datos = con_referencia(datos)
    horas = Decimal(str(datos.horas_jornada))
    costos = Costos(Decimal(str(datos.costo_indirecto_dia)), Decimal(str(datos.costo_por_persona)))
    auto = datos.objetivo in ("cumplir_plazo", "equilibrado")  # el programa decide las personas de cada actividad
    if datos.objetivo == "cumplir_plazo" and datos.plazo_maximo is None:
        raise ValueError("Para «Cumplir el plazo» indica el plazo máximo de la obra.")
    if datos.objetivo == "menor_costo" and costos.indirecto_dia <= 0:
        raise ValueError("Para buscar el menor costo indica el costo indirecto por día de obra (gastos generales diarios).")

    modulos_orden = [m.id for m in proyecto.modulos]
    plazo = Plazo(datos.plazo_maximo, datos.tipo_plazo)
    manuales = {i: list(v) for i, v in datos.predecesoras.items()}
    # Plan del usuario: sus personas, su tope y su secuencia (si la secuencia es la constructiva, con sus predecesoras)
    rendimiento = Decimal(str(datos.rendimiento_pct)) / 100
    actividades, sin = actividades_del_proyecto(proyecto, datos.personas_por_defecto, {} if auto else datos.personas, horas, rendimiento)
    actividades = [_ajustada(a, datos, horas) for a in actividades]
    semana, feriados = calendario_de(datos)
    params = Parametros(datos.fecha_inicio, horas, datos.trabaja_sabados, feriados, datos.secuencia, datos.frentes, semana)
    opt = Optimizador(
        actividades, modulos_orden, params, datos.hitos, {a.id: a.personas for a in actividades}, datos.max_personas,
        plazo, costos, manuales if datos.secuencia == "logica_constructiva" else None,
    )
    escenarios: dict[str, Escenario] = {"manual": opt.manual()}
    tope_auto = tope_automatico(actividades, horas)
    plazo_info: Optional[PlazoInfoOut] = None
    lento_auto = None  # plan con 1 persona por actividad (el más largo posible); solo si se calculó el plan automático
    dias_al_100: Optional[int] = None

    def optimizador_auto(acts) -> Optimizador:
        """Plan automático: parte de 1 persona por actividad, con la lógica constructiva, y suma gente solo donde acorta la ruta crítica."""
        acts_auto = [replace(a, personas=1) for a in acts]
        return Optimizador(acts_auto, modulos_orden, replace(params, secuencia="logica_constructiva"), datos.hitos,
                           {a.id: 1 for a in acts_auto}, tope_auto, plazo, costos, manuales)

    if actividades:
        escenarios["mas_rapido"] = opt.mas_rapido()
        if costos.indirecto_dia > 0:
            escenarios["menor_costo"] = opt.menor_costo()
        # El plan automático (y los límites entre los que se mueve la obra) solo se calcula si hace falta: es el paso más pesado.
        if datos.objetivo == "equilibrado" or datos.plazo_maximo is not None:
            opt_auto = optimizador_auto(actividades)
            equilibrado, lento, rapido_auto = opt_auto.equilibrado()
            if datos.plazo_maximo is not None:
                escenarios["cumplir_plazo"] = opt_auto.cumplir_plazo()
            escenarios["equilibrado"] = equilibrado
            lento_auto = lento
            mas_largo = dias_del_plazo(lento.resultado, datos.fecha_inicio, datos.tipo_plazo)
            plazo_info = PlazoInfoOut(unidad=_unidad(datos.tipo_plazo), mas_largo=mas_largo,
                                      mas_corto=dias_del_plazo(rapido_auto.resultado, datos.fecha_inicio, datos.tipo_plazo))
            if datos.plazo_maximo is not None and datos.plazo_maximo > mas_largo:
                plazo_info.rendimiento_sugerido = _rendimiento_para_plazo(actividades, datos, optimizador_auto, rendimiento)
    elegido = escenarios.get(datos.objetivo, escenarios["manual"])
    res = elegido.resultado
    es_auto = elegido is escenarios.get("cumplir_plazo") or elegido is escenarios.get("equilibrado")
    tope_usado = tope_auto if es_auto else datos.max_personas

    def cumple(e: Escenario):
        if datos.plazo_maximo is None or not e.resultado.actividades:
            return None
        return dias_del_plazo(e.resultado, datos.fecha_inicio, datos.tipo_plazo) <= datos.plazo_maximo

    alargadas = 0
    if datos.plazo_exacto and datos.plazo_maximo is not None and res.actividades and dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo) < datos.plazo_maximo:
        res, alargadas = _estirar(res, datos, replace(params, secuencia=elegido.secuencia or params.secuencia), modulos_orden,
                                  manuales if elegido.secuencia == "logica_constructiva" else None, horas, bool(elegido.frentes))
        elegido.resultado = res  # el mismo escenario: sigue marcado como «en uso»
        elegido.dias_calendario = dias_del_plazo(res, datos.fecha_inicio, "calendario")
        elegido.dias_habiles = res.dias_habiles
        elegido.pico_personas = pico_de_personas(res)
        if not elegido.frentes:
            elegido.personal_total = elegido.pico_personas
        elegido.costo_plazo = costos.indirecto_dia * elegido.dias_calendario

    nombre_modulo = {m.id: m for m in proyecto.modulos}
    from .proyectos import codigo_de_modulo  # numeración configurada: la misma que en el presupuesto
    conf = getattr(proyecto, "numeracion", None) or {}
    codigos, etiquetas = {}, {}
    for n_mod, m in enumerate(proyecto.modulos, start=1):
        codigos[m.id] = codigo_de_modulo(conf.get("modulo", "M01"), n_mod, m.codigo)
        for n_it, i in enumerate(m.items, start=1):
            etiquetas[i.id] = f"{n_mod}.{n_it}" if conf.get("items") == "por_modulo" else str(i.numero)
    modulos = [
        ModuloCronoOut(id=m.id, codigo=codigos[m.id], nombre=nombre_modulo[m.id].nombre, inicio=m.inicio,
                       fin=m.fin, hito=m.hito, atraso_dias=m.atraso_dias, dias_habiles=m.dias_habiles)
        for m in res.modulos
    ]
    avisos: list[str] = []
    detalle = _detalle_frentes(elegido) if elegido.frentes else []
    logica = elegido.secuencia == "logica_constructiva"
    if datos.plazo_maximo is not None and res.actividades:
        unidad = _unidad(datos.tipo_plazo)
        usado = dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo)
        if cumple(elegido):
            avisos.append(f"Cumple el plazo: {usado} {unidad} de {datos.plazo_maximo} permitidos.")
            if alargadas:
                avisos.append(f"Plazo exacto: se alargaron {alargadas} actividades para ocupar los {datos.plazo_maximo} "
                              f"{unidad}. Las horas-hombre no cambian: es más tiempo para el mismo trabajo.")
            elif datos.plazo_exacto and usado < datos.plazo_maximo:
                avisos.append(f"No se pudo llegar exactamente a {datos.plazo_maximo} {unidad}: queda en {usado}. "
                              "Revisa los días que fijaste a mano en la tabla.")
            if not datos.plazo_exacto and plazo_info is not None and datos.plazo_maximo > plazo_info.mas_largo:
                sug = plazo_info.rendimiento_sugerido
                avisos.append(
                    f"La obra no se puede alargar más: aun con 1 persona por actividad (lo mínimo) dura {plazo_info.mas_largo} {unidad}, "
                    f"menos que tu plazo de {datos.plazo_maximo}. Para que ocupe el plazo, baja el rendimiento de la mano de obra "
                    + (f"(con {sug:g} % la obra dura cerca de {datos.plazo_maximo} {unidad})." if sug is not None
                       else "(el plazo es demasiado largo para lograrlo solo con el rendimiento).")
                    + " Esto cambia las duraciones del cronograma, no los precios del presupuesto.")
        elif es_auto:
            minimo = usado  # el plan automático ya lleva a su tope todas las actividades que acortan la ruta crítica
            avisos.append(
                f"No se alcanza el plazo de {datos.plazo_maximo} {unidad}: aun con hasta {tope_auto} personas en cada actividad "
                f"de la ruta crítica, la obra no baja de {minimo} {unidad}.{_esperas_criticas(res)} También la limitan que las "
                "etapas van una tras otra y el tope de cuadrilla. Amplía el plazo, o en la columna «Predecesoras» permite que "
                "más ítems se hagan a la vez.")
        else:
            rapido = escenarios["mas_rapido"]
            minimo = dias_del_plazo(rapido.resultado, datos.fecha_inicio, datos.tipo_plazo)
            auto_e = escenarios.get("cumplir_plazo")
            if auto_e is not None and not cumple(auto_e):
                dias_auto = dias_del_plazo(auto_e.resultado, datos.fecha_inicio, datos.tipo_plazo)
                avisos.append(
                    f"El plazo de {datos.plazo_maximo} {unidad} no se puede cumplir: ni calculando las personas automáticamente "
                    f"(método «Por tiempo») baja de {dias_auto} {unidad}.{_esperas_criticas(auto_e.resultado)} "
                    "Amplía el plazo o revisa las predecesoras.")
            elif minimo > datos.plazo_maximo:
                avisos.append(
                    f"No se alcanza el plazo de {datos.plazo_maximo} {unidad} con esta secuencia: aun con hasta "
                    f"{datos.max_personas} personas por actividad lo más corto posible es {minimo} {unidad} (hoy {usado}). "
                    "Elige el método «Por tiempo» para que el programa calcule las personas, o amplía el plazo.")
            else:
                avisos.append(f"Con este plan la obra dura {usado} {unidad} y el plazo es {datos.plazo_maximo}. "
                              "Elige el método «Por tiempo» para que se calculen las personas necesarias.")
    if datos.objetivo == "equilibrado" and es_auto and plazo_info is not None:
        avisos.append(
            f"Equilibrado: la obra dura {dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo)} {_unidad(datos.tipo_plazo)} con hasta "
            f"{elegido.pico_personas} personas a la vez. Con 1 persona por actividad serían {plazo_info.mas_largo}; lo más rápido que "
            f"se puede es {plazo_info.mas_corto}, pero pidiendo mucha más gente. Se eligió el punto donde sumar más personas deja de "
            "compensar el tiempo que se ahorra.")
    if datos.rendimiento_pct != 100:
        avisos.append(
            f"Rendimiento de la mano de obra al {datos.rendimiento_pct:g} %: las horas-hombre de cada ítem se ajustaron "
            f"({'más' if datos.rendimiento_pct < 100 else 'menos'} horas por el mismo trabajo). Solo cambia las duraciones; "
            "los precios del presupuesto no se tocan.")
    forzado = None
    if res.actividades:
        if datos.rendimiento_pct != 100:  # cuánto duraría la obra (1 persona por actividad) si se respetaran los APU al 100 %
            acts_100 = [replace(a, horas_hombre=a.horas_hombre * rendimiento) for a in actividades]
            dias_al_100 = dias_del_plazo(optimizador_auto(acts_100).manual().resultado, datos.fecha_inicio, datos.tipo_plazo)
        ids = {a.id for a in actividades}
        forzado = construir_forzado(
            datos=datos, unidad=_unidad(datos.tipo_plazo), dias=dias_del_plazo(res, datos.fecha_inicio, datos.tipo_plazo),
            cumple=cumple(elegido), pico=elegido.pico_personas, personal_total=elegido.personal_total,
            horas_hombre=sum((a.horas_hombre for a in actividades), Decimal(0)), plazo_info=plazo_info, dias_al_100=dias_al_100,
            pico_minimo=lento_auto.pico_personas if lento_auto is not None else None, costo_mo=costo_mano_de_obra(proyecto, ids),
            indirecto_dia=float(costos.indirecto_dia), equilibrado=escenarios.get("equilibrado"), tope=tope_usado,
            esperas=[(c.actividad.numero, c.actividad.nombre, c.actividad.espera_calendario) for c in res.actividades if c.actividad.espera_calendario],
            texto_esperas=_esperas_criticas(res))
    if es_auto:
        cuadrillas = [c.actividad.personas for c in res.actividades]
        avisos.append(
            f"Cálculo automático: cada actividad lleva entre {min(cuadrillas)} y {max(cuadrillas)} personas (tope automático "
            f"{tope_auto} por actividad); como máximo trabajan {elegido.pico_personas} personas a la vez. Solo se suma gente a "
            "las actividades de la ruta crítica, y se quita la que sobra mientras el plazo se siga cumpliendo.")
    if logica:
        editadas = sum(1 for c in res.actividades if c.predecesora_manual)
        avisos.append(
            "Predecesoras por lógica constructiva: demolición → obra gruesa → instalaciones → revoques, cielos y pisos → "
            "carpintería → pintura → artefactos → limpieza. La etapa de cada ítem se deduce de su nombre; revísala y corrige "
            "las predecesoras que no correspondan"
            + (f" ({editadas} ítem(s) con predecesoras editadas por ti)." if editadas else "."))
        con_espera = [c for c in res.actividades if c.actividad.espera_calendario > 0 and c.espera_fin]
        if con_espera:
            from ..cronograma.logica import dependen_de
            dep = dependen_de([c.actividad for c in res.actividades])
            num = {c.actividad.id: c.actividad.numero for c in res.actividades}
            partes = []
            for c in con_espera:
                esperan = sorted(num[i] for i, bases in dep.items() if c.actividad.id in bases and i in num)
                esperan += sorted(num[x.actividad.id] for x in res.actividades
                                  if x.predecesora_manual and c.actividad.id in x.predecesoras_definidas and num[x.actividad.id] not in esperan)
                quien = (f"la esperan los ítems {', '.join(map(str, esperan))}" if esperan
                         else "ningún ítem la espera (solo cuenta para el fin de obra)")
                partes.append(f"ítem {c.actividad.numero}: {c.actividad.espera_calendario} días, {quien}")
            avisos.append(
                "Esperas obligatorias del pliego (curado, fraguado, secado), dibujadas rayadas: " + "; ".join(partes) + ". "
                "Corren en paralelo con el resto de la obra: solo frenan a lo que se construye sobre ese ítem (se deduce del nombre) "
                "y a lo que definas en «Predecesoras»; la obra no se entrega antes de que terminen. "
                "Si otro ítem debe esperar un curado y no aparece en la lista, agrégalo en «Predecesoras».")
    elif elegido.personas_agregadas and datos.objetivo != "manual":
        avisos.append(f"Se sumaron {elegido.personas_agregadas} persona(s) en actividades de la ruta crítica "
                      f"(pico de {elegido.pico_personas} personas trabajando el mismo día).")
    for m in modulos:
        if m.atraso_dias and m.fin and m.hito:
            avisos.append(f"El módulo {m.codigo} ({m.nombre}) termina el {_dmy(m.fin)}, {m.atraso_dias} días {'hábiles ' if datos.calendario == 'habiles' else ''}"
                          f"después de su hito ({_dmy(m.hito)}). Aumenta las personas de las actividades críticas.")
    if sin:
        avisos.append(f"{len(sin)} ítem(s) no se pudieron programar porque su APU no tiene toda la mano de obra "
                      "con cantidad (ver la lista).")
    n_estimados = sum(
        1 for m in proyecto.modulos for it in m.items if it.apu is not None and any(
            l.tipo == "mano_obra" and "cantidad" in estimacion_mod.cargar(getattr(l, "estimacion", None)) for l in it.apu.lineas))
    if n_estimados:
        avisos.append(f"{n_estimados} ítem(s) usan horas de mano de obra ESTIMADAS por el modo automático: sus duraciones son "
                      "aproximadas. Revísalas (colores naranja y rojo) en «Armar APU».")
    if sin_f and datos.calendario == "habiles":
        avisos.append("Sin fecha de inicio el plazo se cuenta en días: el Día 1 se toma como lunes para saber qué días no se trabajan "
                      "(no se consideran feriados). Si das la fecha de inicio, se usan fechas y feriados reales.")
    if not res.actividades:
        avisos.append("Todavía no hay ítems programables: carga las cantidades de mano de obra en los APU.")

    return CronogramaOut(
        fecha_inicio=datos.fecha_inicio, sin_fecha=sin_f, fecha_fin=res.fecha_fin, dias_habiles=res.dias_habiles,
        dias_calendario=elegido.dias_calendario, plazo_maximo=datos.plazo_maximo, tipo_plazo=datos.tipo_plazo,
        calendario=datos.calendario, dias_laborales=sorted(semana), horas_jornada=float(horas),
        cumple_plazo=cumple(elegido), objetivo=datos.objetivo if datos.objetivo in escenarios else "manual",
        pico_personas=elegido.pico_personas, secuencia_usada=elegido.secuencia, frentes=elegido.frentes,
        automatico=es_auto, max_personas_usado=tope_usado, personal_total=elegido.personal_total, frentes_detalle=detalle,
        rendimiento_pct=datos.rendimiento_pct, plazo_info=plazo_info, forzado=forzado,
        escenarios=[
            EscenarioCronoOut(
                clave=k, titulo=_titulo(k, e), frentes=e.frentes, personal_total=e.personal_total, dias_calendario=e.dias_calendario, dias_habiles=e.dias_habiles,
                fecha_fin=e.resultado.fecha_fin, pico_personas=e.pico_personas, personas_agregadas=e.personas_agregadas,
                costo_plazo=_bs(e.costo_plazo), costo_movilizacion=_bs(e.costo_movilizacion), costo_total=_bs(e.costo_total),
                cumple_plazo=cumple(e), seleccionado=e is elegido)
            for k, e in escenarios.items()
        ] if res.actividades else [],
        actividades=[
            ActividadCronoOut(
                item_id=c.actividad.id, numero=c.actividad.numero, nombre=c.actividad.nombre,
                modulo_id=c.actividad.modulo, modulo_codigo=codigos[c.actividad.modulo], etiqueta=etiquetas[c.actividad.id],
                horas_hombre=f"{c.actividad.horas_hombre:.2f}", personas=c.actividad.personas,
                duracion_dias=c.duracion, inicio=c.inicio, fin=c.fin, holgura_dias=c.holgura, critica=c.critica,
                espera_dias=c.actividad.espera_calendario, espera_fin=c.espera_fin, duracion_total=c.duracion + (c.espera_laborables if c.espera_fin else 0),
                fin_total=c.espera_fin or c.fin, nota=c.actividad.nota, predecesoras=c.predecesoras,
                predecesoras_definidas=c.predecesoras_definidas, predecesora_manual=c.predecesora_manual,
                fase=FASES[c.fase] if c.fase >= 0 else "", frente=c.frente)
            for c in res.actividades
        ],
        modulos=modulos,
        sin_programar=[SinProgramarOut(item_id=i.id, numero=i.numero, nombre=i.descripcion, motivo=motivo) for i, motivo in sin],
        avisos=avisos,
    )
