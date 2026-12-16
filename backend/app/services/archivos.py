"""Archivos locales: .rino (proyecto completo) y .DDP de PRESCOM (solo el presupuesto)."""
import gzip, io, json
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy import Numeric

from ..costos import ModeloCostos, obtener_predefinido, prescom_con_porcentajes, validar_modelo
from ..costos.modelo import MAX_TEXTO
from ..db.models import (AlertaImportacion, Apu, ApuLinea, DatoTecnicoItem, EspecificacionItem, Item, Modulo,
                         Proyecto, RequisitoRecurso)
from ..importers.b1_parser import normalizar_unidad
from ..prescom import escribir_ddp, leer_ddp
from ..prescom.formula import a_modelo, adaptar, emparejar, es_estandar
from .proyectos import total_item
from . import columnas as columnas_srv
from . import costos as costos_srv
from .apu import recalcular_item

# ---- .rino -----------------------------------------------------------------
FUERA = {"id", "proyecto_id", "modulo_id", "item_id", "apu_id", "biblioteca_id", "origen_apu_id",
         "recurso_id", "grupo_id", "region_id", "creado_en",
         "usuario_id"}  # el dueño es de quien abre el archivo, no de quien lo guardó (y el .rino no debe revelar ids de cuentas)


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
    doc = {"formato": "rinocost", "version": 1, "proyecto": _fila(p), "apus": apus, "modulos": modulos,
           "columnas": [_fila(c) for c in p.columnas]}
    return gzip.compress(json.dumps(doc, ensure_ascii=False).encode())


def _abrir_rino(db, contenido: bytes) -> Proyecto:
    with gzip.GzipFile(fileobj=io.BytesIO(contenido)) as g:
        crudo = g.read(100 * 1024 * 1024)
    doc = json.loads(crudo)
    if doc.get("formato") != "rinocost" or doc.get("version") != 1:
        raise ValueError("No es un archivo .rino compatible.")
    p = _nuevo(Proyecto, doc["proyecto"])
    db.add(p)
    columnas_srv.restaurar(p, doc.get("columnas", []))  # los .rino de antes no las traen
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


def _origen_local(db, p: Proyecto) -> dict:
    """Deja el origen del modelo del proyecto abierto en algo que valga en ESTA instalación y devuelve qué se encontró.
    Un `perfil:<id>` de otra instalación puede ser otro perfil aquí: se marca «externo» para que nunca se actualice por error."""
    if not p.modelo_costos:
        return {"tipo": "ninguno", "cambios": []}
    definicion = dict(p.modelo_costos)
    try:
        info, candidato = costos_srv.reconocer_modelo(db, definicion)
        origen = ModeloCostos.desde_dict(definicion).origen
    except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
        return {"tipo": "ninguno", "cambios": []}   # un modelo raro no impide abrir el proyecto
    if origen is not None:   # el archivo ya sabía de dónde venía: se conservan sus valores de partida
        if not origen["clave"].startswith("predefinido:"):
            origen = {**origen, "clave": "externo"}
        definicion["origen"] = origen
    elif candidato is not None:   # un .rino de antes: se averigua comparando con tus modelos
        definicion["origen"] = candidato.origen
    else:
        definicion.pop("origen", None)
    p.modelo_costos = definicion
    return info


def abrir_rino_con_informe(db, contenido: bytes) -> tuple[Proyecto, dict]:
    p = _abrir_rino(db, contenido)
    info = _origen_local(db, p)
    nombre = (p.modelo_costos or {}).get("nombre", "")
    if info["tipo"] == "nuevo":
        parte = (p.modelo_costos or {}).get("origen")
        quien = (f"parte de «{parte['nombre']}», pero se le cambió la estructura de cálculo, y ese modelo" if parte
                 else f"usa un modelo de cálculo («{nombre}») que")
        info["mensaje"] = (f"El proyecto {quien} no está entre tus modelos. Si lo vas a reutilizar, guárdalo como perfil "
                           "desde la pestaña Cálculo del proyecto.")
    elif info["tipo"] == "parecido":
        n = len(info["cambios"])
        info["mensaje"] = f"El modelo de cálculo del proyecto parte de «{info['nombre']}» con {n} {'cambio' if n == 1 else 'cambios'}."
    db.commit()
    return p, info


def abrir_rino(db, contenido: bytes) -> Proyecto:
    return abrir_rino_con_informe(db, contenido)[0]


# ---- PRESCOM -----------------------------------------------------------------
def modelo_prescom(pc: dict) -> ModeloCostos:
    return prescom_con_porcentajes(pc)


_CLAVES_PRESCOM = ("mo_indirecta", "beneficios", "herramientas", "imprevistos", "gastos_generales", "utilidad", "iva", "it")


def porcentajes_prescom(m: ModeloCostos) -> dict:
    """Los 8 porcentajes de PRESCOM de un modelo, según su ESTRUCTURA (no su nombre): sirve la fórmula estándar de PRESCOM, el
    Formulario B-2 y el solo costo directo, tengan el nombre o el perfil que tengan."""
    pasos = {p.codigo: (float(p.porcentaje) if p.activo else 0.0) for s in m.secciones for p in s.pasos}
    if not pasos:      # solo costo directo
        return {k: 0.0 for k in _CLAVES_PRESCOM}
    mapa = emparejar(m, prescom_con_porcentajes({k: 0 for k in _CLAVES_PRESCOM}))
    if mapa is not None:
        v = lambda c: pasos[mapa[c]]
        return {"mo_indirecta": v("mo_ind"), "beneficios": v("cargas_sociales"), "herramientas": v("herramientas"),
                "imprevistos": v("imprevistos"), "gastos_generales": v("gg"), "utilidad": v("util"), "iva": v("iva"), "it": v("it")}
    mapa = emparejar(m, obtener_predefinido("bolivia_b2"))
    if mapa is not None:    # misma cuenta, expresada con las bases fijas de PRESCOM
        v = lambda c: pasos[mapa[c]]
        c, iva = v("cargas_sociales") / 100, v("iva_mo") / 100
        return {"mo_indirecta": v("iva_mo") * (1 + c), "beneficios": v("cargas_sociales"),
                "herramientas": v("herramientas") * (1 + c) * (1 + iva), "imprevistos": 0.0, "gastos_generales": v("gg"),
                "utilidad": v("util") * (1 + v("gg") / 100), "iva": 0.0, "it": v("it")}
    raise ValueError(f"El modelo de cálculo «{m.nombre}» aún no se puede exportar a PRESCOM.")


def _modelo_del_ddp(db, d: dict) -> tuple[ModeloCostos, str, str]:
    """El modelo de cálculo con el que se importa. Devuelve (modelo, tipo, nota):
    biblioteca = la fórmula del archivo ya está entre tus modelos (base o perfiles): se usa ese, con los porcentajes del archivo ·
    estandar = fórmula de fábrica de PRESCOM, que no está en tu biblioteca · archivo = otra fórmula que tampoco está ·
    respaldo = no se pudo leer o traducir la fórmula, se usa la estándar y cada precio se comprueba.
    Un modelo nuevo solo se crea cuando ninguno de los tuyos calcula igual; los porcentajes distintos no cuentan."""
    anotado = lambda m: m.con_origen("archivo:prescom", "Valores del archivo de PRESCOM")
    formula = d.get("formula")
    if formula:
        try:
            estandar = es_estandar(formula)
            propio = modelo_prescom(d["porcentajes"]) if estandar else a_modelo(formula)
        except ValueError as e:
            propio, motivo = None, f"no se pudo traducir la fórmula del archivo ({e})"
        if propio is not None:
            mejor = None
            for clave, cand, _ in costos_srv._candidatos(db):
                m = adaptar(propio, cand)
                if m is None:
                    continue
                valores = {p.codigo: p.porcentaje for s in cand.secciones for p in s.pasos}
                cambios = sum(1 for s in m.secciones for p in s.pasos if p.porcentaje != valores[p.codigo])
                if mejor is None or cambios < mejor[0]:
                    mejor = (cambios, clave, cand, m)
            if mejor is not None:
                cambios, clave, cand, m = mejor
                m.origen = ModeloCostos.desde_dict(cand.a_dict()).con_origen(clave, cand.nombre).origen
                return m, "biblioteca", (f"La fórmula del archivo es la de «{cand.nombre}», que ya está entre tus modelos: se usa ese "
                                         f"modelo con los porcentajes del archivo ({cambios} {'valor distinto' if cambios == 1 else 'valores distintos'}).")
            if estandar:
                return anotado(propio), "estandar", "Fórmula estándar de PRESCOM."
            return anotado(propio), "archivo", "El archivo trae una fórmula de cálculo que no está entre tus modelos; se creó un modelo con ella."
    else:
        motivo = f"no se pudo leer la fórmula del archivo ({d.get('formula_error') or 'sin CFG'})"
    return anotado(modelo_prescom(d["porcentajes"])), "respaldo", f"{motivo[0].upper()}{motivo[1:]}: se usó la estructura estándar de PRESCOM."


def _construir_ddp(db, d: dict, modelo: ModeloCostos, tipo: str, nota: str, dec_lineas: Optional[int]):
    """Arma el proyecto con el modelo y el redondeo de líneas dados, calcula todo con RinoCost y compara cada precio con el de
    PRESCOM. No confirma la transacción (quien llama decide si se queda con este intento)."""
    modelo = ModeloCostos.desde_dict(modelo.a_dict())
    modelo.decimales_lineas = dec_lineas
    if dec_lineas is not None:
        frase = f"El importe de cada línea del APU se redondea a {dec_lineas} decimales, como en el proyecto de PRESCOM."
        junto = (modelo.nota + " " if modelo.nota else "") + frase
        modelo.nota = junto if len(junto) <= MAX_TEXTO else frase     # el modelo B-2 trae una nota larga: se queda la del redondeo
    insumos = {x["id"]: x for x in d["insumos"]}
    p = Proyecto(nombre=d["proyecto"][:200] or "Proyecto PRESCOM", modelo_costos=modelo.a_dict())
    db.add(p)
    numero = 0
    items: list[tuple[Item, dict]] = []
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
            items.append((item, it))

    # Comprobación (solo verifica; NUNCA cambia lo calculado): el precio de RinoCost contra el que guarda PRESCOM, al centavo.
    # El precio vale siempre el de RinoCost, con su análisis de precios; PRESCOM sirve para detectar diferencias.
    difieren: list[tuple[int, Decimal, Optional[Decimal]]] = []
    total = total_exacto = total_prescom = Decimal(0)   # total como lo muestra la app (cada línea a centavos) y sin redondear líneas
    for item, it in items:
        pc = Decimal(str(round(it["precio_unitario"], 2)))
        rino = item.precio_unitario
        if rino is None and pc == 0:
            rino = Decimal(0)
        if rino is None or Decimal(rino) != pc:
            difieren.append((item.numero, pc, None if rino is None else Decimal(rino)))
        total += total_item(item) or Decimal(0)
        total_exacto += (item.cantidad * Decimal(item.precio_unitario)) if item.precio_unitario is not None else Decimal(0)
        total_prescom += (item.cantidad * pc).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return p, modelo, items, difieren, total, total_exacto, total_prescom


def importar_ddp_con_informe(db, contenido: bytes) -> tuple[Proyecto, dict]:
    """Importa un .DDP: el proyecto queda con la fórmula de PRESCOM y TODO lo calcula RinoCost (los precios de PRESCOM solo
    verifican). PRESCOM redondea el importe de cada línea del APU a los decimales del proyecto: se prueba con los del archivo y sin
    redondear, y se queda lo que más precios reproduce. Si aun así un ítem difiere, vale el precio de RinoCost y se avisa."""
    d = leer_ddp(contenido)
    modelo0, tipo, nota = _modelo_del_ddp(db, d)
    dec_archivo = (d.get("decimales") or {}).get("importe")
    candidatos = [dec_archivo, None] if dec_archivo is not None else [None]
    pruebas: list[tuple[int, int]] = []   # (ítems sin coincidir, posición del candidato)
    for pos, dec in enumerate(candidatos):
        p, modelo, items, difieren, total, total_exacto, total_prescom = _construir_ddp(db, d, modelo0, tipo, nota, dec)
        pruebas.append((len(difieren), pos))
        if not difieren:
            break
        db.rollback()   # este intento no reprodujo todos los precios: se descarta
    else:
        pos = min(pruebas)[1]   # ninguno los reprodujo todos: el que más aciertos tuvo (el del archivo si empatan)
        p, modelo, items, difieren, total, total_exacto, total_prescom = _construir_ddp(db, d, modelo0, tipo, nota, candidatos[pos])
    dec = modelo.decimales_lineas

    n, k = len(items), len(items) - len(difieren)
    cuenta = Decimal("0.01")
    informe = {"modelo": modelo.nombre, "tipo": tipo, "items": n, "verificados": k, "decimales_lineas": dec,
               "diferencias": [f[0] for f in difieren], "total": str(total.quantize(cuenta)),
               "total_sin_redondear": str(total_exacto.quantize(cuenta)), "total_prescom": str(total_prescom.quantize(cuenta)),
               "coincide": not difieren}
    redondeo = f" Importe de cada línea del APU redondeado a {dec} decimales." if dec is not None else ""
    resumen = (f"Importado de PRESCOM con «{modelo.nombre}». {nota}{redondeo} Precios calculados por RinoCost y comprobados ítem por ítem contra PRESCOM: "
               f"{k} de {n} coinciden. Total del presupuesto: {total:,.2f}"
               + (f" (cada línea redondeada a centavos; sumando las líneas sin redondear sería {total_exacto.quantize(cuenta):,.2f})." if total.quantize(cuenta) != total_exacto.quantize(cuenta) else "."))
    if tipo in ("estandar", "archivo"):
        resumen += (" Este cálculo no está entre tus modelos: si lo vas a usar en otros proyectos, guárdalo como perfil desde la "
                    "pestaña Cálculo y la próxima vez se reconocerá.")
        informe["nuevo_modelo"] = True
    p.alertas.append(AlertaImportacion(origen="prescom", nivel="info" if (not difieren and tipo != "respaldo") else "advertencia",
                                       codigo="prescom_comprobacion", mensaje=resumen))
    for num, pc, rino in difieren:
        if rino is None:
            texto = (f"Ítem {num}: RinoCost no pudo calcular el precio (el análisis de precios está incompleto) y PRESCOM tenía "
                     f"{pc:,.2f}. Queda sin precio hasta completarlo; no se usa el de PRESCOM.")
        else:
            texto = (f"Ítem {num}: RinoCost calcula {rino:,.2f} y PRESCOM tenía {pc:,.2f} (diferencia {rino - pc:+,.2f}). "
                     "Vale el cálculo de RinoCost; revisa si el APU, los precios o los porcentajes coinciden con los de PRESCOM.")
        p.alertas.append(AlertaImportacion(origen="prescom", nivel="advertencia", codigo="prescom_diferencia",
                                           item_numero=num, mensaje=texto))
    informe["mensaje"] = resumen + (
        f" {len(difieren)} {'ítem difiere' if len(difieren) == 1 else 'ítems difieren'} de PRESCOM: vale el cálculo de RinoCost; "
        f"revisa la pestaña Avisos. Con los precios de PRESCOM el total sería {total_prescom.quantize(cuenta):,.2f}." if difieren else "")
    db.commit()
    return p, informe


def importar_ddp(db, contenido: bytes) -> Proyecto:
    return importar_ddp_con_informe(db, contenido)[0]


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
