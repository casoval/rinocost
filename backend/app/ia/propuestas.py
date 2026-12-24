"""Propuestas de cambio: la IA propone, la persona decide. La IA NUNCA escribe en los datos por su cuenta.

Ciclo:  pendiente → aplicada → deshecha   (o pendiente → rechazada)
  * proponer(): valida todo contra los datos REALES (ids, alcance, ítems editables, APU de biblioteca, cantidades) y guarda la propuesta con una
    vista previa calculada por el servidor. Aún no cambia nada.
  * aplicar(): solo la persona. Reutiliza los servicios de siempre (los mismos que usan los botones de la app), uno por uno, y anota cada efecto.
    Si algo falla a medias, se revierte lo ya hecho y la propuesta queda pendiente.
  * deshacer(): revierte los efectos. Lo que la persona modificó después se CONSERVA y se avisa (no se borra trabajo suyo).
Operaciones permitidas (lista cerrada; el modelo no puede inventar otras), y cada agente solo puede usar las de su tarea:
  presupuesto: crear_modulo · agregar_item · agregar_desde_biblioteca · editar_item
  apu:         vincular_apu (ítem sin precio + APU de tu biblioteca) · editar_rendimiento (la cantidad de una línea de un APU del proyecto)
  materiales:  fijar_precio_recurso (el precio de un recurso del proyecto, TOMADO de un recurso de tu biblioteca: la IA no escribe precios)
  especificaciones: redactar_especificacion (un borrador para un ítem que aún no tiene; nunca reemplaza una especificación existente)
  calculo:     aplicar_modelo_calculo (cambia el proyecto a un modelo de cálculo que YA existe: predefinido o un perfil de la persona; no inventa porcentajes)
  bim:         crear_vinculo_bim (une elementos de un modelo IFC con un ítem; la cantidad la calcula la app y NUNCA cambia la cantidad del presupuesto)
Los precios salen de los APU de las bibliotecas o de los que la persona fije: la IA no fija precios por su cuenta.
"""
import copy
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db.models import Apu, ApuLinea, EspecificacionItem, Item, Modulo, Proyecto, PropuestaIa, Recurso, VinculoBim
from ..importers.b1_parser import parse_cantidad
from ..matching import LineaApuNueva
from ..schemas import AjusteIn
from ..services import ajuste as ajuste_srv, apu as apu_srv, bim_vinculos as bim_srv, costos as costos_srv, proyectos as srv
from . import motores
from .medicion import ErrorIa

MAX_OPERACIONES = 60
OPERACIONES_PRESUPUESTO = ("crear_modulo", "agregar_item", "agregar_desde_biblioteca", "editar_item")
OPERACIONES_APU = ("vincular_apu", "editar_rendimiento")
OPERACIONES_MATERIALES = ("fijar_precio_recurso",)
OPERACIONES_ESPECIFICACIONES = ("redactar_especificacion",)
OPERACIONES_CALCULO = ("aplicar_modelo_calculo",)
OPERACIONES_BIM = ("crear_vinculo_bim",)
OPERACIONES_AJUSTE = ("aplicar_ajuste",)
OPERACIONES = OPERACIONES_AJUSTE + OPERACIONES_PRESUPUESTO + OPERACIONES_APU + OPERACIONES_MATERIALES + OPERACIONES_ESPECIFICACIONES + OPERACIONES_CALCULO + OPERACIONES_BIM
# Qué puede proponer cada agente. El asistente libre puede todo; los agentes por tarea, solo lo suyo.
OPERACIONES_POR_AGENTE = {"presupuesto": OPERACIONES_PRESUPUESTO, "apu": OPERACIONES_APU, "materiales": OPERACIONES_MATERIALES,
                          "especificaciones": OPERACIONES_ESPECIFICACIONES, "calculo": OPERACIONES_CALCULO + OPERACIONES_AJUSTE, "bim": OPERACIONES_BIM}
MARCA_BORRADOR_IA = "Borrador de IA"  # va en «archivo» de la especificación: así se ve de dónde viene y se puede reconocer al deshacer
MAX_CARACTERISTICAS = 12


class ErrorPropuesta(ErrorIa):
    """Algo que el modelo (al proponer) o la persona (al aplicar) deben saber. `codigo` es el HTTP que le corresponde (main.py lo convierte en respuesta)."""


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _texto(v, nombre: str, maximo: int, obligatorio: bool = True) -> Optional[str]:
    if v is None or (isinstance(v, str) and not v.strip()):
        if obligatorio:
            raise ErrorPropuesta(f"Falta «{nombre}».")
        return None
    if not isinstance(v, str):
        raise ErrorPropuesta(f"«{nombre}» debe ser texto.")
    return " ".join(v.split())[:maximo]


def _cantidad(v) -> Optional[str]:
    """Texto de cantidad con coma decimal (la convención del servidor). Acepta número o texto; vacío = sin cantidad todavía."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ErrorPropuesta("La cantidad debe ser un número.")
    t = format(Decimal(str(v)), "f").replace(".", ",") if isinstance(v, (int, float)) else str(v).strip()
    valor = parse_cantidad(t)
    if valor is None or valor < 0:
        raise ErrorPropuesta(f"Cantidad no válida: «{v}». Usa solo números no negativos.")
    return t


def _precio_en_proyecto(proyecto: Proyecto, apu: Apu, cantidades: Optional[dict] = None, precios: Optional[dict] = None, modelo=None) -> Optional[Decimal]:
    """El precio unitario que tendrá el ítem con este APU: el MISMO cálculo que hace la app (con el modelo de costos del proyecto).
    `cantidades` (id de línea → cantidad nueva) y `precios` (id de línea → precio nuevo) permiten ver el precio como quedaría tras cambiar
    rendimientos o precios de recursos, sin tocar nada."""
    d = lambda v: None if v is None else Decimal(str(v))  # noqa: E731
    cantidades, precios = cantidades or {}, precios or {}
    lineas = []
    for l in apu.lineas:
        cant = cantidades[l.id] if l.id in cantidades else d(l.cantidad)
        precio = precios[l.id] if l.id in precios else d(l.precio_unitario)
        estado = ("completo" if cant is not None and precio is not None else "pendiente") if (l.id in cantidades or l.id in precios) else l.estado
        lineas.append(LineaApuNueva(l.tipo, l.descripcion, l.unidad, cant, precio, l.origen_dato, l.origen_rendimiento, l.requerido_por_pliego, estado))
    return costos_srv.precio_unitario(modelo or costos_srv.modelo_del_proyecto(proyecto), lineas)


def efecto_de_modelo(db: Session, proyecto: Proyecto, nuevo) -> dict:
    """Cómo cambiaría el presupuesto con otro modelo de cálculo, sin tocar nada: el MISMO cálculo de la app, ítem por ítem.
    Solo los ítems con APU cambian (un precio directo no depende del modelo). Un ítem sin cantidad o con APU incompleto no suma."""
    antes = Decimal(0)
    delta = Decimal(0)
    afectados = sin_calcular = 0
    for it in db.scalars(select(Item).join(Item.modulo).where(Item.modulo.has(proyecto_id=proyecto.id))).all():
        total = srv.total_item(it)
        if total is not None:
            antes += Decimal(str(total))
        if it.apu_id is None:
            continue
        afectados += 1
        p_antes, p_nuevo = _precio_en_proyecto(proyecto, it.apu), _precio_en_proyecto(proyecto, it.apu, modelo=nuevo)
        if p_antes is None or p_nuevo is None or it.cantidad is None:
            sin_calcular += 1
            continue
        delta += (Decimal(str(p_nuevo)) - Decimal(str(p_antes))) * Decimal(str(it.cantidad))
    return dict(total_antes=antes.quantize(Decimal("0.01")), total_despues=(antes + delta).quantize(Decimal("0.01")), cambio=delta.quantize(Decimal("0.01")),
                items_con_apu=afectados, items_sin_calcular=sin_calcular)


def _coma(v) -> Optional[str]:
    """Número para mostrar con coma decimal (la convención del servidor)."""
    return None if v is None else format(Decimal(str(v)).normalize(), "f").replace(".", ",")


def _dos_dec(v: Optional[Decimal]) -> Optional[str]:
    return None if v is None else str(Decimal(str(v)).quantize(Decimal("0.01")))


def _firma_vinculo(v: VinculoBim) -> list:
    """Huella de un vínculo BIM: si cambió, la persona lo editó después de que la IA lo creó."""
    return [v.item_id, v.modelo_id, v.nombre, v.conjunto, format(Decimal(str(v.factor)).normalize(), "f"), repr(sorted((v.filtro or {}).items()))]


def _firma_apu(apu: Optional[Apu]) -> list:
    """Huella de las líneas de un APU: sirve para saber, al deshacer, si la persona lo trabajó después."""
    return [] if apu is None else [[l.id, _num(l.cantidad), _num(l.precio_unitario), l.tipo] for l in apu.lineas]


def _num(v) -> Optional[str]:
    """Número comparable sin importar cómo lo devuelva la base (124.74 / 124.7400)."""
    return None if v is None else format(Decimal(str(v)).normalize(), "f")


def _entero(v, nombre: str) -> int:
    if isinstance(v, bool) or not (isinstance(v, int) or (isinstance(v, float) and v == int(v)) or (isinstance(v, str) and v.strip().isdigit())):
        raise ErrorPropuesta(f"«{nombre}» debe ser un número entero.")
    return int(v)


# ---- Validar y previsualizar ------------------------------------------------------------------------------

def validar(db: Session, proyecto: Proyecto, cambios, agente: str = "asistente") -> tuple[list[dict], dict]:
    """(operaciones limpias, vista previa). Lanza ErrorPropuesta con un mensaje que el modelo puede usar para corregirse."""
    if not isinstance(cambios, list) or not cambios:
        raise ErrorPropuesta("«cambios» debe ser una lista con al menos una operación.")
    if len(cambios) > MAX_OPERACIONES:
        raise ErrorPropuesta(f"Demasiadas operaciones ({len(cambios)}): máximo {MAX_OPERACIONES} por propuesta. Divídela en varias.")
    refs: dict[str, str] = {}  # ref de módulo nuevo -> nombre (para la vista previa)
    modulos_del_proyecto = {m.id: m for m in proyecto.modulos}
    limpias: list[dict] = []
    lineas: list[dict] = []
    total = Decimal(0)
    hay_total = False
    editados: set[int] = set()
    permitidas = OPERACIONES_POR_AGENTE.get(agente, OPERACIONES)
    vinculados: set[int] = set()
    lineas_editadas: dict[int, Decimal] = {}  # id de línea → cantidad nueva
    lineas_con_precio: dict[int, Decimal] = {}  # id de línea → precio nuevo (de un recurso de la biblioteca)
    claves_precio: set[str] = set()
    modelo_nuevo = None
    cambio_modelo = None
    ajuste_sim = None
    vinculos_bim: set[tuple] = set()
    con_especificacion: set[int] = set()
    por_item: dict[int, tuple] = {}  # id de ítem → (ítem, su APU, filas de la vista previa) para mostrar el efecto en su precio

    def destino(op: dict, n: int) -> tuple[object, str]:
        m = op.get("modulo")
        if isinstance(m, str) and not m.strip().isdigit():
            if m not in refs:
                raise ErrorPropuesta(f"Operación {n}: el módulo «{m}» no se creó antes en esta propuesta. Usa crear_modulo primero o un id de módulo existente.")
            return m, refs[m]
        mid = _entero(m, "modulo")
        if mid not in modulos_del_proyecto:
            raise ErrorPropuesta(f"Operación {n}: el módulo {mid} no existe en este proyecto.")
        return mid, modulos_del_proyecto[mid].nombre

    for n, op in enumerate(cambios, 1):
        if not isinstance(op, dict) or op.get("op") not in permitidas:
            raise ErrorPropuesta(f"Operación {n}: «op» debe ser una de {', '.join(permitidas)}.")
        tipo = op["op"]
        try:
            if tipo == "crear_modulo":
                ref = _texto(op.get("ref"), "ref", 20)
                if ref in refs:
                    raise ErrorPropuesta(f"Operación {n}: la ref «{ref}» está repetida.")
                nombre = _texto(op.get("nombre"), "nombre", 200)
                refs[ref] = nombre
                limpias.append(dict(op=tipo, ref=ref, nombre=nombre, codigo=_texto(op.get("codigo"), "codigo", 20, False)))
                lineas.append(dict(op=tipo, texto=f"Módulo nuevo: {nombre}"))
            elif tipo == "agregar_item":
                mod, mod_nombre = destino(op, n)
                desc, uni, cant = _texto(op.get("descripcion"), "descripcion", 1000), _texto(op.get("unidad"), "unidad", 20), _cantidad(op.get("cantidad"))
                limpias.append(dict(op=tipo, modulo=mod, descripcion=desc, unidad=uni, cantidad=cant))
                lineas.append(dict(op=tipo, texto=desc, modulo=mod_nombre, unidad=uni, cantidad=cant, nota="Sin precio: lo defines tú o vinculas un APU."))
            elif tipo == "agregar_desde_biblioteca":
                mod, mod_nombre = destino(op, n)
                apu = db.get(Apu, _entero(op.get("apu_id"), "apu_id"))  # filtrado por dueño: el de otra persona «no existe»
                if apu is None or apu.biblioteca_id is None:
                    raise ErrorPropuesta(f"Operación {n}: ese apu_id no existe en tus bibliotecas. Búscalo con buscar_apus_biblioteca.")
                cant = _cantidad(op.get("cantidad"))
                limpias.append(dict(op=tipo, modulo=mod, apu_id=apu.id, cantidad=cant))
                costo = _precio_en_proyecto(proyecto, apu)
                tot = None
                if costo is not None and cant is not None:
                    tot = Decimal(str(costo)) * parse_cantidad(cant)
                    total += tot
                    hay_total = True
                lineas.append(dict(op=tipo, texto=apu.nombre, modulo=mod_nombre, unidad=apu.unidad or apu.unidad_normalizada, cantidad=cant,
                                   precio_unitario=None if costo is None else str(Decimal(str(costo)).quantize(Decimal("0.01"))),
                                   total=None if tot is None else str(tot.quantize(Decimal("0.01"))),
                                   nota="Con el APU de tu biblioteca (se copia al proyecto)." if costo is not None else "El APU de tu biblioteca tiene líneas sin precio o sin cantidad: el ítem quedará pendiente."))
            elif tipo == "vincular_apu":
                iid = _entero(op.get("item_id"), "item_id")
                it = db.get(Item, iid)
                if it is None or it.modulo_id not in modulos_del_proyecto:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} no existe en este proyecto.")
                if iid in vinculados:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya se vincula en otra operación.")
                if it.apu_id is not None:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya tiene APU. Para ajustar sus rendimientos usa editar_rendimiento.")
                if it.modo_precio != "pendiente" or it.precio_unitario is not None:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya tiene un precio fijado por la persona; no se reemplaza.")
                apu = db.get(Apu, _entero(op.get("apu_id"), "apu_id"))  # filtrado por dueño
                if apu is None or apu.biblioteca_id is None:
                    raise ErrorPropuesta(f"Operación {n}: ese apu_id no existe en tus bibliotecas. Búscalo con buscar_apus_biblioteca.")
                vinculados.add(iid)
                limpias.append(dict(op=tipo, item_id=iid, apu_id=apu.id))
                costo = _precio_en_proyecto(proyecto, apu)
                cant = None if it.cantidad is None else Decimal(str(it.cantidad))
                tot = None
                if costo is not None and cant is not None:
                    tot = Decimal(str(costo)) * cant
                    total += tot
                    hay_total = True
                nota = "Se copia el APU de tu biblioteca al ítem (la biblioteca no cambia)." if costo is not None else "El APU de tu biblioteca tiene líneas sin precio o sin cantidad: el ítem quedará pendiente."
                if it.unidad_normalizada and apu.unidad_normalizada and it.unidad_normalizada != apu.unidad_normalizada:
                    nota += f" Ojo: el APU está en {apu.unidad} y el ítem en {it.unidad}; revísalo."
                lineas.append(dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion}"[:200], modulo=modulos_del_proyecto[it.modulo_id].nombre, unidad=it.unidad,
                                   cantidad=it.cantidad_texto or None, precio_unitario=_dos_dec(costo), total=_dos_dec(tot), nota=f"{apu.nombre}. {nota}"))
            elif tipo == "editar_rendimiento":
                lid = _entero(op.get("linea_id"), "linea_id")
                ln = db.get(ApuLinea, lid)
                apu_ln = ln.apu if ln is not None else None
                if ln is None or apu_ln is None or apu_ln.proyecto_id != proyecto.id:
                    raise ErrorPropuesta(f"Operación {n}: la línea {lid} no existe en los APU de este proyecto. Consúltala con ver_apu_del_item.")
                if lid in lineas_editadas:
                    raise ErrorPropuesta(f"Operación {n}: la línea {lid} ya se edita en otra operación; júntalas.")
                it = db.scalar(select(Item).where(Item.apu_id == apu_ln.id))
                if it is None:
                    raise ErrorPropuesta(f"Operación {n}: la línea {lid} no pertenece a ningún ítem.")
                calc = None
                if op.get("calculo") is not None:  # la cantidad la pone la calculadora, no la IA
                    try:
                        calc = motores.cantidad_para_linea(op["calculo"], ln.unidad, it)
                    except ValueError as e:
                        raise ErrorPropuesta(f"Operación {n}: {e}") from None
                cant = _cantidad(op.get("cantidad")) if calc is None else calc["cantidad"].replace(".", ",")
                if cant is None:
                    raise ErrorPropuesta(f"Operación {n}: falta la cantidad (el rendimiento o consumo nuevo).")
                lineas_editadas[lid] = parse_cantidad(cant)
                limpias.append(dict(op=tipo, linea_id=lid, cantidad=cant, **({} if calc is None else {"calculo": op["calculo"]})))
                fila = dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion} — {ln.descripcion}"[:200], unidad=ln.unidad,
                            cambios={"cantidad": dict(antes=_coma(ln.cantidad), despues=cant)})
                if calc is not None:
                    usados = ", ".join(f"{k}={v}" for k, v in op["calculo"]["datos"].items())
                    fila["nota"] = (f"Calculado por la app: {calc['formula']}. Datos que eligió la IA, revísalos: {usados}."
                                    + " Queda como estimación (naranja) hasta que la confirmes.")
                lineas.append(fila)
                por_item.setdefault(it.id, (it, apu_ln, []))[2].append(fila)
            elif tipo == "fijar_precio_recurso":
                clave = _texto(op.get("clave"), "clave", 300)
                if clave in claves_precio:
                    raise ErrorPropuesta(f"Operación {n}: el recurso «{clave}» ya se cambia en otra operación.")
                propias = [l for l in apu_srv._lineas_del_proyecto(db, proyecto.id) if apu_srv.clave_recurso(l.tipo, l.descripcion) == clave]
                if not propias:
                    raise ErrorPropuesta(f"Operación {n}: «{clave}» no es un recurso de los APU de este proyecto. Usa la «clave» exacta que devuelve recursos_del_proyecto.")
                rec = db.get(Recurso, _entero(op.get("recurso_id"), "recurso_id"))  # filtrado por dueño
                if rec is None or rec.biblioteca_id is None:
                    raise ErrorPropuesta(f"Operación {n}: ese recurso_id no existe en tus bibliotecas. Búscalo con buscar_recursos_biblioteca.")
                if rec.precio_referencia is None:
                    raise ErrorPropuesta(f"Operación {n}: el recurso «{rec.nombre}» de tu biblioteca no tiene precio; la IA no escribe precios por su cuenta.")
                if rec.tipo != propias[0].tipo:
                    raise ErrorPropuesta(f"Operación {n}: «{rec.nombre}» es de tipo {rec.tipo} y «{clave}» es {propias[0].tipo}.")
                nuevo = Decimal(str(rec.precio_referencia))
                claves_precio.add(clave)
                for l in propias:
                    lineas_con_precio[l.id] = nuevo
                actuales = {Decimal(str(l.precio_unitario)) for l in propias if l.precio_unitario is not None}
                antes_txt = _coma(next(iter(actuales))) if len(actuales) == 1 and all(l.precio_unitario is not None for l in propias) else ("varios precios" if actuales else None)
                items_l = db.scalars(select(Item).where(Item.apu_id.in_({l.apu_id for l in propias}))).all()
                for it_l in items_l:
                    por_item.setdefault(it_l.id, (it_l, it_l.apu, []))
                limpias.append(dict(op=tipo, clave=clave, recurso_id=rec.id))
                lineas.append(dict(op=tipo, texto=f"{propias[0].descripcion} ({propias[0].tipo.replace('_', ' ')})", unidad=propias[0].unidad,
                                   cambios={"precio": dict(antes=antes_txt, despues=_coma(nuevo))},
                                   nota=f"Precio de «{rec.nombre}» en tu biblioteca. Se aplica en {len(propias)} {'línea' if len(propias) == 1 else 'líneas'} de {len(items_l)} {'ítem' if len(items_l) == 1 else 'ítems'}."))
            elif tipo == "redactar_especificacion":
                iid = _entero(op.get("item_id"), "item_id")
                it = db.get(Item, iid)
                if it is None or it.modulo_id not in modulos_del_proyecto:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} no existe en este proyecto.")
                if iid in con_especificacion:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya tiene un borrador en otra operación.")
                if it.especificacion is not None:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya tiene especificación; la IA no la reemplaza.")
                titulo_e = _texto(op.get("titulo"), "titulo", 200)
                cars = op.get("caracteristicas")
                if not isinstance(cars, list) or not cars:
                    raise ErrorPropuesta(f"Operación {n}: «caracteristicas» debe ser una lista con al menos una línea.")
                if len(cars) > MAX_CARACTERISTICAS:
                    raise ErrorPropuesta(f"Operación {n}: máximo {MAX_CARACTERISTICAS} características por ítem.")
                cars = [_texto(c, "caracteristicas", 400) for c in cars]
                con_especificacion.add(iid)
                limpias.append(dict(op=tipo, item_id=iid, titulo=titulo_e, caracteristicas=cars))
                cambios_e = {"título": dict(antes=None, despues=titulo_e)}
                cambios_e.update({f"característica {i}": dict(antes=None, despues=c) for i, c in enumerate(cars, 1)})
                lineas.append(dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion}"[:200], modulo=modulos_del_proyecto[it.modulo_id].nombre, cambios=cambios_e,
                                   nota="Borrador redactado por la IA, sin cifras ni normas que no estén en tus datos. Un profesional debe revisarlo antes de usarlo en un pliego."))
            elif tipo == "aplicar_modelo_calculo":
                if modelo_nuevo is not None:
                    raise ErrorPropuesta(f"Operación {n}: solo un cambio de modelo de cálculo por propuesta.")
                clave = _texto(op.get("modelo"), "modelo", 80)
                try:
                    modelo_nuevo = costos_srv.resolver_modelo(db, clave)  # predefinido:<código> | perfil:<id> (los perfiles, filtrados por dueño)
                except LookupError:
                    raise ErrorPropuesta(f"Operación {n}: no existe el modelo «{clave}». Usa una «clave» de listar_modelos_de_calculo.") from None
                actual = costos_srv.modelo_del_proyecto(proyecto)
                sin_origen = lambda m: {k: v for k, v in m.a_dict().items() if k != "origen"}  # noqa: E731 — el mismo modelo, aunque uno anote de dónde viene y el otro no
                if sin_origen(modelo_nuevo) == sin_origen(actual):
                    raise ErrorPropuesta(f"Operación {n}: el proyecto ya usa ese modelo de cálculo.")
                limpias.append(dict(op=tipo, modelo=clave))
                ef = cambio_modelo = efecto_de_modelo(db, proyecto, modelo_nuevo)
                con_precio = ef["items_con_apu"] - ef["items_sin_calcular"]
                lineas.append(dict(op=tipo, texto=f"Modelo de cálculo: {modelo_nuevo.nombre}",
                                   cambios={"modelo": dict(antes=actual.nombre, despues=modelo_nuevo.nombre),
                                            "total del presupuesto": dict(antes=_coma(ef["total_antes"]), despues=_coma(ef["total_despues"]))},
                                   nota=(f"Cambia el precio de {con_precio} {'ítem' if con_precio == 1 else 'ítems'} con APU; los de precio directo no cambian."
                                         + (f" {ef['items_sin_calcular']} sin cantidad o con APU incompleto no entran en la cifra." if ef["items_sin_calcular"] else ""))))
            elif tipo == "aplicar_ajuste":
                if len(cambios) > 1:
                    raise ErrorPropuesta(f"Operación {n}: el ajuste del presupuesto va solo en su propuesta.")
                if proyecto.es_plantilla:
                    raise ErrorPropuesta(f"Operación {n}: el ajuste no está disponible en una plantilla.")
                try:
                    datos = AjusteIn(meta=op.get("meta") or {}, palancas=op.get("palancas") or {})
                    sim = ajuste_sim = ajuste_srv.simular(proyecto, datos)
                except ValueError as e:
                    raise ErrorPropuesta(f"Operación {n}: {str(e)[:300]}") from None
                if Decimal(sim.diferencia) == 0:
                    raise ErrorPropuesta(f"Operación {n}: con esa meta y esas palancas el total no cambia. Revisa las palancas con simular_ajuste.")
                limpias.append(dict(op=tipo, meta=datos.meta.model_dump(), palancas={k: v.model_dump() for k, v in datos.palancas.items()}))
                usadas = [f"{p.etiqueta}: {p.pct} %" for p in sim.palancas if p.pct is not None and Decimal(p.pct) != 0]
                lineas.append(dict(op=tipo, texto="Ajuste del presupuesto",
                                   cambios={"total del presupuesto": dict(antes=_coma(sim.total_antes), despues=_coma(sim.total_despues))},
                                   nota=" · ".join(usadas + [sim.meta.mensaje or ""] + list(sim.avisos[:3])).strip(" ·")[:600]))
            elif tipo == "crear_vinculo_bim":
                iid = _entero(op.get("item_id"), "item_id")
                it = db.get(Item, iid)
                if it is None or it.modulo_id not in modulos_del_proyecto:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} no existe en este proyecto.")
                mid = _entero(op.get("modelo_id"), "modelo_id")
                nombre_q = _texto(op.get("nombre"), "nombre", 120)
                conjunto = None if op.get("conjunto") in (None, "") else _texto(op.get("conjunto"), "conjunto", 120)
                nota_v = None if op.get("nota") in (None, "") else _texto(op.get("nota"), "nota", 300)
                try:
                    factor = bim_srv._decimal_factor(op.get("factor"))
                    filtro = bim_srv.normalizar_filtro(op.get("filtro") if isinstance(op.get("filtro"), dict) else {})
                    if bim_srv.filtro_vacio(filtro):
                        raise ErrorPropuesta(f"Operación {n}: el filtro necesita al menos un criterio (clases, tipos, niveles, materiales o global_ids); sin ninguno se vincularía todo el modelo.")
                    if factor > 1000:
                        raise ErrorPropuesta(f"Operación {n}: el factor máximo es 1000.")
                    prev = bim_srv.previsualizar(db, proyecto.id, mid, filtro, conjunto, nombre_q, factor, iid)
                except bim_srv.VinculoError as e:
                    raise ErrorPropuesta(f"Operación {n}: {e}") from None
                res = prev["resultado"]
                if res.elementos == 0:
                    raise ErrorPropuesta(f"Operación {n}: ese filtro no coincide con ningún elemento del modelo. Mira opciones_modelo_bim.")
                if res.cantidad is None:
                    raise ErrorPropuesta(f"Operación {n}: no se puede calcular esa cantidad para un ítem en {it.unidad}: {res.aviso or 'revisa el nombre de la cantidad y su unidad'}.")
                clave_v = (iid, mid, nombre_q, conjunto, repr(sorted(filtro.items())))
                ya = any(v.modelo_id == mid and v.nombre == nombre_q and v.conjunto == conjunto and v.filtro == filtro for v in db.scalars(select(VinculoBim).where(VinculoBim.item_id == iid)))
                if ya or clave_v in vinculos_bim:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya tiene ese mismo vínculo.")
                vinculos_bim.add(clave_v)
                limpias.append(dict(op=tipo, item_id=iid, modelo_id=mid, filtro=filtro, conjunto=conjunto, nombre=nombre_q, factor=str(factor), nota=nota_v))
                estado, _, pct = prev["comparacion"]
                etiqueta = {"coincide": "coincide con el B-1", "difiere_poco": "difiere poco del B-1", "difiere_mucho": "difiere MUCHO del B-1", "sin_b1": "no se puede comparar: el ítem no tiene cantidad en el B-1", "revisar": "hay que revisarla"}.get(estado, estado)
                lineas.append(dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion}"[:200], modulo=modulos_del_proyecto[it.modulo_id].nombre, unidad=it.unidad, cantidad=it.cantidad_texto or None,
                                   cambios={"cantidad según el modelo": dict(antes=None, despues=_coma(res.cantidad)),
                                            "criterio": dict(antes=None, despues=f"{nombre_q} × {_coma(factor)} · {res.elementos} elementos")},
                                   nota=f"El modelo {etiqueta}{'' if pct is None else f' ({pct:+}%)'}. La cantidad del presupuesto NO se cambia: solo se compara."))
            else:  # editar_item
                iid = _entero(op.get("item_id"), "item_id")
                it = db.get(Item, iid)
                if it is None or it.modulo_id not in modulos_del_proyecto:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} no existe en este proyecto.")
                if it.bloqueado:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} viene del Formulario B-1 y no se modifica.")
                if iid in editados:
                    raise ErrorPropuesta(f"Operación {n}: el ítem {iid} ya se edita en otra operación; júntalas.")
                editados.add(iid)
                cam: dict = {}
                if op.get("descripcion") is not None:
                    cam["descripcion"] = _texto(op["descripcion"], "descripcion", 1000)
                if op.get("unidad") is not None:
                    cam["unidad"] = _texto(op["unidad"], "unidad", 20)
                if "cantidad" in op and op["cantidad"] is not None:
                    cam["cantidad"] = _cantidad(op["cantidad"]) or ""
                if not cam:
                    raise ErrorPropuesta(f"Operación {n}: no indica nada que cambiar.")
                limpias.append(dict(op=tipo, item_id=iid, **cam))
                antes = dict(descripcion=it.descripcion, unidad=it.unidad, cantidad=it.cantidad_texto or None)
                lineas.append(dict(op=tipo, texto=f"Ítem {it.numero}: {it.descripcion}"[:200], cambios={k: dict(antes=antes[k], despues=v or None) for k, v in cam.items()}))
        except ErrorPropuesta as e:
            if str(e).startswith("Operación"):
                raise
            raise ErrorPropuesta(f"Operación {n}: {e}") from None
    cambio_total = Decimal(0)
    hay_cambio = False
    for it, apu_ln, filas in por_item.values():
        propias = {l.id for l in apu_ln.lineas}
        antes_p = _precio_en_proyecto(proyecto, apu_ln)
        despues_p = _precio_en_proyecto(proyecto, apu_ln, {k: v for k, v in lineas_editadas.items() if k in propias},
                                        {k: v for k, v in lineas_con_precio.items() if k in propias})
        cant_it = None if it.cantidad is None else Decimal(str(it.cantidad))
        for fila in filas:
            fila["precio_unitario"] = _dos_dec(despues_p)
            fila["total"] = None if (despues_p is None or cant_it is None) else _dos_dec(Decimal(str(despues_p)) * cant_it)
            fila["cambios"]["precio del ítem"] = dict(antes=_dos_dec(antes_p), despues=_dos_dec(despues_p))
        if antes_p is not None and despues_p is not None and cant_it is not None:
            cambio_total += (Decimal(str(despues_p)) - Decimal(str(antes_p))) * cant_it
            hay_cambio = True
    previa = dict(lineas=lineas, total_estimado=str(total.quantize(Decimal("0.01"))) if hay_total else None,
                  aviso="Suma solo lo que trae APU de tu biblioteca y cantidad, con el precio que la app calculará según el modelo de costos de este proyecto. Los ítems sin APU quedan pendientes de precio.")
    if hay_cambio:
        previa["cambio_total"] = str(cambio_total.quantize(Decimal("0.01")))
        previa["aviso"] = "El precio de cada ítem se calcula con el mismo cálculo de la app y el modelo de costos de este proyecto. «Cambio en el total» es la diferencia por las cantidades de los ítems que ya tienen cantidad."
    if cambio_modelo is not None:
        previa["cambio_total"] = str(cambio_modelo["cambio"])
        previa["aviso"] = "El precio de cada ítem con APU se recalcula con el mismo cálculo de la app. Los ítems con precio directo no cambian."
    if ajuste_sim is not None:
        previa["cambio_total"] = ajuste_sim.diferencia
        previa["aviso"] = "Es el cálculo de la pantalla de ajuste. Cambia precios o rendimientos de varios ítems; se puede deshacer."
    if (lineas_editadas or lineas_con_precio) and not (hay_total or hay_cambio):
        previa["aviso"] = "Algún ítem no tiene cantidad o le faltan precios en su APU: el efecto en el total no se puede calcular todavía."
    return limpias, previa


def proponer(db: Session, usuario_id: int, sesion_id: Optional[int], proyecto: Proyecto, agente: str, titulo: str, cambios) -> PropuestaIa:
    titulo = _texto(titulo, "titulo", 160)
    limpias, previa = validar(db, proyecto, cambios, agente)
    p = PropuestaIa(usuario_id=usuario_id, sesion_id=sesion_id, proyecto_id=proyecto.id, agente=agente, titulo=titulo, cambios=limpias, vista_previa=previa)
    db.add(p)
    db.commit()
    return p


# ---- Aplicar ---------------------------------------------------------------------------------------------

def _instantanea(it: Item) -> dict:
    return dict(descripcion=it.descripcion, unidad=it.unidad, cantidad_texto=it.cantidad_texto, modo_precio=it.modo_precio,
                precio_unitario=_num(it.precio_unitario), apu_id=it.apu_id)


def _foto_directo(it: Item) -> dict:
    return dict(precio_unitario=_num(it.precio_unitario), moneda_origen=it.moneda_origen, monto_origen=_num(it.monto_origen))


def _propuesta(db: Session, propuesta_id: int) -> PropuestaIa:
    p = db.get(PropuestaIa, propuesta_id)  # filtrado por dueño: la ajena «no existe»
    if p is None:
        raise ErrorPropuesta("No existe esa propuesta.", 404)
    return p


def aplicar(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    # Se «reclama» con un UPDATE condicional: un doble clic o dos pestañas no la aplican dos veces.
    reclamada = db.execute(update(PropuestaIa).where(PropuestaIa.id == p.id, PropuestaIa.estado == "pendiente").values(estado="aplicando")).rowcount
    db.commit()
    if reclamada != 1:
        db.refresh(p)
        raise ErrorPropuesta(f"Esta propuesta ya está «{p.estado}»: no se puede aplicar de nuevo.", 409)
    db.refresh(p)
    efectos: list[dict] = []
    try:
        proyecto = db.get(Proyecto, p.proyecto_id)
        if proyecto is None:
            raise ErrorPropuesta("El proyecto ya no existe.", 404)
        limpias, _ = validar(db, proyecto, p.cambios, p.agente)  # los datos pudieron cambiar desde que se propuso
        modulos: dict[str, int] = {}

        def mid(v) -> int:
            return v if isinstance(v, int) else modulos[v]

        for op in limpias:
            t = op["op"]
            if t == "crear_modulo":
                m = srv.crear_modulo(db, proyecto, op["nombre"], op.get("codigo"))
                modulos[op["ref"]] = m.id
                efectos.append(dict(t="modulo", id=m.id))
            elif t == "agregar_item":
                it = srv.crear_item(db, mid(op["modulo"]), op["descripcion"], op["unidad"], op["cantidad"])
                efectos.append(dict(t="item", id=it.id, despues=_instantanea(it)))
            elif t == "agregar_desde_biblioteca":
                for it in srv.agregar_desde_biblioteca(db, mid(op["modulo"]), [(op["apu_id"], op["cantidad"])]):
                    efectos.append(dict(t="item", id=it.id, despues=_instantanea(it)))
            elif t == "vincular_apu":
                it = db.get(Item, op["item_id"])
                modo_antes = proyecto.modo_recursos
                apu_srv.vincular_item(db, it, op["apu_id"], "biblioteca", recordar=False)  # la IA no «enseña» equivalencias: solo la persona
                db.refresh(it)
                proyecto.modo_recursos = modo_antes  # vincular un ítem no cambia el modo de recursos del proyecto
                db.commit()
                efectos.append(dict(t="vinculo", id=it.id, apu_id=it.apu_id, firma=_firma_apu(it.apu), modo_recursos=modo_antes, despues=_instantanea(it)))
            elif t == "editar_rendimiento":
                ln = db.get(ApuLinea, op["linea_id"])
                efecto = dict(t="linea", id=ln.id, antes=apu_srv.instantanea_linea(ln), despues=None)
                efectos.append(efecto)  # se anota ANTES de cambiar (ver fijar_precio_recurso)
                cambios_l = {"cantidad": op["cantidad"]}
                if op.get("calculo") is not None:
                    calc = motores.cantidad_para_linea(op["calculo"], ln.unidad, db.scalar(select(Item).where(Item.apu_id == ln.apu_id)))
                    cambios_l.update(origen_rendimiento=calc["origen"], formula=calc["formula"], estimacion=calc["estimacion"])
                apu_srv.editar_linea(db, ln.id, cambios_l)
                db.refresh(ln)
                efecto["despues"] = apu_srv.instantanea_linea(ln)
            elif t == "fijar_precio_recurso":
                rec = db.get(Recurso, op["recurso_id"])
                propias = [l for l in apu_srv._lineas_del_proyecto(db, proyecto.id) if apu_srv.clave_recurso(l.tipo, l.descripcion) == op["clave"]]
                efecto = dict(t="precio_recurso", clave=op["clave"], lineas=[dict(id=l.id, antes=apu_srv.instantanea_linea(l), despues=None) for l in propias])
                efectos.append(efecto)  # se anota ANTES de cambiar: si algo falla justo después, el fallo también se devuelve
                apu_srv.fijar_precio_recurso(db, proyecto, op["clave"], _coma(rec.precio_referencia))
                for x, l in zip(efecto["lineas"], propias):
                    db.refresh(l)
                    x["despues"] = apu_srv.instantanea_linea(l)
            elif t == "aplicar_modelo_calculo":
                efecto = dict(t="modelo", proyecto_id=proyecto.id, antes=copy.deepcopy(proyecto.modelo_costos), despues=None)
                efectos.append(efecto)  # se anota ANTES de cambiar
                problemas = costos_srv.asignar_modelo(db, proyecto, costos_srv.resolver_modelo(db, op["modelo"]).a_dict())
                if problemas:
                    raise ValueError(" | ".join(problemas))
                efecto["despues"] = copy.deepcopy(proyecto.modelo_costos)
            elif t == "aplicar_ajuste":
                lineas_antes = {l.id: apu_srv.instantanea_linea(l) for l in apu_srv._lineas_del_proyecto(db, proyecto.id)}
                items = db.scalars(select(Item).join(Modulo, Item.modulo_id == Modulo.id).where(Modulo.proyecto_id == proyecto.id, Item.apu_id.is_(None))).all()
                directos = {i.id: _foto_directo(i) for i in items}
                modelo_antes = copy.deepcopy(proyecto.modelo_costos)
                ajuste_srv.aplicar(db, proyecto, AjusteIn(meta=op["meta"], palancas=op["palancas"], copia_previa=False))  # «Deshacer» hace de copia
                for l in apu_srv._lineas_del_proyecto(db, proyecto.id):
                    despues = apu_srv.instantanea_linea(l)
                    if l.id in lineas_antes and despues != lineas_antes[l.id]:
                        efectos.append(dict(t="linea", id=l.id, antes=lineas_antes[l.id], despues=despues))
                for iid, antes in directos.items():
                    despues = _foto_directo(db.get(Item, iid))
                    if despues != antes:
                        efectos.append(dict(t="precio_directo", id=iid, antes=antes, despues=despues))
                if proyecto.modelo_costos != modelo_antes:
                    efectos.append(dict(t="modelo", proyecto_id=proyecto.id, antes=modelo_antes, despues=copy.deepcopy(proyecto.modelo_costos)))
            elif t == "crear_vinculo_bim":
                v = bim_srv.crear_vinculo(db, proyecto.id, dict(item_id=op["item_id"], modelo_id=op["modelo_id"], filtro=op["filtro"], conjunto=op["conjunto"],
                                                                nombre=op["nombre"], factor=op["factor"], nota=op["nota"]))
                efectos.append(dict(t="vinculo_bim", id=v.id, firma=_firma_vinculo(v)))
            elif t == "redactar_especificacion":
                it = db.get(Item, op["item_id"])
                it.especificacion = EspecificacionItem(titulo=op["titulo"], unidad_spec=it.unidad, archivo=MARCA_BORRADOR_IA, sin_materiales=False, caracteristicas=list(op["caracteristicas"]))
                db.commit()
                efectos.append(dict(t="especificacion", id=it.id, titulo=op["titulo"], caracteristicas=list(op["caracteristicas"])))
            else:
                it = db.get(Item, op["item_id"])
                antes = dict(descripcion=it.descripcion, unidad=it.unidad, cantidad=it.cantidad_texto)
                cam = {k: op[k] for k in ("descripcion", "unidad", "cantidad") if k in op}
                srv.editar_item(db, it.id, cam)
                db.refresh(it)
                efectos.append(dict(t="edicion", id=it.id, antes=antes, despues=_instantanea(it)))
    except Exception as e:  # noqa: BLE001 — se revierte lo hecho, sea cual sea el fallo
        db.rollback()
        _revertir(db, efectos, forzar=True)
        p = db.get(PropuestaIa, propuesta_id)
        p.estado, p.efectos, p.resultado = "pendiente", None, dict(error=str(e)[:300])
        db.commit()
        if isinstance(e, ErrorPropuesta):
            raise
        if isinstance(e, (ValueError, LookupError)):
            raise ErrorPropuesta(f"No se pudo aplicar: {e}. No se cambió nada.") from None
        raise
    p = db.get(PropuestaIa, propuesta_id)
    p.estado, p.efectos, p.resultado, p.resuelta_en = "aplicada", efectos, None, _ahora()
    db.commit()
    return p


# ---- Rechazar y deshacer ---------------------------------------------------------------------------------

def rechazar(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    if p.estado != "pendiente":
        raise ErrorPropuesta(f"Esta propuesta ya está «{p.estado}».", 409)
    p.estado, p.resuelta_en = "rechazada", _ahora()
    db.commit()
    return p


def _revertir(db: Session, efectos: list[dict], forzar: bool = False) -> dict:
    """Revierte en orden inverso. Sin `forzar`, lo que la persona tocó después NO se borra ni se pisa: se conserva y se avisa."""
    conservados: list[str] = []
    revertidos = 0
    for e in reversed(efectos or []):
        try:
            if e["t"] == "item":
                it = db.get(Item, e["id"])
                if it is None:
                    continue  # ya lo borró la persona
                if not forzar and _instantanea(it) != e["despues"]:
                    conservados.append(f"Ítem {it.numero} «{it.descripcion[:60]}»: lo modificaste después, se conserva.")
                    continue
                srv.borrar_item(db, it.id)
                revertidos += 1
            elif e["t"] == "edicion":
                it = db.get(Item, e["id"])
                if it is None:
                    continue
                if not forzar and _instantanea(it) != e["despues"]:
                    conservados.append(f"Ítem {it.numero}: lo modificaste después, se conserva tu versión.")
                    continue
                srv.editar_item(db, it.id, dict(descripcion=e["antes"]["descripcion"], unidad=e["antes"]["unidad"], cantidad=e["antes"]["cantidad"]))
                revertidos += 1
            elif e["t"] == "linea":
                ln = db.get(ApuLinea, e["id"])
                if ln is None:
                    continue
                clave = ("cantidad", "precio_unitario", "origen_rendimiento")
                if not forzar and e["despues"] is not None and any(apu_srv.instantanea_linea(ln)[k] != e["despues"][k] for k in clave):
                    conservados.append(f"Línea «{ln.descripcion[:60]}»: la modificaste después, se conserva tu versión.")
                    continue
                apu_srv.restaurar_linea(db, ln.id, e["antes"])
                revertidos += 1
            elif e["t"] == "precio_recurso":
                hechas = 0
                for x in e["lineas"]:
                    ln = db.get(ApuLinea, x["id"])
                    if ln is None:
                        continue
                    if not forzar and x["despues"] is not None and any(apu_srv.instantanea_linea(ln)[k] != x["despues"][k] for k in ("cantidad", "precio_unitario", "origen_rendimiento")):
                        conservados.append(f"Línea «{ln.descripcion[:60]}»: la modificaste después, se conserva tu versión.")
                        continue
                    apu_srv.restaurar_linea(db, ln.id, x["antes"])
                    hechas += 1
                revertidos += 1 if hechas else 0
            elif e["t"] == "precio_directo":
                it = db.get(Item, e["id"])
                if it is None:
                    continue
                if not forzar and _foto_directo(it) != e["despues"]:
                    conservados.append(f"Ítem {it.numero}: cambiaste su precio después, se conserva.")
                    continue
                a = e["antes"]
                it.precio_unitario = None if a["precio_unitario"] is None else Decimal(a["precio_unitario"])
                it.moneda_origen, it.monto_origen = a["moneda_origen"], None if a["monto_origen"] is None else Decimal(a["monto_origen"])
                db.commit()
                revertidos += 1
            elif e["t"] == "modelo":
                proyecto = db.get(Proyecto, e["proyecto_id"])
                if proyecto is None:
                    continue
                if not forzar and e["despues"] is not None and proyecto.modelo_costos != e["despues"]:
                    conservados.append("Modelo de cálculo: lo cambiaste después, se conserva tu versión.")
                    continue
                costos_srv.restaurar_modelo(db, proyecto, e["antes"])
                revertidos += 1
            elif e["t"] == "vinculo_bim":
                v = db.get(VinculoBim, e["id"])
                if v is None:
                    continue
                if not forzar and _firma_vinculo(v) != e["firma"]:
                    conservados.append("Un vínculo con el modelo BIM: lo editaste después, se conserva.")
                    continue
                bim_srv.borrar_vinculo(db, v.proyecto_id, v.id)
                revertidos += 1
            elif e["t"] == "especificacion":
                it = db.get(Item, e["id"])
                esp = it.especificacion if it is not None else None
                if esp is None:
                    continue
                if not forzar and (esp.archivo != MARCA_BORRADOR_IA or esp.titulo != e["titulo"] or list(esp.caracteristicas or []) != e["caracteristicas"]):
                    conservados.append(f"Ítem {it.numero}: editaste su especificación después, se conserva.")
                    continue
                it.especificacion = None
                db.commit()
                revertidos += 1
            elif e["t"] == "vinculo":
                it = db.get(Item, e["id"])
                if it is None:
                    continue
                if not forzar and (it.apu_id != e["apu_id"] or it.modo_precio != "apu" or _firma_apu(it.apu) != e["firma"]):
                    conservados.append(f"Ítem {it.numero} «{it.descripcion[:60]}»: trabajaste su APU después, se conserva.")
                    continue
                proyecto = db.get(Proyecto, it.modulo.proyecto_id)
                srv._quitar_apu(db, it)
                it.modo_precio, it.precio_unitario, it.vinculo_confianza, it.vinculo_confirmado = "pendiente", None, None, False
                for a in [a for a in proyecto.alertas if a.origen == "apu" and a.item_numero == it.numero]:
                    proyecto.alertas.remove(a)
                proyecto.modo_recursos = e.get("modo_recursos") or proyecto.modo_recursos
                db.commit()
                revertidos += 1
            elif e["t"] == "modulo":
                m = db.get(Modulo, e["id"])
                if m is None:
                    continue
                if m.items:
                    conservados.append(f"Módulo «{m.nombre}»: tiene ítems que no son de esta propuesta, se conserva.")
                    continue
                srv.borrar_modulo(db, m.id)
                revertidos += 1
        except (ValueError, LookupError) as ex:
            db.rollback()
            conservados.append(f"No se pudo revertir uno de los cambios: {ex}")
    return dict(revertidos=revertidos, conservados=conservados)


def deshacer(db: Session, propuesta_id: int) -> PropuestaIa:
    p = _propuesta(db, propuesta_id)
    if p.estado != "aplicada":
        raise ErrorPropuesta("Solo se puede deshacer una propuesta aplicada.", 409)
    reclamada = db.execute(update(PropuestaIa).where(PropuestaIa.id == p.id, PropuestaIa.estado == "aplicada").values(estado="deshaciendo")).rowcount
    db.commit()
    if reclamada != 1:
        raise ErrorPropuesta("Esta propuesta ya se está deshaciendo.", 409)
    res = _revertir(db, list(db.get(PropuestaIa, propuesta_id).efectos or []))
    p = db.get(PropuestaIa, propuesta_id)
    p.estado, p.resultado, p.resuelta_en = "deshecha", res, _ahora()
    db.commit()
    return p
