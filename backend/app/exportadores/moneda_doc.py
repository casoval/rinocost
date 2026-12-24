"""Presentar un presupuesto en otra moneda (Excel y PDF: B-1, B-2, análisis de precios, recursos).

Convertir solo el total o dividir cada cifra por el cambio haría que el documento NO sume: el evaluador sumaría las líneas y le saldría otro
número. Por eso aquí se hace como lo haría un presupuestista a mano:

  1. Se convierte el precio de CADA recurso (línea de APU) a la moneda nueva, a 4 decimales.
  2. Con esos precios se vuelve a calcular cada análisis con el MISMO motor de la app (subtotales, cargas sociales, utilidad, IVA…).
     El precio unitario del ítem es el que sale de ahí, así el B-1 y el B-2 coinciden exactamente.
  3. Los ítems con precio directo (sin análisis) se convierten y se redondean a los decimales de la moneda.
  4. Total del ítem = cantidad × precio unitario; total del módulo = suma de sus ítems; total del proyecto = suma de los módulos.

Consecuencia (y se dice en el documento): el total puede diferir en centavos de «total en bolivianos ÷ cambio». Es lo correcto: el documento
es coherente consigo mismo. Nada se guarda: esto trabaja sobre una copia.
"""
from copy import deepcopy
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from ..costos import ModeloCostos, calcular, costos_item, obtener_predefinido
from ..matching import LineaApuNueva, costo_unitario, costos_directos
from ..monedas import catalogo, conversion

D = Decimal
_CUATRO = D("0.0001")


def _q(valor: Decimal, decimales: int) -> Decimal:
    return conversion.redondear(valor, decimales)


def _txt(valor: Decimal, decimales: Optional[int] = None) -> str:
    return f"{valor:.{decimales}f}" if decimales is not None else format(valor.normalize(), "f")


def _dos(valor: Optional[Decimal], decimales: int) -> Optional[str]:
    return None if valor is None else _txt(valor, decimales)


def _modelo(p: dict) -> ModeloCostos:
    return ModeloCostos.desde_dict(p.get("modelo_costos") or obtener_predefinido("costo_directo").a_dict())


def _lineas_nuevas(apu: dict) -> list[LineaApuNueva]:
    return [LineaApuNueva(l["tipo"], l["descripcion"], l["unidad"], None if l.get("cantidad") is None else D(l["cantidad"]),
                          None if l.get("precio_unitario") is None else D(l["precio_unitario"]), l.get("origen_dato", "manual"),
                          l.get("origen_rendimiento", "manual"), bool(l.get("requerido_por_pliego")), l.get("estado", "completo")) for l in apu["lineas"]]


def convertir_item(it: dict, modelo: ModeloCostos, tc: D, decimales: int) -> None:
    """Pone el ítem (un diccionario de `ItemOut`) en la otra moneda, en el lugar. Vuelve a calcular su análisis de precios."""
    apu = it.get("apu")
    precio: Optional[D] = None
    res = None
    if apu and apu.get("lineas"):
        for l in apu["lineas"]:
            if l.get("precio_unitario") is not None:
                l["precio_unitario"] = _txt(conversion.bob_a_moneda(l["precio_unitario"], tc, 4))
            if l.get("precio_base") is not None:
                l["precio_base"] = _txt(conversion.bob_a_moneda(l["precio_base"], tc, 4))
        lineas = _lineas_nuevas(apu)
        directos = costos_directos(lineas, modelo.decimales_lineas)
        res = None if directos is None else calcular(modelo, directos["material"], directos["mano_obra"], directos["equipo"])
        costo = costo_unitario(lineas)[0]
        apu["costo"] = None if costo is None else _txt(costo, 2)
        apu["precio"] = None if res is None else _txt(res.precio, 2)
        apu["desglose"] = None if res is None else [
            {"codigo": l.codigo, "etiqueta": l.etiqueta, "porcentaje": None if l.porcentaje is None else _txt(l.porcentaje), "valor": _txt(l.valor, 2)}
            for l in res.lineas]
        if it.get("modo_precio") == "apu":
            precio = None if res is None else res.precio  # ya viene con los decimales del modelo (los mismos que usa el B-2)
    if precio is None and it.get("modo_precio") != "apu" and it.get("precio_unitario") is not None:
        precio = conversion.bob_a_moneda(it["precio_unitario"], tc, decimales)  # precio escrito directo en el ítem
    it["precio_unitario"] = None if precio is None else format(precio, "f")  # ya viene redondeado (decimales del modelo o de la moneda)
    cant = it.get("cantidad")
    it["total"] = None if (precio is None or cant is None) else format(_q(D(cant) * precio, decimales), "f")
    # Las columnas de costos pasan a la otra moneda con el MISMO cálculo (si no, el documento mostraría bolivianos con el símbolo de otra moneda)
    it["costos_unitarios"], it["costos_parciales"] = costos_item.costos_de_item(None if cant is None else D(cant), res, it.get("modo_precio") or "apu", decimales)


def info_moneda(codigo: str, tc: D, fuente: Optional[str] = None, fecha: Optional[str] = None) -> dict:
    m = catalogo.obtener(codigo)
    return {"codigo": m.codigo, "nombre": m.nombre, "simbolo": m.simbolo, "letras": m.letras, "decimales": m.decimales,
            "tc": _txt(tc), "fuente": fuente, "fecha": fecha}


def _es_monto(col: dict) -> bool:
    return col["tipo"] == "moneda" or (col["tipo"] == "formula" and col.get("config", {}).get("formato") == "moneda")


def _convertir_columnas(p: dict, tc: D) -> None:
    """Columnas propias de dinero: sus valores, resultados y los límites de sus reglas de color pasan a la otra moneda."""
    def conv(v):  # solo textos numéricos: un error o un texto calculado se deja como está
        return _txt(conversion.bob_a_moneda(v, tc, 4)) if isinstance(v, str) and v else v

    montos = [c for c in p.get("columnas", []) if _es_monto(c)]
    for c in montos:
        for regla in c.get("config", {}).get("reglas", []):
            if regla["op"] in ("igual", "mayor", "menor", "entre"):
                for k in ("valor", "valor2"):
                    if k in regla:
                        try:
                            regla[k] = conv(regla[k])
                        except (ArithmeticError, ValueError):  # comparación con un texto
                            pass
    for donde in (p, *p["modulos"]):  # los totales de columna de dinero también (un conteo no es dinero)
        totales = donde.get("totales_extras") or {}
        for c in montos:
            if c.get("config", {}).get("total") != "contar" and c["clave"] in totales:
                totales[c["clave"]] = conv(totales[c["clave"]])
    for mod in p["modulos"]:
        for it in mod["items"]:
            for c in montos:
                campo = "calculados" if c["tipo"] == "formula" else "extras"
                if (it.get(campo) or {}).get(c["clave"]) is not None:
                    it[campo][c["clave"]] = conv(it[campo][c["clave"]])


def convertir_proyecto(p: dict, codigo: str, tc, fuente: Optional[str] = None, fecha: Optional[str] = None) -> dict:
    """Copia del proyecto (dict de `ProyectoOut`) puesto en `codigo` al cambio `tc` (bolivianos por unidad). BOB: lo devuelve igual."""
    if codigo == catalogo.BASE:
        return p
    tc = conversion.validar_tc(tc)
    m = catalogo.obtener(codigo)
    out = deepcopy(p)
    modelo = _modelo(out)
    total = D(0)
    hay_total = False
    costos_proyecto: dict = {}
    for mod in out["modulos"]:
        sub = D(0)
        costos_mod: dict = {}
        for it in mod["items"]:
            convertir_item(it, modelo, tc, m.decimales)
            costos_item.sumar(costos_mod, it.get("costos_parciales"))
            if it.get("total") is not None:
                sub += D(it["total"])
                hay_total = True
        mod["total"] = _txt(sub, m.decimales)
        mod["totales_costos"] = {k: _txt(v, m.decimales) for k, v in costos_mod.items()}
        for k, v in costos_mod.items():
            costos_proyecto[k] = costos_proyecto.get(k, D(0)) + v
        total += sub
    out["total"] = _txt(total, m.decimales) if hay_total or out["modulos"] else None
    out["totales_costos"] = {k: _txt(v, m.decimales) for k, v in costos_proyecto.items()}
    rc = out.get("resumen_confianza")
    if rc and rc.get("montos"):  # monto de los ítems por color del semáforo: solo se muestra, se convierte tal cual
        rc["montos"] = {k: _txt(conversion.bob_a_moneda(v, tc, m.decimales), m.decimales) for k, v in rc["montos"].items()}
    _convertir_columnas(out, tc)
    out["moneda_doc"] = info_moneda(codigo, tc, fuente, fecha)
    return out


def convertir_item_solo(proyecto: dict, item: dict, codigo: str, tc, fuente: Optional[str] = None, fecha: Optional[str] = None) -> tuple[dict, dict]:
    """Lo mismo para el B-2 de un solo ítem (`datos_b2_item` entrega el proyecto reducido y el ítem)."""
    if codigo == catalogo.BASE:
        return proyecto, item
    tc = conversion.validar_tc(tc)
    p, it = deepcopy(proyecto), deepcopy(item)
    convertir_item(it, _modelo(p), tc, catalogo.obtener(codigo).decimales)
    p["moneda_doc"] = info_moneda(codigo, tc, fuente, fecha)
    return p, it


def agregar_secundaria(p: dict, codigo: str, tc, fuente: Optional[str] = None, fecha: Optional[str] = None, total_bob=None) -> dict:
    """Pone en `p` la segunda moneda que eligió la persona: SOLO el total como equivalente informativo (las cifras del documento no cambian).
    `total_bob` es el total del proyecto en bolivianos, antes de convertirlo a la moneda principal del documento."""
    tc = conversion.validar_tc(tc)
    info = info_moneda(codigo, tc, fuente, fecha)
    info["total"] = None
    if total_bob not in (None, ""):
        info["total"] = _txt(conversion.bob_a_moneda(total_bob, tc, info["decimales"]), info["decimales"])
    p["moneda_secundaria"] = info
    return p


def _formato(valor: str, decimales: int) -> str:
    """«6667.5» -> «6.667,50» (como se escribe en Bolivia)."""
    return f"{Decimal(valor):,.{decimales}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _origen(m: dict) -> str:
    return f" ({m['fuente']}{', ' + '/'.join(reversed(m['fecha'].split('-'))) if m.get('fecha') else ''})" if m.get("fuente") else ""


def nota_secundaria(p: dict) -> Optional[str]:
    """«Equivalente en …»: el total en la segunda moneda que eligió la persona, claramente marcado como informativo."""
    s = p.get("moneda_secundaria")
    if not s or s.get("total") is None:
        return None
    base = f"Equivalente en {s['letras'].lower()}: {s['simbolo']} {_formato(s['total'], s['decimales'])}"
    if s["codigo"] == catalogo.BASE:
        return f"{base}. Solo informativo: las cifras del documento están expresadas en {nombre_moneda(p)}."
    return (f"{base}, al tipo de cambio de Bs {Decimal(s['tc']):.4f} por {s['simbolo']}{_origen(s)} (total dividido por el cambio, sin recalcular los precios). "
            f"Solo informativo: las cifras del documento están expresadas en {nombre_moneda(p)}.")


def nota_cambio(p: dict) -> Optional[str]:
    """La frase que va al pie del documento cuando está en otra moneda y/o muestra una segunda moneda."""
    partes: list[str] = []
    m = p.get("moneda_doc")
    if m:
        partes.append(f"Importes expresados en {m['letras'].lower()}, al tipo de cambio de Bs {Decimal(m['tc']):.4f} por {m['simbolo']}{_origen(m)}. "
                      f"El precio de cada recurso se convirtió desde bolivianos y los análisis, ítems y totales se recalcularon con esos precios, "
                      f"por lo que pueden diferir en centavos de dividir el total en bolivianos por el cambio.")
    sec = nota_secundaria(p)
    if sec:
        partes.append(sec)
    return " ".join(partes) or None


def nombre_moneda(p: dict) -> str:
    """«bolivianos» o «dólares americanos»… (en minúsculas, para «(En …)»)."""
    m = p.get("moneda_doc")
    return m["letras"].lower() if m else "bolivianos"


def codigo_moneda(p: dict) -> str:
    return p["moneda_doc"]["codigo"] if p.get("moneda_doc") else catalogo.BASE


def simbolo_moneda(p: dict) -> str:
    return p["moneda_doc"]["simbolo"] if p.get("moneda_doc") else "Bs"
