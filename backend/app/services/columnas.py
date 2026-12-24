"""Columnas propias del presupuesto: la persona agrega las que quiera (observaciones, proveedor, fecha de cotización, un cálculo
auxiliar…) como en una hoja de cálculo.

Reglas de diseño:
  * Son AUXILIARES: nunca entran en un precio, un total ni el Formulario B-1. Los campos del B-1 siguen bloqueados.
  * La definición vive en `ColumnaProyecto`; los valores en `Item.extras` = {clave: valor}. La `clave` no cambia aunque se renombre
    el título (así, más adelante, una fórmula no se rompe al renombrar).
  * Los valores se validan SIEMPRE en el servidor, y un cambio con un valor inválido no guarda nada (ni en el pegado de muchas celdas).
  * Los números se guardan como texto decimal ("12.5"), nunca como float: no hay errores de redondeo ni notación científica.
  * Una columna de tipo «formula» no guarda valores: se calcula (services/formulas.py) con `Decimal` cada vez que se arma el proyecto.
    Sus fórmulas citan las columnas por su NOMBRE (`[Costo real]`); al renombrar una columna se reescriben las fórmulas que la citan.
"""
from __future__ import annotations

import copy
import re
import secrets
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from ..db.models import ColumnaProyecto, Item, Proyecto
from ..importers.b1_parser import parse_cantidad
from . import monedas as monedas_srv
from . import formulas as fm
from . import vista_columnas as vista_srv

TIPOS = ("texto", "texto_largo", "numero", "moneda", "porcentaje", "fecha", "casilla", "lista", "formula", "enlace", "multiple")
NUMERICOS = ("numero", "moneda", "porcentaje")
TOTALES = ("ninguno", "suma", "promedio", "minimo", "maximo", "contar")
_TOTAL_MAL = "El total de la columna debe ser «ninguno», «suma», «promedio», «minimo», «maximo» o «contar»."
MAX_DESCRIPCION, MAX_UNIDAD = 200, 12
MAX_COLUMNAS = 30
MAX_CELDAS_PEGADO = 5000
MAX_TEXTO = {"texto": 300, "texto_largo": 3000}
MAX_OPCIONES, MAX_LARGO_OPCION = 50, 60
LIMITE_NUMERO = Decimal("1e15")
ANIO_MIN, ANIO_MAX = 1900, 2200
# Nombres de las columnas fijas del presupuesto: no se pueden repetir (más adelante las fórmulas se escribirán con el nombre de la columna).
# Valores de cada fila que una fórmula puede citar sin ser una columna propia. Costo directo, Materiales, Mano de obra y Equipo son POR UNIDAD
# del ítem (lo que cuesta una unidad, antes de gastos generales, utilidad e impuestos) y salen del APU: vacíos si el ítem no tiene APU completo.
VARIABLES = ("Cantidad", "Precio unitario", "Total", "Costo directo", "Materiales", "Mano de obra", "Equipo", "Gastos generales", "Utilidad", "Impuestos",
             "Unidad", "Descripción")
SISTEMA = {v.casefold() for v in VARIABLES}
NUMERICAS = 10  # las primeras VARIABLES son numéricas; Unidad y Descripción son texto
# Variables que se añadieron DESPUÉS de que la gente ya podía crear columnas: si un proyecto ya tiene una columna propia con ese nombre
# («Utilidad» es muy probable), esa columna conserva su significado en las fórmulas, y no se la deja sin poder editar.
NUEVAS = {"gastos generales", "utilidad", "impuestos"}


def _es_variable(k: str, por_titulo: dict) -> bool:
    """¿`k` (ya en minúsculas) es una variable del sistema y no una columna propia que se llama igual?"""
    return k in SISTEMA and not (k in NUEVAS and k in por_titulo)
ALIAS = {"descripcion": "descripción"}
RESERVADOS = {"n°", "n", "ítem", "item", "total (bs)", "descripcion"} | SISTEMA
ANCHO_DEFECTO = {"texto": 160, "texto_largo": 260, "numero": 110, "moneda": 120, "porcentaje": 100, "fecha": 130, "casilla": 90, "lista": 150, "formula": 130, "enlace": 200, "multiple": 180}
FORMATOS = ("numero", "moneda", "porcentaje")
_GRUPOS = (frozenset({"texto", "texto_largo"}), frozenset(NUMERICOS))


# ---- Configuración de una columna ------------------------------------------------------------------------------------

def normalizar_config(tipo: str, config: Optional[dict], anterior: Optional[dict] = None) -> dict:
    """Config completa y válida para el tipo (lo que no se indica toma el valor anterior o el de por defecto)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de columna no válido: {tipo}.")
    cfg = {**(anterior or {}), **(config or {})}
    visible = cfg.get("visible", True)
    if not isinstance(visible, bool):
        raise ValueError("«visible» debe ser verdadero o falso.")
    ancho = cfg.get("ancho")
    ancho = ANCHO_DEFECTO[tipo] if ancho is None else ancho
    if isinstance(ancho, bool) or not isinstance(ancho, int) or not 60 <= ancho <= 600:
        raise ValueError("El ancho de la columna debe estar entre 60 y 600.")
    salida: dict[str, Any] = {"visible": visible, "ancho": ancho}
    if tipo in NUMERICOS:
        dec = cfg.get("decimales", 2)
        if isinstance(dec, bool) or not isinstance(dec, int) or not 0 <= dec <= 6:
            raise ValueError("Los decimales deben ser un número entero entre 0 y 6.")
        total = cfg.get("total", "ninguno" if tipo == "porcentaje" else "suma")
        if total not in TOTALES:
            raise ValueError(_TOTAL_MAL)
        salida.update(decimales=dec, total=total)
    if tipo == "formula":
        texto = fm.normalizar(cfg.get("formula") if isinstance(cfg.get("formula"), str) else "")
        if not texto:
            raise ValueError("Escribe la fórmula de la columna.")
        try:
            fm.leer_formula(texto)
        except fm.ErrorFormula as e:
            raise ValueError(f"La fórmula no es válida: {e.mensaje}") from None
        formato = cfg.get("formato", "numero")
        if formato not in FORMATOS:
            raise ValueError("El formato del resultado debe ser «numero», «moneda» o «porcentaje».")
        dec = cfg.get("decimales", 2)
        if isinstance(dec, bool) or not isinstance(dec, int) or not 0 <= dec <= 6:
            raise ValueError("Los decimales deben ser un número entero entre 0 y 6.")
        total = cfg.get("total", "ninguno")
        if total not in TOTALES:
            raise ValueError(_TOTAL_MAL)
        salida.update(formula=texto, formato=formato, decimales=dec, total=total)
    if tipo in ("lista", "multiple"):
        crudas = cfg.get("opciones")
        if not isinstance(crudas, list):
            raise ValueError("Escribe las opciones de la lista (al menos una).")
        opciones: list[str] = []
        for o in crudas:
            t = " ".join(str(o).split())
            if not t:
                continue
            if len(t) > MAX_LARGO_OPCION:
                raise ValueError(f"Cada opción admite hasta {MAX_LARGO_OPCION} caracteres.")
            if tipo == "multiple" and ";" in t:
                raise ValueError("En una selección múltiple las opciones no pueden llevar «;»: separa con él las elegidas.")
            if t.casefold() not in {x.casefold() for x in opciones}:
                opciones.append(t)
        if not opciones:
            raise ValueError("Escribe las opciones de la lista (al menos una).")
        if len(opciones) > MAX_OPCIONES:
            raise ValueError(f"Una lista admite hasta {MAX_OPCIONES} opciones.")
        salida["opciones"] = opciones
    reglas = _reglas_validas(tipo, cfg.get("reglas"))
    if reglas:
        salida["reglas"] = reglas
    salida.update(_presentacion(tipo, cfg))
    return salida


def _presentacion(tipo: str, cfg: dict) -> dict:
    """Lo opcional de una columna, solo presentación: descripción, color del encabezado, unidad y si sale en Excel y PDF.
    Solo se guarda lo que se usa; un texto vacío (o `exportar: true`) lo quita."""
    salida: dict[str, Any] = {}
    for clave, tope, nombre in (("descripcion", MAX_DESCRIPCION, "La descripción"), ("unidad", MAX_UNIDAD, "La unidad")):
        v = cfg.get(clave)
        if v is not None and not isinstance(v, str):
            raise ValueError(f"{nombre} debe ser un texto.")
        v = " ".join((v or "").split()).replace('"', "")
        if len(v) > tope:
            raise ValueError(f"{nombre} admite hasta {tope} caracteres.")
        if v and (clave != "unidad" or tipo in ("numero", "moneda", "formula")):
            salida[clave] = v
    color = cfg.get("color")
    if color:
        if color not in COLORES:
            raise ValueError("Ese color de encabezado no existe.")
        salida["color"] = color
    exportar = cfg.get("exportar", True)
    if not isinstance(exportar, bool):
        raise ValueError("«exportar» debe ser verdadero o falso.")
    if not exportar:
        salida["exportar"] = False
    return salida


# ---- Colores según condiciones (solo presentación) --------------------------------------------------------------------

COLORES = ("rojo", "naranja", "amarillo", "verde", "azul", "gris")
MAX_REGLAS = 5
_OPS_NUMERO = ("mayor", "menor", "igual", "entre", "vacio", "no_vacio")
_OPS_TEXTO = ("igual", "contiene", "vacio", "no_vacio")
OPERADORES = {**{t: _OPS_NUMERO for t in (*NUMERICOS, "fecha")}, "formula": (*_OPS_NUMERO, "contiene"),
              "texto": _OPS_TEXTO, "texto_largo": _OPS_TEXTO, "lista": _OPS_TEXTO, "enlace": _OPS_TEXTO, "multiple": _OPS_TEXTO, "casilla": ("igual",)}


def _reglas_validas(tipo: str, reglas: Any) -> list[dict]:
    """Reglas «si la celda cumple X, píntala de color Y». Vale la primera que se cumpla. No cambian ningún valor."""
    if not reglas:
        return []
    if not isinstance(reglas, list) or len(reglas) > MAX_REGLAS:
        raise ValueError(f"Cada columna admite hasta {MAX_REGLAS} reglas de color.")

    def valor(v: Any) -> str:
        t = str("" if v is None else v).strip()
        if not t or len(t) > 100:
            raise ValueError("Cada regla de color necesita un valor (hasta 100 caracteres).")
        if tipo in NUMERICOS:
            return _a_texto_decimal(_decimal(t, "regla de color"))
        if tipo == "fecha":
            return _fecha(t, "regla de color")
        if tipo == "casilla":
            if t.casefold() not in ("si", "sí", "no"):
                raise ValueError("En una casilla la regla solo puede ser «sí» o «no».")
            return "no" if t.casefold() == "no" else "si"
        return t

    salida = []
    for r in reglas:
        if not isinstance(r, dict) or r.get("color") not in COLORES or r.get("op") not in OPERADORES.get(tipo, ()):
            raise ValueError("Hay una regla de color no válida para este tipo de columna.")
        limpia = {"op": r["op"], "color": r["color"]}
        if r["op"] not in ("vacio", "no_vacio"):
            v = r.get("valor")
            # en una fórmula, mayor/menor/entre comparan números
            if tipo == "formula" and r["op"] in ("mayor", "menor", "entre"):
                v = _a_texto_decimal(_decimal(v, "regla de color"))
            limpia["valor"] = valor(v)
        if r["op"] == "entre":
            v2 = r.get("valor2")
            limpia["valor2"] = _a_texto_decimal(_decimal(v2, "regla de color")) if tipo == "formula" else valor(v2)
            a, b = limpia["valor"], limpia["valor2"]
            if (a > b) if tipo == "fecha" else (Decimal(a) > Decimal(b)):
                limpia["valor"], limpia["valor2"] = b, a
        salida.append(limpia)
    return salida


def _titulo_valido(proyecto: Proyecto, texto: Optional[str], ignorar_id: Optional[int] = None) -> str:
    t = " ".join((texto or "").split())
    if not t:
        raise ValueError("La columna necesita un nombre.")
    if len(t) > 80:
        raise ValueError("El nombre de la columna admite hasta 80 caracteres.")
    if "[" in t or "]" in t:
        raise ValueError("El nombre de la columna no puede llevar corchetes.")
    # Una columna que ya se llamaba como una variable nueva puede seguir editándose (sin cambiarle el nombre).
    es_la_misma = t.casefold() in NUEVAS and any(c.id == ignorar_id and c.titulo.casefold() == t.casefold() for c in proyecto.columnas)
    if t.casefold() in RESERVADOS and not es_la_misma:
        raise ValueError(f"«{t}» ya es una columna del presupuesto: elige otro nombre.")
    if any(c.titulo.casefold() == t.casefold() and c.id != ignorar_id for c in proyecto.columnas):
        raise ValueError(f"Ya tienes una columna llamada «{t}».")
    return t


def _clave_nueva(proyecto: Proyecto) -> str:
    usadas = {c.clave for c in proyecto.columnas}
    while True:
        clave = "c_" + secrets.token_hex(3)
        if clave not in usadas:
            return clave


# ---- Valores -----------------------------------------------------------------------------------------------------------

_FECHA_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_FECHA_LATINA = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})")
_SI = {"true", "1", "si", "sí", "x", "✓", "✔", "yes", "verdadero", "v", "s"}
_NO = {"false", "0", "no", "n", "falso", "f"}


def _decimal(valor: Any, titulo: str) -> Decimal:
    if isinstance(valor, bool):
        raise ValueError(f"En «{titulo}»: «{valor}» no es un número.")
    if isinstance(valor, (int, float)):
        d: Optional[Decimal] = Decimal(str(valor))
    else:
        t = str(valor).strip().replace("\u2212", "-")
        t = re.sub(r"(?i)\bbs\.?|[$%]", "", t).strip()
        negativo = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
        t = t.strip("()").lstrip("-+").strip()
        d = parse_cantidad(t)
        if d is not None and negativo:
            d = -d
    if d is None or not d.is_finite():
        raise ValueError(f"En «{titulo}»: «{valor}» no es un número. Usa solo cifras, con coma para los decimales (por ejemplo 12,50).")
    if abs(d) >= LIMITE_NUMERO:
        raise ValueError(f"En «{titulo}»: el número es demasiado grande.")
    return d


def _a_texto_decimal(d: Decimal) -> str:
    q = d.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    t = format(q, "f")
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return "0" if t in ("", "-0", "-") else t


def _fecha(valor: Any, titulo: str) -> str:
    t = str(valor).strip()
    try:
        d = None
        if (m := _FECHA_ISO.fullmatch(t)):
            d = date(int(m[1]), int(m[2]), int(m[3]))
        elif (m := _FECHA_LATINA.fullmatch(t)):
            d = date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1]))
        if d is not None:
            if not ANIO_MIN <= d.year <= ANIO_MAX:  # casi seguro un error al teclear (por ejemplo 0202 en vez de 2026)
                raise ValueError(f"En «{titulo}»: el año {d.year} no parece correcto (debe estar entre {ANIO_MIN} y {ANIO_MAX}).")
            return d.isoformat()
    except ValueError as e:
        if "no parece correcto" in str(e):
            raise
    raise ValueError(f"En «{titulo}»: «{valor}» no es una fecha válida. Usa día/mes/año (por ejemplo 15/03/2026).")


def normalizar_valor(col: ColumnaProyecto, valor: Any) -> Any:
    """Valor listo para guardar, o None si la celda queda vacía. ValueError (mensaje claro) si no corresponde al tipo."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    tipo, titulo = col.tipo, col.titulo
    if tipo == "formula":
        raise ValueError(f"En «{titulo}»: es una columna calculada; su valor sale de la fórmula y no se escribe. Cambia la fórmula si quieres otro resultado.")
    if tipo in MAX_TEXTO:
        t = str(valor).replace("\r\n", "\n").replace("\r", "\n").strip()
        if tipo == "texto":
            t = " ".join(t.split())
        if len(t) > MAX_TEXTO[tipo]:
            raise ValueError(f"En «{titulo}» el texto admite hasta {MAX_TEXTO[tipo]} caracteres.")
        return t or None
    if tipo in NUMERICOS:
        return _a_texto_decimal(_decimal(valor, titulo))
    if tipo == "fecha":
        return _fecha(valor, titulo)
    if tipo == "casilla":
        t = str(valor).strip().casefold()
        if valor is True or t in _SI:
            return True
        if valor is False or t in _NO:
            return None  # sin marcar = sin valor
        raise ValueError(f"En «{titulo}»: «{valor}» no es sí ni no.")
    if tipo == "enlace":
        return _enlace(valor, titulo)
    if tipo == "multiple":  # varias opciones de la lista, guardadas como texto «A; B» en el orden de la lista
        pedidas = valor if isinstance(valor, list) else str(valor).split(";")
        pedidas = {" ".join(str(x).split()).casefold() for x in pedidas} - {""}
        opciones = col.config.get("opciones", [])
        sobran = pedidas - {o.casefold() for o in opciones}
        if sobran:
            raise ValueError(f"En «{titulo}»: «{sorted(sobran)[0]}» no está en las opciones de la lista.")
        return "; ".join(o for o in opciones if o.casefold() in pedidas) or None
    if tipo == "lista":
        t = " ".join(str(valor).split()).casefold()
        for o in col.config.get("opciones", []):
            if o.casefold() == t:
                return o
        raise ValueError(f"En «{titulo}»: «{valor}» no está en las opciones de la lista.")
    raise ValueError(f"Tipo de columna no válido: {tipo}.")


_DOMINIO = re.compile(r"^[\w-]+(\.[\w-]+)+(:\d+)?([/?#]\S*)?$")
MAX_ENLACE = 1000


def _enlace(valor: Any, titulo: str) -> str:
    """Solo direcciones web o de correo: nunca «javascript:», «file:» u otro esquema que al hacer clic haga algo distinto de abrir una página."""
    t = str(valor).strip()
    if len(t) > MAX_ENLACE:
        raise ValueError(f"En «{titulo}» el enlace admite hasta {MAX_ENLACE} caracteres.")
    if not any(c.isspace() for c in t):
        if re.match(r"(?i)^(https?://[^/]|mailto:[^@]+@.)", t):
            return t
        if _DOMINIO.match(t):
            return "https://" + t
    raise ValueError(f"En «{titulo}»: «{t[:60]}» no es una dirección web (ejemplo: https://ejemplo.com).")


# ---- Búsquedas ----------------------------------------------------------------------------------------------------------

def _columna(db: Session, columna_id: int) -> ColumnaProyecto:
    c = db.get(ColumnaProyecto, columna_id)
    if c is None:
        raise LookupError("Columna no encontrada.")
    return c


def _items(proyecto: Proyecto) -> list[Item]:
    return [it for m in proyecto.modulos for it in m.items]


def _con_valor(proyecto: Proyecto, clave: str) -> list[Item]:
    return [it for it in _items(proyecto) if (it.extras or {}).get(clave) is not None]


def _poner(item: Item, clave: str, valor: Any) -> None:
    """Cambia un valor reasignando el diccionario (SQLAlchemy no detecta cambios dentro de un JSON)."""
    extras = dict(item.extras or {})
    if valor is None:
        extras.pop(clave, None)
    else:
        extras[clave] = valor
    item.extras = extras or None


# ---- Columnas -------------------------------------------------------------------------------------------------------------

def crear(db: Session, proyecto: Proyecto, titulo: str, tipo: str, config: Optional[dict] = None,
          junto_a: Optional[str] = None, despues: bool = True) -> ColumnaProyecto:
    if len(proyecto.columnas) >= MAX_COLUMNAS:
        raise ValueError(f"Un proyecto admite hasta {MAX_COLUMNAS} columnas propias.")
    titulo = _titulo_valido(proyecto, titulo)
    config = normalizar_config(tipo, config)
    clave = _clave_nueva(proyecto)
    if tipo == "formula":
        _validar_formula(proyecto, clave, titulo, config["formula"])
    col = ColumnaProyecto(
        proyecto_id=proyecto.id, clave=clave, titulo=titulo, tipo=tipo,
        orden=max((c.orden for c in proyecto.columnas), default=0) + 1, config=config,
    )
    proyecto.columnas.append(col)
    if junto_a:
        vista_srv.colocar(proyecto, clave, junto_a, despues)
    db.commit()
    return col


def duplicar(db: Session, columna_id: int) -> int:
    """Copia la columna (configuración y valores) y la pone a la derecha de la original. Devuelve el id del proyecto."""
    original = _columna(db, columna_id)
    proyecto = original.proyecto
    usados = {c.titulo.casefold() for c in proyecto.columnas}
    n = 1
    while True:
        sufijo = " (copia)" if n == 1 else f" (copia {n})"
        titulo = original.titulo[:80 - len(sufijo)].rstrip() + sufijo
        if titulo.casefold() not in usados:
            break
        n += 1
    copia = crear(db, proyecto, titulo, original.tipo, dict(original.config), junto_a=vista_srv.id_de_propia(original))
    for it in _con_valor(proyecto, original.clave):
        _poner(it, copia.clave, it.extras[original.clave])
    db.commit()
    return proyecto.id


def editar(db: Session, columna_id: int, cambios: dict) -> ColumnaProyecto:
    col = _columna(db, columna_id)
    proyecto = col.proyecto
    tipo = cambios.get("tipo", col.tipo)
    titulo = _titulo_valido(proyecto, cambios["titulo"], col.id) if "titulo" in cambios else col.titulo
    # al pasar a otro grupo de tipos solo se conserva lo común (visible, ancho); lo propio del tipo viejo no tiene sentido en el nuevo
    anterior = col.config if _mismo_grupo(tipo, col.tipo) else {k: col.config[k] for k in ("visible", "descripcion", "color", "exportar") if k in col.config}
    config = normalizar_config(tipo, cambios.get("config"), anterior)
    if tipo == "formula":
        _validar_formula(proyecto, col.clave, titulo, config["formula"])
    items = _con_valor(proyecto, col.clave)
    if tipo != col.tipo and items and not _mismo_grupo(tipo, col.tipo):
        raise ValueError(f"No se puede cambiar el tipo de «{col.titulo}» porque ya tiene {len(items)} "
                         f"{'valor' if len(items) == 1 else 'valores'}. Crea una columna nueva del tipo que necesitas.")
    if tipo in ("lista", "multiple"):
        permitidas = {o.casefold() for o in config["opciones"]}
        usadas = [x for it in items for x in (str(it.extras[col.clave]).split("; ") if tipo == "multiple" else [it.extras[col.clave]])]
        usos = Counter(x for x in usadas if str(x).casefold() not in permitidas)
        if usos:
            valor, n = usos.most_common(1)[0]
            raise ValueError(f"La opción «{valor}» está en uso en {n} {'ítem' if n == 1 else 'ítems'}: no se puede quitar de la lista.")
    nuevos: dict[int, Any] = {}
    if tipo != col.tipo:
        # cambio dentro del mismo grupo: los valores existentes tienen que seguir siendo válidos en el tipo nuevo
        prueba = ColumnaProyecto(titulo=titulo, tipo=tipo, config=config)
        for it in items:
            nuevos[it.id] = normalizar_valor(prueba, it.extras[col.clave])
    if titulo != col.titulo:
        _renombrar_en_formulas(proyecto, col, titulo)
    col.titulo, col.tipo, col.config = titulo, tipo, config
    for it in items:
        if it.id in nuevos:
            _poner(it, col.clave, nuevos[it.id])
    db.commit()
    return col


def _mismo_grupo(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in _GRUPOS)


def mover(db: Session, columna_id: int, direccion: str) -> int:
    col = _columna(db, columna_id)
    proyecto = col.proyecto
    columnas = sorted(proyecto.columnas, key=lambda c: (c.orden, c.id))
    i = columnas.index(col)
    j = i - 1 if direccion == "izquierda" else i + 1
    if 0 <= j < len(columnas):
        vista_srv.intercambiar_propias(proyecto, col.clave, columnas[j].clave)  # la vista guardada acompaña el cambio
        columnas[i], columnas[j] = columnas[j], columnas[i]
    for n, c in enumerate(columnas, start=1):
        c.orden = n
    db.commit()
    return proyecto.id


def borrar(db: Session, columna_id: int) -> int:
    """Borra la columna y todos sus valores."""
    col = _columna(db, columna_id)
    proyecto = col.proyecto
    usan = _formulas_que_citan(proyecto, col)
    if usan:
        nombres = ", ".join(f"«{c.titulo}»" for c in usan)
        raise ValueError(f"No se puede borrar «{col.titulo}»: la usa la fórmula de {nombres}. Cambia o borra primero esa fórmula.")
    for it in _con_valor(proyecto, col.clave):
        _poner(it, col.clave, None)
    proyecto.columnas.remove(col)
    db.commit()
    return proyecto.id


# ---- Valores de los ítems ----------------------------------------------------------------------------------------------------

def _proyecto_de(item: Item) -> Proyecto:
    return item.modulo.proyecto


def _en_bolivianos(db: Session, proyecto: Proyecto, col: ColumnaProyecto, valor: Any, moneda: Optional[str]) -> Any:
    """Un monto escrito en otra moneda se guarda en bolivianos, como todo. Las demás columnas no cambian."""
    if col.tipo != "moneda" or valor is None:
        return valor
    return _a_texto_decimal(monedas_srv.convertir_entrada(db, proyecto, Decimal(valor), moneda)[0])


def fijar_valores(db: Session, item_id: int, valores: dict[str, Any], moneda: Optional[str] = None) -> Item:
    """Cambia uno o varios valores de un ítem (de cualquier ítem, también los del B-1: son columnas auxiliares)."""
    item = db.get(Item, item_id)
    if item is None:
        raise LookupError("Ítem no encontrado.")
    por_clave = {c.clave: c for c in _proyecto_de(item).columnas}
    nuevos = {}
    for clave, valor in valores.items():
        if clave not in por_clave:
            raise LookupError("Esa columna ya no existe: actualiza la pantalla.")
        col = por_clave[clave]  # si algo no es válido, no se guarda nada
        nuevos[clave] = _en_bolivianos(db, _proyecto_de(item), col, normalizar_valor(col, valor), moneda)
    for clave, v in nuevos.items():
        _poner(item, clave, v)
    db.commit()
    return item


def pegar(db: Session, proyecto: Proyecto, celdas: list[tuple[int, str, Any]], moneda: Optional[str] = None) -> int:
    """Pega muchas celdas de una vez (desde Excel). Todo o nada: si una celda no es válida no se guarda ninguna y el mensaje dice cuál."""
    if not celdas:
        raise ValueError("No hay nada que pegar.")
    if len(celdas) > MAX_CELDAS_PEGADO:
        raise ValueError(f"Se pueden pegar hasta {MAX_CELDAS_PEGADO} celdas a la vez.")
    por_clave = {c.clave: c for c in proyecto.columnas}
    items = {it.id: it for it in _items(proyecto)}
    plan: list[tuple[Item, str, Any]] = []
    errores: list[str] = []
    for item_id, clave, valor in celdas:
        it, col = items.get(item_id), por_clave.get(clave)
        if it is None or col is None:
            raise LookupError("Alguna fila o columna ya no existe: actualiza la pantalla y vuelve a pegar.")
        try:
            plan.append((it, clave, _en_bolivianos(db, proyecto, col, normalizar_valor(col, valor), moneda)))
        except ValueError as e:
            errores.append(f"ítem {it.numero}: {str(e).removeprefix('En ')}")
    if errores:
        resto = f" … y {len(errores) - 5} más" if len(errores) > 5 else ""
        raise ValueError("No se pegó nada. " + "; ".join(errores[:5]) + resto)
    for it, clave, v in plan:
        _poner(it, clave, v)
    db.commit()
    return len(plan)


# ---- Totales y salida --------------------------------------------------------------------------------------------------------

def totales(items: list[Item], columnas: list[ColumnaProyecto], calc: Optional[dict] = None) -> dict[str, Any]:
    """Total por columna ({clave: texto con sus decimales}) solo para las numéricas (y las fórmulas) que piden suma o promedio.
    None si no hay datos; si alguna celda calculada da error, el total es ese error (no se suma «lo que sí salió» en silencio)."""
    calc = calc or {}
    salida: dict[str, Any] = {}
    for c in columnas:
        calculada = c.tipo == "formula"
        modo = c.config.get("total", "ninguno") if (c.tipo in NUMERICOS or calculada) else "ninguno"
        if modo == "ninguno":
            continue
        if calculada:
            celdas = [calc.get(it.id, {}).get(c.clave) for it in items]
            con_error = [v for v in celdas if isinstance(v, fm.Err)]
            if con_error:
                salida[c.clave] = fm.a_json(fm.Err(con_error[0].codigo, f"{len(con_error)} {'celda tiene' if len(con_error) == 1 else 'celdas tienen'} error en esta columna."))
                continue
            valores = [v for v in celdas if isinstance(v, Decimal)]
        else:
            valores = [Decimal(it.extras[c.clave]) for it in items if (it.extras or {}).get(c.clave) is not None]
        if modo == "contar":
            salida[c.clave] = str(len(valores))
            continue
        if not valores:
            salida[c.clave] = None
            continue
        if modo in ("minimo", "maximo"):
            t = min(valores) if modo == "minimo" else max(valores)
        else:
            t = sum(valores, Decimal("0"))
            if modo == "promedio":
                t = t / len(valores)
        dec = c.config.get("decimales", 2)
        salida[c.clave] = format(t.quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP), "f")
    return salida


def usos(proyecto: Proyecto) -> Counter:
    """Cuántos ítems tienen valor en cada columna."""
    n: Counter = Counter()
    for it in _items(proyecto):
        for clave, v in (it.extras or {}).items():
            if v is not None:
                n[clave] += 1
    return n


def tiene_formulas(proyecto: Proyecto) -> bool:
    return any(c.tipo == "formula" for c in proyecto.columnas)


def restaurar(destino: Proyecto, datos: list[dict]) -> None:
    """Columnas que vienen dentro de un archivo .rino: se validan como si la persona las creara (el archivo pudo editarse a mano)."""
    if len(datos) > MAX_COLUMNAS:
        raise ValueError(f"Un proyecto admite hasta {MAX_COLUMNAS} columnas propias.")
    for d in datos:
        clave = str(d["clave"])
        if not re.fullmatch(r"c_[0-9a-f]{1,18}", clave) or any(c.clave == clave for c in destino.columnas):
            raise ValueError("El archivo trae una columna propia no válida.")
        titulo = _titulo_valido(destino, str(d["titulo"]))
        destino.columnas.append(ColumnaProyecto(clave=clave, titulo=titulo, tipo=d["tipo"], orden=int(d["orden"]),
                                                config=normalizar_config(d["tipo"], d.get("config"))))


def copiar(origen: Proyecto, destino: Proyecto) -> None:
    """Las columnas de un proyecto se copian a su duplicado (plantillas incluidas) con las mismas claves."""
    for c in sorted(origen.columnas, key=lambda c: (c.orden, c.id)):
        destino.columnas.append(ColumnaProyecto(clave=c.clave, titulo=c.titulo, tipo=c.tipo, orden=c.orden, config=copy.deepcopy(c.config)))


# ---- Fórmulas ------------------------------------------------------------------------------------------------------------------------------------

def _k(nombre: str) -> str:
    """Nombre de columna para comparar: sin importar mayúsculas, y «Descripcion» = «Descripción»."""
    k = " ".join(nombre.split()).casefold()
    return ALIAS.get(k, k)


def _dependencias(texto: str, por_titulo: dict[str, ColumnaProyecto]) -> set[str]:
    """Claves de las columnas FÓRMULA que cita un texto de fórmula (las únicas que importan para el orden de cálculo)."""
    try:
        nodo = fm.leer_formula(texto)
    except fm.ErrorFormula:
        return set()
    return {por_titulo[_k(n)].clave for n, _ in fm.referencias(nodo) if _k(n) in por_titulo and por_titulo[_k(n)].tipo == "formula"}


def _validar_formula(proyecto: Proyecto, clave: str, titulo: str, texto: str, columnas: Optional[list[ColumnaProyecto]] = None) -> None:
    """Que la fórmula cite columnas que existen, no a sí misma, y no forme un ciclo con las demás. ValueError con el motivo."""
    try:
        nodo = fm.leer_formula(texto)
    except fm.ErrorFormula as e:
        raise ValueError(f"La fórmula no es válida: {e.mensaje}") from None
    otras = [c for c in (proyecto.columnas if columnas is None else columnas) if c.clave != clave]
    por_titulo = {_k(c.titulo): c for c in otras}
    for nombre, _ in fm.referencias(nodo):
        k = _k(nombre)
        if _es_variable(k, por_titulo):
            continue
        if k == _k(titulo):
            raise ValueError(f"La fórmula de «{titulo}» se cita a sí misma. Una columna no puede usar su propio resultado.")
        if k not in por_titulo:
            disponibles = ", ".join(f"[{v}]" for v in VARIABLES[:NUMERICAS]) + "".join(f", [{c.titulo}]" for c in otras)
            raise ValueError(f"La columna «{nombre}» no existe. Puedes usar: {disponibles}.")
    # ciclo: ¿alguna columna que esta fórmula cita termina citando de vuelta a esta?
    esta = ColumnaProyecto(clave=clave, titulo=titulo, tipo="formula", config={"formula": texto})
    todas = otras + [esta]
    por_titulo_todas = {_k(c.titulo): c for c in todas}
    grafo = {c.clave: _dependencias(c.config.get("formula", ""), por_titulo_todas) for c in todas if c.tipo == "formula"}
    pila, vistos = list(grafo[clave]), set()
    while pila:
        actual = pila.pop()
        if actual == clave:
            raise ValueError(f"La fórmula de «{titulo}» forma un ciclo: usa columnas que a su vez dependen de «{titulo}».")
        if actual not in vistos:
            vistos.add(actual)
            pila.extend(grafo.get(actual, ()))


def _formulas_que_citan(proyecto: Proyecto, col: ColumnaProyecto) -> list[ColumnaProyecto]:
    usan = []
    for c in proyecto.columnas:
        if c.tipo != "formula" or c.id == col.id:
            continue
        try:
            nodo = fm.leer_formula(c.config.get("formula", ""))
        except fm.ErrorFormula:
            continue
        if any(_k(n) == _k(col.titulo) for n, _ in fm.referencias(nodo)):
            usan.append(c)
    return usan


def _renombrar_en_formulas(proyecto: Proyecto, col: ColumnaProyecto, nuevo: str) -> None:
    """Al renombrar una columna, las fórmulas que la citan por su nombre se reescriben para seguir apuntando a ella."""
    for c in _formulas_que_citan(proyecto, col):
        c.config = {**c.config, "formula": fm.renombrar_referencia(c.config["formula"], col.titulo, nuevo)}


class _Contexto:
    """Todo lo que necesita calcular las fórmulas de un proyecto: filas, columnas, resultados ya calculados y caches de los agregados."""

    def __init__(self, filas: list[tuple[Any, Item]], columnas: list[ColumnaProyecto], variables: dict[int, dict[str, Any]]):
        self.filas, self.variables = filas, variables
        self.por_titulo = {_k(c.titulo): c for c in columnas}
        self.resultados: dict[str, dict[int, Any]] = {}  # clave de una columna fórmula → {id de ítem: valor}
        self._cache: dict[tuple, list] = {}
        self._posiciones: dict[str, dict[int, int]] = {}

    def valor_columna(self, col: ColumnaProyecto, it: Item) -> Any:
        if col.tipo == "formula":
            hecho = self.resultados.get(col.clave)
            return fm.Err("#CICLO!", f"«{col.titulo}» todavía no se puede calcular (forma un ciclo).") if hecho is None else hecho[it.id]
        v = (it.extras or {}).get(col.clave)
        if col.tipo in NUMERICOS:
            return None if v is None else Decimal(v)
        if col.tipo == "casilla":
            return v is True
        return v

    def valor(self, nombre: str, it: Item) -> Any:
        k = _k(nombre)
        if _es_variable(k, self.por_titulo):
            return self.variables[it.id].get(k)
        col = self.por_titulo.get(k)
        if col is None:
            return fm.Err("#NOMBRE?", f"No existe la columna «{nombre}».")
        return self.valor_columna(col, it)

    def posiciones(self, ambito: str) -> dict[int, int]:
        """{id de ítem: su lugar dentro del módulo o del proyecto}, en el orden en que se ven."""
        if ambito not in self._posiciones:
            cuenta: dict[Any, int] = {}
            salida: dict[int, int] = {}
            for m, it in self.filas:
                grupo = m.id if ambito == "modulo" else None
                salida[it.id] = cuenta.get(grupo, 0)
                cuenta[grupo] = salida[it.id] + 1
            self._posiciones[ambito] = salida
        return self._posiciones[ambito]

    def columna(self, nombre: str, ambito: str, modulo: Any) -> list:
        k = _k(nombre)
        clave = (k, ambito, modulo.id if ambito == "modulo" else None)
        if clave not in self._cache:
            filas = [it for m, it in self.filas if ambito == "proyecto" or m.id == modulo.id]
            self._cache[clave] = [self.valor(nombre, it) for it in filas]
        return self._cache[clave]


class _Entorno(fm.Entorno):
    def __init__(self, ctx: _Contexto, modulo: Any, it: Item):
        self.ctx, self.modulo, self.it = ctx, modulo, it

    def valor(self, nombre: str):
        return self.ctx.valor(nombre, self.it)

    def columna(self, nombre: str, ambito: str):
        return self.ctx.columna(nombre, ambito, self.modulo)

    def posicion(self, ambito: str) -> int:
        return self.ctx.posiciones(ambito)[self.it.id]


def _orden_de_calculo(formulas: list[ColumnaProyecto], deps: dict[str, set[str]]) -> tuple[list[ColumnaProyecto], list[ColumnaProyecto]]:
    """(columnas en el orden en que se pueden calcular, columnas atrapadas en un ciclo)."""
    pendientes = {c.clave: c for c in formulas}
    orden: list[ColumnaProyecto] = []
    while True:
        # lista para calcular = ninguna de las fórmulas que cita está pendiente (ni se cita a sí misma)
        listas = [c for c in pendientes.values() if not (deps[c.clave] & set(pendientes))]
        if not listas:
            break
        for c in listas:
            orden.append(c)
            del pendientes[c.clave]
    return orden, list(pendientes.values())


def calcular(proyecto: Proyecto, columnas: list[ColumnaProyecto], variables: Callable[[Item, set[str]], dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Resultado de todas las columnas fórmula: {id de ítem: {clave de la columna: valor}} (valor: Decimal, texto, bool, None o `Err`).
    `variables(item, nombres)` da lo propio de cada fila que una fórmula puede citar (Cantidad, Total, Materiales…): lo arma quien llama,
    porque sale del modelo de costos."""
    formulas = [c for c in columnas if c.tipo == "formula"]
    if not formulas:
        return {}
    filas = [(m, it) for m in proyecto.modulos for it in m.items]
    por_titulo = {_k(c.titulo): c for c in columnas}
    arboles: dict[str, Any] = {}
    usadas: set[str] = set()
    deps: dict[str, set[str]] = {}
    for c in formulas:
        try:
            arboles[c.clave] = fm.leer_formula(c.config.get("formula", ""))
        except fm.ErrorFormula as e:
            arboles[c.clave] = fm.Err("#VALOR!", f"La fórmula no es válida: {e.mensaje}")
            deps[c.clave] = set()
            continue
        deps[c.clave] = set()
        for nombre, _ in fm.referencias(arboles[c.clave]):
            k = _k(nombre)
            if _es_variable(k, por_titulo):
                usadas.add(k)
            elif k in por_titulo and por_titulo[k].tipo == "formula":
                deps[c.clave].add(por_titulo[k].clave)
    ctx = _Contexto(filas, columnas, {it.id: variables(it, usadas) for _, it in filas})
    orden, atrapadas = _orden_de_calculo(formulas, deps)
    for c in atrapadas:
        ctx.resultados[c.clave] = {it.id: fm.Err("#CICLO!", f"«{c.titulo}» forma un ciclo con otras columnas.") for _, it in filas}
    for c in orden:
        arbol = arboles[c.clave]
        ctx.resultados[c.clave] = {it.id: arbol if isinstance(arbol, fm.Err) else fm.evaluar(arbol, _Entorno(ctx, m, it)) for m, it in filas}
    salida: dict[int, dict[str, Any]] = {it.id: {} for _, it in filas}
    for clave, por_item in ctx.resultados.items():
        for item_id, v in por_item.items():
            salida[item_id][clave] = v
    return salida


def probar(proyecto: Proyecto, formula: str, columna_id: Optional[int], titulo: Optional[str],
           variables: Callable[[Item, set[str]], dict[str, Any]], cuantas: int = 5) -> dict[str, Any]:
    """Prueba una fórmula SIN guardarla: dice si está bien escrita y qué resultado da en los primeros ítems."""
    texto = fm.normalizar(formula)
    desfase = max(formula.find(texto), 0) if texto else 0
    actual = next((c for c in proyecto.columnas if c.id == columna_id), None) if columna_id is not None else None
    nombre = actual.titulo if actual else " ".join((titulo or "").split()) or "(columna nueva)"
    clave = actual.clave if actual else "c_prueba"
    try:
        fm.leer_formula(texto)
        _validar_formula(proyecto, clave, nombre, texto)
    except fm.ErrorFormula as e:
        return {"ok": False, "error": e.mensaje, "posicion": None if e.pos is None else e.pos + desfase, "muestras": []}
    except ValueError as e:
        return {"ok": False, "error": str(e).removeprefix("La fórmula no es válida: "), "posicion": None, "muestras": []}
    temporal = ColumnaProyecto(clave=clave, titulo=nombre, tipo="formula", orden=10**6, config={"formula": texto})
    columnas = [c for c in proyecto.columnas if c.clave != clave] + [temporal]
    calc = calcular(proyecto, columnas, variables)
    muestras = [{"item_id": it.id, "numero": it.numero, "descripcion": it.descripcion, "valor": fm.a_json(calc[it.id][clave])}
                for it in _items(proyecto)[:cuantas]]
    return {"ok": True, "error": None, "posicion": None, "muestras": muestras}


def variables_para_excel(proyecto: Proyecto, variables: Callable[[Item, set[str]], dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """{id de ítem: {costo directo/materiales/mano de obra/equipo/gastos generales/utilidad/impuestos: texto decimal}} de lo que usan las fórmulas: el Excel los lleva en
    columnas auxiliares ocultas (esos valores salen del APU y no existen como columna en la hoja). Vacío si ninguna fórmula los usa."""
    pedidas: set[str] = set()
    for c in proyecto.columnas:
        if c.tipo != "formula":
            continue
        try:
            pedidas |= {_k(n) for n, _ in fm.referencias(fm.leer_formula(c.config.get("formula", "")))}
        except fm.ErrorFormula:
            continue
    # Solo las variables del sistema: una columna propia que ya se llamaba «Utilidad» no es del APU (ver `_es_variable`)
    por_titulo = {_k(c.titulo): c for c in proyecto.columnas}
    pedidas = {k for k in pedidas if _es_variable(k, por_titulo)} & {"costo directo", "materiales", "mano de obra", "equipo", "gastos generales", "utilidad", "impuestos"}
    if not pedidas:
        return {}
    return {it.id: {k: fm.a_json(v) for k, v in variables(it, pedidas).items() if k in pedidas} for it in _items(proyecto)}


def ayuda() -> dict[str, Any]:
    """Lo que el editor de fórmulas muestra: funciones con su ejemplo y valores propios de cada fila."""
    return {
        "variables": [{"nombre": v, "ayuda": _AYUDA_VARIABLES[v]} for v in VARIABLES],
        "funciones": [{"nombre": f.nombre, "ayuda": f.ayuda, "ejemplo": f.ejemplo, "minimo": f.minimo, "maximo": f.maximo, "agregado": f.agregado, "categoria": fm.categoria(f.nombre)}
                      for f in fm.FUNCIONES.values()],
    }


_AYUDA_VARIABLES = {
    "Cantidad": "Cantidad del ítem.",
    "Precio unitario": "Precio unitario del ítem (el final, con gastos generales, utilidad e impuestos).",
    "Total": "Cantidad × precio unitario.",
    "Costo directo": "Costo directo por unidad: materiales + mano de obra + equipo del APU. Vacío si el ítem no tiene APU completo.",
    "Materiales": "Costo de materiales por unidad, según el APU.",
    "Mano de obra": "Costo de mano de obra por unidad, según el APU: los jornales, sin cargas sociales ni impuestos de mano de obra.",
    "Equipo": "Costo de equipo y herramientas por unidad, según el APU.",
    "Gastos generales": "Gastos generales por unidad, según el modelo de costos del proyecto. Vacío si el precio se escribió a mano o el modelo no tiene esa sección.",
    "Utilidad": "Utilidad por unidad, según el modelo de costos del proyecto. Vacío si el precio se escribió a mano o el modelo no tiene esa sección.",
    "Impuestos": "Impuestos (IT) por unidad, según el modelo de costos del proyecto. Vacío si el precio se escribió a mano o el modelo no tiene esa sección.",
    "Unidad": "Unidad del ítem (texto).",
    "Descripción": "Descripción del ítem (texto).",
}
