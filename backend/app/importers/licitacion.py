"""Reconoce los documentos de una licitación (DBC, especificaciones o ambos) y arma lo necesario para el presupuesto.

No depende del nombre del archivo ni de una plantilla: mira el contenido.
- Lista oficial de ítems: tablas con descripción, unidad y cantidad llena (los formularios en blanco no cuentan).
- Especificaciones: bloques que empiezan en «ITEM n» o antes de «Unidad:», dentro o fuera de tablas.
- Cada especificación se une a su ítem por nombre y, si no alcanza, por número.
Todo dato del DBC guarda la frase de donde salió; lo que no se encuentra se dice, no se rellena.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from . import spec_parser as sp
from .b1_parser import AlertaB1, ResultadoB1, _clave, _Constructor, normalizar_unidad, parse_cantidad, unidad_conocida


@dataclass
class Documento:
    nombre: str
    lineas: list[tuple[int, str]]  # (página, texto); en Word la página es 1
    tablas: list[tuple[str, list[list[str]]]]  # (texto que la precede, filas)
    tipo: str = "desconocido"  # dbc_completo | dbc | especificaciones | lista | desconocido
    bloques: list["Bloque"] = field(default_factory=list)
    lista: Optional[ResultadoB1] = None


@dataclass
class Bloque:
    numero: Optional[int]
    titulo: str
    unidad: Optional[str]
    lineas: list[tuple[int, str]]


@dataclass
class Licitacion:
    documentos: list[Documento]
    lista: Optional[ResultadoB1]
    especificaciones: Optional[sp.ResultadoEspecificaciones]
    datos: dict[str, dict]
    recomendaciones: list[AlertaB1]


# ---- Lectura ---------------------------------------------------------------

def _leer_docx(ruta: Path) -> tuple[list, list]:
    import docx
    from docx.oxml.ns import qn

    lineas: list[tuple[int, str]] = []
    tablas: list[list[list[str]]] = []

    def texto(el) -> str:
        partes = [(x.text or "") if x.tag == qn("w:t") else " " for x in el.iter(qn("w:t"), qn("w:tab"), qn("w:br"))]
        return " ".join("".join(partes).split())

    def recorrer(el):
        for ch in el.iterchildren():
            if ch.tag == qn("w:p"):
                estilo = ch.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
                if estilo is not None and re.match(r"(?i)(toc|tdc)\s*\d", estilo.get(qn("w:val"), "")):
                    continue  # entrada del índice, no es contenido
                if any(h.get(qn("w:anchor"), "").startswith("_Toc") for h in ch.findall(qn("w:hyperlink"))):
                    continue
                t = texto(ch)
                if t:
                    lineas.append((1, t))
            elif ch.tag == qn("w:tbl"):
                filas = [tr.findall(qn("w:tc")) for tr in ch.findall(qn("w:tr"))]
                tablas.append((" ".join(t for _, t in lineas[-6:]), [[" ".join(texto(p) for p in c.findall(qn("w:p"))).strip() for c in f] for f in filas]))
                for celdas in filas:
                    simple = len(celdas) > 1 and all(not c.findall(qn("w:tbl")) and len(c.findall(qn("w:p"))) <= 3 for c in celdas)
                    if simple:  # fila de datos: una sola línea
                        lineas.append((1, "| " + " | ".join(texto(c) for c in celdas)))
                    else:  # celda que contiene páginas enteras (especificaciones dentro del DBC)
                        for c in celdas:
                            recorrer(c)
            elif ch.tag == qn("w:sdt"):
                contenido = ch.find(qn("w:sdtContent"))
                if contenido is not None:
                    recorrer(contenido)

    recorrer(docx.Document(str(ruta)).element.body)
    return lineas, tablas


def _leer_pdf(ruta: Path) -> tuple[list, list]:
    import pdfplumber

    lineas, tablas = [], []
    with pdfplumber.open(str(ruta)) as pdf:
        for n, pagina in enumerate(pdf.pages, 1):
            lineas += [(n, " ".join(x.split())) for x in (pagina.extract_text() or "").splitlines() if x.strip()]
            tablas += [("", [[" ".join((c or "").split()) for c in f] for f in t]) for t in pagina.extract_tables()]
    return lineas, tablas


# ---- Lista de ítems --------------------------------------------------------

def _columnas(fila: list[str]) -> Optional[dict]:
    claves = [_clave(c) for c in fila]
    if any(k.startswith(("precio", "potencia", "capacidad", "costo")) for k in claves):
        return None  # formularios de precios y listas de equipo
    def buscar(*opciones):
        return next((i for i, k in enumerate(claves) if k in opciones), None)
    d, u, c = buscar("descripcion", "actividad", "detalle"), buscar("unidad", "und", "unid", "u"), buscar("cantidad", "cant", "total", "volumen")
    if None in (d, u, c):
        return None
    return dict(d=d, u=u, c=c, n=buscar("n", "no", "nro", "item", "numero", "num"))


_TITULO_LISTA = re.compile(r"(?i)vol[uú]men(es)?\s+de\s+(la\s+)?obra|c[oó]mputos?\s+m[eé]tricos|cantidades\s+de\s+obra")
_TITULO_EQUIPO = re.compile(r"(?i)equipo|maquinaria|herramientas|personal")


def _continuacion(fila: list[str], col: dict) -> Optional[list[str]]:
    """Fila de la página siguiente de la lista (sin encabezado y a veces con columnas vacías de más), acomodada a `col`."""
    celdas = [c.strip() for c in fila if c.strip()]
    ancho = max(v for v in col.values() if v is not None) + 1
    out = [""] * ancho
    if len(celdas) == 4 and re.fullmatch(r"\d{1,4}", celdas[0]) and len(celdas[2]) <= 12 and parse_cantidad(celdas[3]) is not None:
        for clave, valor in zip(("n", "d", "u", "c"), celdas):
            if col[clave] is not None:
                out[col[clave]] = valor
        return out
    modulo = [c for c in celdas if c != ">"]
    if len(modulo) == 1 and len(celdas) <= 2 and (celdas[0] == ">" or (modulo[0].isupper() and len(modulo[0]) > 3 and not modulo[0].isdigit())):
        out[col["d"]] = modulo[0]
        return out
    return None


def _filas_de_lista(tablas: list, k: int, inicio: int, col: dict) -> list[list[str]]:
    """Las filas bajo el encabezado y las que siguen en otras tablas (otra página), reconocidas por la numeración correlativa."""
    filas = list(tablas[k][1][inicio + 1:])
    numeros = [int(f[col["n"]].strip()) for f in filas if col["n"] is not None and col["n"] < len(f) and f[col["n"]].strip().isdigit()]
    if not numeros:
        return filas
    ultimo, sin_avance = numeros[-1], 0
    for _, tabla in tablas[k + 1:]:
        antes, modulos = ultimo, []
        for fila in tabla:
            acomodada = _continuacion(fila, col)
            if acomodada is None:
                continue
            if not acomodada[col["c"]]:
                modulos.append(acomodada)
            elif acomodada[col["n"]] == str(ultimo + 1):
                filas += modulos + [acomodada]
                modulos, ultimo = [], ultimo + 1
        sin_avance = 0 if ultimo > antes else sin_avance + 1
        if sin_avance >= 4:  # la lista ya terminó
            break
    return filas


def leer_lista(tablas: list[tuple[str, list[list[str]]]]) -> Optional[ResultadoB1]:
    """La tabla de volúmenes de obra: primero la que va bajo ese título; nunca una lista de equipo."""
    mejor: Optional[ResultadoB1] = None
    mejor_puntaje = (False, 0)
    for k, (contexto, tabla) in enumerate(tablas):
        for inicio, col in ((i, c) for i, c in ((i, _columnas(f)) for i, f in enumerate(tabla)) if c):
            previo = contexto + " " + " ".join(" ".join(f) for f in tabla[max(0, inicio - 5):inicio])
            titulada = bool(_TITULO_LISTA.search(previo))
            if not titulada and _TITULO_EQUIPO.search(previo):
                continue
            con = _Constructor()
            vistos = 0
            for fila in _filas_de_lista(tablas, k, inicio, col):
                if _columnas(fila):
                    break  # empieza otra tabla
                celda = lambda i: fila[i].strip() if i is not None and i < len(fila) else ""
                desc, unidad, cantidad, numero = celda(col["d"]), celda(col["u"]), celda(col["c"]), celda(col["n"])
                m = re.match(r"\d+", numero)
                if desc and unidad and parse_cantidad(cantidad) is not None:
                    vistos += 1
                    con.agregar_item(int(m.group()) if m else vistos, desc, unidad, cantidad, 1)
                elif not unidad and not cantidad:
                    titulo = next((c.strip() for c in fila if len(c.strip()) > 3), "")
                    if m and desc:  # ítem sin unidad ni cantidad: no se pierde
                        vistos += 1
                        con.agregar_item(int(m.group()), desc, "", "", 1)
                        con.alerta("advertencia", "item_incompleto", f"El ítem {m.group()} no tiene unidad ni cantidad en la lista.", int(m.group()))
                    elif titulo:  # fila de módulo
                        mm = re.match(r"(?i)^M(?:OD)?\s*-?\s*0*(\d+)\s*[-–—.:]*\s*(?:MOD\s*\d+\s*)?(.*)$", titulo)
                        codigo = f"M{int(mm.group(1)):02d}" if mm else f"M{len(con.modulos) + 1:02d}"
                        con.abrir_modulo(codigo, (mm.group(2) if mm else titulo).strip() or titulo)
            puntaje = (titulada, vistos)
            if vistos >= 3 and puntaje > mejor_puntaje:
                mejor, mejor_puntaje = con.resultado("tablas_licitacion"), puntaje
    if mejor:
        mejor.modulos = [m for m in mejor.modulos if m.items]  # subtítulos sin ítems
    return mejor


# ---- Especificaciones ------------------------------------------------------

# «Unidad: m2», «Unid. PZA», «UNID-GLB», «UNIDAD DE MEDIDA: M3»
_UNIDAD = re.compile(r"(?i)^unid(?:ad|\.)?(?:\s+de\s+medida)?\s*[.:\-]+\s*([^\s|][^|]{0,14})$")
# «ITEM 4: …», «ITEM N°1 …», «ITEM NRO 2.- …», «ITEM NRO 11-62.- …», «| ITEM -1 | … | glb»
_ITEM = re.compile(r"(?i)^\|?\s*[IÍ]TEM\s*(?:N(?:RO)?\s*[°º.]*\s*)?-?\s*(\d{1,3}(?:\s*[-,y]\s*\d{1,3})*)\s*(?![\d])[\s.:\-–—|]*(.*)$")
_SIN_NUMERO = ("descripcion", "definicion", "materiales", "procedimiento", "formadeejecucion", "medicion", "formadepago")


def _encabezado(lineas: list, i: int) -> Optional[tuple[int, list, str, Optional[str]]]:
    """Si en `i` empieza una especificación: (líneas que ocupa, números, título, unidad)."""
    t = lineas[i][1].strip("* ")
    if re.search(r"\.{4,}", t):  # las líneas del índice llevan puntos
        return None
    mi = _ITEM.match(t)
    if mi and mi.group(2):
        numeros = [int(x) for x in re.findall(r"\d+", mi.group(1))]
        titulo, unidad = mi.group(2), None
        if "|" in titulo:
            titulo, _, unidad = (x.strip() for x in titulo.partition("|"))
        for j in range(i + 1, min(i + 4, len(lineas))):
            siguiente = lineas[j][1].strip("* ")
            if _ITEM.match(siguiente):
                break
            mu = _UNIDAD.match(siguiente)
            if mu:
                return j - i + 1, numeros, titulo, mu.group(1)
        return 1, numeros, titulo, unidad or None
    if i + 1 < len(lineas):
        mu = _UNIDAD.match(lineas[i + 1][1].strip("* "))
        if mu and len(t) <= 160 and not _UNIDAD.match(t) and not _ITEM.match(t):
            return 2, [], t, mu.group(1)
    return None


def leer_bloques(lineas: list[tuple[int, str]]) -> list[Bloque]:
    bloques: list[Bloque] = []
    i = 0
    while i < len(lineas):
        enc = _encabezado(lineas, i)
        if enc:
            salto, numeros, titulo, unidad = enc
            for numero in numeros or [None]:
                bloques.append(Bloque(numero, titulo.strip(" .-*"), unidad and unidad.strip(" .*"), []))
            i += salto
            continue
        if bloques:
            pagina, t = lineas[i]
            plano = re.sub(r"^[\d\s.\-)]+", "", t)
            if len(plano) <= 60 and _clave(plano).startswith(_SIN_NUMERO):
                t = f"1. {plano}"  # la numeración automática de Word no viene en el texto
            bloques[-1].lineas.append((pagina, t))
        i += 1
    # Encabezados seguidos (una especificación para varios ítems) comparten el texto del siguiente.
    for b, siguiente in zip(reversed(bloques[:-1]), reversed(bloques[1:])):
        if not b.lineas:
            b.lineas, b.unidad = siguiente.lineas, b.unidad or siguiente.unidad
    # Un bloque sin ninguna sección reconocible es un índice o una mención suelta.
    return [b for b in bloques if any(x.startswith(("1. ", "2", "3", "4", "5")) and (m := sp._SECCION_RE.match(x)) and sp._tipo_seccion(m.group(2))
                                      for _, x in b.lineas)]


def _parecido(a: str, b: str) -> float:
    return SequenceMatcher(None, _clave(a), _clave(b), autojunk=False).ratio()


def unir(bloques: list[Bloque], lista: Optional[ResultadoB1]) -> tuple[sp.ResultadoEspecificaciones, list[AlertaB1]]:
    """Asigna cada bloque a un ítem (uno a uno, primero los parecidos más claros) y lo lee con el lector de especificaciones."""
    items = lista.items() if lista else []
    pares = []
    for bi, b in enumerate(bloques):
        for it in items:
            p = _parecido(b.titulo, it.descripcion)
            mismo_numero = b.numero == it.numero
            if p >= 0.72 or (mismo_numero and p >= 0.45):
                pares.append((p + (0.15 if mismo_numero else 0), bi, it.numero))
    asignado: dict[int, int] = {}
    usados: set[int] = set()
    for _, bi, numero in sorted(pares, reverse=True):
        if bi not in asignado and numero not in usados:
            asignado[bi] = numero
            usados.add(numero)
    # El mismo trabajo repetido en varios módulos usa la misma especificación.
    por_bloque: dict[int, list[int]] = {bi: [n] for bi, n in asignado.items()}
    repetidos = 0
    for it in items:
        if it.numero in usados or not por_bloque:
            continue
        bi, p = max(((bi, _parecido(bloques[bi].titulo, it.descripcion)) for bi in range(len(bloques))), key=lambda x: x[1])
        if p >= 0.92 and normalizar_unidad(bloques[bi].unidad or it.unidad) == it.unidad_normalizada:
            por_bloque.setdefault(bi, []).append(it.numero)
            usados.add(it.numero)
            repetidos += 1
    lineas: list[tuple[int, str]] = []
    alertas: list[AlertaB1] = []
    if repetidos:
        alertas.append(AlertaB1("info", "especificacion_compartida", f"{repetidos} ítems repetidos usan la especificación de otro ítem con el mismo nombre."))
    for bi, b in enumerate(bloques):
        if not items:
            numeros = [b.numero or bi + 1]
        elif bi in por_bloque:
            numeros = por_bloque[bi]
        else:
            alertas.append(AlertaB1("advertencia", "especificacion_sin_item", f"La especificación «{b.titulo[:120]}» no corresponde a ningún ítem de la lista."))
            continue
        pagina = b.lineas[0][0] if b.lineas else 1
        for numero in numeros:
            lineas.append((pagina, f"ITEM N°{numero} {b.titulo}"))
            if b.unidad:
                lineas.append((pagina, f"Unidad: {b.unidad}"))
            lineas += [x for x in b.lineas if not sp._ITEM_RE.match(x[1])]
    res = sp._parsear(lineas)
    texto = {numero: _materiales_en_prosa(b) for bi, b in enumerate(bloques) for numero in (por_bloque.get(bi, []) if items else [b.numero or bi + 1])}
    for it in res.items:
        if not it.recursos:  # materiales escritos como texto corrido: se conservan para leerlos (la persona y la IA)
            it.caracteristicas += texto.get(it.numero, [])
    return res, alertas


def _materiales_en_prosa(b: Bloque) -> list[str]:
    dentro, partes = False, []
    for _, t in b.lineas:
        m = sp._SECCION_RE.match(t)
        tipo = sp._tipo_seccion(m.group(2)) if m else None
        if tipo:
            dentro = tipo == "materiales"
        elif dentro:
            partes.append(t)
    todo = " ".join(partes)[:3000]
    return ["Materiales según la especificación: " + todo[:280]] + [todo[i:i + 300] for i in range(280, len(todo), 300)] if todo else []


def _items_desde_bloques(bloques: list[Bloque]) -> ResultadoB1:
    """Solo hay especificaciones: se crean los ítems sin cantidad."""
    con = _Constructor()
    for n, b in enumerate(bloques, 1):
        con.agregar_item(n, b.titulo, b.unidad or "", "", 1)
    res = con.resultado("especificaciones")
    res.alertas = [AlertaB1("advertencia", "sin_cantidades",
                            "Los ítems salen de las especificaciones y no tienen cantidades. Sube el DBC o los volúmenes de obra.")]
    return res


# ---- Datos del DBC ---------------------------------------------------------

def _monto(texto: str) -> Decimal:
    if re.search(r"\.\d{2}$", texto):  # 304,894.82
        return Decimal(texto.replace(",", ""))
    return Decimal(texto.replace(".", "").replace(",", "."))


def leer_datos(lineas: list[tuple[int, str]]) -> dict[str, dict]:
    datos: dict[str, dict] = {}
    montos = []
    for i, (pagina, t) in enumerate(lineas):
        antes = " ".join(x for _, x in lineas[max(0, i - 6):i + 1]).lower()
        for m in re.finditer(r"Bs\.?\s*-?\s*(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?(?!\d)|\d{1,3}(?:,\d{3})+\.\d{2})", t):
            valor = _monto(m.group(1))
            if valor % 100000 == 0:  # topes de la norma (200.000, 8.000.000), no el precio de esta obra
                continue
            if "referencial" in antes or "presupuesto" in antes:
                montos.append((valor, pagina, t))
    if montos:
        valor, pagina, frase = montos[0]
        datos["precio_referencial"] = dict(valor=str(valor), pagina=pagina, frase=frase[:300],
                                           otros=sorted({str(v) for v, _, _ in montos if v != valor}))
    for patron in (r"^\|\s*plazo de ejecuci[oó]n[^|]*\|\s*(\d{2,4})\s*d[ií]as",  # la tabla de datos del DBC manda
                   r"plazo[^.|]{0,40}(?:ejecuci[oó]n|construcci[oó]n)[^|]{0,90}?\b(\d{2,4})\s*(?:\([^)]*\)\s*)?d[ií]as\s+calendario"):
        hallado = next(((m, p, t) for p, t in lineas if (m := re.search(patron, t, re.IGNORECASE))), None)
        if hallado:
            datos["plazo_dias"] = dict(valor=hallado[0].group(1), pagina=hallado[1], frase=hallado[2][:300])
            break
    # Filas «| Etiqueta | valor» de los datos del proceso; las casillas marcadas con X van antes de su rótulo.
    for clave, etiqueta in (("entidad", r"nombre de la entidad|entidad convocante"), ("objeto", r"objeto de la contrataci[oó]n"),
                            ("ubicacion", r"localizaci[oó]n de la obra"), ("modalidad", r"modalidad de contrataci[oó]n"),
                            ("adjudicacion", r"forma de adjudicaci[oó]n")):
        for pagina, t in lineas:
            celdas = [c.strip() for c in t.split("|")][1:]
            if len(celdas) < 2 or not re.fullmatch(rf"(?i)(?:{etiqueta})\s*:?", celdas[0]):
                continue
            resto = [c for c in celdas[1:] if c and c != ":"]
            if clave == "adjudicacion":
                resto = resto[resto.index("X") + 1:] if "X" in resto else []
            if resto and len(resto[0]) > 3 and not resto[0].startswith("("):  # «(Indicar…)» es el modelo en blanco
                datos[clave] = dict(valor=resto[0][:300], pagina=pagina, frase=t[:300])
                break
    for clave, patron in (("garantia_adicional_85", r"ochenta y cinco por ciento|85\s*%"), ("error_aritmetico_2", r"dos por ciento \(2%\)|mayor o menor al 2\s*%")):
        hallado = next(((p, t) for p, t in lineas if re.search(patron, t, re.IGNORECASE)), None)
        if hallado:
            datos[clave] = dict(valor="si", pagina=hallado[0], frase=hallado[1][:300])
    return datos


# ---- Conjunto --------------------------------------------------------------

def leer_documento(ruta: str | Path, nombre: Optional[str] = None) -> Documento:
    ruta = Path(ruta)
    nombre = nombre or ruta.name
    ext = Path(nombre).suffix.lower()
    if ext not in (".docx", ".pdf"):
        raise ValueError(f"«{nombre}»: solo se leen archivos Word (.docx) y PDF. Si es un .doc, guárdalo como .docx.")
    lineas, tablas = (_leer_docx if ext == ".docx" else _leer_pdf)(ruta)
    if not lineas:
        raise ValueError(f"«{nombre}»: no tiene texto (¿es un escaneado?). Sube la versión digital o pásalo por OCR.")
    doc = Documento(nombre, lineas, tablas)
    todo = " ".join(t for _, t in lineas).lower()
    es_dbc = sum(x in todo for x in ("documento base de contratación", "proponentes elegibles", "propuesta económica", "descalificación")) >= 2
    doc.lista = leer_lista(tablas)
    doc.bloques = leer_bloques(lineas)
    # Una parte suelta de especificaciones puede traer uno o dos ítems; en un DBC, tan pocos son menciones sueltas.
    hay_esp = len(doc.bloques) >= (3 if es_dbc else 1)
    if not hay_esp:
        doc.bloques = []
    doc.tipo = ("dbc_completo" if es_dbc and hay_esp else "dbc" if es_dbc else "especificaciones" if hay_esp
                else "lista" if doc.lista else "desconocido")
    return doc


def analizar(documentos: list[Documento], propia: Optional[ResultadoB1] = None) -> Licitacion:
    """`propia`: los ítems que el proyecto ya tiene; mandan sobre cualquier lista de los documentos."""
    rec: list[AlertaB1] = []
    con_lista = [] if propia else sorted((d for d in documentos if d.lista), key=lambda d: (not d.tipo.startswith("dbc"), -d.lista.total_items))
    lista = propia or (con_lista[0].lista if con_lista else None)
    for otro in con_lista[1:]:
        if otro.lista.total_items != lista.total_items:
            rec.append(AlertaB1("advertencia", "listas_distintas", f"«{otro.nombre}» trae {otro.lista.total_items} ítems y «{con_lista[0].nombre}» {lista.total_items}. Se usa esta última; comprueba si hay una enmienda."))
    # Si hay un archivo aparte de especificaciones, manda sobre lo que venga dentro del DBC.
    fuentes = [d for d in documentos if d.tipo == "especificaciones"] or [d for d in documentos if d.bloques]
    bloques = [b for d in fuentes for b in d.bloques]
    if lista is None and bloques:
        lista = _items_desde_bloques(bloques)
    especificaciones = None
    if bloques:
        especificaciones, alertas = unir(bloques, lista)
        rec += alertas
        con_esp = especificaciones.por_numero()
        faltan = [it for it in lista.items() if it.numero not in con_esp]
        if faltan:
            rec.append(AlertaB1("advertencia", "items_sin_especificacion", f"{len(faltan)} de {lista.total_items} ítems no tienen especificación: "
                                + ", ".join(f"{it.numero} {it.descripcion[:40]}" for it in faltan[:8]) + ("…" if len(faltan) > 8 else "")))
    elif lista and any(sum(bool(re.search(r"(?i)forma\s+de\s+pago", t)) for _, t in d.lineas) >= 5 for d in documentos):
        rec.append(AlertaB1("error", "especificaciones_no_reconocidas",
                            "El documento parece traer especificaciones técnicas, pero en un formato que no puedo separar por ítem. "
                            "Revísalas en el documento: no quedaron cargadas en el proyecto."))
    elif lista:
        rec.append(AlertaB1("error", "faltan_especificaciones", "No se encontraron especificaciones técnicas. Si te las dieron aparte, súbelas: sin ellas los APU no se pueden verificar."))
    if lista is None:
        rec.append(AlertaB1("error", "sin_lista", "No se encontraron los volúmenes de obra ni especificaciones. No se puede armar el presupuesto con estos archivos."))
    dbcs = [d for d in documentos if d.tipo.startswith("dbc")]
    # En PDF el texto de una celda se corta en varias líneas: las filas de tabla se leen también enteras.
    datos = leer_datos([x for d in dbcs for x in d.lineas + [(1, "| " + " | ".join(c for c in f if c)) for _, t in d.tablas for f in t if len(f) <= 8]]) if dbcs else {}
    if not dbcs:
        rec.append(AlertaB1("advertencia", "falta_dbc", "No se subió el DBC: no se conocen el precio referencial, el plazo ni las causas de descalificación."))
    else:
        pr = datos.get("precio_referencial")
        if pr is None:
            rec.append(AlertaB1("advertencia", "sin_precio_referencial", "No encontré el precio referencial en el DBC. Escríbelo en el proyecto para poder comparar tu total."))
        else:
            if pr["otros"]:
                rec.append(AlertaB1("advertencia", "varios_referenciales", f"El DBC menciona otros montos además de Bs {pr['valor']}: {', '.join(pr['otros'][:4])}. Confirma cuál es el de tu lote."))
            rec.append(AlertaB1("info", "no_superar_referencial", f"Tu propuesta no debe superar el precio referencial de Bs {pr['valor']}."))
        if "plazo_dias" in datos:
            rec.append(AlertaB1("info", "plazo", f"Arma el cronograma dentro de {datos['plazo_dias']['valor']} días calendario."))
        if "garantia_adicional_85" in datos:
            rec.append(AlertaB1("info", "garantia_85", "El DBC menciona el 85 % del precio referencial (garantía adicional). Revísalo antes de ofertar por debajo."))
        if "error_aritmetico_2" in datos:
            rec.append(AlertaB1("info", "aritmetica_2", "El DBC descalifica diferencias aritméticas mayores al 2 %. Verifica el B-1 antes de presentar."))
    if lista:
        raras = [it for it in lista.items() if it.unidad and not unidad_conocida(it.unidad.rstrip("."))
                 and _clave(it.unidad) not in {"km", "jgo", "juego", "conj", "pto", "und", "glb", "pza"}]
        if raras:
            rec.append(AlertaB1("advertencia", "unidades_no_reconocidas", "Unidades por revisar: " + ", ".join(f"ítem {i.numero} «{i.unidad}»" for i in raras[:8])))
    return Licitacion(documentos, lista, especificaciones, datos, rec)
