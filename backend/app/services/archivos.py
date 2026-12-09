"""Archivos locales: .rino (proyecto completo) y .DDP de PRESCOM (solo el presupuesto)."""
import gzip, io, json
from decimal import Decimal

from sqlalchemy import Numeric

from ..costos import ModeloCostos, validar_modelo
from ..costos.modelo import Paso, Seccion
from ..db.models import (Apu, ApuLinea, DatoTecnicoItem, EspecificacionItem, Item, Modulo, Proyecto,
                         RequisitoRecurso)
from ..importers.b1_parser import normalizar_unidad
from ..prescom import escribir_ddp, leer_ddp
from . import costos as costos_srv
from .apu import recalcular_item

# ---- .rino -----------------------------------------------------------------
FUERA = {"id", "proyecto_id", "modulo_id", "item_id", "apu_id", "biblioteca_id", "origen_apu_id",
         "recurso_id", "grupo_id", "region_id", "creado_en"}


def _fila(o):
    d = {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name not in FUERA}
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in d.items()}


def _nuevo(cls, d, **extra):
    cols = cls.__table__.columns
    v = {k: Decimal(str(x)) if x is not None and isinstance(cols[k].type, Numeric) else x
         for k, x in d.items() if k in cols and k not in FUERA}
    return cls(**v, **extra)


def guardar_rino(p: Proyecto) -> bytes:
    modulos = [{**_fila(m), "items": [{
        **_fila(i), "apu": i.apu_id,
        "especificacion": _fila(i.especificacion) if i.especificacion else None,
        "requisitos": [_fila(r) for r in i.requisitos],
        "datos_tecnicos": [_fila(x) for x in i.datos_tecnicos]} for i in m.items]} for m in p.modulos]
    apus = [{**_fila(a), "ref": a.id, "lineas": [_fila(l) for l in a.lineas]} for a in p.apus]
    doc = {"formato": "rinocost", "version": 1, "proyecto": _fila(p), "apus": apus, "modulos": modulos}
    return gzip.compress(json.dumps(doc, ensure_ascii=False).encode())


def abrir_rino(db, contenido: bytes) -> Proyecto:
    with gzip.GzipFile(fileobj=io.BytesIO(contenido)) as g:
        crudo = g.read(100 * 1024 * 1024)
    doc = json.loads(crudo)
    if doc.get("formato") != "rinocost" or doc.get("version") != 1:
        raise ValueError("No es un archivo .rino compatible.")
    p = _nuevo(Proyecto, doc["proyecto"])
    db.add(p)
    apus = {}
    for a in doc["apus"]:
        apu = apus[a["ref"]] = _nuevo(Apu, a)
        apu.lineas = [_nuevo(ApuLinea, l) for l in a["lineas"]]
        p.apus.append(apu)
    for m in doc["modulos"]:
        mod = _nuevo(Modulo, m)
        p.modulos.append(mod)
        for i in m["items"]:
            item = _nuevo(Item, i)
            item.apu = apus.get(i["apu"])
            if i["especificacion"]:
                item.especificacion = _nuevo(EspecificacionItem, i["especificacion"])
            item.requisitos = [_nuevo(RequisitoRecurso, r) for r in i["requisitos"]]
            item.datos_tecnicos = [_nuevo(DatoTecnicoItem, x) for x in i["datos_tecnicos"]]
            mod.items.append(item)
    db.commit()
    return p


# ---- PRESCOM -----------------------------------------------------------------
def modelo_prescom(pc: dict) -> ModeloCostos:
    D = lambda k: Decimal(str(pc[k]))
    mo, base = ["mano_obra.directo"], ["materiales", "mano_obra", "equipo"]
    todo = base + ["imprevistos_s", "gastos_generales", "utilidad"]
    P = lambda cod, txt, k, b: Paso(cod, txt + " = {pct}%", D(k), b)
    S = lambda cod, txt, tipo, pasos: Seccion(cod, txt, tipo, etiqueta_total="TOTAL " + txt, pasos=pasos)
    m = ModeloCostos("prescom", "PRESCOM (importado)", "Fórmula y porcentajes del archivo de PRESCOM.", [
        S("materiales", "MATERIALES", "material", []),
        S("mano_obra", "MANO DE OBRA", "mano_obra", [P("mo_ind", "MANO DE OBRA INDIRECTA", "mo_indirecta", mo),
                                                    P("cargas_sociales", "BENEFICIOS SOCIALES", "beneficios", mo)]),
        S("equipo", "EQUIPO Y HERRAMIENTAS", "equipo", [P("herramientas", "HERRAMIENTAS", "herramientas", mo)]),
        S("imprevistos_s", "IMPREVISTOS", None, [P("imprevistos", "IMPREVISTOS", "imprevistos", base)]),
        S("gastos_generales", "GASTOS GENERALES", None, [P("gg", "GASTOS GENERALES", "gastos_generales", base)]),
        S("utilidad", "UTILIDAD", None, [P("util", "UTILIDAD", "utilidad", base)]),
        S("impuestos", "IMPUESTOS", None, [P("iva", "IVA", "iva", todo), P("it", "IT", "it", todo)]),
    ], 2)
    problemas = validar_modelo(m)
    if problemas:
        raise ValueError(" | ".join(problemas))
    return m


def porcentajes_prescom(m: ModeloCostos) -> dict:
    pasos = {p.codigo: (float(p.porcentaje) if p.activo else 0.0) for s in m.secciones for p in s.pasos}
    v = lambda c: pasos.get(c, 0.0)
    pc = {"mo_indirecta": v("mo_ind"), "beneficios": v("cargas_sociales"), "herramientas": v("herramientas"),
          "imprevistos": v("imprevistos"), "gastos_generales": v("gg"), "utilidad": v("util"),
          "iva": v("iva"), "it": v("it")}
    if m.codigo == "bolivia_b2":  # misma cuenta, expresada con las bases fijas de PRESCOM
        c, iva = v("cargas_sociales") / 100, v("iva_mo") / 100
        pc["mo_indirecta"] = v("iva_mo") * (1 + c)
        pc["herramientas"] = v("herramientas") * (1 + c) * (1 + iva)
        pc["utilidad"] = v("util") * (1 + v("gg") / 100)
    elif m.codigo not in ("prescom", "costo_directo"):
        raise ValueError(f"El modelo de cálculo «{m.nombre}» aún no se puede exportar a PRESCOM.")
    return pc


def importar_ddp(db, contenido: bytes) -> Proyecto:
    d = leer_ddp(contenido)
    insumos = {x["id"]: x for x in d["insumos"]}
    p = Proyecto(nombre=d["proyecto"][:200] or "Proyecto PRESCOM",
                 modelo_costos=modelo_prescom(d["porcentajes"]).a_dict())
    db.add(p)
    numero = 0
    for orden, nombre in enumerate(d["modulos"], 1):
        mod = Modulo(codigo=f"M{orden:02d}", orden=orden,
                     nombre=nombre.removeprefix(f"M{orden:02d}:").strip()[:200])
        p.modulos.append(mod)
        for it in (x for x in d["items"] if x["modulo"] == nombre):
            numero += 1
            u = normalizar_unidad(it["unidad"])
            apu = Apu(nombre=it["descripcion"][:300], unidad=it["unidad"], unidad_normalizada=u)
            apu.lineas = [ApuLinea(tipo=x["tipo"], descripcion=x["nombre"], unidad=x["unidad"],
                                   cantidad=Decimal(str(a["rendimiento"])),
                                   precio_unitario=Decimal(str(x["precio"])),
                                   origen_dato="manual", origen_rendimiento="manual")
                          for a in it["apu"] for x in [insumos[a["insumo_id"]]]]
            p.apus.append(apu)
            item = Item(numero=numero, orden=numero, descripcion=it["descripcion"],
                        descripcion_original=it["descripcion"], unidad=it["unidad"], unidad_normalizada=u,
                        cantidad=Decimal(str(it["cantidad"])), cantidad_texto=f"{it['cantidad']:g}",
                        bloqueado=False, origen="manual", apu=apu)
            mod.items.append(item)
            recalcular_item(item)
    db.commit()
    return p


def exportar_ddp(p: Proyecto) -> tuple[bytes, list[str]]:
    insumos, items, claves = [], [], {}
    sin_apu = incompletas = largas = 0
    for m in p.modulos:
        for it in m.items:
            lineas = []
            for l in (it.apu.lineas if it.apu else []):
                incompletas += l.cantidad is None or l.precio_unitario is None
                k = (l.tipo, l.descripcion, l.unidad, float(l.precio_unitario or 0))
                if k not in claves:
                    claves[k] = len(insumos) + 1
                    insumos.append({"id": claves[k], "tipo": k[0], "nombre": k[1], "unidad": k[2], "precio": k[3]})
                lineas.append({"insumo_id": claves[k], "rendimiento": float(l.cantidad or 0)})
            sin_apu += not lineas
            largas += len(it.descripcion) > 70
            items.append({"modulo": f"{m.codigo}: {m.nombre}", "grupo": "", "descripcion": it.descripcion,
                          "unidad": it.unidad, "cantidad": float(it.cantidad or 0), "apu": lineas})
    if not items:
        raise ValueError("El proyecto no tiene ítems.")
    salida = io.BytesIO()
    escribir_ddp({"proyecto": p.nombre, "porcentajes": porcentajes_prescom(costos_srv.modelo_del_proyecto(p)),
                  "modulos": [f"{m.codigo}: {m.nombre}" for m in p.modulos], "insumos": insumos,
                  "items": items}, salida, nombre="PRESUPUESTO")
    avisos = [f"{n} {t}" for n, t in ((sin_apu, "ítems sin análisis salen con precio 0"),
              (incompletas, "recursos sin cantidad o precio salen en 0"),
              (largas, "descripciones se cortaron a 70 letras")) if n]
    return salida.getvalue(), avisos
