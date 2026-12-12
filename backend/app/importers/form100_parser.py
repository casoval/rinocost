"""Lector del «Formulario 100» del SICOES (volúmenes de obra en Excel) para las propuestas virtuales.

Cuando la convocatoria se presenta por el RUPE, en SICOES → Convocatorias → «FORM 100» se descarga un Excel con los ítems y
sus volúmenes. Estructura del archivo real (hoja «Volúmenes»):

    A1  VOLÚMENES DE OBRA
    A2  DESCRIPCIÓN DEL PROCESO: <objeto de contratación>
    A3  CUCE: 26-0389-00-1698236-2-1
    A4… #  | Código | Descripción | Unidad | Cantidad       (cabecera con fondo gris)
    A5… 1  | 1045596 | INSTALACION DE FAENAS | GLB | 1.0

A diferencia del B-1 en PDF, aquí cada ítem trae su **código del SICOES**: el RUPE identifica los ítems por ese código, así que se
guarda en `ItemB1.codigo` y se usa al devolver el presupuesto en los formatos del RUPE.

Reglas (las mismas del resto de lectores):
- El archivo manda: descripción, unidad y cantidad no se corrigen; lo dudoso se reporta como alerta con el número del ítem.
- Las columnas se buscan por el nombre de su cabecera, no por posición.
- El Formulario 100 no trae módulos: todos los ítems van en un solo módulo «M01 - PRESUPUESTO GENERAL».
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO, Optional, Union

from openpyxl import load_workbook

from .b1_parser import AlertaB1, ItemB1, ModuloB1, ResultadoB1, normalizar_unidad, parse_cantidad, unidad_conocida

_CUCE = re.compile(r"\d{2}-\d{4}-\d{2}-\d+-\d-\d")
_MODULO_CODIGO, _MODULO_NOMBRE = "M01", "PRESUPUESTO GENERAL"


class ResultadoForm100(ResultadoB1):
    """Igual que el del B-1, más los datos de la convocatoria que trae el encabezado del Excel."""

    def __init__(self, cuce: Optional[str] = None, proceso: Optional[str] = None):
        super().__init__(estrategia="form100")
        self.cuce = cuce
        self.proceso = proceso

    def to_dict(self) -> dict:
        d = super().to_dict()
        d.update({"cuce": self.cuce, "proceso": self.proceso})
        return d


def _clave(texto) -> str:
    t = unicodedata.normalize("NFD", str(texto or ""))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn").lower())


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))  # un código que Excel guardó como 1045596.0 es «1045596»
    return re.sub(r"\s+", " ", str(valor).replace("\u00a0", " ")).strip()


def _cantidad(valor) -> tuple[Optional[Decimal], str]:
    """(valor, texto tal como vino). Un número de Excel pasa por `repr` para no arrastrar ruido binario (49.13 → 49.13)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None, ""
    if isinstance(valor, bool):
        return None, str(valor)
    if isinstance(valor, (int, float, Decimal)):
        d = Decimal(repr(valor)) if isinstance(valor, float) else Decimal(valor)
        return d, format(d.normalize(), "f")
    texto = str(valor).strip()
    return parse_cantidad(texto), texto


def _encabezado(filas: list[list]) -> tuple[Optional[str], Optional[str]]:
    cuce = proceso = None
    for fila in filas:
        for celda in fila:
            t = _texto(celda)
            if not t:
                continue
            k = _clave(t)
            if k.startswith("cuce") and cuce is None:
                m = _CUCE.search(t)
                cuce = m.group(0) if m else (t.split(":", 1)[1].strip() if ":" in t else None)
            elif k.startswith("descripciondelproceso") and proceso is None:
                proceso = t.split(":", 1)[1].strip() if ":" in t else None
    return cuce or None, proceso or None


def _columnas(fila: list) -> Optional[dict[str, int]]:
    """Posiciones de las columnas si esta fila es la cabecera (tiene Código, Descripción, Unidad y Cantidad)."""
    claves = {(_clave(c) or "#"): i for i, c in enumerate(fila) if _texto(c)}  # «#» no deja letras: se guarda como «#»
    if not all(k in claves for k in ("codigo", "descripcion", "unidad", "cantidad")):
        return None
    return {"numero": claves.get("#", claves.get("n", claves.get("nro", -1))), "codigo": claves["codigo"],
            "descripcion": claves["descripcion"], "unidad": claves["unidad"], "cantidad": claves["cantidad"]}


def parse_form100(fuente: Union[str, Path, BinaryIO, bytes]) -> ResultadoForm100:
    import io

    if isinstance(fuente, (bytes, bytearray)):
        fuente = io.BytesIO(fuente)
    libro = load_workbook(fuente, data_only=True, read_only=True)
    try:
        hoja = next((h for h in libro.worksheets if _clave(h.title).startswith("volumen")), libro.worksheets[0])
        filas = [list(f) for f in hoja.iter_rows(values_only=True)]
    finally:
        libro.close()

    inicio, cols = None, None
    for i, fila in enumerate(filas[:30]):
        cols = _columnas(fila)
        if cols:
            inicio = i
            break
    cuce, proceso = _encabezado(filas[: (inicio if inicio is not None else 6)])
    res = ResultadoForm100(cuce, proceso)
    if cols is None or inicio is None:
        res.alertas.append(AlertaB1("error", "sin_cabecera", "No se encontró la fila de títulos (#, Código, Descripción, Unidad, Cantidad). ¿Es el Excel del Formulario 100 del SICOES?"))
        return res
    if not cuce:
        res.alertas.append(AlertaB1("advertencia", "sin_cuce", "El archivo no trae el CUCE de la convocatoria; anótalo a mano en los datos del proyecto."))

    def celda(fila, clave):
        i = cols[clave]
        return fila[i] if 0 <= i < len(fila) else None

    modulo = ModuloB1(_MODULO_CODIGO, _MODULO_NOMBRE, 1)
    codigos: dict[str, int] = {}
    esperado = 1
    for fila in filas[inicio + 1:]:
        cod, desc = _texto(celda(fila, "codigo")), _texto(celda(fila, "descripcion"))
        num_txt, unidad = _texto(celda(fila, "numero")), _texto(celda(fila, "unidad"))
        cant, cant_txt = _cantidad(celda(fila, "cantidad"))
        if not (cod or desc or num_txt or unidad or cant_txt):
            continue  # fila en blanco
        orden = len(modulo.items) + 1
        numero = int(num_txt) if num_txt.isdigit() else orden
        if num_txt and not num_txt.isdigit():
            res.alertas.append(AlertaB1("advertencia", "numero_ilegible", f"El número «{num_txt}» de la fila {orden} no es un entero; se usó {orden}.", orden))
        if numero != esperado:
            res.alertas.append(AlertaB1("advertencia", "numeracion_salteada", f"Se esperaba el ítem {esperado} y viene el {numero}.", numero))
        esperado = numero + 1

        if not cod:
            res.alertas.append(AlertaB1("error", "codigo_faltante", f"El ítem {numero} no tiene código del SICOES: sin él no se puede devolver el presupuesto al RUPE.", numero))
        elif cod in codigos:
            res.alertas.append(AlertaB1("error", "codigo_duplicado", f"El código {cod} del ítem {numero} ya lo usa el ítem {codigos[cod]}.", numero))
        else:
            codigos[cod] = numero
        if not desc:
            res.alertas.append(AlertaB1("error", "descripcion_vacia", f"El ítem {numero} no tiene descripción.", numero))
        if cant is None:
            res.alertas.append(AlertaB1("error", "cantidad_invalida", f"Cantidad ilegible o vacía en el ítem {numero}: «{cant_txt}».", numero))
        elif cant == 0:
            res.alertas.append(AlertaB1("advertencia", "cantidad_cero", f"El ítem {numero} tiene cantidad 0.", numero))
        if not unidad:
            res.alertas.append(AlertaB1("error", "unidad_vacia", f"El ítem {numero} no tiene unidad.", numero))
        elif not unidad_conocida(unidad):
            res.alertas.append(AlertaB1("info", "unidad_desconocida", f"Unidad no reconocida en el ítem {numero}: «{unidad}».", numero))

        modulo.items.append(ItemB1(
            numero=numero, descripcion=desc, descripcion_original=desc, unidad=unidad,
            unidad_normalizada=normalizar_unidad(unidad), cantidad=cant, cantidad_texto=cant_txt,
            orden=orden, pagina=1, modulo_codigo=_MODULO_CODIGO, codigo=cod or None,
        ))
    if modulo.items:
        res.modulos.append(modulo)
    else:
        res.alertas.append(AlertaB1("error", "sin_items", "El archivo no tiene ítems debajo de la fila de títulos."))
    return res
