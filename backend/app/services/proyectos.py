"""Lógica de proyectos. Los cálculos viven aquí (servidor = fuente de verdad)."""
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

import copy

from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import Session, object_session, selectinload

from ..costos import obtener_predefinido, obra
from ..db.models import (
    Apu, ApuLinea, AlertaImportacion, DatoTecnicoItem, EspecificacionItem, Item, Modulo, PreguntaOmitida, Proyecto, RequisitoRecurso,
)
from . import estructura as estructura_srv
from ..importers.b1_parser import ItemB1, ModuloB1, ResultadoB1, normalizar_unidad, parse_cantidad
from ..importers.spec_parser import ResultadoEspecificaciones, cruzar_con_b1
from ..schemas import (CambioItemOut, NumeracionIn, 
    AlertaOut, ApuProyectoOut, ColumnaOut, DatoTecnicoOut, DesgloseOut, ItemOut, LineaApuOut, ModuloOut, ProyectoOut, ProyectoResumen,
    RequisitoOut, ResumenConfianzaOut, VistaColumnaOut,
)
from .apu import recursos_del_proyecto
from .bibliotecas import costo_apu
from . import columnas as columnas_srv
from . import vista_columnas as vista_srv
from ..costos import costos_item, incidencia
from . import formulas as fm
from . import costos as costos_srv
from . import monedas as monedas_srv
from . import origen as origen_mod
from ..matching import LineaApuNueva, costos_directos, semaforo as semaforo_mod
from ..matching import estimacion as estimacion_mod

_DOS = Decimal("0.01")


def _redondear(valor: Decimal) -> Decimal:
    return valor.quantize(_DOS, rounding=ROUND_HALF_UP)


def _dos(valor: Optional[Decimal]) -> Optional[str]:
    return None if valor is None else f"{Decimal(valor):.2f}"


def _txt(valor) -> Optional[str]:
    """Decimal -> texto sin ceros sobrantes ('12.0000' -> '12', '0.0400' -> '0.04')."""
    return None if valor is None else format(Decimal(valor).normalize(), "f")


_SIN_CALCULAR = object()

def _resultado_apu(apu):
    """El cálculo del APU con el modelo de costos del proyecto (None si no hay APU o está incompleto). Se hace UNA vez por ítem."""
    if apu is None:
        return None
    return costos_srv.calcular_apu(
        costos_srv.modelo_del_proyecto(apu.proyecto),
        [LineaApuNueva(l.tipo, l.descripcion, l.unidad, None if l.cantidad is None else Decimal(l.cantidad),
                       None if l.precio_unitario is None else Decimal(l.precio_unitario), l.origen_dato,
                       l.origen_rendimiento, l.requerido_por_pliego, l.estado) for l in apu.lineas],
    )


def _costos_de_item(cantidad, res, modo_precio: str = "apu") -> tuple[Optional[dict], Optional[dict]]:
    """(unitarios, parciales) de las columnas de costos de la tabla, a 2 decimales. Ver `costos/costos_item.py` (se comparte con Excel y la conversión
    de moneda de los documentos)."""
    return costos_item.costos_de_item(cantidad, res, modo_precio, 2)


def _apu_out(apu, res=_SIN_CALCULAR) -> Optional[ApuProyectoOut]:
    if apu is None:
        return None
    origen_apu = origen_mod.nombre_apu_origen(apu)
    origen_bib = origen_mod.biblioteca_del_apu(apu)
    pendientes = sum(1 for l in apu.lineas if l.cantidad is None or l.precio_unitario is None)
    costo = costo_apu(apu)
    if res is _SIN_CALCULAR:
        res = _resultado_apu(apu)
    desglose = None if res is None else [
        DesgloseOut(codigo=l.codigo, etiqueta=l.etiqueta, porcentaje=None if l.porcentaje is None else _txt(l.porcentaje),
                    valor=_dos(l.valor)) for l in res.lineas]
    return ApuProyectoOut(
        id=apu.id, origen_apu_id=apu.origen_apu_id, pendientes=pendientes, costo=_dos(costo),
        precio=None if res is None else _dos(res.precio), desglose=desglose,
        estado="vacio" if not apu.lineas else ("completo" if pendientes == 0 else "incompleto"),
        semaforo=semaforo_mod.peor_de(_semaforo_linea(l) for l in apu.lineas),
        lineas=[
            LineaApuOut(
                fecha_precio=l.fecha_del_precio(), id=l.id, tipo=l.tipo, descripcion=l.descripcion, unidad=l.unidad, cantidad=_txt(l.cantidad),
                precio_unitario=_txt(l.precio_unitario), origen_dato=l.origen_dato,
                origen_rendimiento=l.origen_rendimiento, requerido_por_pliego=l.requerido_por_pliego,
                estado=l.estado, fuente=l.fuente, confianza=l.confianza, semaforo=_semaforo_linea(l),
                estimacion=estimacion_mod.cargar(l.estimacion) or None,
                origen_cantidad=origen_mod.origen_cantidad(l, origen_apu, origen_bib), origen_precio=origen_mod.origen_precio(l, origen_apu, origen_bib),
                cantidad_base=origen_mod.valor_base(l, "cantidad"), precio_base=origen_mod.valor_base(l, "precio"), formula=l.formula,
            )
            for l in apu.lineas
        ],
    )


def crear_desde_b1(
    db: Session, resultado: ResultadoB1, nombre: str, archivo: Optional[str], modelo: Optional[dict] = None,
    modalidad: str = "fisica", cuce: Optional[str] = None, entidad: Optional[str] = None,
) -> Proyecto:
    """Crea el proyecto con lo que leyó el lector. Sirve para el B-1 en PDF (propuesta física) y, con `modalidad="virtual"`,
    para el Excel del Formulario 100 del SICOES, cuyos ítems traen además su código."""
    proyecto = Proyecto(nombre=nombre, archivo_b1=archivo, modelo_costos=modelo or obtener_predefinido("bolivia_b2").a_dict(),
                        modalidad=modalidad, cuce=cuce, entidad=entidad)
    _agregar_lista(proyecto, resultado)
    db.add(proyecto)
    db.commit()
    db.refresh(proyecto)
    return proyecto


def _agregar_lista(proyecto: Proyecto, resultado: ResultadoB1) -> None:
    """Pone en el proyecto los módulos, ítems y avisos que leyó el lector."""
    for m in resultado.modulos:
        modulo = Modulo(codigo=m.codigo, nombre=m.nombre, orden=m.orden)
        for it in m.items:
            modulo.items.append(
                Item(
                    numero=it.numero,
                    codigo=getattr(it, "codigo", None),
                    orden=it.orden,
                    descripcion=it.descripcion,
                    descripcion_original=it.descripcion_original,
                    unidad=it.unidad,
                    unidad_normalizada=it.unidad_normalizada,
                    cantidad=it.cantidad,
                    cantidad_texto=it.cantidad_texto,
                    pagina=it.pagina,
                )
            )
        proyecto.modulos.append(modulo)
    for a in resultado.alertas:
        proyecto.alertas.append(
            AlertaImportacion(nivel=a.nivel, codigo=a.codigo, mensaje=a.mensaje, item_numero=a.item_numero)
        )


def _semaforo_linea(l) -> Optional[str]:
    """Una línea pendiente (sin cantidad o sin precio) no tiene color. Completa: el de su confianza; verde si la completó la persona."""
    if l.cantidad is None or l.precio_unitario is None:
        return None
    return semaforo_mod.de_clase(l.confianza) if l.confianza else semaforo_mod.VERDE


def semaforo_item(item: Item) -> Optional[str]:
    """Confianza del precio del ítem: la de su línea menos confiable. Un precio puesto a mano es verde."""
    if item.precio_unitario is None:
        return None
    if item.apu is None:
        return semaforo_mod.VERDE
    return semaforo_mod.peor_de(_semaforo_linea(l) for l in item.apu.lineas) or semaforo_mod.VERDE


def resumen_confianza(p: Proyecto) -> ResumenConfianzaOut:
    items = {s: 0 for s in semaforo_mod.SEMAFOROS}
    items["sin_precio"] = 0
    montos = {s: Decimal("0") for s in semaforo_mod.SEMAFOROS}
    for m in p.modulos:
        for it in m.items:
            s = semaforo_item(it)
            if s is None:
                items["sin_precio"] += 1
                continue
            items[s] += 1
            t = total_item(it)
            if t is not None:
                montos[s] += t
    return ResumenConfianzaOut(items=items, montos={s: _dos(v) or "0.00" for s, v in montos.items()})


def total_item(item: Item) -> Optional[Decimal]:
    if item.cantidad is None or item.precio_unitario is None:
        return None
    return _redondear(Decimal(item.cantidad) * Decimal(item.precio_unitario))


def variables_item(it: Item, usadas: set[str]) -> dict:
    """Lo propio de un ítem que una fórmula puede citar, SOLO lo que alguna fórmula usa (calcular el APU de todos los ítems cuesta).
    Claves en minúsculas, como las compara columnas.py. Vacío (None) si el dato no existe: nunca se inventa un número."""
    v: dict = {}
    if "cantidad" in usadas:
        v["cantidad"] = None if it.cantidad is None else Decimal(it.cantidad)
    if "precio unitario" in usadas:
        v["precio unitario"] = None if it.precio_unitario is None else Decimal(it.precio_unitario)
    if "total" in usadas:
        v["total"] = total_item(it)
    if "unidad" in usadas:
        v["unidad"] = it.unidad
    if "descripción" in usadas:
        v["descripción"] = it.descripcion
    if usadas & {"gastos generales", "utilidad", "impuestos"}:
        # Secciones del modelo de costos del proyecto. Vacío si el precio no viene del APU (precio escrito a mano) o el modelo no tiene la sección.
        res = _resultado_apu(it.apu) if it.modo_precio == "apu" else None
        for nombre, clave in (("gastos generales", "gastos_generales"), ("utilidad", "utilidad"), ("impuestos", "impuestos")):
            v[nombre] = None if res is None or clave not in res.secciones else res.secciones[clave]
    if usadas & {"costo directo", "materiales", "mano de obra", "equipo"}:
        d = None
        if it.apu is not None:
            d = costos_directos([LineaApuNueva(l.tipo, l.descripcion, l.unidad, None if l.cantidad is None else Decimal(l.cantidad),
                                               None if l.precio_unitario is None else Decimal(l.precio_unitario), l.origen_dato,
                                               l.origen_rendimiento, l.requerido_por_pliego, l.estado) for l in it.apu.lineas])
        v["materiales"] = None if d is None else d.get("material", Decimal(0))
        v["mano de obra"] = None if d is None else d.get("mano_obra", Decimal(0))
        v["equipo"] = None if d is None else d.get("equipo", Decimal(0))
        v["costo directo"] = None if d is None else sum(d.values(), Decimal(0))
    return v


def a_item_out(it: Item) -> ItemOut:
    """Un ítem listo para la API. Se usa también solo (hoja B-2 y PDF de un ítem) para no armar el proyecto entero."""
    t = total_item(it)
    res = _resultado_apu(it.apu)
    unitarios, parciales = _costos_de_item(it.cantidad, res, it.modo_precio)
    hh, hh_parcial = obra.horas_hombre(it)
    apu_out = _apu_out(it.apu, res)
    return ItemOut(
        horas_hombre=hh, horas_hombre_parcial=hh_parcial, estado_apu=obra.estado_apu(it, None if apu_out is None else apu_out.estado),
        id=it.id, numero=it.numero, codigo=it.codigo, original=it.original, codigo_interno=it.codigo_interno, descripcion=it.descripcion, unidad=it.unidad,
        unidad_normalizada=it.unidad_normalizada,
        cantidad=None if it.cantidad is None else str(it.cantidad),
        cantidad_texto=it.cantidad_texto, pagina=it.pagina, bloqueado=it.bloqueado,
        modo_precio=it.modo_precio, precio_unitario=_dos(it.precio_unitario), total=_dos(t),
        tiene_especificacion=it.especificacion is not None,
        sin_materiales=bool(it.especificacion and it.especificacion.sin_materiales),
        caracteristicas=list((it.especificacion.caracteristicas or []) if it.especificacion else []),
        requisitos=[
            RequisitoOut(id=r.id, tipo=r.tipo, nombre=r.nombre, unidad=r.unidad, detalle=r.detalle,
                         pagina=r.pagina, fragmento=r.fragmento, estado=r.estado)
            for r in it.requisitos
        ],
        datos_tecnicos=[
            DatoTecnicoOut(tipo=d.tipo, valor=d.valor, fragmento=d.fragmento, pagina=d.pagina)
            for d in it.datos_tecnicos
        ],
        apu=apu_out, vinculo_confianza=it.vinculo_confianza,
        vinculo_confirmado=it.vinculo_confirmado, semaforo=semaforo_item(it), origen=it.origen or "b1",
        extras=dict(it.extras or {}), costos_unitarios=unitarios, costos_parciales=parciales,
    )


def aporte_de_item(db: Session, item_id: int) -> Optional[tuple[Optional[str], Optional[str]]]:
    """(semáforo, total) del ítem ahora; hay que pedirlo ANTES de cambiarlo. None si no existe."""
    it = db.get(Item, item_id)
    return None if it is None else (semaforo_item(it), _dos(total_item(it)))


def cambio_de_item(item: Item, antes: tuple[Optional[str], Optional[str]]) -> CambioItemOut:
    return CambioItemOut(item=a_item_out(item), antes_semaforo=antes[0], antes_total=antes[1])


def precargar_arbol(p: Proyecto) -> None:
    """Trae de una vez (en lotes) todo lo que hace falta para armar el proyecto: módulos, ítems, especificaciones, requisitos,
    datos técnicos, APU con sus líneas y los APU de origen. Sin esto, cada ítem dispara ~5 consultas sueltas (320 ítems = 1.600
    consultas) y abrir un proyecto grande tardaba muchos segundos. Con esto son unas pocas consultas, sea cual sea el tamaño."""
    db = object_session(p)
    if db is None:
        return
    db.execute(select(Proyecto).where(Proyecto.id == p.id).options(
        selectinload(Proyecto.alertas),
        selectinload(Proyecto.columnas),
        selectinload(Proyecto.modulos).selectinload(Modulo.items).options(
            selectinload(Item.especificacion), selectinload(Item.requisitos), selectinload(Item.datos_tecnicos),
            selectinload(Item.apu).selectinload(Apu.lineas).selectinload(ApuLinea.recurso),
        ),
    )).unique().all()
    # APU y bibliotecas de origen (de donde se copió cada APU): una sola consulta cada uno, así `session.get` los halla ya cargados.
    precargar_origenes(db, [it for m in p.modulos for it in m.items])


def precargar_origenes(db: Session, items: list[Item]) -> None:
    origenes = {it.apu.origen_apu_id for it in items if it.apu is not None and it.apu.origen_apu_id is not None}
    if origenes:
        from ..db.models import Biblioteca
        cargados = list(db.scalars(select(Apu).where(Apu.id.in_(origenes))).all())
        bibs = {a.biblioteca_id for a in cargados if a.biblioteca_id is not None}
        cargadas = list(db.scalars(select(Biblioteca).where(Biblioteca.id.in_(bibs))).all()) if bibs else []
        # El mapa de identidad de SQLAlchemy guarda referencias DÉBILES: sin esto los objetos se descartan y cada `session.get` vuelve a la base.
        db.info["_origenes_precargados"] = (cargados, cargadas)


def codigo_de_modulo(ejemplo: str, n: int, guardado: str) -> str:
    """«Mod-01» → Mod-01, Mod-02…; el estándar M01 respeta el código que el módulo ya tiene."""
    m = re.match(r"^(.*?)(\d+)$", ejemplo or "")
    if ejemplo == "M01" or not m:
        return guardado
    ancho = len(m[2]) if m[2].startswith("0") else 1
    return f"{m[1]}{n:0{ancho}d}"


def _totales_costos(acumulado: dict) -> dict[str, str]:
    return {k: _dos(v) for k, v in acumulado.items()}  # {} si ningún ítem tiene APU completo y cantidad


def _a_columnas_out(columnas, usos) -> list[ColumnaOut]:
    return [ColumnaOut(id=c.id, clave=c.clave, titulo=c.titulo, tipo=c.tipo, orden=c.orden, config=c.config, en_uso=usos[c.clave]) for c in columnas]


def columnas_out(p: Proyecto) -> list[ColumnaOut]:
    """Las columnas propias del proyecto, en su orden (para respuestas cortas que no arman el proyecto entero)."""
    return _a_columnas_out(sorted(p.columnas, key=lambda c: (c.orden, c.id)), columnas_srv.usos(p))


def a_proyecto_out(p: Proyecto) -> ProyectoOut:
    with origen_mod.memoria():  # cada texto de origen se calcula una sola vez (ver origen.py)
        return _a_proyecto_out(p)


def _a_proyecto_out(p: Proyecto) -> ProyectoOut:
    precargar_arbol(p)
    modulos, total, n_items, con_precio = [], Decimal("0"), 0, 0
    usos = columnas_srv.usos(p)
    columnas = sorted(p.columnas, key=lambda c: (c.orden, c.id))  # ordenadas aquí: la lista en memoria puede traer el orden anterior a un cambio
    calc = columnas_srv.calcular(p, columnas, variables_item)  # resultados de las columnas fórmula ({} si no hay)
    conf = NumeracionIn(**(p.numeracion or {}))
    costos_proyecto: dict = {}
    analisis, peso_modulo = incidencia.calcular([[total_item(it) for it in m.items] for m in p.modulos])
    for n_mod, m in enumerate(p.modulos, start=1):
        items, total_m, con_m = [], Decimal("0"), 0
        costos_m: dict = {}
        for n_it, it in enumerate(m.items, start=1):
            t = total_item(it)
            if t is not None:
                total_m += t
            if it.precio_unitario is not None:
                con_m += 1
            salida = a_item_out(it)
            salida.analisis = analisis[n_mod - 1][n_it - 1]
            salida.etiqueta = f"{n_mod}.{n_it}" if conf.items == "por_modulo" else str(it.numero)
            salida.calculados = {clave: fm.a_json(v) for clave, v in calc.get(it.id, {}).items()}
            costos_item.sumar(costos_m, salida.costos_parciales)
            items.append(salida)
        modulos.append(
            ModuloOut(nombre_original=m.nombre_original, id=m.id, codigo=codigo_de_modulo(conf.modulo, n_mod, m.codigo), nombre=m.nombre, orden=m.orden, items=items,
                      total=_dos(total_m) or "0.00", items_con_precio=con_m,
                      editable=p.estructura is not None or not any(it.bloqueado for it in m.items),
                      totales_extras=columnas_srv.totales(list(m.items), columnas, calc), totales_costos=_totales_costos(costos_m), incidencia=peso_modulo[n_mod - 1],
                      horas_hombre=obra.sumar_horas(i.horas_hombre_parcial for i in items))
        )
        for k, v in costos_m.items():
            costos_proyecto[k] = costos_proyecto.get(k, Decimal(0)) + v
        total += total_m
        n_items += len(items)
        con_precio += con_m
    return ProyectoOut(
        numeracion=conf,
        estructura_libre=p.estructura is not None, estructura_fija=p.estructura is None and estructura_srv.importado(p),
        id=p.id, nombre=p.nombre, entidad=p.entidad, ubicacion=p.ubicacion, notas=p.notas,
        archivo_b1=p.archivo_b1, creado_en=p.creado_en, modulos=modulos,
        alertas=[AlertaOut(id=a.id, item_numero=a.item_numero, origen=a.origen, nivel=a.nivel, codigo=a.codigo,
                           mensaje=a.mensaje) for a in p.alertas],
        total=_dos(total) or "0.00", total_items=n_items, items_con_precio=con_precio,
        items_con_especificacion=sum(1 for m in p.modulos for it in m.items if it.especificacion is not None),
        items_con_apu=sum(1 for m in p.modulos for it in m.items if it.apu_id is not None),
        modo_recursos=p.modo_recursos, modelo_costos=p.modelo_costos,
        recursos=recursos_del_proyecto(p), resumen_confianza=resumen_confianza(p), es_plantilla=bool(p.es_plantilla),
        precio_referencial=_dos(None if p.precio_referencial is None else Decimal(p.precio_referencial)),
        modalidad=p.modalidad or "fisica", cuce=p.cuce,
        columnas=_a_columnas_out(columnas, usos),
        totales_extras=columnas_srv.totales([it for m in p.modulos for it in m.items], columnas, calc),
        totales_costos=_totales_costos(costos_proyecto),
        horas_hombre=obra.sumar_horas(m.horas_hombre for m in modulos),
        vista_columnas=[VistaColumnaOut(**e) for e in vista_srv.vista_de(p)],
        **_campos_moneda(p),
    )


def _campos_moneda(p: Proyecto) -> dict:
    e = monedas_srv.estado_proyecto(p)
    return {"moneda": e["moneda"], "tc_valor": e["tc_valor"], "tc_fecha": p.tc_fecha if e["moneda"] != "BOB" else None,
            "tc_fuente": e["tc_fuente"], "avisos_moneda": e["avisos"]}


def datos_b2_item(proyecto: Proyecto, item: Item) -> tuple[dict, dict]:
    """(proyecto, ítem) como diccionarios, solo con lo que usan la hoja B-2 y su PDF: nombre y modelo de cálculo del proyecto,
    y ese ítem. Evita recorrer y serializar todos los ítems del proyecto (miles de consultas) para mostrar uno."""
    return ({"nombre": proyecto.nombre, "modelo_costos": proyecto.modelo_costos},
            a_item_out(item).model_dump(mode="json"))


def listar_resumenes(db: Session) -> list[ProyectoResumen]:
    """Lista de proyectos con su total. Solo lee módulos y las cantidades y precios de cada ítem (3 consultas en total), en
    lugar de armar cada proyecto completo como al abrirlo. El total se redondea por ítem, igual que en `a_proyecto_out`."""
    proyectos = db.scalars(select(Proyecto).where(Proyecto.es_plantilla.isnot(True)).order_by(Proyecto.id.desc())).all()
    if not proyectos:
        return []
    ids = [p.id for p in proyectos]
    modulos: dict[int, int] = {}
    por_proyecto: dict[int, int] = {}
    for mid, pid in db.execute(select(Modulo.id, Modulo.proyecto_id).where(Modulo.proyecto_id.in_(ids))).all():
        modulos[mid] = pid
        por_proyecto[pid] = por_proyecto.get(pid, 0) + 1
    n_items: dict[int, int] = {}
    totales: dict[int, Decimal] = {}
    if modulos:
        for mod_id, cant, precio in db.execute(
                select(Item.modulo_id, Item.cantidad, Item.precio_unitario).where(Item.modulo_id.in_(list(modulos)))).all():
            pid = modulos[mod_id]
            n_items[pid] = n_items.get(pid, 0) + 1
            if cant is not None and precio is not None:
                totales[pid] = totales.get(pid, Decimal("0")) + _redondear(Decimal(cant) * Decimal(precio))
    return [
        ProyectoResumen(id=p.id, modalidad=p.modalidad or "fisica", nombre=p.nombre, entidad=p.entidad, archivo_b1=p.archivo_b1, creado_en=p.creado_en,
                        total_modulos=por_proyecto.get(p.id, 0), total_items=n_items.get(p.id, 0),
                        total=_dos(totales.get(p.id, Decimal("0"))) or "0.00",
                        moneda=p.moneda or "BOB", tc_valor=monedas_srv.estado_proyecto(p)["tc_valor"])
        for p in proyectos
    ]


def actualizar_precio(db: Session, item_id: int, texto: Optional[str], moneda: Optional[str] = None) -> Item:
    """Fija el precio unitario directo de un ítem (2 decimales). Vacío = quitar precio. Con `moneda` el precio se escribió en esa moneda:
    se guarda en bolivianos y se recuerda lo que la persona escribió."""
    item = db.get(Item, item_id)
    if item is None:
        raise LookupError(f"No existe el ítem {item_id}.")
    if texto is None or texto.strip() == "":
        item.precio_unitario, item.modo_precio = None, "pendiente"
        item.moneda_origen = item.monto_origen = None
    else:
        valor = parse_cantidad(texto)
        if valor is None or valor < 0:
            raise ValueError("Precio no válido. Usa solo números, con coma para los decimales (por ejemplo 12,50).")
        bob, item.moneda_origen, item.monto_origen = monedas_srv.convertir_entrada(db, item.modulo.proyecto, valor, moneda)
        item.precio_unitario, item.modo_precio = _redondear(bob), "directo"
    db.commit()
    return item


def guardar_especificaciones(
    db: Session, proyecto: Proyecto, esp: ResultadoEspecificaciones, archivo: Optional[str], conservar: bool = False
) -> Proyecto:
    """Asigna cada especificación a su ítem por NÚMERO. El B-1 manda: no se toca nombre, unidad ni cantidad.
    Volver a importar reemplaza lo anterior (la especificación nueva es la vigente)."""
    items = [it for m in proyecto.modulos for it in m.items]
    por_numero: dict[int, Item] = {}
    for it in items:
        por_numero.setdefault(it.numero, it)

    nuevos = {x.numero for x in esp.items}
    for it in items:  # limpiar lo importado antes (con `conservar`, solo lo que llega de nuevo)
        if conservar and it.numero not in nuevos:
            continue
        it.especificacion = None
        it.requisitos.clear()
        it.datos_tecnicos.clear()
    for a in [a for a in proyecto.alertas if a.origen == "especificaciones"]:
        proyecto.alertas.remove(a)
    db.flush()

    for sp in esp.items:
        item = por_numero.get(sp.numero)
        if item is None or item.especificacion is not None:  # sin ítem en el B-1, o número repetido
            continue
        item.especificacion = EspecificacionItem(
            titulo=sp.titulo, unidad_spec=sp.unidad_spec, modulo_spec=sp.modulo_spec, pagina=sp.pagina_inicio,
            archivo=archivo, sin_materiales=sp.sin_materiales, caracteristicas=list(sp.caracteristicas),
        )
        for r in sp.recursos:
            item.requisitos.append(RequisitoRecurso(
                tipo=r.tipo, nombre=r.nombre, unidad=r.unidad, unidad_normalizada=r.unidad_normalizada,
                detalle=r.detalle, pagina=r.pagina, fragmento=r.fragmento,
            ))
        for d in sp.datos_tecnicos:
            item.datos_tecnicos.append(DatoTecnicoItem(tipo=d.tipo, valor=d.valor, fragmento=d.fragmento, pagina=d.pagina))

    for a in list(esp.alertas) + cruzar_con_b1(esp, items):
        if conservar and a.codigo == "item_sin_especificacion" and por_numero[a.item_numero].especificacion is not None:
            continue  # ya la tenía por una parte subida antes
        proyecto.alertas.append(AlertaImportacion(
            origen="especificaciones", nivel=a.nivel, codigo=a.codigo, mensaje=a.mensaje, item_numero=a.item_numero))
    db.commit()
    return proyecto


def lista_del_proyecto(proyecto: Proyecto) -> Optional[ResultadoB1]:
    """Los ítems que ya tiene el proyecto, en la forma que entiende el lector de la licitación."""
    modulos = [ModuloB1(codigo=m.codigo, nombre=m.nombre, orden=m.orden, items=[
        ItemB1(numero=i.numero, descripcion=i.descripcion, descripcion_original=i.descripcion, unidad=i.unidad,
               unidad_normalizada=i.unidad_normalizada, cantidad=i.cantidad, cantidad_texto=i.cantidad_texto or "",
               orden=i.orden, pagina=i.pagina or 1, modulo_codigo=m.codigo) for i in m.items]) for m in proyecto.modulos]
    res = ResultadoB1(modulos=modulos)
    return res if res.total_items else None


def aplicar_licitacion(db: Session, proyecto: Proyecto, leido) -> Proyecto:
    """Lleva al proyecto lo leído del DBC y las especificaciones. Si ya tiene ítems, no los toca."""
    archivos = ", ".join(d.nombre for d in leido.documentos)[:200]
    tenia_items = any(m.items for m in proyecto.modulos)
    if not tenia_items:
        for vacio in list(proyecto.modulos):
            proyecto.modulos.remove(vacio)
        db.flush()
        _agregar_lista(proyecto, leido.lista)
        proyecto.archivo_b1 = archivos
        db.commit()
        db.refresh(proyecto)
    if leido.especificaciones:
        guardar_especificaciones(db, proyecto, leido.especificaciones, archivos, conservar=tenia_items)
    pr = leido.datos.get("precio_referencial")
    if pr and proyecto.precio_referencial is None:
        proyecto.precio_referencial = _redondear(Decimal(pr["valor"]))
    tipos = {"dbc_completo": "DBC con especificaciones", "dbc": "DBC sin especificaciones", "especificaciones": "especificaciones técnicas",
             "lista": "lista de cantidades", "desconocido": "no reconocido"}
    avisos = [("info", "documentos", "Reconocido: " + "; ".join(f"{d.nombre} → {tipos[d.tipo]}" for d in leido.documentos))]
    # Al agregar una parte a un proyecto con ítems, los avisos sobre el DBC que no se subió esta vez no aplican.
    avisos += [(a.nivel, a.codigo, a.mensaje) for a in leido.recomendaciones
               if not (tenia_items and a.codigo in ("falta_dbc", "items_sin_especificacion", "faltan_especificaciones", "especificaciones_no_reconocidas")
                       and any(it.especificacion for m in proyecto.modulos for it in m.items))]
    # Ficha del proyecto: lo que dice el DBC, para la pantalla y para la IA.
    for clave, etiqueta in (("entidad", "Entidad"), ("objeto", "Objeto"), ("ubicacion", "Ubicación"), ("modalidad", "Modalidad"),
                            ("adjudicacion", "Adjudicación"), ("precio_referencial", "Precio referencial"), ("plazo_dias", "Plazo de obra")):
        if clave in leido.datos:
            valor = leido.datos[clave]["valor"]
            valor = f"Bs {valor}" if clave == "precio_referencial" else f"{valor} días calendario" if clave == "plazo_dias" else valor
            avisos.append(("info", f"dbc_{clave}", f"{etiqueta}: {valor}"))
    for clave, etiqueta in (("precio_referencial", "Precio referencial"), ("plazo_dias", "Plazo de obra")):
        if clave in leido.datos:
            avisos.append(("info", f"origen_{clave}", f"{etiqueta} tomado de: «{leido.datos[clave]['frase'][:200]}»"))
    nuevos = {codigo for _, codigo, _ in avisos}
    for vieja in [a for a in proyecto.alertas if a.origen == "licitacion" and a.codigo in nuevos]:
        proyecto.alertas.remove(vieja)
    for nivel, codigo, mensaje in avisos:
        proyecto.alertas.append(AlertaImportacion(origen="licitacion", nivel=nivel, codigo=codigo, mensaje=mensaje))
    db.commit()
    return proyecto


def crear_desde_licitacion(db: Session, leido, nombre: str, modelo: Optional[dict] = None) -> Proyecto:
    """Proyecto nuevo desde el DBC y las especificaciones (ver `importers/licitacion.py`)."""
    proyecto = Proyecto(nombre=nombre[:200], modelo_costos=modelo or obtener_predefinido("bolivia_b2").a_dict(), modalidad="fisica")
    db.add(proyecto)
    db.commit()
    return aplicar_licitacion(db, proyecto, leido)


# ---------------------------------------------------------------- proyectos en blanco y su edición
def _limpio(texto: Optional[str], maximo: int) -> Optional[str]:
    t = " ".join((texto or "").split())
    return t[:maximo] or None


def crear_vacio(
    db: Session, nombre: str, entidad: Optional[str] = None, ubicacion: Optional[str] = None,
    notas: Optional[str] = None, modelo: Optional[dict] = None, es_plantilla: bool = False,
) -> Proyecto:
    """Proyecto sin módulos ni ítems, para armarlo desde cero. Lleva el mismo modelo de cálculo que uno importado."""
    titulo = _limpio(nombre, 200)
    if not titulo:
        raise ValueError("Escribe un nombre para el proyecto.")
    proyecto = Proyecto(
        nombre=titulo, entidad=_limpio(entidad, 200), ubicacion=_limpio(ubicacion, 200),
        notas=(notas or "").strip() or None, modelo_costos=modelo or obtener_predefinido("bolivia_b2").a_dict(),
        es_plantilla=es_plantilla,  # se fija al crear: así los límites del plan cuentan bien lo que nace como plantilla
    )
    db.add(proyecto)
    db.commit()
    db.refresh(proyecto)
    return proyecto


def editar_datos(db: Session, proyecto: Proyecto, cambios: dict) -> Proyecto:
    """Cambia nombre, entidad, ubicación o notas. Solo toca lo que viene en `cambios`; el nombre no puede quedar vacío."""
    if "nombre" in cambios:
        titulo = _limpio(cambios["nombre"], 200)
        if not titulo:
            raise ValueError("El nombre del proyecto no puede quedar vacío.")
        proyecto.nombre = titulo
    if "entidad" in cambios:
        proyecto.entidad = _limpio(cambios["entidad"], 200)
    if "ubicacion" in cambios:
        proyecto.ubicacion = _limpio(cambios["ubicacion"], 200)
    if "notas" in cambios:
        proyecto.notas = (cambios["notas"] or "").strip() or None
    if "precio_referencial" in cambios:
        escrito = leer_precio_referencial(cambios["precio_referencial"])
        bob = monedas_srv.convertir_entrada(db, proyecto, escrito, cambios.get("moneda"))[0]  # se guarda en bolivianos, como todo
        proyecto.precio_referencial = None if bob is None else _redondear(bob)
    if cambios.get("modalidad"):
        proyecto.modalidad = cambios["modalidad"]
    if "cuce" in cambios:
        proyecto.cuce = _limpio(cambios["cuce"], 40)
    db.commit()
    return proyecto


def leer_precio_referencial(texto) -> Optional[Decimal]:
    """Texto -> precio referencial (2 decimales). Vacío = sin precio referencial. Debe ser mayor que cero."""
    if texto is None or str(texto).strip() == "":
        return None
    try:
        valor = Decimal(str(texto).strip().replace(" ", "").replace(",", "."))
    except ArithmeticError:
        raise ValueError("El precio referencial no es un número. Escríbelo solo con números (por ejemplo 250000,00).") from None
    if not valor.is_finite() or valor <= 0:
        raise ValueError("El precio referencial debe ser mayor que cero.")
    return _redondear(valor)


def _modulo(db: Session, modulo_id: int) -> Modulo:
    m = db.get(Modulo, modulo_id)
    if m is None:
        raise LookupError("Módulo no encontrado.")
    return m


def _item(db: Session, item_id: int) -> Item:
    it = db.get(Item, item_id)
    if it is None:
        raise LookupError("Ítem no encontrado.")
    return it


def _solo_manual(items) -> None:
    if any(it.bloqueado and it.modulo.proyecto.estructura is None for it in items):
        raise ValueError("Esto viene del Formulario B-1 y no se modifica. Solo se editan los módulos e ítems creados aquí.")


def crear_modulo(db: Session, proyecto: Proyecto, nombre: str, codigo: Optional[str] = None) -> Modulo:
    titulo = _limpio(nombre, 200)
    if not titulo:
        raise ValueError("Escribe un nombre para el módulo.")
    orden = max((m.orden for m in proyecto.modulos), default=0) + 1
    modulo = Modulo(codigo=_limpio(codigo, 20) or f"M{orden:02d}", nombre=titulo, orden=orden)
    proyecto.modulos.append(modulo)
    db.commit()
    return modulo


def editar_modulo(db: Session, modulo_id: int, cambios: dict) -> Modulo:
    modulo = _modulo(db, modulo_id)
    importado = any(it.bloqueado for it in modulo.items)
    if "codigo" in cambios:
        _solo_manual(modulo.items)
    antes = modulo.nombre
    if "nombre" in cambios:
        titulo = _limpio(cambios["nombre"], 200)
        if not titulo:
            raise ValueError("El nombre del módulo no puede quedar vacío.")
        modulo.nombre = titulo
        if importado:  # el nombre leído del documento se guarda para poder restaurarlo
            original = modulo.nombre_original or antes
            modulo.nombre_original = None if titulo == original else original
    if "codigo" in cambios:
        modulo.codigo = _limpio(cambios["codigo"], 20) or modulo.codigo
    db.commit()
    return modulo


def borrar_modulo(db: Session, modulo_id: int) -> int:
    """Borra el módulo con sus ítems (y los APU del proyecto que esos ítems tenían). Devuelve el id del proyecto."""
    modulo = _modulo(db, modulo_id)
    _solo_manual(modulo.items)
    proyecto_id = modulo.proyecto_id
    estructura_srv.al_borrar_modulo(modulo)
    for it in list(modulo.items):
        estructura_srv.al_borrar_item(db, it)
        _quitar_apu(db, it)
    db.delete(modulo)
    db.flush()
    _renumerar_si_manual(db, proyecto_id)
    db.commit()
    return proyecto_id


def _quitar_apu(db: Session, item: Item) -> None:
    if item.apu_id is None:
        return
    apu = db.get(Apu, item.apu_id)
    item.apu_id = None
    db.flush()
    if (apu is not None and apu.proyecto_id == item.modulo.proyecto_id
            and db.scalars(select(Item.id).where(Item.apu_id == apu.id)).first() is None):  # otro ítem puede compartirlo
        db.delete(apu)


def _cantidad(texto: Optional[str]):
    """(valor, texto mostrado). Vacío = sin cantidad todavía; un texto que no es número es un error."""
    t = (texto or "").strip()
    if not t:
        return None, ""
    valor = parse_cantidad(t)
    if valor is None or valor < 0:
        raise ValueError("Cantidad no válida. Usa solo números, con coma para los decimales (por ejemplo 12,50).")
    return valor, t


def _siguiente_numero(proyecto: Proyecto) -> int:
    return max((it.numero for m in proyecto.modulos for it in m.items), default=0) + 1


def crear_item(
    db: Session, modulo_id: int, descripcion: str, unidad: str, cantidad: Optional[str] = None, origen: str = "manual",
    codigo: Optional[str] = None,
) -> Item:
    """Ítem nuevo al final del módulo. Queda sin precio y sin bloquear: la persona puede cambiarlo cuando quiera."""
    modulo = _modulo(db, modulo_id)
    texto = _limpio(descripcion, 1000)
    u = _limpio(unidad, 20)
    if not texto:
        raise ValueError("Escribe la descripción del ítem.")
    if not u:
        raise ValueError("Escribe la unidad del ítem (m², m³, pza, glb…).")
    valor, mostrado = _cantidad(cantidad)
    item = Item(
        numero=_siguiente_numero(modulo.proyecto), orden=max((i.orden for i in modulo.items), default=0) + 1,
        descripcion=texto, descripcion_original=texto, unidad=u, unidad_normalizada=normalizar_unidad(u),
        cantidad=valor, cantidad_texto=mostrado, pagina=0, bloqueado=False, origen=origen,
    )
    if modulo.proyecto.modalidad == "virtual":
        item.codigo = _limpio(codigo, 20)
    modulo.items.append(item)
    db.flush()
    _renumerar_si_manual(db, modulo.proyecto_id)
    db.commit()
    return item


def editar_item(db: Session, item_id: int, cambios: dict) -> Item:
    item = _item(db, item_id)
    _solo_manual([item])
    if "codigo" in cambios and item.modulo.proyecto.modalidad == "virtual":
        item.codigo = _limpio(cambios["codigo"], 20)
    if "descripcion" in cambios:
        texto = _limpio(cambios["descripcion"], 1000)
        if not texto:
            raise ValueError("La descripción no puede quedar vacía.")
        item.descripcion = item.descripcion_original = texto
    if "unidad" in cambios:
        u = _limpio(cambios["unidad"], 20)
        if not u:
            raise ValueError("La unidad no puede quedar vacía.")
        item.unidad, item.unidad_normalizada = u, normalizar_unidad(u)
    if "cantidad" in cambios:
        item.cantidad, item.cantidad_texto = _cantidad(cambios["cantidad"])
    db.commit()
    return item


def pegar_en_items(db: Session, proyecto: Proyecto, campo: str, celdas: list[tuple[int, str]], moneda: Optional[str] = None) -> int:
    """Pega cantidades o precios en varios ítems a la vez (una columna de Excel). Todo o nada: si una no es válida no se guarda ninguna."""
    if not celdas:
        raise ValueError("No hay nada que pegar.")
    if len(celdas) > columnas_srv.MAX_CELDAS_PEGADO:
        raise ValueError(f"Se pueden pegar hasta {columnas_srv.MAX_CELDAS_PEGADO} celdas a la vez.")
    items = {it.id: it for m in proyecto.modulos for it in m.items}
    plan, errores = [], []
    for item_id, texto in celdas:
        it = items.get(item_id)
        if it is None:
            raise LookupError("Alguna fila ya no existe: actualiza la pantalla y vuelve a pegar.")
        try:
            if campo == "cantidad":
                _solo_manual([it])
                plan.append((it, _cantidad(texto)))
                continue
            if it.modo_precio == "apu":
                raise ValueError("Su precio se calcula con el APU.")
            limpio = texto.strip()
            valor = parse_cantidad(limpio) if limpio else None
            if limpio and (valor is None or valor < 0):
                raise ValueError("Precio no válido. Usa solo números, con coma para los decimales.")
            plan.append((it, None if valor is None else monedas_srv.convertir_entrada(db, proyecto, valor, moneda)))
        except ValueError as e:
            errores.append(f"ítem {it.numero}: {e}")
    if errores:
        resto = f" … y {len(errores) - 5} más" if len(errores) > 5 else ""
        raise ValueError("No se pegó nada. " + "; ".join(errores[:5]) + resto)
    for it, v in plan:
        if campo == "cantidad":
            it.cantidad, it.cantidad_texto = v
        elif v is None:
            it.precio_unitario, it.modo_precio = None, "pendiente"
            it.moneda_origen = it.monto_origen = None
        else:
            bob, it.moneda_origen, it.monto_origen = v
            it.precio_unitario, it.modo_precio = _redondear(bob), "directo"
    db.commit()
    return len(plan)


def fijar_codigo(db: Session, item_id: int, codigo: Optional[str]) -> Item:
    """Código SICOES escrito a mano: en ítems propios, o en importados que llegaron sin código."""
    item = _item(db, item_id)
    if item.bloqueado and item.codigo and item.modulo.proyecto.estructura is None:
        raise ValueError("El código de este ítem viene del documento importado y no se cambia.")
    if item.modulo.proyecto.modalidad != "virtual":
        raise ValueError("El código SICOES solo se usa en propuestas virtuales.")
    item.codigo = _limpio(codigo, 20)
    db.commit()
    return item


def corregir_item(db: Session, item_id: int, cambios: dict) -> Item:
    """Corrige un error de lectura en un ítem importado. Guarda lo leído la primera vez y el ítem sigue bloqueado."""
    item = _item(db, item_id)
    if not item.bloqueado:
        raise ValueError("Este ítem es tuyo: usa «Editar».")
    foto = item.original or {
        "descripcion": item.descripcion, "descripcion_original": item.descripcion_original, "unidad": item.unidad,
        "unidad_normalizada": item.unidad_normalizada, "cantidad_texto": item.cantidad_texto,
        "cantidad": None if item.cantidad is None else str(item.cantidad),
    }
    if cambios.get("descripcion") is not None:
        texto = _limpio(cambios["descripcion"], 1000)
        if not texto:
            raise ValueError("La descripción no puede quedar vacía.")
        item.descripcion = texto
    if cambios.get("unidad") is not None:
        u = _limpio(cambios["unidad"], 20)
        if not u:
            raise ValueError("La unidad no puede quedar vacía.")
        item.unidad, item.unidad_normalizada = u, normalizar_unidad(u)
    if cambios.get("cantidad") is not None:
        item.cantidad, item.cantidad_texto = _cantidad(cambios["cantidad"])
    item.original = foto
    db.commit()
    return item


def restaurar_item(db: Session, item_id: int, campo: Optional[str] = None) -> Item:
    item = _item(db, item_id)
    if not item.original:
        raise ValueError("Este ítem no tiene correcciones.")
    foto = dict(item.original)
    if campo:
        grupos = {"descripcion": ("descripcion", "descripcion_original"), "unidad": ("unidad", "unidad_normalizada"),
                  "cantidad": ("cantidad", "cantidad_texto")}
        for c in grupos[campo]:
            v = foto[c]
            setattr(item, c, Decimal(v) if c == "cantidad" and v is not None else v)
        if (item.descripcion, item.unidad, item.cantidad_texto) == (foto["descripcion"], foto["unidad"], foto["cantidad_texto"]):
            item.original = None
        db.commit()
        return item
    cantidad = foto.pop("cantidad")
    for campo, valor in foto.items():
        setattr(item, campo, valor)
    item.cantidad = None if cantidad is None else Decimal(cantidad)
    item.original = None
    db.commit()
    return item


def borrar_item(db: Session, item_id: int) -> int:
    item = _item(db, item_id)
    _solo_manual([item])
    proyecto_id = item.modulo.proyecto_id
    estructura_srv.al_borrar_item(db, item)
    _quitar_apu(db, item)
    db.delete(item)
    db.flush()
    _renumerar_si_manual(db, proyecto_id)
    db.commit()
    return proyecto_id


def agregar_desde_biblioteca(db: Session, modulo_id: int, elegidos: list[tuple[int, Optional[str]]]) -> list[Item]:
    """Trae ítems de las bibliotecas: cada uno nace con el nombre y la unidad del APU elegido y con una COPIA de su análisis
    (editarla no cambia la biblioteca). La cantidad es la que escribe la persona; sin ella el ítem queda sin total."""
    from . import apu as apu_srv  # evita importar el servicio de APU al cargar este módulo

    modulo = _modulo(db, modulo_id)
    if not elegidos:
        raise ValueError("Elige al menos un ítem de la biblioteca.")
    plan = []
    for apu_id, cantidad in elegidos:
        apu = db.get(Apu, apu_id)
        if apu is None or apu.biblioteca_id is None:
            raise LookupError("El ítem elegido no existe en ninguna biblioteca.")
        _cantidad(cantidad)  # valida todo antes de crear algo
        plan.append((apu, cantidad))
    creados = []
    for apu, cantidad in plan:
        item = crear_item(db, modulo.id, apu.nombre, apu.unidad or apu.unidad_normalizada or "u", cantidad, origen="biblioteca")
        item.codigo_interno = apu.codigo
        apu_srv.vincular_item(db, item, apu.id, "biblioteca", recordar=False, confirmado=True)
        creados.append(item)
    db.commit()
    return creados


# ---------------------------------------------------------------- reordenar
def _modulos_en_orden(db: Session, proyecto_id: int) -> list[Modulo]:
    return list(db.scalars(select(Modulo).where(Modulo.proyecto_id == proyecto_id).order_by(Modulo.orden, Modulo.id)).all())


def _items_en_orden(db: Session, modulo_id: int) -> list[Item]:
    return list(db.scalars(select(Item).where(Item.modulo_id == modulo_id).order_by(Item.orden, Item.id)).all())


def _renumerar_si_manual(db: Session, proyecto_id: int) -> None:
    """En un proyecto armado desde cero, el N° de cada ítem sigue el orden en pantalla (1, 2, 3…). No se toca si el proyecto
    tiene ítems del B-1 (su numeración es la de la convocatoria) ni especificaciones o avisos que se ligan por ese número."""
    modulos = _modulos_en_orden(db, proyecto_id)
    por_modulo = [_items_en_orden(db, m.id) for m in modulos]
    items = [it for lista in por_modulo for it in lista]
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto.estructura is not None:
        estructura_srv.renumerar(proyecto, items)
        return
    if any(it.bloqueado for it in items):
        return
    if db.scalars(select(EspecificacionItem.id).where(EspecificacionItem.item_id.in_([it.id for it in items]))).first() is not None:
        return
    if db.scalars(select(AlertaImportacion.id).where(AlertaImportacion.proyecto_id == proyecto_id,
                                                     AlertaImportacion.item_numero.is_not(None))).first() is not None:
        return
    for n, it in enumerate(items, start=1):
        it.numero = n


def _vecino(lista: list, actual, direccion: str) -> None:
    """Cambia de lugar `actual` con su vecino en `lista` (la lista se modifica); en el borde no hace nada."""
    i = lista.index(actual)
    j = i - 1 if direccion == "arriba" else i + 1
    if 0 <= j < len(lista):
        lista[i], lista[j] = lista[j], lista[i]


def mover_modulo(db: Session, modulo_id: int, direccion: str) -> int:
    """Sube o baja un módulo propio un lugar. Los módulos del B-1 no se mueven (su orden es el de la convocatoria)."""
    modulo = _modulo(db, modulo_id)
    _solo_manual(modulo.items)
    lista = _modulos_en_orden(db, modulo.proyecto_id)
    _vecino(lista, modulo, direccion)
    for orden, m in enumerate(lista, start=1):
        m.orden = orden
    # los códigos automáticos (M01, M02…) siguen el nuevo orden; los puestos a mano y los proyectos con ítems del B-1 no se tocan
    if all(re.match(r"^M\d+$", m.codigo or "") for m in lista) and (modulo.proyecto.estructura is not None or not any(it.bloqueado for m in lista for it in m.items)):
        for orden, m in enumerate(lista, start=1):
            m.codigo = f"M{orden:02d}"
    db.flush()
    _renumerar_si_manual(db, modulo.proyecto_id)
    db.commit()
    return modulo.proyecto_id


def mover_item(db: Session, item_id: int, direccion: Optional[str] = None, modulo_destino_id: Optional[int] = None) -> int:
    """Sube o baja un ítem propio un lugar dentro de su módulo, o lo pasa al final de otro módulo del mismo proyecto."""
    if (direccion is None) == (modulo_destino_id is None):
        raise ValueError("Indica si el ítem sube, baja o pasa a otro módulo.")
    item = _item(db, item_id)
    _solo_manual([item])
    origen = item.modulo
    proyecto_id = origen.proyecto_id
    if direccion is not None:
        lista = _items_en_orden(db, origen.id)
        _vecino(lista, item, direccion)
        for orden, it in enumerate(lista, start=1):
            it.orden = orden
    else:
        destino = _modulo(db, modulo_destino_id)
        if destino.proyecto_id != proyecto_id:
            raise ValueError("Ese módulo es de otro proyecto.")
        if destino.id != origen.id:
            item.modulo_id = destino.id
            item.orden = max((i.orden for i in _items_en_orden(db, destino.id)), default=0) + 1
            db.flush()
            db.refresh(destino)
            db.refresh(origen)
            for modulo in (origen, destino):
                for orden, it in enumerate(_items_en_orden(db, modulo.id), start=1):
                    it.orden = orden
    db.flush()
    _renumerar_si_manual(db, proyecto_id)
    db.commit()
    return proyecto_id


# ---------------------------------------------------------------- duplicar
def _columnas(obj, excluir: set[str]) -> dict:
    return {a.key: getattr(obj, a.key) for a in sa_inspect(type(obj)).mapper.column_attrs if a.key not in excluir}


def duplicar(db: Session, origen: Proyecto, nombre: Optional[str] = None, ajustar=None) -> Proyecto:
    """Copia completa e independiente: módulos, ítems (con lo que traen del pliego), APU con todas sus líneas y marcas de confianza,
    modelo de cálculo, columnas propias con sus valores, avisos y preguntas omitidas. Cambiar la copia no toca el original y viceversa."""
    titulo = _limpio(nombre, 200) or _limpio(f"{origen.nombre} (copia)", 200)
    nuevo = Proyecto(**_columnas(origen, {"id", "nombre", "creado_en", "modelo_costos", "estructura"}), nombre=titulo,
                     modelo_costos=copy.deepcopy(origen.modelo_costos))
    db.add(nuevo)
    db.flush()

    apus: dict[int, Apu] = {}
    for apu in origen.apus:
        copia = Apu(**_columnas(apu, {"id", "proyecto_id"}), proyecto_id=nuevo.id)
        for l in apu.lineas:
            copia.lineas.append(ApuLinea(**_columnas(l, {"id", "apu_id"})))
        db.add(copia)
        apus[apu.id] = copia
    db.flush()

    copias_mod, copias_item, copias_alerta = [], [], []
    for m in origen.modulos:
        modulo = Modulo(**_columnas(m, {"id", "proyecto_id"}))
        copias_mod.append((m, modulo))
        for it in m.items:
            item = Item(**_columnas(it, {"id", "modulo_id", "apu_id", "extras"}), extras=copy.deepcopy(it.extras),
                        apu_id=apus[it.apu_id].id if it.apu_id in apus else it.apu_id)
            if it.especificacion is not None:
                item.especificacion = EspecificacionItem(**_columnas(it.especificacion, {"id", "item_id"}))
            item.requisitos = [RequisitoRecurso(**_columnas(r, {"id", "item_id"})) for r in it.requisitos]
            item.datos_tecnicos = [DatoTecnicoItem(**_columnas(d, {"id", "item_id"})) for d in it.datos_tecnicos]
            modulo.items.append(item)
            copias_item.append((it, item))
        nuevo.modulos.append(modulo)
    for a in origen.alertas:
        copia_alerta = AlertaImportacion(**_columnas(a, {"id", "proyecto_id"}))
        nuevo.alertas.append(copia_alerta)
        copias_alerta.append((a, copia_alerta))
    if origen.estructura is not None:
        db.flush()
        ids = lambda pares: {viejo.id: copia.id for viejo, copia in pares}
        nuevo.estructura = estructura_srv.para_copia(origen.estructura, ids(copias_mod), ids(copias_item), ids(copias_alerta))
    columnas_srv.copiar(origen, nuevo)
    for clave in db.scalars(select(PreguntaOmitida.clave).where(PreguntaOmitida.proyecto_id == origen.id)).all():
        db.add(PreguntaOmitida(proyecto_id=nuevo.id, clave=clave))
    if ajustar is not None:
        ajustar(nuevo)   # retoques de la copia ANTES de guardar: si algo falla no queda una copia a medias
    db.commit()
    db.refresh(nuevo)
    return nuevo
