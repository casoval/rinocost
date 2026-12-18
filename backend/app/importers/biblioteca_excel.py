"""Importa una biblioteca de APU desde Excel: UNA FILA POR LÍNEA de cada APU.

Columnas (el orden no importa; los nombres se reconocen con variantes):
  APU | Unidad del APU | Tipo | Recurso | Unidad | Cantidad | Precio unitario | Origen del rendimiento | Código
  y, opcionales: Grupo, Fecha, Código/Grupo recurso, Fecha cotización, Cantidad del APU, Costo directo del APU.
La hoja opcional «Recursos» lleva recursos que aún no usa ningún ítem (y datos de los que sí se usan):
  Código | Tipo | Nombre | Grupo | Unidad | Precio unitario | Fecha cotización
- Si la celda "APU" está vacía, la fila sigue en el APU anterior (como en una planilla con celdas combinadas).
- Tipo: material, mano de obra o equipo.
- Cantidad = consumo o rendimiento por unidad del APU (p. ej. kg de cemento por m²).
Nada se corrige en silencio: lo dudoso se reporta como alerta con su número de fila.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO, Optional, Union

from .b1_parser import _clave, normalizar_unidad, parse_cantidad
from .simbolos import clave_nombre as _clave_nombre, limpiar as _limpiar


@dataclass
class AlertaFila:
    nivel: str  # error | advertencia | info
    codigo: str
    mensaje: str
    fila: Optional[int] = None


@dataclass
class LineaImportada:
    tipo: str
    recurso: str
    unidad: str
    cantidad: Optional[Decimal]
    precio_unitario: Optional[Decimal]
    origen_rendimiento: str
    fila: int
    codigo: Optional[str] = None
    grupo: Optional[str] = None
    fecha: Optional[date] = None


@dataclass
class ApuImportado:
    nombre: str
    unidad: str
    codigo: Optional[str]
    fila: int
    lineas: list[LineaImportada] = field(default_factory=list)

    grupo: Optional[str] = None
    fecha: Optional[date] = None
    cantidad: Decimal = Decimal(1)  # para cuántas unidades están escritas las cantidades (hoja unitaria = 1)
    costo_control: Optional[Decimal] = None  # solo para comprobar; el precio siempre se calcula desde los recursos

    @property
    def unidad_normalizada(self) -> str:
        return normalizar_unidad(self.unidad)


@dataclass
class RecursoImportado:
    """Una fila de la hoja «Recursos»: existe en la biblioteca aunque ningún ítem lo use."""
    tipo: str
    nombre: str
    unidad: str
    precio_unitario: Optional[Decimal]
    fila: int
    codigo: Optional[str] = None
    grupo: Optional[str] = None
    fecha: Optional[date] = None


@dataclass
class ResultadoBiblioteca:
    apus: list[ApuImportado] = field(default_factory=list)
    alertas: list[AlertaFila] = field(default_factory=list)
    hoja: str = ""
    recursos: list[RecursoImportado] = field(default_factory=list)

    @property
    def total_lineas(self) -> int:
        return sum(len(a.lineas) for a in self.apus)

    @property
    def hay_errores(self) -> bool:
        return any(a.nivel == "error" for a in self.alertas)


COLUMNAS = ["APU", "Unidad del APU", "Tipo", "Recurso", "Unidad", "Cantidad", "Precio unitario",
            "Origen del rendimiento", "Código", "Grupo", "Fecha", "Código recurso", "Grupo recurso", "Fecha cotización",
            "Cantidad del APU", "Costo directo del APU"]
COLUMNAS_RECURSOS = ["Código", "Tipo", "Nombre", "Grupo", "Unidad", "Precio unitario", "Fecha cotización"]

_ALIAS = {
    "apu": ["apu", "nombredelapu", "analisis", "descripciondelapu", "item", "partida"],
    "unidad_apu": ["unidaddelapu", "unidadapu", "unidaddelitem", "unidaditem", "unidadpartida"],
    "tipo": ["tipo", "tipoderecurso", "categoria", "clase"],
    "recurso": ["recurso", "insumo", "componente", "descripciondelrecurso", "detalle", "material"],
    "unidad": ["unidad", "unidadrecurso", "unidaddelrecurso", "und", "unid"],
    "cantidad": ["cantidad", "cant", "rendimiento", "consumo", "incidencia"],
    "precio": ["preciounitario", "precio", "pu", "costounitario", "costo"],
    "origen": ["origendelrendimiento", "origenrendimiento", "origen", "fuente"],
    "codigo": ["codigo", "cod", "codigoapu"],
}
_ALIAS.update({"grupo": ["grupo", "grupodelitem"], "fecha": ["fecha", "fechadelitem"], "codigo_recurso": ["codigorecurso"],
               "grupo_recurso": ["gruporecurso"], "fecha_cotizacion": ["fechacotizacion", "fechadecotizacion"]})
_ALIAS.update({"cantidad_apu": ["cantidaddelapu", "cantidadapu", "cantidaddelitem", "cantidaditem"],
               "costo_apu": ["costodirectodelapu", "costodirecto", "preciodelapu", "preciodelitem"]})
_ALIAS_RECURSOS = {
    "codigo": ["codigo", "cod", "codigorecurso"],
    "tipo": _ALIAS["tipo"],
    "nombre": ["nombre", "recurso", "insumo", "descripcion", "nombredelrecurso"],
    "grupo": ["grupo", "gruporecurso"],
    "unidad": _ALIAS["unidad"],
    "precio": _ALIAS["precio"],
    "fecha": ["fecha", "fechacotizacion", "fechadecotizacion"],
}
_TIPOS = {
    "material": "material", "materiales": "material", "mat": "material",
    "manodeobra": "mano_obra", "mo": "mano_obra", "obra": "mano_obra", "personal": "mano_obra",
    "equipo": "equipo", "equipos": "equipo", "maquinaria": "equipo", "herramienta": "equipo",
    "herramientas": "equipo", "equipoymaquinaria": "equipo", "equipomaquinaria": "equipo",
}
_ORIGENES = {"biblioteca", "medido", "calculado", "similar", "comunitario", "referencial", "manual"}


def _texto(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return _limpiar(str(v))


def _numero(v: Any) -> tuple[Optional[Decimal], bool]:
    """(valor, legible). Una celda vacía es (None, True); un texto ilegible es (None, False)."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, True
    if isinstance(v, bool):
        return None, False
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v)), True  # str() evita los artefactos binarios del float
    n = parse_cantidad(re.sub(r"(?i)\b(?:bs|usd|\$us)\.?|\$", "", _limpiar(str(v))))  # «Bs 12,50» también se lee
    return n, n is not None


def _dia(v: Any) -> Optional[date]:
    """Fecha de Excel o texto día/mes/año (o año-mes-día). Ilegible o vacía = None."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(_texto(v), formato).date()
        except ValueError:
            pass
    return None


def _detectar_cabecera(filas: list[tuple[int, list[Any]]]) -> Optional[tuple[int, dict[str, int]]]:
    for nfila, celdas in filas[:20]:
        encontrado: dict[str, int] = {}
        for idx, c in enumerate(celdas):
            k = _clave(_texto(c))
            if not k:
                continue
            for campo, alias in _ALIAS.items():
                if k in alias and campo not in encontrado:
                    encontrado[campo] = idx
                    break
        # "Unidad" sola, cuando existe "Unidad del APU", es la unidad del recurso (ya queda así por el orden de alias)
        if "recurso" in encontrado and "cantidad" in encontrado and "apu" in encontrado:
            return nfila, encontrado
    return None


def _fecha_celda(res: ResultadoBiblioteca, v: Any, fila: int, hoja: str = "") -> Optional[date]:
    d = _dia(v)
    if d is None and _texto(v):
        res.alertas.append(AlertaFila("advertencia", "fecha_ilegible",
                                      f"{hoja}Fecha '{_texto(v)}' ilegible (usa día/mes/año): se usa la fecha por defecto.", fila))
    return d


def _leer_recursos(res: ResultadoBiblioteca, filas: list[tuple[int, list[Any]]]) -> None:
    col: Optional[dict[str, int]] = None
    vistos: set[tuple[str, str, str]] = set()
    hoja = "Hoja «Recursos»: "

    def error(codigo: str, mensaje: str, fila: int, nivel: str = "error") -> None:
        res.alertas.append(AlertaFila(nivel, codigo, hoja + mensaje, fila))

    for nfila, fila in filas:
        if col is None:
            encontrado: dict[str, int] = {}
            for idx, c in enumerate(fila):
                k = _clave(_texto(c))
                for campo, alias in _ALIAS_RECURSOS.items():
                    if k in alias and campo not in encontrado:
                        encontrado[campo] = idx
                        break
            if "tipo" in encontrado and "nombre" in encontrado:
                col = encontrado
            continue
        if not any(_texto(c) for c in fila):
            continue
        v = {campo: fila[i] if i < len(fila) else None for campo, i in col.items()}
        nombre = _texto(v.get("nombre"))
        if not nombre:
            error("sin_recurso", "falta el nombre del recurso. Fila omitida.", nfila)
            continue
        tipo = _TIPOS.get(_clave(_texto(v.get("tipo"))))
        if tipo is None:
            error("tipo_desconocido", f"tipo '{_texto(v.get('tipo'))}' no reconocido en '{nombre}'. Fila omitida.", nfila)
            continue
        precio, ok = _numero(v.get("precio"))
        if not ok:
            error("precio_ilegible", f"precio ilegible en '{nombre}': queda pendiente.", nfila, "advertencia")
        if precio is not None and precio < 0:
            error("valor_negativo", f"precio negativo en '{nombre}'. Fila omitida.", nfila)
            continue
        unidad = _texto(v.get("unidad"))[:20]
        clave = (tipo, _clave_nombre(nombre), normalizar_unidad(unidad))
        if clave in vistos:
            error("recurso_repetido", f"'{nombre}' está repetido: se usa la primera fila.", nfila, "advertencia")
            continue
        vistos.add(clave)
        res.recursos.append(RecursoImportado(tipo, nombre, unidad, precio, nfila, _texto(v.get("codigo"))[:40] or None,
                                             _texto(v.get("grupo"))[:100] or None, _fecha_celda(res, v.get("fecha"), nfila, hoja)))
    if col is None and any(any(_texto(c) for c in f) for _, f in filas):
        res.alertas.append(AlertaFila("error", "sin_encabezado", hoja + "faltan los encabezados «Tipo» y «Nombre»."))


def _completar_con_catalogo(res: ResultadoBiblioteca) -> None:
    """Lo que una línea deja vacío (unidad, precio, código, grupo, fecha) se toma de la hoja «Recursos»."""
    catalogo: dict[tuple[str, str], list[RecursoImportado]] = {}
    for r in res.recursos:
        catalogo.setdefault((r.tipo, _clave_nombre(r.nombre)), []).append(r)
    for a in res.apus:
        for l in a.lineas:
            posibles = catalogo.get((l.tipo, _clave_nombre(l.recurso)), [])
            if l.unidad:
                posibles = [r for r in posibles if not r.unidad or normalizar_unidad(r.unidad) == normalizar_unidad(l.unidad)]
            if len(posibles) != 1:
                continue  # no está, o hay varias unidades posibles: no se adivina
            r = posibles[0]
            l.unidad = l.unidad or r.unidad
            if l.precio_unitario is None:
                l.precio_unitario, l.fecha = r.precio_unitario, l.fecha or r.fecha
            l.codigo, l.grupo = l.codigo or r.codigo, l.grupo or r.grupo


def _ajustar_cantidades(res: ResultadoBiblioteca) -> None:
    for a in res.apus:
        if a.cantidad != 1:
            for l in a.lineas:
                if l.cantidad is not None:
                    l.cantidad = (l.cantidad / a.cantidad).quantize(Decimal("0.000001"))
            res.alertas.append(AlertaFila("advertencia", "cantidad_apu_distinta",
                f"'{a.nombre}' estaba escrito para {a.cantidad} unidades: las cantidades de sus recursos se dividieron entre {a.cantidad}.", a.fila))
        if a.costo_control is None:
            continue
        if not a.lineas or any(l.cantidad is None or l.precio_unitario is None for l in a.lineas):
            res.alertas.append(AlertaFila("advertencia", "costo_no_comprobado",
                f"'{a.nombre}': no se pudo comprobar el costo directo (faltan recursos, cantidades o precios). Ese costo no se guarda.", a.fila))
            continue
        suma = sum(l.cantidad * l.precio_unitario for l in a.lineas)
        esperado = a.costo_control / a.cantidad
        if abs(suma - esperado) > Decimal("0.05"):
            res.alertas.append(AlertaFila("advertencia", "costo_distinto",
                f"'{a.nombre}': los recursos suman {suma:.2f} por unidad y tu costo directo es {esperado:.2f}. Se usan los recursos.", a.fila))


def aplicar_fecha(res: ResultadoBiblioteca, por_defecto: date) -> None:
    """Pone fecha a lo que no la trae: primero la que el mismo recurso tenga en otra fila con ese precio; si no, `por_defecto`."""
    todo = [(l.tipo, l.recurso, l) for a in res.apus for l in a.lineas] + [(r.tipo, r.nombre, r) for r in res.recursos]
    u = lambda x: normalizar_unidad(x.unidad)  # el mismo nombre en otra unidad es otro recurso
    conocidas: dict[tuple, date] = {}
    for tipo, nombre, x in todo:
        if x.fecha:
            conocidas.setdefault((tipo, _clave_nombre(nombre), u(x), x.precio_unitario), x.fecha)
    for tipo, nombre, x in todo:
        x.fecha = x.fecha or conocidas.get((tipo, _clave_nombre(nombre), u(x), x.precio_unitario), por_defecto)
    for a in res.apus:
        a.fecha = a.fecha or por_defecto


def _filas_calamine(fuente) -> tuple[list[str], Any]:
    """Lector en Rust (python-calamine): unas 10 veces más rápido que openpyxl con archivos grandes."""
    from python_calamine import CalamineWorkbook

    libro = CalamineWorkbook.from_path(str(fuente)) if isinstance(fuente, (str, Path)) else CalamineWorkbook.from_filelike(fuente)

    def filas(nombre: str) -> list[list[Any]]:
        # calamine da "" en las celdas vacías y 14.0 en los enteros; openpyxl, None y 14. Se unifica para que el resto del lector
        # (y lo que se guarda: «14», no «14.0») no note la diferencia.
        def valor(v: Any) -> Any:
            if v == "":
                return None
            if isinstance(v, float) and v.is_integer():
                return int(v)
            return v

        return [[valor(v) for v in fila] for fila in libro.get_sheet_by_name(nombre).to_python(skip_empty_area=False)]

    return list(libro.sheet_names), filas


def _filas_openpyxl(fuente) -> tuple[list[str], Any]:
    from openpyxl import load_workbook  # import perezoso

    libro = load_workbook(fuente, data_only=True, read_only=True)

    def filas(nombre: str) -> list[list[Any]]:
        return [list(r) for r in libro[nombre].iter_rows(values_only=True)]

    return list(libro.sheetnames), filas


def _abrir_filas(fuente) -> tuple[list[str], Any]:
    """(nombres de hojas, función que da las filas de una hoja). Prueba calamine y, si no está o no puede con el archivo, openpyxl."""
    try:
        return _filas_calamine(fuente)
    except Exception:
        if hasattr(fuente, "seek"):
            fuente.seek(0)
        return _filas_openpyxl(fuente)


def leer_biblioteca_excel(fuente: Union[str, Path, BinaryIO, bytes]) -> ResultadoBiblioteca:
    res = ResultadoBiblioteca()
    if isinstance(fuente, (bytes, bytearray)):
        fuente = io.BytesIO(fuente)
    try:
        nombres, leer = _abrir_filas(fuente)
    except Exception as exc:
        res.alertas.append(AlertaFila("error", "archivo_ilegible", f"No se pudo abrir el Excel (.xlsx): {exc}"))
        return res
    nombre_hoja = "Biblioteca" if "Biblioteca" in nombres else nombres[0]
    res.hoja = nombre_hoja
    filas = list(enumerate(leer(nombre_hoja), start=1))
    extra = next((n for n in nombres if _clave(n) == "recursos"), None)
    filas_extra = list(enumerate(leer(extra), start=1)) if extra else []
    _leer_recursos(res, filas_extra)
    cab = _detectar_cabecera(filas)
    if cab is None and res.recursos:
        return res  # Excel solo con recursos
    if cab is None:
        res.alertas.append(AlertaFila(
            "error", "sin_encabezado",
            "No se encontró la fila de encabezados. Se esperan al menos las columnas APU, Recurso y Cantidad "
            "(descarga la plantilla para ver el formato)."))
        return res
    n_cab, col = cab

    def celda(fila: list[Any], campo: str) -> Any:
        i = col.get(campo)
        return fila[i] if i is not None and i < len(fila) else None

    actual: Optional[ApuImportado] = None
    for nfila, fila in filas:
        if nfila <= n_cab or not any(_texto(c) for c in fila):
            continue
        nombre = _texto(celda(fila, "apu"))
        unidad_fila = _texto(celda(fila, "unidad_apu"))
        otra_unidad = bool(actual and unidad_fila and actual.unidad and normalizar_unidad(unidad_fila) != actual.unidad_normalizada)  # mismo nombre en otra unidad = otro APU
        if nombre and (actual is None or _clave_nombre(nombre) != _clave_nombre(actual.nombre) or otra_unidad or _texto(celda(fila, "codigo")) not in ("", actual.codigo or "")):
            actual = ApuImportado(nombre=nombre, unidad="", codigo=_texto(celda(fila, "codigo")) or None, fila=nfila)
            res.apus.append(actual)
        if actual is None:
            res.alertas.append(AlertaFila("error", "fila_sin_apu", "Fila sin APU: no hay un APU anterior al que pertenezca.", nfila))
            continue
        actual.grupo = actual.grupo or _texto(celda(fila, "grupo")) or None
        actual.fecha = actual.fecha or _fecha_celda(res, celda(fila, "fecha"), nfila)
        cant_apu, ok = _numero(celda(fila, "cantidad_apu"))
        if not ok or (cant_apu is not None and cant_apu <= 0):
            res.alertas.append(AlertaFila("advertencia", "cantidad_apu_invalida",
                                          f"«Cantidad del APU» no válida en '{actual.nombre}': se toma 1.", nfila))
        elif cant_apu is not None:
            actual.cantidad = cant_apu
        control, ok = _numero(celda(fila, "costo_apu"))
        if ok and control is not None:
            actual.costo_control = control
        unidad_apu = _texto(celda(fila, "unidad_apu"))
        if unidad_apu and not actual.unidad:
            actual.unidad = unidad_apu

        recurso = _texto(celda(fila, "recurso"))
        tipo_txt = _texto(celda(fila, "tipo"))
        if not recurso and not tipo_txt and celda(fila, "cantidad") is None:
            continue  # fila que solo repite/define el APU
        if not recurso:
            res.alertas.append(AlertaFila("error", "sin_recurso", f"Falta el nombre del recurso en el APU '{actual.nombre}'.", nfila))
            continue
        tipo = _TIPOS.get(_clave(tipo_txt))
        if tipo is None:
            res.alertas.append(AlertaFila(
                "error", "tipo_desconocido",
                f"Tipo '{tipo_txt}' no reconocido en '{recurso}' (usa material, mano de obra o equipo). Fila omitida.", nfila))
            continue
        cantidad, ok_c = _numero(celda(fila, "cantidad"))
        precio, ok_p = _numero(celda(fila, "precio"))
        if not ok_c:
            res.alertas.append(AlertaFila("advertencia", "cantidad_ilegible", f"Cantidad ilegible en '{recurso}': queda pendiente.", nfila))
        if not ok_p:
            res.alertas.append(AlertaFila("advertencia", "precio_ilegible", f"Precio ilegible en '{recurso}': queda pendiente.", nfila))
        if (cantidad is not None and cantidad < 0) or (precio is not None and precio < 0):
            res.alertas.append(AlertaFila("error", "valor_negativo", f"Valor negativo en '{recurso}'. Fila omitida.", nfila))
            continue
        origen = _clave(_texto(celda(fila, "origen"))) or "biblioteca"
        if origen not in _ORIGENES:
            res.alertas.append(AlertaFila("advertencia", "origen_desconocido",
                                          f"Origen del rendimiento '{_texto(celda(fila, 'origen'))}' no reconocido; se usa 'manual'.", nfila))
            origen = "manual"
        actual.lineas.append(LineaImportada(tipo, recurso, _texto(celda(fila, "unidad")), cantidad, precio, origen, nfila,
                                            _texto(celda(fila, "codigo_recurso"))[:40] or None, _texto(celda(fila, "grupo_recurso"))[:100] or None,
                                            _fecha_celda(res, celda(fila, "fecha_cotizacion"), nfila)))

    _completar_con_catalogo(res)
    _ajustar_cantidades(res)
    vistos: dict[str, int] = {}
    for a in res.apus:
        if not a.lineas:
            res.alertas.append(AlertaFila("advertencia", "apu_sin_lineas", f"El APU '{a.nombre}' no tiene recursos.", a.fila))
        if not a.unidad:
            res.alertas.append(AlertaFila("info", "apu_sin_unidad",
                                          f"El APU '{a.nombre}' no tiene unidad; no se podrá comprobar contra la unidad del B-1.", a.fila))
        k = _clave_nombre(a.nombre) + "|" + normalizar_unidad(a.unidad)
        if k in vistos:
            res.alertas.append(AlertaFila("advertencia", "apu_repetido",
                                          f"El APU '{a.nombre}' ya apareció en la fila {vistos[k]}. Se importan ambos.", a.fila))
        vistos.setdefault(k, a.fila)
    return res


# ---- plantilla descargable -------------------------------------------------------------------------

_EJEMPLO = [
    ("RETIRO DE CIELO RASO DE YESO", "m2", "Mano de obra", "Peón", "h", 0.8, 20, "biblioteca", "A-001", "Obras preliminares", "01/12/2026", "MO-001", "Cuadrilla", "01/12/2026"),
    ("RETIRO DE CIELO RASO DE YESO", "m2", "Equipo", "Herramientas menores", "%", 0.05, 16, "biblioteca", None),
    ("CONTRAPISO DE HORMIGON E=5 CM + EMPEDRADO", "m2", "Material", "Cemento portland", "kg", 17.5, 1.3, "calculado", "A-002"),
    (None, None, "Material", "Arena común", "m3", 0.03, 150, "calculado", None),
    (None, None, "Material", "Grava común", "m3", 0.04, 170, "calculado", None),
    (None, None, "Material", "Piedra manzana", "m3", 0.05, 160, "biblioteca", None),
    (None, None, "Mano de obra", "Albañil", "h", 0.6, 30, "biblioteca", None),
    (None, None, "Mano de obra", "Ayudante", "h", 0.6, 20, "biblioteca", None),
    (None, None, "Equipo", "Mezcladora", "h", 0.15, 25, "biblioteca", None),
]


_EJEMPLO_RECURSOS = [
    ("MAT-010", "Material", "Ladrillo 6 huecos", "Cerámicos", "pza", 1.1, "01/12/2026"),
    ("EQ-005", "Equipo", "Vibradora de concreto", "Maquinaria", "h", 18, None),
]


def hoja_recursos(wb, filas) -> None:
    from openpyxl.styles import Font, PatternFill

    ws = wb.create_sheet("Recursos")
    ws.append(COLUMNAS_RECURSOS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D4F91")
    for fila in filas:
        ws.append(list(fila))
    for letra, ancho in zip("ABCDEFG", [14, 16, 40, 20, 10, 16, 18]):
        ws.column_dimensions[letra].width = ancho
    ws.freeze_panes = "A2"


def crear_plantilla_bytes() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Biblioteca"
    ws.append(COLUMNAS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D4F91")
    inicios = set()
    for fila in _EJEMPLO:
        ws.append(list(fila))
        if fila[0] and fila[0] not in inicios:  # primera fila de cada ítem: cantidad 1
            inicios.add(fila[0])
            ws.cell(ws.max_row, COLUMNAS.index("Cantidad del APU") + 1, 1)
    for i, ancho in enumerate([46, 14, 16, 30, 10, 12, 16, 22, 12, 24, 12, 16, 18, 16, 18, 22], start=1):
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = "A2"
    hoja_recursos(wb, _EJEMPLO_RECURSOS)

    info = wb.create_sheet("Instrucciones")
    for linea in [
        "Una fila por cada recurso de cada APU.",
        "Si la celda APU está vacía, la fila sigue en el APU de arriba.",
        "Tipo: Material, Mano de obra o Equipo.",
        "Cantidad: consumo o rendimiento POR UNIDAD DEL APU (por ejemplo, kg de cemento por m²).",
        "Origen del rendimiento (opcional): biblioteca, medido, calculado, similar, referencial o manual.",
        "Código, grupo y fechas son opcionales. Subgrupos con «/» (Obra gruesa / Hormigones). Fechas como día/mes/año.",
        "Cantidad del APU (opcional): 1 en una hoja unitaria. Si escribes otra, las cantidades de los recursos se dividen entre ella.",
        "Costo directo del APU (opcional): solo sirve para comprobar la suma de materiales, mano de obra y equipo. El precio se calcula en la app.",
        "Hoja «Recursos» (opcional): recursos que todavía no usa ningún ítem. Si uno se usa, lo que dejes vacío en el ítem se toma de ahí.",
        "Si no escribes una fecha, se usa la que elijas al importar (por defecto, la de hoy).",
        "Usa coma o punto para los decimales. Los precios son en bolivianos.",
        "Los valores de las filas de ejemplo son solo ilustrativos: reemplázalos por los tuyos.",
    ]:
        info.append([linea])
    info.column_dimensions["A"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _main(argv: Optional[list[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Lee una biblioteca de APU en Excel, o crea la plantilla.")
    ap.add_argument("xlsx", nargs="?")
    ap.add_argument("--plantilla", help="crear la plantilla en esta ruta")
    args = ap.parse_args(argv)
    if args.plantilla:
        Path(args.plantilla).write_bytes(crear_plantilla_bytes())
        print("Plantilla creada:", args.plantilla)
        return 0
    if not args.xlsx:
        ap.error("indica un .xlsx o usa --plantilla")
    r = leer_biblioteca_excel(args.xlsx)
    print(f"Hoja '{r.hoja}': {len(r.apus)} APU, {r.total_lineas} líneas, {len(r.recursos)} recursos en «Recursos»")
    for a in r.apus:
        print(f"  {a.nombre} [{a.unidad}] — {len(a.lineas)} líneas")
    for al in r.alertas:
        print(f"  [{al.nivel}] fila {al.fila}: {al.mensaje}")
    return 1 if r.hay_errores else 0


if __name__ == "__main__":
    raise SystemExit(_main())
