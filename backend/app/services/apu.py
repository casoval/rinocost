"""Vinculación de ítems del proyecto con APU de la biblioteca, según el modo de recursos."""
import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session, selectinload

from ..db.models import AlertaImportacion, Apu, ApuLinea, Biblioteca, Equivalencia, Item, Modulo, Proyecto, Recurso
from ..importers.b1_parser import parse_cantidad
from ..matching import (
    ApuRef, ApuSimilar, Candidato, Estimador, LineaApuNueva, LineaBib, MuestraLinea, RecursoCat, RequisitoRef, armar_lineas,
    clave_equivalencia, costo_unitario, ordenar_candidatos, peor_clase, preparar, sugerir,
)
from ..matching import estimacion as estimacion_mod
from ..matching.apu_modos import completar_linea
from ..matching.estimacion import clave_de_recurso
from . import confirmaciones as confirmaciones_srv
from ..matching import semaforo as semaforo_mod
from ..schemas import RecursoProyectoOut, UsoRecursoOut
from . import costos as costos_srv
from . import monedas as monedas_srv
from . import equivalencias as equivalencias_srv
from . import origen as origen_mod
from ..matching.apu_modos import unidad_por_defecto
from ..matching.motor import ORDEN_CONFIANZA, RecursoRef, buscar_recurso
from ..matching import conocimiento
from ..matching.estimacion import normalizar_unidad


log = logging.getLogger(__name__)

# Un APU parecido solo sirve de «donante» de cantidades si se parece al ítem al menos tanto como esto (el piso del motor de
# coincidencia para «baja»). Lo que se toma de ellos queda marcado como suposición y se avisa.
UMBRAL_DONANTE = 0.40
MAX_DONANTES = 5


def _clase_vinculo(confianza: Optional[str], confirmado: bool) -> str:
    """Confianza de las líneas que vienen del APU elegido: exacta si la persona lo eligió o el parecido es alto;
    si no (parecido medio o bajo), suposición."""
    return "exacta" if (confirmado or confianza == "alta") else "supuesta"


def _dec(v) -> Optional[Decimal]:
    return None if v is None else Decimal(v)


def _requisitos(item: Item) -> list[RequisitoRef]:
    return [RequisitoRef(r.tipo, r.nombre, r.unidad, r.pagina, r.detalle) for r in item.requisitos]


def _lineas_biblioteca(apu: Apu) -> list[LineaBib]:
    return [LineaBib(l.tipo, l.descripcion, l.unidad, _dec(l.cantidad), _dec(l.precio_unitario),
                     l.origen_rendimiento or "biblioteca", l.recurso_id) for l in apu.lineas]


def _apus_de_biblioteca(db: Session, biblioteca_ids: Optional[Sequence[int]]) -> list[Apu]:
    """Los APU de las bibliotecas, primero los de la biblioteca con menor número de prioridad."""
    consulta = select(Apu).join(Biblioteca, Apu.biblioteca_id == Biblioteca.id).where(Apu.biblioteca_id.is_not(None))
    if biblioteca_ids:
        consulta = consulta.where(Apu.biblioteca_id.in_(list(biblioteca_ids)))
    return list(db.scalars(consulta.order_by(Biblioteca.prioridad, Biblioteca.id, Apu.id).options(selectinload(Apu.lineas))).all())


def _contexto_ranking(db: Session, apus: Sequence[Apu]):
    """(líneas, prioridad, biblioteca) de cada APU: lo que necesita el ranking por completitud."""
    prioridad_bib = {b.id: (b.prioridad if b.prioridad is not None else 100) for b in db.scalars(select(Biblioteca)).all()}
    return (
        {a.id: _lineas_biblioteca(a) for a in apus},
        {a.id: prioridad_bib.get(a.biblioteca_id, 100) for a in apus},
        {a.id: a.biblioteca_id for a in apus},
    )


def _catalogo(db: Session, biblioteca_ids: Optional[Sequence[int]] = None) -> list[RecursoCat]:
    """Los recursos (materiales, mano de obra, equipo) de las bibliotecas, con su unidad y precio de referencia.
    Sirven para completar lo que el pliego pide y el APU no trae (p. ej. «Peón» → unidad Hr y su precio)."""
    consulta = select(Recurso, Biblioteca.nombre).join(Biblioteca, Recurso.biblioteca_id == Biblioteca.id).where(Recurso.biblioteca_id.is_not(None))
    if biblioteca_ids:
        consulta = consulta.where(Recurso.biblioteca_id.in_(list(biblioteca_ids)))
    # Si el mismo recurso está en varias bibliotecas, el motor toma el primero: el de la biblioteca de menor prioridad.
    consulta = consulta.order_by(Biblioteca.prioridad, Recurso.biblioteca_id, Recurso.id)
    return [
        RecursoCat(r.id, r.tipo, r.nombre, r.unidad or unidad_por_defecto(r.tipo),
                   None if r.precio_referencia is None else Decimal(str(r.precio_referencia)), nb or "")
        for r, nb in db.execute(consulta).all()
    ]


def _clave_item(item: Item) -> str:
    return " ".join(preparar(item.descripcion).tokens)


def _muestras(db: Session, biblioteca_ids: Optional[Sequence[int]] = None) -> list[MuestraLinea]:
    """Las líneas de los APU de las bibliotecas: la materia prima de las medianas del modo automático."""
    consulta = select(ApuLinea, Apu.unidad_normalizada).join(Apu, ApuLinea.apu_id == Apu.id).where(Apu.biblioteca_id.is_not(None))
    if biblioteca_ids:
        consulta = consulta.where(Apu.biblioteca_id.in_(list(biblioteca_ids)))
    return [MuestraLinea(l.tipo, l.recurso_id, l.unidad or "", _dec(l.cantidad), _dec(l.precio_unitario), ua or "")
            for l, ua in db.execute(consulta).all()]


def crear_estimador(db: Session, biblioteca_ids: Optional[Sequence[int]] = None, catalogo: Optional[Sequence[RecursoCat]] = None,
                    equivalencias: Optional[dict] = None, solo_confirmado: bool = False) -> Estimador:
    """El estimador. Se crea una vez y sirve para todos los ítems del proyecto. Con `solo_confirmado` (modos semi y manual) no
    estima nada: solo devuelve lo que la persona confirmó antes. Lo confirmado vale siempre, en cualquier modo."""
    return Estimador(
        catalogo if catalogo is not None else _catalogo(db, biblioteca_ids), [] if solo_confirmado else _muestras(db, biblioteca_ids),
        equivalencias if equivalencias is not None else equivalencias_srv.indice(db),
        confirmaciones=confirmaciones_srv.cargar(db), solo_confirmado=solo_confirmado,
    )


def _equivalencias(db: Session) -> dict[str, int]:
    return {e.clave: e.apu_id for e in db.scalars(select(Equivalencia)).all()}


def candidatos_para_item(
    db: Session, item: Item, biblioteca_ids: Optional[Sequence[int]] = None, maximo: int = 5
) -> list[Candidato]:
    apus = _apus_de_biblioteca(db, biblioteca_ids)
    refs = [ApuRef(a.id, a.nombre, a.unidad_normalizada) for a in apus]
    cands = sugerir(item.descripcion, item.unidad_normalizada, refs, _equivalencias(db), maximo + 5)
    lineas, prioridad, biblioteca = _contexto_ranking(db, apus)
    return ordenar_candidatos(cands, _requisitos(item), lineas, prioridad, biblioteca, equivalencias_srv.indice(db))[:maximo]


def _guardar_equivalencia(db: Session, item: Item, apu_id: int) -> None:
    clave = clave_equivalencia(item.descripcion, item.unidad_normalizada)
    existente = db.scalar(select(Equivalencia).where(Equivalencia.clave == clave))
    if existente:
        existente.apu_id = apu_id
    else:
        db.add(Equivalencia(clave=clave, apu_id=apu_id))


def vincular_item(
    db: Session, item: Item, apu_id: Optional[int], modo: str, recordar: bool = True,
    confianza: Optional[str] = None, confirmado: bool = True, catalogo: Optional[Sequence[RecursoCat]] = None,
    similares: Optional[Sequence[ApuSimilar]] = None, equivalencias: Optional[dict] = None,
    estimador: Optional[Estimador] = None,
) -> list[str]:
    """Crea para el ítem una COPIA del APU de la biblioteca (editarla no altera la biblioteca), armada según el
    modo: 'pliego', 'biblioteca' o 'hibrido'. Con apu_id=None se usan solo los recursos del pliego.
    Lo que el pliego pide y el APU no trae se busca en el catálogo de recursos de la biblioteca (unidad y precio;
    la cantidad queda pendiente). `catalogo` y `equivalencias` permiten reutilizarlos cuando se vinculan muchos ítems seguidos.
    Con `similares` (otros APU parecidos) también se intenta tomar de ellos la cantidad que falte, como SUPOSICIÓN.
    Cada línea guarda su `confianza` (exacta, equivalente, supuesta, estimada o por_defecto) y lo no exacto genera un aviso.
    Con `estimador` (modo automático) lo que siga faltando se estima con las medianas de la biblioteca, siempre marcado."""
    if estimador is None:  # lo que la persona confirmó antes se usa siempre, aunque no se estime nada
        estimador = Estimador([], [], None, confirmaciones=confirmaciones_srv.cargar(db), solo_confirmado=True)
    proyecto: Proyecto = item.modulo.proyecto
    apu_bib = db.get(Apu, apu_id) if apu_id is not None else None
    if apu_id is not None and (apu_bib is None or apu_bib.biblioteca_id is None):
        raise LookupError("El APU elegido no existe en ninguna biblioteca.")

    if catalogo is None:
        catalogo = _catalogo(db, [apu_bib.biblioteca_id] if apu_bib else None)
    if equivalencias is None:
        equivalencias = equivalencias_srv.indice(db)
    res = armar_lineas(
        modo, _requisitos(item), _lineas_biblioteca(apu_bib) if apu_bib else None, catalogo=catalogo,
        equivalencias=equivalencias, similares=similares, confianza_apu=_clase_vinculo(confianza, confirmado),
        nombre_apu=apu_bib.nombre if apu_bib else None, estimador=estimador, unidad_item=item.unidad_normalizada or item.unidad,
        clave_item=_clave_item(item),
    )

    if item.apu_id is not None:  # reemplazar el APU anterior del ítem
        viejo = db.get(Apu, item.apu_id)
        item.apu_id = None
        db.flush()
        if viejo is not None and viejo.proyecto_id == proyecto.id:
            db.delete(viejo)

    nuevo = Apu(
        proyecto_id=proyecto.id, origen_apu_id=apu_bib.id if apu_bib else None, nombre=item.descripcion,
        nombre_normalizado=" ".join(preparar(item.descripcion).tokens), unidad=item.unidad,
        unidad_normalizada=item.unidad_normalizada,
    )
    for l in res.lineas:
        nuevo.lineas.append(ApuLinea(
            recurso_id=l.recurso_id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad, cantidad=l.cantidad,
            precio_unitario=l.precio_unitario, origen_dato=l.origen_dato, origen_rendimiento=l.origen_rendimiento,
            requerido_por_pliego=l.requerido_por_pliego, estado=l.estado, fuente=l.fuente, confianza=l.confianza,
            estimacion=estimacion_mod.guardar(l.estimacion or {}),
        ))
    for x in nuevo.lineas:  # se guarda la fecha de cotización que tenía al traerlo
        r = db.get(Recurso, x.recurso_id) if x.recurso_id else None
        if r is not None and x.precio_unitario is not None and r.precio_referencia is not None and float(x.precio_unitario) == float(r.precio_referencia):
            x.fecha_precio = r.fecha_cotizacion
    db.add(nuevo)
    db.flush()

    costo = costos_srv.precio_unitario(costos_srv.modelo_del_proyecto(proyecto), res.lineas)
    item.apu = nuevo  # asigna la relación (no solo el id) para que no quede en caché un None
    item.modo_precio = "apu"
    item.precio_unitario = costo  # solo si TODAS las líneas están completas; si no, queda sin precio
    if apu_bib is None and confianza is None:  # sin APU de la biblioteca: la fila refleja lo menos confiable que se usó
        clases = {l.confianza for l in res.lineas}
        confianza = "baja" if clases & {"supuesta", "estimada", "por_defecto"} else ("media" if "equivalente" in clases else None)
    item.vinculo_confianza, item.vinculo_confirmado = confianza, confirmado
    proyecto.modo_recursos = modo

    for a in [a for a in proyecto.alertas if a.origen == "apu" and a.item_numero == item.numero]:
        proyecto.alertas.remove(a)
    for aviso in res.avisos:
        proyecto.alertas.append(AlertaImportacion(
            origen="apu", nivel="advertencia", codigo="apu_aviso", mensaje=f"Ítem {item.numero}: {aviso}",
            item_numero=item.numero))
    if recordar and apu_bib is not None:
        _guardar_equivalencia(db, item, apu_bib.id)
    db.commit()
    return res.avisos


def _apu_automatico_reemplazable(item: Item, incluir_biblioteca: bool = False) -> bool:
    """APU armado por el método automático y que nadie tocó: se puede rehacer sin perder trabajo. Una línea que la persona editó
    pierde su marca de confianza (o queda marcada como «editada» si aún tiene otra parte estimada), y con ella el APU deja de ser
    reemplazable. Sin `incluir_biblioteca` solo cuentan los armados únicamente con el pliego; con él (modo automático con
    estimaciones) también los vinculados a un APU de la biblioteca sin confirmar, para poder completarles lo que falte."""
    apu = item.apu
    if apu is None or item.vinculo_confirmado or (apu.origen_apu_id is not None and not incluir_biblioteca):
        return False
    for l in apu.lineas:
        if estimacion_mod.cargar(l.estimacion).get("editado"):
            return False
        if not (l.confianza is not None or _linea_sin_trabajo(l)):
            return False
    return True


def _linea_sin_trabajo(l: ApuLinea) -> bool:
    """Línea que nadie trabajó: viene del pliego, sin cantidad y sin precio (o con precio 0, que no es un dato). Antes bastaba un
    solo precio suelto (por ejemplo un 0 en «Madera») para que todo el ítem pareciera trabajado y el automático lo saltara."""
    sin_precio = l.precio_unitario is None or Decimal(str(l.precio_unitario)) == 0
    return l.origen_dato == "pliego" and l.cantidad is None and sin_precio and l.origen_rendimiento in (None, "pendiente")


def _donantes(cands: Sequence[Candidato], por_id: dict[int, Apu], excluir: Optional[int]) -> list[ApuSimilar]:
    """Los APU parecidos al ítem (misma unidad) de los que se puede tomar una cantidad que falte."""
    out: list[ApuSimilar] = []
    for c in cands:
        if c.apu_id == excluir or not c.compatible_unidad or c.puntaje < UMBRAL_DONANTE or c.apu_id not in por_id:
            continue
        a = por_id[c.apu_id]
        sesion = object_session(a)
        bib = sesion.get(Biblioteca, a.biblioteca_id) if sesion is not None and a.biblioteca_id is not None else None
        out.append(ApuSimilar(c.nombre, c.puntaje, _lineas_biblioteca(a), bib.nombre if bib is not None else ""))
        if len(out) >= MAX_DONANTES:
            break
    return out


def _avisar_sin_vincular(db: Session, proyecto: Proyecto, item: Item, modo: str, mejor: Optional[Candidato]) -> None:
    """Un ítem que queda sin vincular nunca queda en silencio: la persona decide qué hacer con él."""
    if mejor is None:
        donde = "tus bibliotecas"
        texto = (f"no hay en {donde} un ítem igual o parecido. Queda sin vincular: decide si lo armas solo con el pliego, "
                 "buscas otro ítem parecido («Buscar en tus bibliotecas» en «Ver detalle») o cargas los recursos a mano.")
    else:
        motivo = (f"está en otra unidad ({mejor.unidad_normalizada or 'sin unidad'})" if not mejor.compatible_unidad
                  else f"la coincidencia es de confianza {mejor.confianza}")
        texto = (f"lo más parecido en tus bibliotecas es «{mejor.nombre}», pero {motivo}. Queda sin vincular: revísalo en "
                 "«Ver detalle» o búscalo en tus bibliotecas.")
    for a in [a for a in proyecto.alertas if a.origen == "apu" and a.item_numero == item.numero]:
        proyecto.alertas.remove(a)
    proyecto.alertas.append(AlertaImportacion(
        origen="apu", nivel="advertencia", codigo="apu_sin_vincular", mensaje=f"Ítem {item.numero}: {texto}", item_numero=item.numero))
    db.commit()


def vincular_automatico(
    db: Session, proyecto: Proyecto, modo: str, biblioteca_ids: Optional[Sequence[int]] = None,
    minimo_confianza: str = "alta", estimar: bool = False,
) -> dict:
    """Vincula los ítems con la biblioteca. Los vínculos automáticos NO se recuerdan como equivalencias.

    Sin `estimar` (comportamiento seguro): solo candidatos de la confianza pedida (por omisión 'alta') con la unidad del B-1; lo
    demás queda para revisar, y lo que no tiene fuente queda pendiente.
    Con `estimar` (MODO AUTOMÁTICO): se acepta el mejor candidato de unidad compatible aunque su confianza sea baja; si no hay
    ninguno se arma con el pliego (salvo en el modo «biblioteca», que NUNCA cae al pliego: el ítem queda sin vincular y se avisa,
    porque la persona decide); y todo lo que falte (cantidad, precio, unidad) se estima con las medianas de la biblioteca.
    Nada queda vacío si hay alguna base, y todo lo estimado queda marcado (naranja o rojo) y con aviso.

    Cada ítem se procesa aislado: si uno falla, se anota en `errores` y los demás siguen.
    Los ítems con un APU ya trabajado (editado o confirmado) no se pisan y se cuentan en «omitidos»."""
    if minimo_confianza not in ORDEN_CONFIANZA:
        raise ValueError("minimo_confianza debe ser alta, media o baja.")
    resumen: dict = {"vinculados": 0, "solo_pliego": 0, "por_revisar": 0, "sin_candidato": 0, "omitidos": 0,
                     "fallidos": 0, "errores": [], "sin_precio": 0}
    apus = _apus_de_biblioteca(db, biblioteca_ids)
    refs = [ApuRef(a.id, a.nombre, a.unidad_normalizada) for a in apus]
    equiv = _equivalencias(db)
    catalogo = _catalogo(db, biblioteca_ids)
    equivalencias = equivalencias_srv.indice(db)
    por_id = {a.id: a for a in apus}
    lineas_ctx, prioridad_ctx, biblioteca_ctx = _contexto_ranking(db, apus)
    estimador = crear_estimador(db, biblioteca_ids, catalogo, equivalencias, solo_confirmado=not estimar)
    umbral = "baja" if estimar else minimo_confianza
    ids_items = [(it.id, it.numero) for m in proyecto.modulos for it in m.items]
    for item_id, numero in ids_items:
        try:
            item = db.get(Item, item_id)
            if item.apu_id is not None and not _apu_automatico_reemplazable(item, incluir_biblioteca=estimar):
                resumen["omitidos"] += 1  # ya tiene un APU con trabajo: no se pisa
                continue
            cands = ordenar_candidatos(
                sugerir(item.descripcion, item.unidad_normalizada, refs, equiv, maximo=MAX_DONANTES + 5), _requisitos(item),
                lineas_ctx, prioridad_ctx, biblioteca_ctx, equivalencias)
            if estimar:  # el primero de unidad compatible, aunque no sea el primero de la lista
                mejor = next((c for c in cands if c.compatible_unidad), None)
                if mejor and ORDEN_CONFIANZA[mejor.confianza] < ORDEN_CONFIANZA[umbral]:
                    mejor = None
            else:
                mejor = cands[0] if cands else None
                if mejor and not (mejor.compatible_unidad and ORDEN_CONFIANZA[mejor.confianza] >= ORDEN_CONFIANZA[umbral]):
                    mejor = None
            if mejor is not None:
                vincular_item(db, item, mejor.apu_id, modo, recordar=False, confianza=mejor.confianza, confirmado=False,
                              catalogo=catalogo, equivalencias=equivalencias, similares=_donantes(cands, por_id, mejor.apu_id),
                              estimador=estimador)
                resumen["vinculados"] += 1
            elif modo in ("pliego", "hibrido") and item.requisitos:
                # sin un APU confiable: se arma con lo que pide el pliego, completado desde la biblioteca (catálogo, APU parecidos
                # y, en modo automático, estimaciones)
                vincular_item(db, item, None, "pliego", recordar=False, confianza=None, confirmado=False, catalogo=catalogo,
                              equivalencias=equivalencias, similares=_donantes(cands, por_id, None), estimador=estimador)
                resumen["solo_pliego"] += 1
            elif cands:
                resumen["por_revisar"] += 1
                _avisar_sin_vincular(db, proyecto, item, modo, cands[0])
            else:
                resumen["sin_candidato"] += 1
                _avisar_sin_vincular(db, proyecto, item, modo, None)
        except Exception as e:  # noqa: BLE001 — un ítem raro no debe romper el lote
            db.rollback()
            log.exception("Falló la vinculación automática del ítem %s", numero)
            resumen["fallidos"] += 1
            resumen["errores"].append(f"Ítem {numero}: {type(e).__name__}: {e}"[:300])
    proyecto = db.get(Proyecto, proyecto.id)
    try:  # un recurso, un precio: se iguala al final, cuando todos los ítems ya tienen su APU
        unif = unificar_precios_recursos(db, proyecto, biblioteca_ids)
        resumen["unificados"], resumen["lineas_unificadas"] = unif["recursos"], unif["lineas"]
    except Exception as e:  # noqa: BLE001 — unificar no debe tirar un lote que ya vinculó los ítems
        db.rollback()
        log.exception("Falló la unificación de precios")
        resumen["errores"].append(f"Unificar precios: {type(e).__name__}: {e}"[:300])
    proyecto = db.get(Proyecto, proyecto.id)
    resumen["sin_precio"] = sum(1 for m in proyecto.modulos for it in m.items if it.precio_unitario is None)
    return resumen


def estimar_pendientes(db: Session, proyecto: Proyecto, biblioteca_ids: Optional[Sequence[int]] = None) -> dict:
    """«Resolver el resto en automático»: a cada línea de los APU del proyecto que sigue sin cantidad o sin precio le pone una
    estimación marcada (naranja o rojo). No cambia lo que ya tiene datos ni lo que la persona respondió, y no rehace ningún APU."""
    estimador = crear_estimador(db, biblioteca_ids)
    lineas = items = sin_base = 0
    for m in proyecto.modulos:
        for it in m.items:
            if it.apu is None:
                continue
            cambiado = False
            for l in it.apu.lineas:
                if l.cantidad is not None and l.precio_unitario is not None:
                    continue
                nueva = LineaApuNueva(
                    tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad or "", cantidad=_dec(l.cantidad), precio_unitario=_dec(l.precio_unitario),
                    origen_dato=l.origen_dato, origen_rendimiento=l.origen_rendimiento, requerido_por_pliego=l.requerido_por_pliego,
                    estado=l.estado, fuente=l.fuente, recurso_id=l.recurso_id, confianza=l.confianza,
                    estimacion=estimacion_mod.cargar(l.estimacion) or None)
                completar_linea(nueva, estimador, it.unidad_normalizada or it.unidad, _clave_item(it))
                if nueva.cantidad is None or nueva.precio_unitario is None:
                    sin_base += 1
                if (nueva.cantidad, nueva.precio_unitario) != (_dec(l.cantidad), _dec(l.precio_unitario)):
                    l.cantidad, l.precio_unitario, l.unidad = nueva.cantidad, nueva.precio_unitario, nueva.unidad
                    l.origen_rendimiento, l.confianza, l.estado = nueva.origen_rendimiento, nueva.confianza, nueva.estado
                    l.estimacion = estimacion_mod.guardar(nueva.estimacion or {})
                    lineas += 1
                    cambiado = True
            if cambiado:
                items += 1
                _recalcular_apus(db, {it.apu.id})
    db.commit()
    proyecto = db.get(Proyecto, proyecto.id)
    return {"lineas": lineas, "items": items, "sin_base": sin_base,
            "sin_precio": sum(1 for m in proyecto.modulos for it in m.items if it.precio_unitario is None)}


# ======================================================================================================
# Edición de las líneas del APU del proyecto (cantidad/rendimiento, precio, origen) y precios de recursos
# ======================================================================================================

_TIPOS = {"material", "mano_obra", "equipo"}
_ORIGENES = {"biblioteca", "medido", "calculado", "similar", "comunitario", "referencial", "manual", "pendiente"}
_CUATRO, _SEIS = Decimal("0.0001"), Decimal("0.000001")


def _num(texto: Optional[str], escala: Decimal, nombre: str) -> Optional[Decimal]:
    """Texto -> Decimal (coma o punto decimal). Vacío = None (queda pendiente). Negativos no se aceptan."""
    if texto is None or str(texto).strip() == "":
        return None
    valor = parse_cantidad(str(texto))
    if valor is None or valor < 0:
        raise ValueError(f"{nombre} no es válido. Usa solo números, con coma para los decimales (por ejemplo 0,25).")
    return valor.quantize(escala, rounding=ROUND_HALF_UP)


def clave_recurso(tipo: str, descripcion: str) -> str:
    """Identifica 'el mismo recurso' dentro de un proyecto (Albañil = albañil = ALBAÑIL)."""
    return clave_de_recurso(tipo, descripcion)


def _dato_de_la_persona(linea: ApuLinea, campo: str) -> None:
    """Un precio o cantidad escrito a mano ya no es una suposición del método automático: se quita su estimación.
    `campo` es «cantidad» o «precio». Si la línea aún tiene OTRA parte estimada, conserva esa marca (y queda anotada como editada,
    para que «Vincular automáticamente» no la rehaga). Si la cantidad sigue siendo la tomada de otro APU («similar»), conserva
    su marca de suposición."""
    est = estimacion_mod.cargar(linea.estimacion)
    estimadas = {k: v for k, v in est.items() if k in ("cantidad", "precio")}
    estimadas.pop(campo, None)
    if estimadas:
        linea.estimacion = estimacion_mod.guardar({**estimadas, "editado": True})
        clase = None
        for v in estimadas.values():
            clase = peor_clase(clase, v.get("clase"))
        linea.confianza = clase
        return
    linea.estimacion = None
    if linea.origen_rendimiento != "similar":
        linea.confianza = None


def _es_dato_de_la_app(linea: ApuLinea, campo: str) -> bool:
    """¿El valor actual de «cantidad» o «precio» lo puso la aplicación (biblioteca, pliego, estimación) y no la persona?
    Solo a esos se les guarda un valor por defecto al que poder volver."""
    valor = linea.cantidad if campo == "cantidad" else linea.precio_unitario
    if valor is None:
        return False
    if campo == "precio":
        return not origen_mod.precio_de_la_persona(linea)
    if campo in estimacion_mod.cargar(linea.estimacion):
        return True
    if linea.origen_rendimiento in ("biblioteca", "similar"):
        return True
    return linea.confianza is not None and linea.origen_rendimiento != "manual"


def _guardar_base(linea: ApuLinea) -> None:
    """Antes de que la persona cambie a mano la «cantidad» o el «precio», se anota el valor que tenía cada uno (y de dónde venía)
    para poder restablecerlo. Se anotan los DOS a la vez porque, al editar uno, la línea pierde su marca de confianza y el otro
    ya no se distingue de uno escrito por la persona. Solo se anota la primera vez: los cambios siguientes no pisan el original."""
    base = origen_mod.cargar_base(linea)
    est = estimacion_mod.cargar(linea.estimacion)
    for campo in ("cantidad", "precio"):
        if campo in base or not _es_dato_de_la_app(linea, campo):
            continue
        valor = linea.cantidad if campo == "cantidad" else linea.precio_unitario
        base[campo] = {
            "valor": str(Decimal(str(valor))), "confianza": linea.confianza, "estimacion": est.get(campo),
            "origen_rendimiento": linea.origen_rendimiento if campo == "cantidad" else None,
        }
    linea.valores_base = estimacion_mod.guardar(base)


def _restaurar_base(linea: ApuLinea, campo: str) -> bool:
    """Devuelve a la línea el valor por defecto de «cantidad» o «precio», con su origen y su marca de confianza.
    False si no había nada guardado."""
    base = origen_mod.cargar_base(linea)
    b = base.pop(campo, None)
    if b is None:
        return False
    valor = None if b.get("valor") is None else Decimal(str(b["valor"]))
    est = estimacion_mod.cargar(linea.estimacion)
    est.pop(campo, None)
    if b.get("estimacion"):
        est[campo] = b["estimacion"]
    if campo == "cantidad":
        linea.cantidad = valor
        linea.formula = None
        linea.origen_rendimiento = b.get("origen_rendimiento") or "biblioteca"
    else:
        linea.precio_unitario = valor
        linea.moneda_origen = linea.monto_origen = None  # el valor por defecto no se escribió en otra moneda
    linea.valores_base = estimacion_mod.guardar(base)
    # Lo que ya está en su valor por defecto no necesita seguir anotado; lo que la persona sigue cambiando, sí.
    for otro in [c for c in base if origen_mod.valor_base(linea, c) is None]:
        base.pop(otro)
    otra_sigue_cambiada = bool(base)
    estimadas = {k: v for k, v in est.items() if k in ("cantidad", "precio")}
    clase = b.get("confianza")
    for v in estimadas.values():
        clase = peor_clase(clase, v.get("clase"))
    linea.confianza = clase
    # Si la otra parte sigue escrita por la persona, la línea queda marcada como «editada» (igual que al editarla).
    linea.estimacion = estimacion_mod.guardar({**estimadas, **({"editado": True} if otra_sigue_cambiada else {})})
    linea.valores_base = estimacion_mod.guardar(base)
    _estado_linea(linea)
    return True


def _estado_linea(linea: ApuLinea) -> None:
    linea.estado = "completo" if linea.cantidad is not None and linea.precio_unitario is not None else "pendiente"


def recalcular_item(item: Item) -> None:
    """El precio del ítem sale del APU y solo existe si TODAS sus líneas están completas."""
    if item.apu is None:
        return
    lineas = [
        LineaApuNueva(l.tipo, l.descripcion, l.unidad, _dec(l.cantidad), _dec(l.precio_unitario), l.origen_dato,
                      l.origen_rendimiento, l.requerido_por_pliego, l.estado)
        for l in item.apu.lineas
    ]
    item.modo_precio = "apu"
    item.precio_unitario = costos_srv.precio_unitario(costos_srv.modelo_del_proyecto(item.apu.proyecto), lineas)


def _recalcular_apus(db: Session, apu_ids: set[int]) -> None:
    db.flush()
    if apu_ids:
        for item in db.scalars(select(Item).where(Item.apu_id.in_(list(apu_ids)))).all():
            recalcular_item(item)


def _lineas_del_proyecto(db: Session, proyecto_id: int) -> list[ApuLinea]:
    consulta = select(ApuLinea).join(Apu, ApuLinea.apu_id == Apu.id).where(Apu.proyecto_id == proyecto_id)
    return list(db.scalars(consulta).all())


def _linea_editable(db: Session, linea_id: int) -> ApuLinea:
    linea = db.get(ApuLinea, linea_id)
    if linea is None:
        raise LookupError("No existe esa línea del APU.")
    if linea.apu.proyecto_id is None:
        raise ValueError("Solo se editan los APU del proyecto; los de la biblioteca no se tocan desde aquí.")
    return linea


def editar_linea(db: Session, linea_id: int, cambios: dict, aplicar_precio_a_recurso: bool = True) -> int:
    """Cambia cantidad (consumo o rendimiento por unidad del ítem), precio, unidad u origen de una línea.
    `cambios` solo trae lo que se quiere cambiar. Devuelve el id del proyecto.
    - Si cambia la cantidad y no se indica el origen, el origen pasa a 'manual'.
    - Con aplicar_precio_a_recurso, un precio nuevo se aplica a TODAS las líneas del mismo recurso en el proyecto."""
    linea = _linea_editable(db, linea_id)
    apu = linea.apu
    proyecto_id = apu.proyecto_id
    afectados = {apu.id}
    origen = cambios.get("origen_rendimiento")
    if origen is not None and origen not in _ORIGENES:
        raise ValueError("Origen del rendimiento no válido.")

    if "unidad" in cambios:
        linea.unidad = (cambios["unidad"] or "").strip()[:20]
    if "cantidad" in cambios:
        nueva = _num(cambios["cantidad"], _SEIS, "La cantidad")
        _guardar_base(linea)
        linea.cantidad = nueva
        linea.origen_rendimiento = origen or ("manual" if nueva is not None else "pendiente")
        # La fórmula solo acompaña a una cantidad que vino de una calculadora; escrita a mano, ya no aplica.
        linea.formula = (str(cambios.get("formula") or "").strip()[:500] or None)
    elif origen is not None:
        linea.origen_rendimiento = origen
    if "precio_unitario" in cambios:
        nuevo = _num(cambios["precio_unitario"], _CUATRO, "El precio")
        # Escrito en otra moneda («moneda»: «USD»): se guarda en bolivianos y se recuerda lo que escribió (ver services/monedas.py).
        nuevo, moneda_origen, monto_origen = monedas_srv.convertir_entrada(db, db.get(Proyecto, proyecto_id), nuevo, cambios.get("moneda"))
        objetivo = [linea]
        if aplicar_precio_a_recurso and nuevo is not None:
            clave = clave_recurso(linea.tipo, linea.descripcion)
            objetivo = [l for l in _lineas_del_proyecto(db, proyecto_id) if clave_recurso(l.tipo, l.descripcion) == clave]
        for l in objetivo:
            _guardar_base(l)
            l.precio_unitario = nuevo
            l.moneda_origen, l.monto_origen = moneda_origen, monto_origen
            _estado_linea(l)
            _dato_de_la_persona(l, "precio")
            afectados.add(l.apu_id)
    if "cantidad" in cambios:
        _dato_de_la_persona(linea, "cantidad")
        if cambios.get("estimacion"):
            _marcar_estimacion_cantidad(linea, cambios["estimacion"])
    _estado_linea(linea)
    _recalcular_apus(db, afectados)
    db.commit()
    return proyecto_id


def items_con_el_recurso_de(db: Session, linea_id: int) -> tuple[int, str, list[Item]]:
    """(proyecto, clave del recurso, ítems que lo usan, en el orden del proyecto y ya cargados): todo lo que puede cambiar al
    editar o restablecer una línea."""
    linea = _linea_editable(db, linea_id)
    proyecto_id, clave = linea.apu.proyecto_id, clave_recurso(linea.tipo, linea.descripcion)
    filas = db.execute(select(ApuLinea.apu_id, ApuLinea.tipo, ApuLinea.descripcion).join(Apu, ApuLinea.apu_id == Apu.id)
                       .where(Apu.proyecto_id == proyecto_id)).all()
    apu_ids = {a for a, tipo, descripcion in filas if clave_recurso(tipo, descripcion) == clave}
    items = list(db.scalars(
        select(Item).join(Modulo, Item.modulo_id == Modulo.id).where(Item.apu_id.in_(apu_ids))
        .order_by(Modulo.orden, Modulo.id, Item.orden, Item.id)
        .options(selectinload(Item.especificacion), selectinload(Item.requisitos), selectinload(Item.datos_tecnicos),
                 selectinload(Item.apu).selectinload(Apu.lineas).selectinload(ApuLinea.recurso))).all())
    return proyecto_id, clave, items


def _marcar_estimacion_cantidad(linea: ApuLinea, e: dict) -> None:
    """Una cantidad elegida de una tabla de referencia (no escrita por la persona ni calculada con datos de su proyecto) queda como
    ESTIMACIÓN (semáforo naranja), con el rango que la persona vio. `e`: {minimo, maximo, n?, nota?}."""
    try:
        minimo, maximo = Decimal(str(e["minimo"])), Decimal(str(e["maximo"]))
    except (KeyError, InvalidOperation):
        raise ValueError("La estimación necesita un mínimo y un máximo.")
    if not (minimo.is_finite() and maximo.is_finite()) or minimo < 0 or maximo < 0:
        raise ValueError("El mínimo y el máximo de la estimación deben ser números no negativos.")
    if minimo > maximo:
        minimo, maximo = maximo, minimo
    try:
        n = int(e.get("n") or 0)
    except (TypeError, ValueError):
        raise ValueError("El número de fuentes de la estimación debe ser un entero.")
    est = {k: v for k, v in estimacion_mod.cargar(linea.estimacion).items() if k in ("cantidad", "precio")}
    est["cantidad"] = {"clase": "estimada", "minimo": str(minimo), "maximo": str(maximo), "n": n,
                       "nota": str(e.get("nota") or "")[:300], "fuente": "referencia"}
    linea.estimacion = estimacion_mod.guardar({**est, "editado": True})
    linea.confianza = peor_clase(linea.confianza, "estimada")


_CAMPOS_RESTABLECIBLES = {"cantidad": "cantidad", "precio_unitario": "precio"}


def restablecer_linea(db: Session, linea_id: int, campos: Sequence[str], aplicar_precio_a_recurso: bool = True) -> int:
    """Devuelve «cantidad» y/o «precio_unitario» de una línea al valor por defecto (el de la biblioteca, el pliego o el método
    automático) que tenía antes de que la persona lo cambiara. Con aplicar_precio_a_recurso, el precio vuelve en todas las líneas
    del mismo recurso del proyecto que tengan un valor por defecto guardado (cada una al suyo). Devuelve el id del proyecto."""
    desconocidos = [c for c in campos if c not in _CAMPOS_RESTABLECIBLES]
    if not campos or desconocidos:
        raise ValueError("Indica qué restablecer: «cantidad» y/o «precio_unitario».")
    linea = _linea_editable(db, linea_id)
    proyecto_id = linea.apu.proyecto_id
    afectados = {linea.apu_id}
    pedidos = list(dict.fromkeys(_CAMPOS_RESTABLECIBLES[c] for c in campos))
    if any(c not in origen_mod.cargar_base(linea) for c in pedidos):
        raise ValueError("Este valor no tiene un valor por defecto guardado al que volver.")
    for campo in pedidos:
        objetivo = [linea]
        if campo == "precio" and aplicar_precio_a_recurso:
            clave = clave_recurso(linea.tipo, linea.descripcion)
            objetivo = [l for l in _lineas_del_proyecto(db, proyecto_id)
                        if clave_recurso(l.tipo, l.descripcion) == clave and (l.id == linea.id or "precio" in origen_mod.cargar_base(l))]
        for l in objetivo:
            _restaurar_base(l, campo)
            afectados.add(l.apu_id)
    _recalcular_apus(db, afectados)
    db.commit()
    return proyecto_id


def agregar_linea(
    db: Session, item: Item, tipo: str, descripcion: str, unidad: str = "",
    cantidad: Optional[str] = None, precio: Optional[str] = None,
    origen_rendimiento: Optional[str] = None, formula: Optional[str] = None, estimacion: Optional[dict] = None,
    moneda: Optional[str] = None,
) -> int:
    """Agrega un recurso propio al APU del ítem (si el ítem no tiene APU, se crea uno vacío del proyecto).
    Si no se da precio y el mismo recurso ya tiene precio en el proyecto, se reutiliza.
    `origen_rendimiento`, `formula` y `estimacion` los usan las calculadoras cuando la línea nace de un cálculo."""
    if tipo not in _TIPOS:
        raise ValueError("Tipo no válido: usa material, mano_obra o equipo.")
    if origen_rendimiento is not None and origen_rendimiento not in _ORIGENES:
        raise ValueError("Origen de rendimiento no válido.")
    descripcion = (descripcion or "").strip()
    if not descripcion:
        raise ValueError("Escribe el nombre del recurso.")
    cant = _num(cantidad, _SEIS, "La cantidad")
    prec = _num(precio, _CUATRO, "El precio")
    proyecto = item.modulo.proyecto
    prec, moneda_origen, monto_origen = monedas_srv.convertir_entrada(db, proyecto, prec, moneda)

    if item.apu is None:
        apu = Apu(proyecto_id=proyecto.id, nombre=item.descripcion, nombre_normalizado=" ".join(preparar(item.descripcion).tokens),
                  unidad=item.unidad, unidad_normalizada=item.unidad_normalizada)
        db.add(apu)
        db.flush()
        item.apu = apu
    apu = item.apu

    if prec is None:
        clave = clave_recurso(tipo, descripcion)
        for l in _lineas_del_proyecto(db, proyecto.id):
            if l.precio_unitario is not None and clave_recurso(l.tipo, l.descripcion) == clave:
                prec = Decimal(l.precio_unitario)
                break
    linea = ApuLinea(
        tipo=tipo, descripcion=descripcion, unidad=((unidad or "").strip() or unidad_por_defecto(tipo))[:20],
        cantidad=cant, precio_unitario=prec, fecha_precio=None if prec is None else date.today(), moneda_origen=moneda_origen, monto_origen=monto_origen,
        origen_dato="manual", origen_rendimiento=(origen_rendimiento or "manual") if cant is not None else "pendiente",
        requerido_por_pliego=False,
        formula=(str(formula or "").strip()[:500] or None) if cant is not None else None,
    )
    if cant is not None and estimacion:
        _marcar_estimacion_cantidad(linea, estimacion)
    _estado_linea(linea)
    apu.lineas.append(linea)
    _recalcular_apus(db, {apu.id})
    db.commit()
    return proyecto.id


def eliminar_linea(db: Session, linea_id: int) -> int:
    linea = _linea_editable(db, linea_id)
    apu = linea.apu
    proyecto_id = apu.proyecto_id
    apu.lineas.remove(linea)  # delete-orphan la borra
    _recalcular_apus(db, {apu.id})
    db.commit()
    return proyecto_id


_CAMPOS_FOTO = ("cantidad", "precio_unitario", "origen_rendimiento", "formula", "confianza", "estimacion", "valores_base", "estado", "moneda_origen", "monto_origen")
_NUMERICOS_FOTO = ("cantidad", "precio_unitario", "monto_origen")


def instantanea_linea(linea: ApuLinea) -> dict:
    """Foto de una línea (lo que cambia al editar su cantidad) para poder devolverla EXACTAMENTE como estaba: con su origen, su marca de confianza y su valor por defecto."""
    return {c: (None if getattr(linea, c) is None else (format(Decimal(str(getattr(linea, c))).normalize(), "f") if c in _NUMERICOS_FOTO else getattr(linea, c)))
            for c in _CAMPOS_FOTO}


def restaurar_linea(db: Session, linea_id: int, foto: dict) -> int:
    """Devuelve una línea del proyecto al estado de `foto` y recalcula el precio de su ítem. Devuelve el id del proyecto."""
    linea = _linea_editable(db, linea_id)
    for c in _CAMPOS_FOTO:
        v = foto.get(c)
        setattr(linea, c, Decimal(v) if (v is not None and c in _NUMERICOS_FOTO) else v)
    apu = linea.apu
    proyecto_id = apu.proyecto_id
    _recalcular_apus(db, {apu.id})
    db.commit()
    return proyecto_id


def restablecer_precio_recurso(db: Session, proyecto: Proyecto, clave: str) -> None:
    """Devuelve el precio de UN recurso a su valor por defecto (biblioteca, pliego o método automático), cada línea al suyo.
    Es lo mismo que la flecha circular de una línea del APU con «aplicar a todo el recurso», pero desde la lista de precios."""
    lineas = [l for l in _lineas_del_proyecto(db, proyecto.id) if clave_recurso(l.tipo, l.descripcion) == clave]
    if not lineas:
        raise LookupError("Ese recurso no está en los APU del proyecto.")
    con_base = [l for l in lineas if "precio" in origen_mod.cargar_base(l)]
    if not con_base:
        raise ValueError("Este precio no tiene un valor por defecto guardado al que volver.")
    for l in con_base:
        _restaurar_base(l, "precio")
    _recalcular_apus(db, {l.apu_id for l in con_base})
    db.commit()


def fijar_precio_recurso(db: Session, proyecto: Proyecto, clave: str, texto: Optional[str], moneda: Optional[str] = None, confirmar: bool = True) -> None:
    """Pone (o quita) el precio de UN recurso en todas las líneas del proyecto que lo usan. Con `moneda` el precio se escribió en esa moneda."""
    precio = _num(texto, _CUATRO, "El precio")
    precio, moneda_origen, monto_origen = monedas_srv.convertir_entrada(db, proyecto, precio, moneda)
    lineas = [l for l in _lineas_del_proyecto(db, proyecto.id) if clave_recurso(l.tipo, l.descripcion) == clave]
    if not lineas:
        raise LookupError("Ese recurso no está en los APU del proyecto.")
    for l in lineas:
        _guardar_base(l)
        l.precio_unitario = precio
        l.moneda_origen, l.monto_origen = moneda_origen, monto_origen
        _estado_linea(l)
        _dato_de_la_persona(l, "precio")
    _recalcular_apus(db, {l.apu_id for l in lineas})
    if confirmar:
        db.commit()


# ======================================================================================================
# Un recurso, un precio: «Plomero» cuesta lo mismo en todos los ítems del proyecto
# ======================================================================================================

_ORDEN_CLASE = {"exacta": 0, "equivalente": 1, "supuesta": 2, "estimada": 3, "por_defecto": 4}


_precio_de_la_persona = origen_mod.precio_de_la_persona


def _canonico_del_catalogo(nombre: str, tipo: str, cat: Sequence[RecursoCat], equivalencias: Optional[dict] = None) -> Optional[tuple[RecursoCat, str, str]]:
    """La línea del catálogo que mejor representa a `nombre`: (recurso, clase, nota). Manda el NOMBRE: si el pliego dice «Plomero» y
    la biblioteca trae «Especialista plomero» y «Plomero certificado», se elige UNA sola (la de nombre más completo; en un empate, la del
    nivel preferido: «Especialista»), no una distinta en cada ítem. Una equivalencia que la persona confirmó (p. ej. «Plomero» = «Plomero certificado») manda sobre el parecido de nombres."""
    refs = [RecursoRef(i, c.tipo, c.nombre) for i, c in enumerate(cat)]
    m = buscar_recurso(nombre, tipo, refs, equivalencias)
    if m is not None and m.clase in ("exacta", "equivalente"):  # el mismo nombre, una equivalencia que confirmaste o un sinónimo del rubro
        return cat[m.ref.clave], m.clase, m.nota
    if tipo in ("mano_obra", "equipo"):  # «Plomero» → la línea que lo contiene con menos palabras de más («Especialista plomero»)
        a = set(preparar(nombre).tokens)
        if a:
            mayores = []
            for c in cat:
                b = set(preparar(c.nombre).tokens)
                if c.tipo == tipo and a < b:
                    extra = " ".join(sorted(b - a))
                    mayores.append((len(b - a), conocimiento.prioridad_nivel(extra), " ".join(preparar(c.nombre).tokens), c))
            if mayores:
                mayores.sort(key=lambda x: x[:3])
                c = mayores[0][3]
                return c, "supuesta", f"«{nombre}» se tomó como «{c.nombre}» (nombre más completo)."
    return (cat[m.ref.clave], m.clase, m.nota) if m is not None else None


def unificar_precios_recursos(db: Session, proyecto: Proyecto, biblioteca_ids: Optional[Sequence[int]] = None, confirmar: bool = True) -> dict:
    """Deja UN solo precio por recurso en todo el proyecto. Cada ítem arma su APU por separado y puede emparejar el mismo recurso
    con líneas distintas de la biblioteca («Plomero» → «Especialista plomero» en un ítem, «Especialista» en otro, «Plomero certificado»
    en un tercero): aquí se elige una sola línea y su precio vale para todos.
    Orden de prioridad:
      1. Un precio que la persona escribió manda (si hay dos distintos escritos por ella, no se toca nada y se avisa).
      2. Si no, el de la línea del catálogo que la persona confirmó como equivalente; y si no hay, la que mejor lo representa por su nombre.
      3. Si el catálogo no tiene nada parecido, el de la línea más confiable ya armada (exacta > equivalente > supuesta).
    No cambia cantidades. No toca una línea cuya unidad no coincide con la del catálogo. Cada cambio queda avisado."""
    for a in [a for a in proyecto.alertas if a.origen == "apu" and a.codigo == "recurso_unificado"]:
        proyecto.alertas.remove(a)
    cat = _catalogo(db, biblioteca_ids)
    equivalencias = equivalencias_srv.indice(db)
    grupos: dict[str, list[tuple[Item, ApuLinea]]] = {}
    for m in proyecto.modulos:
        for it in m.items:
            if it.apu is None:
                continue
            for l in it.apu.lineas:
                grupos.setdefault(clave_recurso(l.tipo, l.descripcion), []).append((it, l))

    resumen = {"recursos": 0, "lineas": 0, "sin_cambio": 0, "sin_base": 0}
    afectados: set[int] = set()
    for clave, usos in grupos.items():
        precios = {Decimal(str(l.precio_unitario)) for _, l in usos if l.precio_unitario is not None}
        inconsistente = len(precios) > 1 or any(l.precio_unitario is None for _, l in usos)
        tipo, nombre = usos[0][1].tipo, usos[0][1].descripcion
        propios = {Decimal(str(l.precio_unitario)) for _, l in usos if _precio_de_la_persona(l)}
        origen_txt, canon, clase = "", None, None
        if len(propios) > 1:
            resumen["sin_base"] += 1
            proyecto.alertas.append(AlertaImportacion(
                origen="apu", nivel="advertencia", codigo="recurso_unificado",
                mensaje=f"«{nombre}» tiene precios que escribiste distintos ({', '.join(str(p.normalize()) for p in sorted(propios))}); "
                        "no se unificó. Fija uno solo en «Recursos y precios»."))
            continue
        if propios:
            if not inconsistente:
                continue
            precio, origen_txt = next(iter(propios)), "es el precio que escribiste"
        else:
            c = _canonico_del_catalogo(nombre, tipo, cat, equivalencias)
            if c is not None and c[0].precio is not None:
                canon, clase, nota = c
                precio, origen_txt = c[0].precio, (f"es el de «{canon.nombre}», de la biblioteca «{canon.biblioteca}»" if canon.biblioteca else f"es el de «{canon.nombre}», de la biblioteca")
            elif not inconsistente:
                continue  # sin una línea mejor en el catálogo y con un solo precio: nada que unificar
            else:
                con_precio = [(_ORDEN_CLASE.get(l.confianza or "exacta", 5), l) for _, l in usos if l.precio_unitario is not None]
                if not con_precio:
                    resumen["sin_base"] += 1
                    continue
                mejor = min(o for o, _ in con_precio)
                del_mejor = {Decimal(str(l.precio_unitario)) for o, l in con_precio if o == mejor}
                if len(del_mejor) != 1:  # empate entre precios igual de confiables: no se adivina
                    resumen["sin_base"] += 1
                    proyecto.alertas.append(AlertaImportacion(
                        origen="apu", nivel="advertencia", codigo="recurso_unificado",
                        mensaje=f"«{nombre}» sigue con precios distintos y la biblioteca no tiene una línea con ese nombre: fija el precio en «Recursos y precios»."))
                    continue
                precio, origen_txt = next(iter(del_mejor)), "es el de la línea más confiable ya armada"
        cambiados = []
        for it, l in usos:
            if _precio_de_la_persona(l):
                continue
            if canon is not None and l.unidad and canon.unidad and normalizar_unidad(l.unidad) != normalizar_unidad(canon.unidad):
                continue  # otra unidad: el precio del catálogo no vale
            if l.precio_unitario is not None and Decimal(str(l.precio_unitario)) == precio:
                continue
            l.precio_unitario = precio
            notas = [t for t in (l.fuente or "").split(" · ") if t and not t.startswith("Precio unificado")]
            nota = f"Precio unificado: {origen_txt.removeprefix('es ')}"
            l.fuente = (" · ".join(notas)[: max(0, 300 - len(nota) - 3)] + " · " + nota).lstrip(" ·")[-300:]
            if canon is not None:
                l.recurso_id = canon.id
                l.confianza = clase if clase != "exacta" else (l.confianza or "exacta")
            est = estimacion_mod.cargar(l.estimacion)
            if est.pop("precio", None) is not None:
                l.estimacion = estimacion_mod.guardar(est) if est else None
            _estado_linea(l)
            afectados.add(l.apu_id)
            cambiados.append(it.numero)
        if cambiados:
            resumen["recursos"] += 1
            resumen["lineas"] += len(cambiados)
            nums = ", ".join(str(n) for n in sorted(set(cambiados)))
            proyecto.alertas.append(AlertaImportacion(
                origen="apu", nivel="info", codigo="recurso_unificado",
                mensaje=f"«{nombre}»: un solo precio ({precio.normalize():f}); {origen_txt}. Se igualó en los ítems {nums}."))
        else:
            resumen["sin_cambio"] += 1
    if confirmar:  # sin confirmar es una vista previa: quien llama deshace con rollback
        _recalcular_apus(db, afectados)
        db.commit()
    return resumen



def _txt_dec(v: Optional[Decimal]) -> Optional[str]:
    return None if v is None else format(v.normalize(), "f")


def recursos_del_proyecto(proyecto: Proyecto) -> list[RecursoProyectoOut]:
    """Lista única de los recursos que usan los APU del proyecto, con su precio (para cargarlos de una vez) y los ítems donde
    se usa cada uno (con su cantidad, precio e importe en cada ítem)."""
    return recursos_de_items([it for m in proyecto.modulos for it in m.items])


def recursos_de_items(items: Sequence[Item], solo: Optional[str] = None) -> list[RecursoProyectoOut]:
    """Lo mismo, a partir de una lista de ítems en el orden del proyecto. Con `solo` (clave de recurso) arma únicamente ese."""
    grupos: dict[str, dict] = {}
    for it in items:
        if it.apu is None:
            continue
        origen_apu = origen_mod.nombre_apu_origen(it.apu)  # una vez por ítem, no por cada línea
        origen_bib = origen_mod.biblioteca_del_apu(it.apu)
        for l in it.apu.lineas:
            if solo is not None and clave_recurso(l.tipo, l.descripcion) != solo:
                continue
            g = grupos.setdefault(clave_recurso(l.tipo, l.descripcion),
                                  {"tipo": l.tipo, "nombre": l.descripcion, "unidad": "", "items": set(), "precios": [], "usos": [], "bases": []})
            g["items"].add(it.id)
            base_precio = origen_mod.valor_base(l, "precio")
            if base_precio is not None:
                g["bases"].append(Decimal(base_precio))
            g["precios"].append(None if l.precio_unitario is None else Decimal(l.precio_unitario))
            if not g["unidad"] and l.unidad:
                g["unidad"] = l.unidad
            cant = None if l.cantidad is None else Decimal(l.cantidad)
            prec = None if l.precio_unitario is None else Decimal(l.precio_unitario)
            importe = None if cant is None or prec is None else (cant * prec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            color = None if importe is None else (semaforo_mod.de_clase(l.confianza) if l.confianza else semaforo_mod.VERDE)
            g["usos"].append(UsoRecursoOut(
                item_id=it.id, item_numero=it.numero, item_descripcion=it.descripcion, item_unidad=it.unidad or "", linea_id=l.id,
                unidad=l.unidad or "", cantidad=_txt_dec(cant), precio=_txt_dec(prec), importe=_txt_dec(importe), confianza=color,
                origen_cantidad=origen_mod.origen_cantidad(l, origen_apu, origen_bib), origen_precio=origen_mod.origen_precio(l, origen_apu, origen_bib)))
    salida = []
    for clave, g in grupos.items():
        distintos = {p for p in g["precios"] if p is not None}
        faltan = any(p is None for p in g["precios"])
        unico = format(next(iter(distintos)).normalize(), "f") if len(distintos) == 1 else None
        if not distintos:
            estado = "sin_precio"
        elif len(distintos) == 1 and not faltan:
            estado = "completo"
        else:
            estado = "varios"
        importes = [Decimal(u.importe) for u in g["usos"] if u.importe is not None]
        salida.append(RecursoProyectoOut(clave=clave, tipo=g["tipo"], nombre=g["nombre"], unidad=g["unidad"],
                                         usos=len(g["items"]), precio=unico, estado=estado,
                                         usado_en=sorted(g["usos"], key=lambda u: u.item_numero),
                                         importe_total=_txt_dec(sum(importes, Decimal("0"))) if importes else None,
                                         precio_restablecible=bool(g["bases"]),
                                         precio_base=format(g["bases"][0].normalize(), "f") if len(set(g["bases"])) == 1 else None))
    orden = {"material": 0, "mano_obra": 1, "equipo": 2}
    salida.sort(key=lambda r: (orden.get(r.tipo, 9), r.nombre.lower()))
    return salida
