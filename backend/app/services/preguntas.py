"""Cola de preguntas del MODO SEMIAUTOMÁTICO.

Las preguntas se CALCULAN a partir del estado actual del proyecto (no se guardan), así que nunca quedan viejas: si arreglas algo
por otro lado, la pregunta desaparece sola. Solo se guardan las que decides omitir.

Se pregunta todo lo que no es verde (dato confiable), ordenado por impacto (cuánto presupuesto depende de la respuesta):
  - apu:      ¿con qué ítem de tus bibliotecas se arma este ítem?  (sin APU, o vinculado con confianza media o baja)
  - recurso:  ¿qué recurso de tu biblioteca es «Pintor»? (sin equivalente seguro, o equivalente por parecido). Se responde UNA vez
              para todos los ítems del proyecto y se recuerda como equivalencia para siempre.
  - precio:   ¿cuánto cuesta «Hormigonera»? (también una vez para todo el proyecto; se recuerda)
  - cantidad: las cantidades por unidad de un ítem que faltan o son una suposición (una tarjeta por ítem; se recuerdan para un ítem igual)
Lo que respondes queda verde y el modo automático no lo pisa.
"""
from __future__ import annotations

from decimal import Decimal
from statistics import median
from typing import Optional, Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db.models import Apu, ApuLinea, Item, PreguntaOmitida, Proyecto, Recurso
from ..matching import ApuRef, ordenar_candidatos, preparar, puntaje, semaforo as sem, sugerir
from ..matching import estimacion as estimacion_mod
from ..schemas import (
    ItemAfectadoOut, LineaPreguntaOut, OpcionPreguntaOut, PreguntaOut, PreguntasOut,
)
from . import apu as apu_srv
from . import monedas as monedas_srv
from . import confirmaciones as confirmaciones_srv
from . import equivalencias as equivalencias_srv

_ORDEN_TIPO = {"apu": 0, "recurso": 1, "precio": 2, "cantidad": 3}
_ITEMS_MOSTRADOS = 6
_SEIS, _CUATRO = Decimal("0.000001"), Decimal("0.0001")


def _txt(v) -> Optional[str]:
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def _bs(v: Decimal) -> str:
    return f"{v.quantize(Decimal('0.01')):,.2f}"


def _semaforo_linea(l: ApuLinea) -> Optional[str]:
    if l.cantidad is None or l.precio_unitario is None:
        return None  # pendiente: no tiene color
    return sem.de_clase(l.confianza) if l.confianza else sem.VERDE


def _clave_item(item: Item) -> str:
    return apu_srv._clave_item(item)


def _peso(item: Item, mediana: Decimal) -> Decimal:
    """Cuánto presupuesto representa el ítem: su total si ya tiene precio; si no, su metrado por el precio típico del proyecto."""
    cant = Decimal(str(item.cantidad)) if item.cantidad is not None else Decimal(0)
    unitario = Decimal(str(item.precio_unitario)) if item.precio_unitario is not None else mediana
    return cant * unitario


def _necesita_apu(it: Item) -> bool:
    if it.apu is None:
        return True
    return bool(it.apu.origen_apu_id is not None and not it.vinculo_confirmado and it.vinculo_confianza in ("media", "baja"))


class _Contexto:
    """Lo que se lee una sola vez de la base para armar todas las preguntas."""

    def __init__(self, db: Session, proyecto: Proyecto, biblioteca_ids: Optional[Sequence[int]]) -> None:
        self.db, self.proyecto = db, proyecto
        self.items = [it for m in proyecto.modulos for it in m.items]
        precios = [Decimal(str(i.precio_unitario)) for i in self.items if i.precio_unitario]
        self.mediana = Decimal(str(median(precios))) if precios else Decimal(1)
        self.estimador = apu_srv.crear_estimador(db, biblioteca_ids)
        self.catalogo = apu_srv._catalogo(db, biblioteca_ids)
        self.cat_por_id = {c.id: c for c in self.catalogo}
        self.apus = apu_srv._apus_de_biblioteca(db, biblioteca_ids)
        self.refs = [ApuRef(a.id, a.nombre, a.unidad_normalizada) for a in self.apus]
        self.equiv_apu = apu_srv._equivalencias(db)
        self.equiv_rec = equivalencias_srv.indice(db)
        self.lineas_ctx, self.prioridad_ctx, self.bib_ctx = apu_srv._contexto_ranking(db, self.apus)

    def candidatos(self, it: Item, maximo: int = 4):
        cands = sugerir(it.descripcion, it.unidad_normalizada, self.refs, self.equiv_apu, maximo + 5)
        return ordenar_candidatos(cands, apu_srv._requisitos(it), self.lineas_ctx, self.prioridad_ctx, self.bib_ctx, self.equiv_rec)[:maximo]


# ------------------------------------------------------------------ detectar
def _lineas_dudosas(it: Item):
    """Las líneas del APU del ítem que no son verdes, ya clasificadas por qué se preguntan."""
    for l in it.apu.lineas if it.apu is not None else []:
        if _semaforo_linea(l) == sem.VERDE:
            continue
        est = estimacion_mod.cargar(l.estimacion)
        recurso = (l.recurso_id is None and l.precio_unitario is None) or (
            l.confianza == "supuesta" and l.origen_rendimiento != "similar" and l.recurso_id is not None)
        precio = (l.precio_unitario is None and not recurso) or "precio" in est
        cantidad = l.cantidad is None or "cantidad" in est or l.origen_rendimiento == "similar"
        yield l, recurso, precio, cantidad


def _afectados(grupo: dict) -> tuple[list[ItemAfectadoOut], int, Decimal]:
    items = list(grupo["items"].values())
    peso = sum((p for _, p in items), Decimal(0))
    return ([ItemAfectadoOut(id=i.id, numero=i.numero, descripcion=i.descripcion) for i, _ in items[:_ITEMS_MOSTRADOS]], len(items), peso)


def _pregunta_apu(ctx: _Contexto, it: Item, peso: Decimal) -> PreguntaOut:
    cands = ctx.candidatos(it)
    primera = next((i for i, c in enumerate(cands) if c.compatible_unidad), None)
    opciones = [OpcionPreguntaOut(
        id=f"apu:{c.apu_id}", etiqueta=c.nombre,
        detalle=" · ".join([c.unidad_normalizada or "sin unidad", *c.criterios[:2], *c.avisos[:1]]),
        semaforo=sem.NARANJA if not c.compatible_unidad else sem.de_vinculo(c.confianza), recomendada=(i == primera),
    ) for i, c in enumerate(cands)]
    if it.requisitos and not (it.apu is not None and it.apu.origen_apu_id is None):
        opciones.append(OpcionPreguntaOut(
            id="pliego", etiqueta="Armarlo solo con los recursos del pliego",
            detalle=f"{len(it.requisitos)} recursos del pliego; las cantidades y precios los completas tú o se estiman al final."))
    hoy = ("Hoy no tiene APU." if it.apu is None else
           f"Hoy está vinculado a «{it.apu.nombre}» con confianza {it.vinculo_confianza}: confírmalo o elige otro.")
    return PreguntaOut(
        id=f"apu:{it.id}", tipo="apu", titulo=f"¿Con qué ítem de tus bibliotecas se arma «{it.descripcion}»?",
        contexto=f"{hoy} Metrado: {it.cantidad_texto} {it.unidad}." + ("" if cands else " No hay ítems parecidos en tus bibliotecas: usa el pliego o búscalo en el detalle."),
        items=[ItemAfectadoOut(id=it.id, numero=it.numero, descripcion=it.descripcion)], n_items=1,
        n_lineas=len(it.apu.lineas) if it.apu else 0, impacto=_bs(peso), opciones=opciones,
    )


def _pregunta_recurso(ctx: _Contexto, clave: str, g: dict) -> PreguntaOut:
    tipo, nombre = g["tipo"], g["nombre"]
    mostrados, n_items, peso = _afectados(g)
    opciones: list[OpcionPreguntaOut] = []
    vistos: set[str] = set()
    if g["recurso_id"] is not None and g["recurso_id"] in ctx.cat_por_id:
        r = ctx.cat_por_id[g["recurso_id"]]
        vistos.add(estimacion_mod.clave_de_recurso(r.tipo, r.nombre))
        opciones.append(OpcionPreguntaOut(
            id=f"rec:{r.id}", etiqueta=f"Sí, es «{r.nombre}»", detalle=f"{r.unidad} · {monedas_srv.texto_importe(ctx.proyecto, r.precio) if r.precio is not None else 'sin precio'}",
            semaforo=sem.AMARILLO, recomendada=True))
    buscado = preparar(nombre)
    parecidos = []
    for c in ctx.catalogo:
        k = estimacion_mod.clave_de_recurso(c.tipo, c.nombre)
        if c.tipo != tipo or k in vistos:
            continue
        v = puntaje(buscado, preparar(c.nombre)).valor
        if v >= 0.30:
            parecidos.append((v, k, c))
    for v, k, c in sorted(parecidos, key=lambda t: -t[0])[:3]:
        if k in vistos:
            continue
        vistos.add(k)
        opciones.append(OpcionPreguntaOut(
            id=f"rec:{c.id}", etiqueta=f"«{c.nombre}»", detalle=f"{c.unidad} · {monedas_srv.texto_importe(ctx.proyecto, c.precio) if c.precio is not None else 'sin precio'} · se parece {round(v * 100)} %",
            semaforo=sem.NARANJA))
    titulo = (f"¿«{nombre}» es «{ctx.cat_por_id[g['recurso_id']].nombre}»?" if g["recurso_id"] in ctx.cat_por_id
              else f"¿Qué es «{nombre}» en tus bibliotecas?")
    return PreguntaOut(
        id=f"recurso:{clave}", tipo="recurso", titulo=titulo, recurso_tipo=tipo,
        contexto=f"Aparece en {n_items} {'ítem' if n_items == 1 else 'ítems'}. Al elegir uno se recuerda para todos tus proyectos. "
                 "Si no está en ninguna biblioteca, búscalo o escribe su precio.",
        items=mostrados, n_items=n_items, n_lineas=len(g["lineas"]), impacto=_bs(peso), opciones=opciones, pide_valor="precio")


def _pregunta_precio(ctx: _Contexto, clave: str, g: dict) -> PreguntaOut:
    tipo, nombre = g["tipo"], g["nombre"]
    mostrados, n_items, peso = _afectados(g)
    l0 = g["lineas"][0]
    d = ctx.estimador.precio(tipo, nombre, l0.recurso_id, l0.unidad)
    opciones = []
    if d is not None:
        opciones.append(OpcionPreguntaOut(id="estimado", etiqueta=f"Usar {monedas_srv.texto_importe(ctx.proyecto, d.valor)}", detalle=d.nota,
                                          semaforo=sem.de_clase(d.clase), recomendada=True))
    hoy = next((_txt(l.precio_unitario) for l in g["lineas"] if l.precio_unitario is not None), None)
    return PreguntaOut(
        id=f"precio:{clave}", tipo="precio", titulo=f"¿Cuánto cuesta «{nombre}»?", recurso_tipo=tipo,
        contexto=(f"Hoy tiene {monedas_srv.texto_importe(ctx.proyecto, hoy)} (estimado). " if hoy else "Hoy no tiene precio. ") +
                 f"Aparece en {n_items} {'ítem' if n_items == 1 else 'ítems'}; se aplica a todos y se recuerda para tus próximos proyectos.",
        items=mostrados, n_items=n_items, n_lineas=len(g["lineas"]), impacto=_bs(peso), opciones=opciones, pide_valor="precio")


def _pregunta_cantidad(ctx: _Contexto, it: Item, lineas: list[ApuLinea], peso: Decimal) -> PreguntaOut:
    out = []
    unidad_item, clave_item = it.unidad_normalizada or it.unidad, _clave_item(it)
    for l in lineas:
        d = ctx.estimador.cantidad(l.tipo, l.descripcion, l.recurso_id, l.unidad, unidad_item, clave_item)
        actual = _txt(l.cantidad)
        propuesta = actual if actual is not None else (_txt(d.valor) if d else None)
        out.append(LineaPreguntaOut(
            linea_id=l.id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad, actual=actual, propuesta=propuesta,
            minimo=_txt(d.minimo) if d and d.n > 1 else None, maximo=_txt(d.maximo) if d and d.n > 1 else None,
            semaforo=_semaforo_linea(l) or (sem.de_clase(d.clase) if d else None),
            nota=(d.nota if d else "No hay referencia en tus bibliotecas: escribe la cantidad por " + (it.unidad or "unidad") + ".")))
    opciones = ([OpcionPreguntaOut(id="aceptar", etiqueta="Aceptar las propuestas", recomendada=True,
                                   detalle="Las que no tienen propuesta quedan pendientes.")] if any(x.propuesta for x in out) else [])
    return PreguntaOut(
        id=f"cantidad:{it.id}", tipo="cantidad", titulo=f"¿Cuánto se usa por {it.unidad or 'unidad'} en «{it.descripcion}»?",
        contexto="Revisa o corrige cada cantidad. Lo que confirmes se recuerda para un ítem igual.",
        items=[ItemAfectadoOut(id=it.id, numero=it.numero, descripcion=it.descripcion)], n_items=1, n_lineas=len(out),
        impacto=_bs(peso), opciones=opciones, lineas=out)


def calcular(db: Session, proyecto: Proyecto, biblioteca_ids: Optional[Sequence[int]] = None, limite: int = 200) -> PreguntasOut:
    """Todas las preguntas pendientes, de mayor a menor impacto."""
    omitidas = set(db.scalars(select(PreguntaOmitida.clave).where(PreguntaOmitida.proyecto_id == proyecto.id)).all())
    ctx = _Contexto(db, proyecto, biblioteca_ids)
    preguntas: list[tuple[Decimal, PreguntaOut]] = []
    g_recurso: dict[str, dict] = {}
    g_precio: dict[str, dict] = {}

    def agrupar(dic: dict, it: Item, peso: Decimal, l: ApuLinea) -> None:
        clave = apu_srv.clave_recurso(l.tipo, l.descripcion)
        g = dic.setdefault(clave, {"tipo": l.tipo, "nombre": l.descripcion, "recurso_id": None, "lineas": [], "items": {}})
        g["lineas"].append(l)
        g["items"][it.id] = (it, peso)
        g["recurso_id"] = g["recurso_id"] or l.recurso_id

    for it in ctx.items:
        peso = _peso(it, ctx.mediana)
        if _necesita_apu(it):
            q = _pregunta_apu(ctx, it, peso)
            if q.id not in omitidas:
                preguntas.append((peso, q))
            continue
        cantidades: list[ApuLinea] = []
        for l, recurso, precio, cantidad in _lineas_dudosas(it):
            if recurso:
                agrupar(g_recurso, it, peso, l)
            elif precio:
                agrupar(g_precio, it, peso, l)
            if cantidad:
                cantidades.append(l)
        if cantidades and f"cantidad:{it.id}" not in omitidas:
            preguntas.append((peso, _pregunta_cantidad(ctx, it, cantidades, peso)))
    for clave, g in g_recurso.items():
        if f"recurso:{clave}" not in omitidas:
            q = _pregunta_recurso(ctx, clave, g)
            preguntas.append((_afectados(g)[2], q))
    for clave, g in g_precio.items():
        if f"precio:{clave}" not in omitidas:
            q = _pregunta_precio(ctx, clave, g)
            preguntas.append((_afectados(g)[2], q))

    preguntas.sort(key=lambda t: (-t[0], _ORDEN_TIPO[t[1].tipo], t[1].id))
    return PreguntasOut(total=len(preguntas), omitidas=len(omitidas), impacto_total=_bs(sum((p for p, _ in preguntas), Decimal(0))),
                        preguntas=[q for _, q in preguntas[:limite]])


# ------------------------------------------------------------------ responder
def _item_del_proyecto(db: Session, proyecto: Proyecto, item_id: str) -> Item:
    try:
        it = db.get(Item, int(item_id))
    except ValueError:
        it = None
    if it is None or it.modulo.proyecto_id != proyecto.id:
        raise LookupError("Esa pregunta ya no existe: el ítem no está en este proyecto.")
    return it


def _lineas_de_recurso(db: Session, proyecto: Proyecto, clave: str) -> list[ApuLinea]:
    lineas = [l for l in apu_srv._lineas_del_proyecto(db, proyecto.id) if apu_srv.clave_recurso(l.tipo, l.descripcion) == clave]
    if not lineas:
        raise LookupError("Esa pregunta ya no existe: ese recurso ya no está en los APU del proyecto.")
    return lineas


def _responder_apu(db, proyecto, resto, opcion, modo) -> None:
    item = _item_del_proyecto(db, proyecto, resto)
    if opcion == "pliego":
        apu_srv.vincular_item(db, item, None, "pliego", recordar=False, confianza=None, confirmado=True)
    elif opcion and opcion.startswith("apu:"):
        apu = db.get(Apu, int(opcion[4:]))
        if apu is None or apu.biblioteca_id is None:
            raise LookupError("Ese ítem ya no existe en la biblioteca.")
        # la persona lo confirma: se trata como coincidencia segura y se recuerda para la próxima vez
        apu_srv.vincular_item(db, item, apu.id, modo, recordar=True, confianza="alta", confirmado=True)
    else:
        raise ValueError("Elige una de las opciones.")


def _responder_recurso(db, proyecto, clave, opcion, valor, moneda=None) -> None:
    lineas = _lineas_de_recurso(db, proyecto, clave)
    tipo, nombre = lineas[0].tipo, lineas[0].descripcion
    if opcion and opcion.startswith("rec:"):
        r = db.get(Recurso, int(opcion[4:]))
        if r is None or r.biblioteca_id is None:
            raise LookupError("Ese recurso ya no existe en la biblioteca.")
        if estimacion_mod.clave_de_recurso(tipo, r.nombre) != clave:
            try:
                equivalencias_srv.agregar(db, tipo, nombre, r.nombre, confirmar=False)  # se recuerda para todos los proyectos
            except ValueError:
                pass  # ya existía
        for l in lineas:
            est = estimacion_mod.cargar(l.estimacion)
            l.recurso_id = r.id
            if not l.unidad and r.unidad:
                l.unidad = r.unidad[:20]
            if r.precio_referencia is not None and (l.precio_unitario is None or "precio" in est or l.confianza in ("supuesta", "estimada", "por_defecto")):
                l.precio_unitario = Decimal(str(r.precio_referencia))
            apu_srv._estado_linea(l)
            apu_srv._dato_de_la_persona(l, "precio")
        apu_srv._recalcular_apus(db, {l.apu_id for l in lineas})
    elif opcion == "nuevo" or (valor and not opcion):
        precio = apu_srv._num(valor, _CUATRO, "El precio")
        if precio is None:
            raise ValueError("Escribe el precio.")
        apu_srv.fijar_precio_recurso(db, proyecto, clave, str(precio), moneda)
        confirmaciones_srv.recordar(db, "precio", tipo, nombre, monedas_srv.convertir_entrada(db, proyecto, precio, moneda)[0], unidad=lineas[0].unidad)  # se recuerda en bolivianos
    else:
        raise ValueError("Elige una opción o escribe el precio.")


def _responder_precio(db, proyecto, clave, opcion, valor, biblioteca_ids, moneda=None) -> None:
    lineas = _lineas_de_recurso(db, proyecto, clave)
    l0 = lineas[0]
    moneda_usada = None  # lo propuesto por la app ya está en bolivianos; lo escrito por la persona vale en su moneda de trabajo
    if valor and valor.strip():
        precio = apu_srv._num(valor, _CUATRO, "El precio")
        moneda_usada = moneda
    elif opcion == "estimado":
        d = apu_srv.crear_estimador(db, biblioteca_ids).precio(l0.tipo, l0.descripcion, l0.recurso_id, l0.unidad)
        if d is None:
            raise ValueError("No hay base para proponer un precio: escríbelo.")
        precio = d.valor
    else:
        raise ValueError("Elige la propuesta o escribe el precio.")
    if precio is None:
        raise ValueError("Escribe el precio.")
    apu_srv.fijar_precio_recurso(db, proyecto, clave, str(precio), moneda_usada)  # convierte y guarda el origen
    confirmaciones_srv.recordar(db, "precio", l0.tipo, l0.descripcion, monedas_srv.convertir_entrada(db, proyecto, precio, moneda_usada)[0], unidad=l0.unidad)  # se recuerda en bolivianos


def _responder_cantidad(db, proyecto, resto, opcion, valores, biblioteca_ids) -> None:
    item = _item_del_proyecto(db, proyecto, resto)
    if item.apu is None:
        raise LookupError("Ese ítem ya no tiene APU.")
    por_id = {l.id: l for l in item.apu.lineas}
    elegidos: dict[int, Decimal] = {}
    if valores:
        for lid, texto in valores.items():
            if lid not in por_id:
                raise LookupError("Una de las líneas ya no está en el APU del ítem.")
            c = apu_srv._num(texto, _SEIS, "La cantidad")
            if c is not None:
                elegidos[lid] = c
    elif opcion == "aceptar":
        ctx_est = apu_srv.crear_estimador(db, biblioteca_ids)
        for l, _, _, cantidad in _lineas_dudosas(item):
            if not cantidad:
                continue
            if l.cantidad is not None:
                elegidos[l.id] = Decimal(str(l.cantidad))
            else:
                d = ctx_est.cantidad(l.tipo, l.descripcion, l.recurso_id, l.unidad, item.unidad_normalizada or item.unidad, _clave_item(item))
                if d is not None:
                    elegidos[l.id] = d.valor
    else:
        raise ValueError("Acepta las propuestas o escribe las cantidades.")
    if not elegidos:
        raise ValueError("No hay ninguna cantidad para guardar.")
    for lid, c in elegidos.items():
        l = por_id[lid]
        l.cantidad, l.origen_rendimiento = c, "manual"
        apu_srv._estado_linea(l)
        apu_srv._dato_de_la_persona(l, "cantidad")
        confirmaciones_srv.recordar(db, "cantidad", l.tipo, l.descripcion, c, contexto=_clave_item(item), unidad=l.unidad)
    apu_srv._recalcular_apus(db, {item.apu.id})


def responder(db: Session, proyecto: Proyecto, id_: str, opcion: Optional[str] = None, valor: Optional[str] = None,
              valores: Optional[dict[int, str]] = None, modo: str = "hibrido", biblioteca_ids: Optional[Sequence[int]] = None, moneda: Optional[str] = None) -> None:
    """Aplica la respuesta a una pregunta. Todo lo respondido queda como dato de la persona (verde) y se recuerda."""
    tipo, _, resto = id_.partition(":")
    if tipo == "apu":
        _responder_apu(db, proyecto, resto, opcion, modo)
    elif tipo == "recurso":
        _responder_recurso(db, proyecto, resto, opcion, valor, moneda)
    elif tipo == "precio":
        _responder_precio(db, proyecto, resto, opcion, valor, biblioteca_ids, moneda)
    elif tipo == "cantidad":
        _responder_cantidad(db, proyecto, resto, opcion, valores, biblioteca_ids)
    else:
        raise LookupError("Esa pregunta no existe.")
    db.execute(delete(PreguntaOmitida).where(PreguntaOmitida.proyecto_id == proyecto.id, PreguntaOmitida.clave == id_))
    db.commit()


def omitir(db: Session, proyecto: Proyecto, id_: str) -> None:
    if db.scalar(select(PreguntaOmitida).where(PreguntaOmitida.proyecto_id == proyecto.id, PreguntaOmitida.clave == id_)) is None:
        db.add(PreguntaOmitida(proyecto_id=proyecto.id, clave=id_))
        db.commit()


def restaurar_omitidas(db: Session, proyecto: Proyecto) -> int:
    n = db.execute(delete(PreguntaOmitida).where(PreguntaOmitida.proyecto_id == proyecto.id)).rowcount or 0
    db.commit()
    return n
