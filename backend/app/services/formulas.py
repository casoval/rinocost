"""Motor de fórmulas de las columnas propias del presupuesto. Módulo PURO (sin base de datos): lee una fórmula, la valida, la evalúa
con `Decimal` y la traduce a una fórmula de Excel.

Reglas de diseño:
  * NUNCA se usa `eval`: la fórmula se lee con un analizador propio y solo se evalúan las funciones de la lista cerrada `FUNCIONES`.
  * Sintaxis como el Excel en español: separador de argumentos «;», coma o punto decimal, texto entre comillas, `[Nombre de columna]`
    para citar una columna, `%` después de un número (`[Total]*10%`), `&` para unir textos, `=` `<>` `<` `>` `<=` `>=` para comparar.
  * Una fórmula calcula UNA FILA: cita columnas de esa misma fila y, con las funciones «.MODULO» y «.PROYECTO», todos los valores de una
    columna (por ejemplo la incidencia: `[Total]/SUMA.PROYECTO([Total])*100`). No hay referencias a celdas sueltas (B7): eso sería una hoja
    de cálculo aparte y chocaría con los campos bloqueados del B-1.
  * Una celda vacía vale 0 en una cuenta y «» en un texto (igual que Excel). Los errores son valores visibles (`#DIV/0!`…), nunca un
    número inventado, y un error se propaga a lo que dependa de él (salvo `SI.ERROR`).
  * Los límites (largo, profundidad, tamaño de los números) evitan fórmulas que cuelguen el servidor.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, ROUND_UP, Decimal, DivisionByZero, InvalidOperation, Overflow
from typing import Any, Callable, Optional, Union

MAX_LARGO = 500
MAX_PROFUNDIDAD = 30
MAX_ARGUMENTOS = 30
LIMITE = Decimal("1e15")
MAX_TEXTO = 32767  # lo que admite una celda de Excel
_BOLIVIA = timezone(timedelta(hours=-4))  # para HOY(): el servidor puede estar en otra hora

# ---- Errores -------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Err:
    """Un error de cálculo como valor (se muestra en la celda y se propaga)."""
    codigo: str  # #DIV/0! · #VALOR! · #NOMBRE? · #NUM! · #CICLO!
    mensaje: str


class ErrorFormula(Exception):
    """Fórmula mal escrita (se avisa al guardarla, con el lugar del error)."""
    def __init__(self, mensaje: str, pos: Optional[int] = None):
        super().__init__(mensaje)
        self.mensaje, self.pos = mensaje, pos


class _Falla(Exception):
    """Interno: un error de cálculo que corta la evaluación de la celda."""
    def __init__(self, err: Err):
        self.err = err


def _fallar(codigo: str, mensaje: str):
    raise _Falla(Err(codigo, mensaje))


Valor = Union[Decimal, str, bool, None, Err]

# ---- Lector ----------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Token:
    tipo: str  # num | texto | ref | nombre | op | ( | ) | ; | fin
    valor: Any
    ini: int
    fin: int


_OPERADORES = ("<=", ">=", "<>", "+", "-", "*", "/", "^", "&", "=", "<", ">", "%")
_NUMERO = re.compile(r"\d+(?:[.,]\d+)?|[.,]\d+")
_NOMBRE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ_][A-Za-zÁÉÍÓÚÜÑáéíóúüñ_0-9.]*")


def leer(texto: str) -> list[Token]:
    """Divide la fórmula en piezas. Los errores dicen en qué posición están."""
    if len(texto) > MAX_LARGO:
        raise ErrorFormula(f"La fórmula admite hasta {MAX_LARGO} caracteres.")
    toks: list[Token] = []
    i, n = 0, len(texto)
    while i < n:
        c = texto[i]
        if c.isspace():
            i += 1
        elif c == "[":
            j = texto.find("]", i + 1)
            if j < 0:
                raise ErrorFormula("Falta cerrar el corchete ]: el nombre de una columna va entre [ y ].", i)
            nombre = " ".join(texto[i + 1:j].split())
            if not nombre:
                raise ErrorFormula("Hay un [] vacío: escribe el nombre de la columna entre los corchetes.", i)
            toks.append(Token("ref", nombre, i, j + 1))
            i = j + 1
        elif c == '"':
            j, buf = i + 1, []
            while True:
                if j >= n:
                    raise ErrorFormula("Falta cerrar las comillas del texto.", i)
                if texto[j] == '"':
                    if j + 1 < n and texto[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    break
                buf.append(texto[j])
                j += 1
            toks.append(Token("texto", "".join(buf), i, j + 1))
            i = j + 1
        elif c.isdigit() or (c in ".," and i + 1 < n and texto[i + 1].isdigit()):
            m = _NUMERO.match(texto, i)
            assert m is not None
            toks.append(Token("num", Decimal(m.group().replace(",", ".")), i, m.end()))
            i = m.end()
        elif c in "();":
            toks.append(Token(c, c, i, i + 1))
            i += 1
        elif (m := _NOMBRE.match(texto, i)):
            toks.append(Token("nombre", m.group(), i, m.end()))
            i = m.end()
        else:
            op = next((o for o in _OPERADORES if texto.startswith(o, i)), None)
            if op is None:
                raise ErrorFormula(f"No entiendo el carácter «{c}».", i)
            toks.append(Token("op", op, i, i + len(op)))
            i += len(op)
    toks.append(Token("fin", None, n, n))
    return toks


# ---- Árbol ---------------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Num:
    valor: Decimal


@dataclass(frozen=True)
class Texto:
    valor: str


@dataclass(frozen=True)
class Logico:
    valor: bool


@dataclass(frozen=True)
class Ref:
    nombre: str
    ini: int = 0
    fin: int = 0


@dataclass(frozen=True)
class Unario:
    op: str  # - | + | %
    x: Any


@dataclass(frozen=True)
class Binario:
    op: str
    a: Any
    b: Any


@dataclass(frozen=True)
class Llamada:
    nombre: str  # en mayúsculas
    args: tuple
    pos: int = 0


Nodo = Union[Num, Texto, Logico, Ref, Unario, Binario, Llamada]

# Precedencia como en Excel: comparar < unir textos < sumar/restar < multiplicar/dividir < potencia < signo < porcentaje
_NIVELES = [("=", "<>", "<", ">", "<=", ">="), ("&",), ("+", "-"), ("*", "/"), ("^",)]


class _Lector:
    def __init__(self, toks: list[Token]):
        self.t, self.i, self.prof = toks, 0, 0

    @property
    def actual(self) -> Token:
        return self.t[self.i]

    def avanzar(self) -> Token:
        tok = self.t[self.i]
        self.i += 1
        return tok

    def esperar(self, tipo: str, que: str) -> Token:
        if self.actual.tipo != tipo:
            raise ErrorFormula(f"Falta {que}.{_pista_coma(self.t, self.i)}", self.actual.ini)
        return self.avanzar()

    def expresion(self, nivel: int = 0) -> Nodo:
        self.prof += 1
        if self.prof > MAX_PROFUNDIDAD:
            raise ErrorFormula("La fórmula está demasiado anidada.", self.actual.ini)
        try:
            if nivel >= len(_NIVELES):
                return self.unario()
            izq = self.expresion(nivel + 1)
            while self.actual.tipo == "op" and self.actual.valor in _NIVELES[nivel]:
                op = self.avanzar().valor
                izq = Binario(op, izq, self.expresion(nivel + 1))  # izquierda a derecha, como Excel (también la potencia)
            return izq
        finally:
            self.prof -= 1

    def unario(self) -> Nodo:
        if self.actual.tipo == "op" and self.actual.valor in ("-", "+"):
            op = self.avanzar().valor
            self.prof += 1
            if self.prof > MAX_PROFUNDIDAD:
                raise ErrorFormula("La fórmula está demasiado anidada.", self.actual.ini)
            try:
                return Unario(op, self.unario())
            finally:
                self.prof -= 1
        x = self.primario()
        while self.actual.tipo == "op" and self.actual.valor == "%":
            self.avanzar()
            x = Unario("%", x)
        return x

    def primario(self) -> Nodo:
        tok = self.actual
        if tok.tipo == "num":
            self.avanzar()
            return Num(tok.valor)
        if tok.tipo == "texto":
            self.avanzar()
            return Texto(tok.valor)
        if tok.tipo == "ref":
            self.avanzar()
            return Ref(tok.valor, tok.ini, tok.fin)
        if tok.tipo == "(":
            self.avanzar()
            x = self.expresion()
            self.esperar(")", "cerrar el paréntesis )")
            return x
        if tok.tipo == "nombre":
            self.avanzar()
            nombre = tok.valor.upper()
            if self.actual.tipo == "(":
                self.avanzar()
                args: list[Nodo] = []
                if self.actual.tipo != ")":
                    while True:
                        args.append(self.expresion())
                        if len(args) > MAX_ARGUMENTOS:
                            raise ErrorFormula(f"{nombre} admite hasta {MAX_ARGUMENTOS} argumentos.", tok.ini)
                        if self.actual.tipo == ";":
                            self.avanzar()
                            continue
                        break
                self.esperar(")", f"cerrar el paréntesis ) de {nombre}")
                return Llamada(nombre, tuple(args), tok.ini)
            if nombre in ("VERDADERO", "FALSO"):
                return Logico(nombre == "VERDADERO")
            raise ErrorFormula(f"«{tok.valor}» no se entiende. Si es una columna, escríbela entre corchetes: [{tok.valor}]; si es una función, "
                               "le falta el paréntesis (por ejemplo SUMA(...)).", tok.ini)
        if tok.tipo == "fin":
            raise ErrorFormula("La fórmula está incompleta.", tok.ini)
        raise ErrorFormula(f"No esperaba «{tok.valor}» aquí.", tok.ini)


def _pista_coma(toks: list[Token], i: int) -> str:
    """Dos números seguidos casi siempre son argumentos separados con coma (estilo inglés): «SUMA(1,2)» se lee como 1,2."""
    if 0 < i < len(toks) and toks[i].tipo == "num" and toks[i - 1].tipo == "num":
        return " Los argumentos se separan con punto y coma (;): la coma es la del decimal (por ejemplo 12,5)."
    return ""


def leer_formula(texto: str) -> Nodo:
    """Texto → árbol. Admite un «=» inicial. ErrorFormula si está mal escrita."""
    t = (texto or "").strip()
    if t.startswith("="):
        t = t[1:]
    if not t.strip():
        raise ErrorFormula("Escribe la fórmula.")
    lector = _Lector(leer(t))
    nodo = lector.expresion()
    if lector.actual.tipo != "fin":
        raise ErrorFormula(f"No esperaba «{lector.actual.valor}» aquí.{_pista_coma(lector.t, lector.i)}", lector.actual.ini)
    _revisar_llamadas(nodo)
    return nodo


def normalizar(texto: str) -> str:
    """La fórmula sin el «=» inicial ni espacios sobrantes (como se guarda)."""
    t = (texto or "").strip()
    return t[1:].strip() if t.startswith("=") else t


# ---- Funciones ---------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Funcion:
    nombre: str
    minimo: int
    maximo: Optional[int]  # None = sin tope
    ayuda: str
    ejemplo: str
    excel: Optional[str] = None  # nombre en Excel (en inglés); None = se traduce a mano
    agregado: Optional[str] = None  # modulo | proyecto: recibe columnas enteras
    columnas: tuple = (0,)  # en un agregado, qué argumentos son una columna entera (los demás son un valor de la fila)


def _lista(*especificaciones: tuple) -> dict[str, Funcion]:
    return {e[0]: Funcion(*e) for e in especificaciones}


FUNCIONES: dict[str, Funcion] = _lista(
    ("SUMA", 1, None, "Suma los números (ignora textos y celdas vacías).", "SUMA([Materiales]; [Mano de obra]; [Equipo])", "SUM"),
    ("PROMEDIO", 1, None, "Promedio de los números (ignora celdas vacías).", "PROMEDIO([A]; [B])", "AVERAGE"),
    ("MAX", 1, None, "El mayor.", "MAX([A]; [B])", "MAX"),
    ("MIN", 1, None, "El menor.", "MIN([A]; [B])", "MIN"),
    ("CONTAR", 1, None, "Cuántos son números.", "CONTAR([A]; [B]; [C])", "COUNT"),
    ("ABS", 1, 1, "Valor sin signo.", "ABS([Diferencia])", "ABS"),
    ("REDONDEAR", 2, 2, "Redondea a N decimales (0,5 sube).", "REDONDEAR([Total]; 0)", "ROUND"),
    ("REDONDEAR.MAS", 2, 2, "Redondea hacia arriba (lejos del cero).", "REDONDEAR.MAS([Cantidad]; 0)", "ROUNDUP"),
    ("REDONDEAR.MENOS", 2, 2, "Redondea hacia abajo (hacia el cero).", "REDONDEAR.MENOS([Total]; 1)", "ROUNDDOWN"),
    ("ENTERO", 1, 1, "Parte entera (hacia abajo).", "ENTERO([Cantidad])", "INT"),
    ("POTENCIA", 2, 2, "Elevar a una potencia.", "POTENCIA([Largo]; 2)", "POWER"),
    ("RAIZ", 1, 1, "Raíz cuadrada.", "RAIZ([Area])", "SQRT"),
    ("RESIDUO", 2, 2, "Resto de una división.", "RESIDUO([Cantidad]; 5)", "MOD"),
    ("SI", 2, 3, "Si se cumple, un valor; si no, otro (o vacío).", "SI([Estado]=\"Comprado\"; [Total]; 0)", "IF"),
    ("SI.ERROR", 2, 2, "Si el primero da error, el segundo.", "SI.ERROR([Total]/[Cantidad]; 0)", "IFERROR"),
    ("Y", 1, None, "Verdadero si todo se cumple.", "Y([Total]>1000; [Revisado])", "AND"),
    ("O", 1, None, "Verdadero si algo se cumple.", "O([Estado]=\"A\"; [Estado]=\"B\")", "OR"),
    ("NO", 1, 1, "Invierte verdadero y falso.", "NO([Revisado])", "NOT"),
    ("ESBLANCO", 1, 1, "Verdadero si la celda está vacía.", "ESBLANCO([Costo real])", "ISBLANK"),
    ("ESNUMERO", 1, 1, "Verdadero si es un número.", "ESNUMERO([Costo real])", "ISNUMBER"),
    ("CONCATENAR", 1, None, "Une textos.", "CONCATENAR([Descripción]; \" - \"; [Estado])", "CONCATENATE"),
    ("LARGO", 1, 1, "Cantidad de caracteres de un texto.", "LARGO([Observaciones])", "LEN"),
    ("MAYUSCULA", 1, 1, "Texto en MAYÚSCULAS.", "MAYUSCULA([Estado])", "UPPER"),
    ("SI.CONJUNTO", 2, None, "Primer resultado cuya condición se cumple (vacío si ninguna).", "SI.CONJUNTO([Total]>10000; \"Alto\"; [Total]>1000; \"Medio\"; VERDADERO; \"Bajo\")", "IF"),
    ("CAMBIAR", 3, None, "Según el valor, devuelve un resultado; el último suelto es «si no».", "CAMBIAR([Estado]; \"Comprado\"; 1; \"Pendiente\"; 0; -1)", "IF"),
    ("CONTIENE", 2, 2, "Verdadero si el texto contiene a otro (sin importar mayúsculas).", "CONTIENE([Descripción]; \"hormig\")", "ISNUMBER"),
    ("TECHO", 1, 2, "Sube al múltiplo indicado (si no, al entero).", "TECHO([Cantidad]; 5)", "INT"),
    ("PISO", 1, 2, "Baja al múltiplo indicado (si no, al entero).", "PISO([Cantidad]; 5)", "INT"),
    ("REDONDEAR.MULTIPLO", 2, 2, "Redondea al múltiplo más cercano.", "REDONDEAR.MULTIPLO([Total]; 10)", "ROUND"),
    ("PI", 0, 0, "El número π.", "PI()*POTENCIA([Radio]; 2)", "PI"),
    ("MEDIANA", 1, None, "El valor del medio.", "MEDIANA([A]; [B]; [C])", "MEDIAN"),
    ("DESVEST", 1, None, "Desviación estándar (muestra).", "DESVEST([A]; [B]; [C])", "STDEV"),
    ("MINUSCULA", 1, 1, "Texto en minúsculas.", "MINUSCULA([Estado])", "LOWER"),
    ("NOMPROPIO", 1, 1, "La Primera Letra De Cada Palabra En Mayúscula.", "NOMPROPIO([Descripción])", "PROPER"),
    ("RECORTAR", 1, 1, "Quita los espacios que sobran.", "RECORTAR([Observaciones])", "TRIM"),
    ("IZQUIERDA", 1, 2, "Los primeros caracteres.", "IZQUIERDA([Descripción]; 10)", "LEFT"),
    ("DERECHA", 1, 2, "Los últimos caracteres.", "DERECHA([Observaciones]; 4)", "RIGHT"),
    ("EXTRAE", 3, 3, "Caracteres desde una posición.", "EXTRAE([Descripción]; 1; 8)", "MID"),
    ("SUSTITUIR", 3, 3, "Reemplaza un texto por otro.", "SUSTITUIR([Estado]; \"Comprado\"; \"OK\")", "SUBSTITUTE"),
    ("ENCONTRAR", 2, 3, "Posición de un texto dentro de otro (distingue mayúsculas).", "SI.ERROR(ENCONTRAR(\"H21\"; [Descripción]); 0)", "FIND"),
    # Fechas: se escriben y devuelven como AAAA-MM-DD. En Excel salen con sus valores ya calculados.
    ("HOY", 0, 0, "La fecha de hoy (hora de Bolivia).", "DIAS([Entrega]; HOY())"),
    ("FECHA", 3, 3, "Arma una fecha con año, mes y día.", "FECHA(2026; 12; 31)"),
    ("DIAS", 2, 2, "Días entre dos fechas (final; inicial).", "DIAS([Entrega]; HOY())"),
    ("DIAS.LAB", 2, 2, "Días de lunes a viernes entre dos fechas, contando ambas (inicial; final). No descuenta feriados.", "DIAS.LAB([Inicio]; [Entrega])"),
    ("SUMAR.DIAS", 2, 2, "La fecha que resulta de sumar días.", "SUMAR.DIAS([Pedido]; 15)"),
    ("AÑO", 1, 1, "El año de una fecha.", "AÑO([Entrega])"),
    ("MES", 1, 1, "El mes (1 a 12).", "MES([Entrega])"),
    ("DIA", 1, 1, "El día del mes.", "DIA([Entrega])"),
    # Agregados: reciben UNA columna entera (de todo el módulo del ítem o de todo el proyecto)
    ("SUMA.MODULO", 1, 1, "Suma de una columna en el módulo del ítem.", "[Total]/SUMA.MODULO([Total])*100", None, "modulo"),
    ("SUMA.PROYECTO", 1, 1, "Suma de una columna en todo el proyecto.", "[Total]/SUMA.PROYECTO([Total])*100", None, "proyecto"),
    ("PROMEDIO.MODULO", 1, 1, "Promedio de una columna en el módulo.", "[Total]-PROMEDIO.MODULO([Total])", None, "modulo"),
    ("PROMEDIO.PROYECTO", 1, 1, "Promedio de una columna en el proyecto.", "[Precio unitario]-PROMEDIO.PROYECTO([Precio unitario])", None, "proyecto"),
    ("MAX.MODULO", 1, 1, "El mayor de una columna en el módulo.", "[Total]/MAX.MODULO([Total])", None, "modulo"),
    ("MAX.PROYECTO", 1, 1, "El mayor de una columna en el proyecto.", "[Total]/MAX.PROYECTO([Total])", None, "proyecto"),
    ("MIN.MODULO", 1, 1, "El menor de una columna en el módulo.", "[Total]-MIN.MODULO([Total])", None, "modulo"),
    ("MIN.PROYECTO", 1, 1, "El menor de una columna en el proyecto.", "[Total]-MIN.PROYECTO([Total])", None, "proyecto"),
    ("CONTAR.MODULO", 1, 1, "Cuántos números tiene una columna en el módulo.", "CONTAR.MODULO([Costo real])", None, "modulo"),
    ("CONTAR.PROYECTO", 1, 1, "Cuántos números tiene una columna en el proyecto.", "CONTAR.PROYECTO([Costo real])", None, "proyecto"),
    ("SUMAR.SI.MODULO", 3, 3, 'Suma una columna solo donde otra cumple, en el módulo.', 'SUMAR.SI.MODULO([Unidad]; "m3"; [Total])', None, "modulo", (0, 2)),
    ("CONTAR.SI.MODULO", 2, 2, 'Cuántos ítems de el módulo cumplen.', 'CONTAR.SI.MODULO([Total]; ">1000")', None, "modulo", (0,)),
    ("PROMEDIO.SI.MODULO", 3, 3, 'Promedio de una columna donde otra cumple, en el módulo.', 'PROMEDIO.SI.MODULO([Unidad]; [Unidad]; [Precio unitario])', None, "modulo", (0, 2)),
    ("RANGO.MODULO", 1, 1, 'Puesto del ítem en el módulo (1 = el mayor).', 'RANGO.MODULO([Total])', None, "modulo", (0,)),
    ("ACUMULADO.MODULO", 1, 1, 'Suma desde el primer ítem de el módulo hasta este.', 'ACUMULADO.MODULO([Total])', None, "modulo", (0,)),
    ("MEDIANA.MODULO", 1, 1, 'El valor del medio de una columna en el módulo.', 'MEDIANA.MODULO([Precio unitario])', None, "modulo", (0,)),
    ("DESVEST.MODULO", 1, 1, 'Desviación estándar de una columna en el módulo.', 'DESVEST.MODULO([Precio unitario])', None, "modulo", (0,)),
    ("SUMAR.SI.PROYECTO", 3, 3, 'Suma una columna solo donde otra cumple, en el proyecto.', 'SUMAR.SI.PROYECTO([Unidad]; "m3"; [Total])', None, "proyecto", (0, 2)),
    ("CONTAR.SI.PROYECTO", 2, 2, 'Cuántos ítems de el proyecto cumplen.', 'CONTAR.SI.PROYECTO([Total]; ">1000")', None, "proyecto", (0,)),
    ("PROMEDIO.SI.PROYECTO", 3, 3, 'Promedio de una columna donde otra cumple, en el proyecto.', 'PROMEDIO.SI.PROYECTO([Unidad]; [Unidad]; [Precio unitario])', None, "proyecto", (0, 2)),
    ("RANGO.PROYECTO", 1, 1, 'Puesto del ítem en el proyecto (1 = el mayor).', 'RANGO.PROYECTO([Total])', None, "proyecto", (0,)),
    ("ACUMULADO.PROYECTO", 1, 1, 'Suma desde el primer ítem de el proyecto hasta este.', 'ACUMULADO.PROYECTO([Total])', None, "proyecto", (0,)),
    ("MEDIANA.PROYECTO", 1, 1, 'El valor del medio de una columna en el proyecto.', 'MEDIANA.PROYECTO([Precio unitario])', None, "proyecto", (0,)),
    ("DESVEST.PROYECTO", 1, 1, 'Desviación estándar de una columna en el proyecto.', 'DESVEST.PROYECTO([Precio unitario])', None, "proyecto", (0,)),
)

_CATEGORIAS = {
    "Condiciones": "SI SI.ERROR SI.CONJUNTO CAMBIAR Y O NO ESBLANCO ESNUMERO CONTIENE",
    "Números": "SUMA PROMEDIO MAX MIN CONTAR MEDIANA DESVEST ABS REDONDEAR REDONDEAR.MAS REDONDEAR.MENOS REDONDEAR.MULTIPLO TECHO PISO ENTERO POTENCIA RAIZ RESIDUO PI",
    "Texto": "CONCATENAR LARGO MAYUSCULA MINUSCULA NOMPROPIO RECORTAR IZQUIERDA DERECHA EXTRAE SUSTITUIR ENCONTRAR",
    "Fechas": "HOY FECHA DIAS DIAS.LAB SUMAR.DIAS AÑO MES DIA",
}
_DE_FECHA = frozenset(_CATEGORIAS["Fechas"].split())


def categoria(nombre: str) -> str:
    """Grupo en el que el editor muestra la función."""
    f = FUNCIONES[nombre]
    if f.agregado:
        return "De todo el módulo" if f.agregado == "modulo" else "De todo el proyecto"
    return next(c for c, nombres in _CATEGORIAS.items() if nombre in nombres.split())

_AGREGADOS_BASE = {"SUMA": "SUM", "PROMEDIO": "AVERAGE", "MAX": "MAX", "MIN": "MIN", "CONTAR": "COUNT", "MEDIANA": "MEDIAN", "DESVEST": "STDEV"}
_CONDICIONALES = ("SUMAR.SI", "CONTAR.SI", "PROMEDIO.SI")
_OPERADOR_CRITERIO = re.compile(r"^(<=|>=|<>|<|>|=)\s*(.*)$", re.S)


def _criterio_escrito(nodo: Nodo) -> Optional[tuple[str, Valor]]:
    """Un criterio escrito en la fórmula que empieza con un operador (">1000", "<>Anulado") → (operador, valor). Si no, None: se
    compara por igualdad. Solo vale para texto ESCRITO: lo que venga de una celda se compara tal cual (así Excel puede hacer lo mismo)."""
    if not isinstance(nodo, Texto) or not (m := _OPERADOR_CRITERIO.match(nodo.valor)):
        return None
    op, resto = m.group(1), m.group(2).strip()
    try:
        v: Valor = Decimal(resto.replace(",", "."))
        if not v.is_finite():
            v = resto
    except InvalidOperation:
        v = resto
    return op, v


def _revisar_llamadas(nodo: Nodo) -> None:
    """Funciones que existen y con la cantidad de argumentos correcta (se revisa al guardar, no al calcular)."""
    if isinstance(nodo, Llamada):
        f = FUNCIONES.get(nodo.nombre)
        if f is None:
            cercanas = [n for n in FUNCIONES if n.startswith(nodo.nombre[:3])][:4]
            ayuda = f" ¿Quisiste decir {', '.join(cercanas)}?" if cercanas else ""
            raise ErrorFormula(f"No existe la función «{nodo.nombre}».{ayuda}", nodo.pos)
        n = len(nodo.args)
        if n < f.minimo or (f.maximo is not None and n > f.maximo):
            esperado = f"{f.minimo}" if f.maximo == f.minimo else (f"al menos {f.minimo}" if f.maximo is None else f"entre {f.minimo} y {f.maximo}")
            raise ErrorFormula(f"{nodo.nombre} necesita {esperado} {'argumento' if f.minimo == f.maximo == 1 else 'argumentos'} y tiene {n}.", nodo.pos)
        if f.agregado and not all(isinstance(nodo.args[i], Ref) for i in f.columnas):
            cuales = "UNA columna entera" if f.columnas == (0,) else "columnas enteras"
            raise ErrorFormula(f"{nodo.nombre} trabaja sobre {cuales}: escribe solo el nombre entre corchetes, por ejemplo {f.ejemplo}.", nodo.pos)
        if nodo.nombre == "SI.CONJUNTO" and n % 2:
            raise ErrorFormula("SI.CONJUNTO va en parejas: condición; resultado.", nodo.pos)
        if nodo.nombre.rsplit(".", 1)[0] in _CONDICIONALES:
            c = _criterio_escrito(nodo.args[1])
            if c and c[0] not in ("=", "<>") and not isinstance(c[1], Decimal):
                raise ErrorFormula(f"Con «{c[0]}» el criterio debe ser un número, por ejemplo \"{c[0]}1000\".", nodo.pos)
    for hijo in _hijos(nodo):
        _revisar_llamadas(hijo)


def _hijos(nodo: Nodo) -> tuple:
    if isinstance(nodo, Unario):
        return (nodo.x,)
    if isinstance(nodo, Binario):
        return (nodo.a, nodo.b)
    if isinstance(nodo, Llamada):
        return nodo.args
    return ()


def referencias(nodo: Nodo) -> list[tuple[str, bool]]:
    """Columnas que cita la fórmula: [(nombre, es_agregado)], sin repetir."""
    vistas: dict[tuple[str, bool], None] = {}

    def ir(n: Nodo, agregado: bool = False) -> None:
        if isinstance(n, Ref):
            vistas[(n.nombre, agregado)] = None
        elif isinstance(n, Llamada):
            f = FUNCIONES.get(n.nombre)
            for i, a in enumerate(n.args):
                ir(a, bool(f and f.agregado and i in f.columnas))
        else:
            for h in _hijos(n):
                ir(h)
    ir(nodo)
    return list(vistas)


def renombrar_referencia(texto: str, viejo: str, nuevo: str) -> str:
    """Cambia [viejo] por [nuevo] en el texto de una fórmula (sin importar mayúsculas), respetando todo lo demás."""
    try:
        toks = leer(texto)
    except ErrorFormula:
        return texto
    salida, pos = [], 0
    for t in toks:
        if t.tipo == "ref" and t.valor.casefold() == viejo.casefold():
            salida += [texto[pos:t.ini], f"[{nuevo}]"]
            pos = t.fin
    salida.append(texto[pos:])
    return "".join(salida)


# ---- Evaluación ---------------------------------------------------------------------------------------------------------------------------


class Entorno:
    """De dónde saca la fórmula los valores. Lo implementa quien calcula el proyecto (ver columnas.py)."""

    def valor(self, nombre: str) -> Valor:  # el valor de una columna en la fila actual
        raise NotImplementedError

    def columna(self, nombre: str, ambito: str) -> list[Valor]:  # todos los valores de una columna (ambito: modulo | proyecto)
        raise NotImplementedError

    def posicion(self, ambito: str) -> int:  # lugar de la fila actual dentro de `columna(…, ambito)`, desde 0
        raise NotImplementedError


def _redondear_dec(d: Decimal, decimales: int, modo: str) -> Decimal:
    q = Decimal(1).scaleb(-decimales)
    return d.quantize(q, rounding=modo)


def _comprobar(d: Decimal) -> Decimal:
    if not d.is_finite() or abs(d) >= LIMITE:
        _fallar("#NUM!", "El resultado es demasiado grande.")
    return d


def _num(v: Valor, desde: str = "") -> Decimal:
    """Valor → número para una cuenta: vacío = 0; verdadero/falso = 1/0; un texto solo si es un número escrito."""
    if isinstance(v, Err):
        raise _Falla(v)
    if v is None:
        return Decimal(0)
    if isinstance(v, bool):
        return Decimal(1 if v else 0)
    if isinstance(v, Decimal):
        return v
    t = str(v).strip().replace(",", ".")
    try:
        return Decimal(t)
    except InvalidOperation:
        _fallar("#VALOR!", f"«{v}» es un texto y aquí se necesita un número.")
    raise AssertionError


def _texto(v: Valor) -> str:
    if isinstance(v, Err):
        raise _Falla(v)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "VERDADERO" if v else "FALSO"
    if isinstance(v, Decimal):
        t = format(v.normalize(), "f")
        return t
    return str(v)


def _logico(v: Valor) -> bool:
    if isinstance(v, Err):
        raise _Falla(v)
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, Decimal):
        return v != 0
    t = str(v).strip().casefold()
    if t in ("verdadero", "true"):
        return True
    if t in ("falso", "false"):
        return False
    _fallar("#VALOR!", f"«{v}» no es verdadero ni falso.")
    raise AssertionError


def _comparar(op: str, a: Valor, b: Valor) -> bool:
    for v in (a, b):
        if isinstance(v, Err):
            raise _Falla(v)
    # texto contra texto: sin importar mayúsculas; número contra número; si no, el vacío se parece al otro lado
    if a is None:
        a = "" if isinstance(b, str) else (False if isinstance(b, bool) else Decimal(0))
    if b is None:
        b = "" if isinstance(a, str) else (False if isinstance(a, bool) else Decimal(0))
    if isinstance(a, str) and isinstance(b, str):
        x, y = a.casefold(), b.casefold()
    elif isinstance(a, bool) and isinstance(b, bool):
        x, y = a, b
    elif isinstance(a, (Decimal, bool)) and isinstance(b, (Decimal, bool)):
        x, y = _num(a), _num(b)
    else:  # texto contra número: se comparan como en Excel, el texto es siempre mayor; solo = y <> tienen sentido
        x, y = (1, 0) if isinstance(a, str) else (0, 1)
        if op in ("=", "<>"):
            return op == "<>"
    return {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]  # type: ignore[operator]


def evaluar(nodo: Nodo, entorno: Entorno) -> Valor:
    """Evalúa una celda. Nunca lanza por un error de cálculo: lo devuelve como `Err`."""
    try:
        return _ev(nodo, entorno)
    except _Falla as f:
        return f.err
    except (DivisionByZero, ZeroDivisionError):
        return Err("#DIV/0!", "División entre cero.")
    except (InvalidOperation, Overflow, ArithmeticError):
        return Err("#NUM!", "El resultado no es un número válido o es demasiado grande.")


def _ev(n: Nodo, e: Entorno) -> Valor:
    if isinstance(n, Num):
        return n.valor
    if isinstance(n, Texto):
        return n.valor
    if isinstance(n, Logico):
        return n.valor
    if isinstance(n, Ref):
        v = e.valor(n.nombre)
        if isinstance(v, Err):
            raise _Falla(v)
        return v
    if isinstance(n, Unario):
        x = _num(_ev(n.x, e))
        return _comprobar(-x if n.op == "-" else (x / 100 if n.op == "%" else x))
    if isinstance(n, Binario):
        return _binario(n, e)
    if isinstance(n, Llamada):
        return _llamada(n, e)
    raise AssertionError(n)


def _binario(n: Binario, e: Entorno) -> Valor:
    op = n.op
    if op == "&":
        return _texto(_ev(n.a, e)) + _texto(_ev(n.b, e))
    a, b = _ev(n.a, e), _ev(n.b, e)
    if op in ("=", "<>", "<", ">", "<=", ">="):
        return _comparar(op, a, b)
    x, y = _num(a), _num(b)
    if op == "+":
        return _comprobar(x + y)
    if op == "-":
        return _comprobar(x - y)
    if op == "*":
        return _comprobar(x * y)
    if op == "/":
        if y == 0:
            _fallar("#DIV/0!", "División entre cero.")
        return _comprobar(x / y)
    if op == "^":
        if y != y.to_integral_value():
            if x < 0:
                _fallar("#NUM!", "No se puede elevar un número negativo a una potencia con decimales.")
        if abs(y) > 200:
            _fallar("#NUM!", "El exponente es demasiado grande.")
        if x == 0 and y < 0:
            _fallar("#DIV/0!", "División entre cero.")
        return _comprobar(x ** y)
    raise AssertionError(op)


def _numeros(args: list[Valor], *, estricto: bool) -> list[Decimal]:
    """Números de una lista de valores. `estricto`: lo escrito directamente en la fórmula (un texto que no es número es error);
    si no (celdas de una columna), los textos y los vacíos se ignoran, como hace Excel."""
    out = []
    for v in args:
        if isinstance(v, Err):
            raise _Falla(v)
        if v is None:
            continue
        if isinstance(v, Decimal):
            out.append(v)
        elif isinstance(v, bool):
            if estricto:
                out.append(Decimal(1 if v else 0))
        elif estricto:
            out.append(_num(v))
    return out


def _llamada(n: Llamada, e: Entorno) -> Valor:
    nombre, a = n.nombre, n.args
    f = FUNCIONES[nombre]
    if f.agregado:
        return _agregado(n, f, e)
    if nombre == "PI":
        return Decimal("3.14159265358979323846")
    if nombre == "HOY":
        return datetime.now(_BOLIVIA).date().isoformat()
    if nombre == "SI.CONJUNTO":
        for k in range(0, len(a), 2):
            if _logico(_ev(a[k], e)):
                return _ev(a[k + 1], e)
        return None
    if nombre == "CAMBIAR":
        v = _ev(a[0], e)
        for k in range(1, len(a) - 1, 2):
            if _comparar("=", v, _ev(a[k], e)):
                return _ev(a[k + 1], e)
        return _ev(a[-1], e) if len(a) % 2 == 0 else None
    # funciones de control: no evalúan todos sus argumentos
    if nombre == "SI":
        return _ev(a[1], e) if _logico(_ev(a[0], e)) else (_ev(a[2], e) if len(a) > 2 else None)
    if nombre == "SI.ERROR":
        try:
            v = _ev(a[0], e)
        except _Falla:
            return _ev(a[1], e)
        return _ev(a[1], e) if isinstance(v, Err) else v
    if nombre == "Y":
        return all(_logico(_ev(x, e)) for x in a)
    if nombre == "O":
        return any(_logico(_ev(x, e)) for x in a)
    if nombre == "ESBLANCO":
        v = _ev(a[0], e)
        return v is None or v == ""
    if nombre == "ESNUMERO":
        try:
            return isinstance(_ev(a[0], e), Decimal)
        except _Falla:
            return False
    vals = [_ev(x, e) for x in a]
    if nombre in _DE_FECHA:
        return _de_fecha(nombre, vals)
    if nombre in ("MEDIANA", "DESVEST"):
        return _estadistica(nombre, _numeros(vals, estricto=True))
    if nombre == "CONTIENE":
        return _texto(vals[1]).upper() in _texto(vals[0]).upper()
    if nombre == "MINUSCULA":
        return _texto(vals[0]).lower()
    if nombre == "NOMPROPIO":
        t = _texto(vals[0]).lower()
        return "".join(c.upper() if i == 0 or not t[i - 1].isalpha() else c for i, c in enumerate(t))
    if nombre == "RECORTAR":
        return " ".join(p for p in _texto(vals[0]).split(" ") if p)
    if nombre in ("IZQUIERDA", "DERECHA"):
        t, k = _texto(vals[0]), _entero(vals[1], 0) if len(vals) > 1 else 1
        return t[:k] if nombre == "IZQUIERDA" else (t[-k:] if k else "")
    if nombre == "EXTRAE":
        t, ini, k = _texto(vals[0]), _entero(vals[1], 1), _entero(vals[2], 0)
        return t[ini - 1:ini - 1 + k]
    if nombre == "SUSTITUIR":
        t, viejo, nuevo = (_texto(v) for v in vals)
        if not viejo:
            return t
        if len(t) + t.count(viejo) * len(nuevo) > MAX_TEXTO:
            _fallar("#VALOR!", "El texto que resulta es demasiado largo.")
        return t.replace(viejo, nuevo)
    if nombre == "ENCONTRAR":
        buscado, t, ini = _texto(vals[0]), _texto(vals[1]), _entero(vals[2], 1) if len(vals) > 2 else 1
        k = t.find(buscado, ini - 1) if ini - 1 <= len(t) else -1
        if k < 0:
            _fallar("#VALOR!", f"«{buscado}» no está en el texto.")
        return Decimal(k + 1)
    if nombre == "NO":
        return not _logico(vals[0])
    if nombre in ("SUMA", "PROMEDIO", "MAX", "MIN", "CONTAR"):
        nums = _numeros(vals, estricto=True) if nombre != "CONTAR" else [v for v in vals if isinstance(v, Decimal)]
        if nombre == "CONTAR":
            return Decimal(len(nums))
        if nombre == "SUMA":
            return _comprobar(sum(nums, Decimal(0)))
        if not nums:
            return _promedio_vacio() if nombre == "PROMEDIO" else Decimal(0)
        return _comprobar({"PROMEDIO": lambda: sum(nums, Decimal(0)) / len(nums), "MAX": lambda: max(nums), "MIN": lambda: min(nums)}[nombre]())
    if nombre == "CONCATENAR":
        return "".join(_texto(v) for v in vals)
    if nombre == "LARGO":
        return Decimal(len(_texto(vals[0])))
    if nombre == "MAYUSCULA":
        return _texto(vals[0]).upper()
    x = _num(vals[0])
    if nombre == "ABS":
        return abs(x)
    if nombre == "ENTERO":
        return x.to_integral_value(rounding=ROUND_FLOOR)
    if nombre == "RAIZ":
        if x < 0:
            _fallar("#NUM!", "No existe la raíz cuadrada de un número negativo.")
        return _comprobar(x.sqrt())
    if nombre in ("TECHO", "PISO", "REDONDEAR.MULTIPLO"):
        m = _num(vals[1]) if len(vals) > 1 else Decimal(1)
        if m == 0:
            _fallar("#DIV/0!", "El múltiplo no puede ser cero.")
        if m < 0:
            _fallar("#NUM!", "El múltiplo debe ser positivo.")
        modo = {"TECHO": ROUND_CEILING, "PISO": ROUND_FLOOR, "REDONDEAR.MULTIPLO": ROUND_HALF_UP}[nombre]
        return _comprobar(_redondear_dec(x / m, 9, ROUND_HALF_UP).to_integral_value(rounding=modo) * m)
    y = _num(vals[1])
    if nombre in ("REDONDEAR", "REDONDEAR.MAS", "REDONDEAR.MENOS"):
        if y != y.to_integral_value() or abs(y) > 10:
            _fallar("#NUM!", "Los decimales deben ser un número entero entre -10 y 10.")
        modo = {"REDONDEAR": ROUND_HALF_UP, "REDONDEAR.MAS": ROUND_UP, "REDONDEAR.MENOS": ROUND_DOWN}[nombre]
        return _redondear_dec(x, int(y), modo)
    if nombre == "POTENCIA":
        return _binario(Binario("^", Num(x), Num(y)), e)
    if nombre == "RESIDUO":
        if y == 0:
            _fallar("#DIV/0!", "División entre cero.")
        return _comprobar(x - y * (x / y).to_integral_value(rounding=ROUND_FLOOR))  # el resto lleva el signo del divisor, como en Excel
    raise AssertionError(nombre)


def _entero(v: Valor, minimo: int) -> int:
    d = _num(v)
    if d != d.to_integral_value() or d < minimo or d > MAX_TEXTO:
        _fallar("#VALOR!", f"Aquí va un número entero desde {minimo}.")
    return int(d)


def _fecha(v: Valor) -> date:
    if isinstance(v, str):
        try:
            return date.fromisoformat(v.strip())
        except ValueError:
            pass
    _fallar("#VALOR!", "Aquí va una fecha (AAAA-MM-DD)." if v not in (None, "") else "Falta la fecha.")
    raise AssertionError


def _de_fecha(nombre: str, vals: list[Valor]) -> Valor:
    for v in vals:
        if isinstance(v, Err):
            raise _Falla(v)
    try:
        if nombre == "FECHA":
            anio, mes, dia = (_entero(v, 1) for v in vals)
            return date(anio, mes, dia).isoformat()
        if nombre == "SUMAR.DIAS":
            d, k = _fecha(vals[0]), _num(vals[1])
            return (d + timedelta(days=int(k))).isoformat()
        if nombre == "DIAS":
            return Decimal((_fecha(vals[0]) - _fecha(vals[1])).days)
        if nombre == "DIAS.LAB":
            a, b = _fecha(vals[0]), _fecha(vals[1])
            signo = 1 if a <= b else -1
            a, b = min(a, b), max(a, b)
            semanas, resto = divmod((b - a).days + 1, 7)
            return Decimal(signo * (semanas * 5 + sum((a.weekday() + k) % 7 < 5 for k in range(resto))))
        d = _fecha(vals[0])
        return Decimal({"AÑO": d.year, "MES": d.month, "DIA": d.day}[nombre])
    except (ValueError, OverflowError):
        _fallar("#NUM!", "Esa fecha no existe.")
    raise AssertionError


def _estadistica(nombre: str, nums: list[Decimal]) -> Decimal:
    if nombre == "MEDIANA":
        if not nums:
            _fallar("#NUM!", "No hay ningún número para sacar la mediana.")
        o, k = sorted(nums), len(nums) // 2
        return o[k] if len(o) % 2 else _comprobar((o[k - 1] + o[k]) / 2)
    if len(nums) < 2:
        _fallar("#DIV/0!", "La desviación necesita al menos dos números.")
    media = sum(nums, Decimal(0)) / len(nums)
    return _comprobar((sum(((x - media) ** 2 for x in nums), Decimal(0)) / (len(nums) - 1)).sqrt())


def _cumple(v: Valor, op: str, contra: Valor) -> bool:
    """¿La celda cumple el criterio? Una celda vacía (o un criterio vacío) no cumple nunca."""
    if isinstance(v, Err):
        raise _Falla(v)
    if v is None or v == "" or contra is None or (contra == "" and op == "="):
        return False
    if op not in ("=", "<>") and not isinstance(v, Decimal):
        return False
    return _comparar(op, v, contra)


def _agregado(n: Llamada, f: Funcion, e: Entorno) -> Valor:
    base, ambito = n.nombre.rsplit(".", 1)[0], f.agregado
    valores = e.columna(n.args[0].nombre, ambito)  # type: ignore[union-attr,arg-type]
    if base in _CONDICIONALES:
        escrito = _criterio_escrito(n.args[1])
        op, contra = escrito if escrito else ("=", _ev(n.args[1], e))
        si = [_cumple(v, op, contra) for v in valores]
        if base == "CONTAR.SI":
            return Decimal(sum(si))
        sumar = e.columna(n.args[2].nombre, ambito)  # type: ignore[union-attr,arg-type]
        elegidos = [v for v, ok in zip(sumar, si) if ok]
        if base == "SUMAR.SI":
            return _comprobar(sum(_numeros(elegidos, estricto=False), Decimal(0)))
        nums = _numeros(elegidos, estricto=False)
        if not nums:
            return _promedio_vacio()
        return _comprobar(sum(nums, Decimal(0)) / len(nums))
    if base == "RANGO":
        propio = valores[e.posicion(ambito)]  # type: ignore[arg-type]
        if isinstance(propio, Err):
            raise _Falla(propio)
        if not isinstance(propio, Decimal):
            return None
        return Decimal(1 + sum(x > propio for x in _numeros(valores, estricto=False)))
    if base == "ACUMULADO":
        return _comprobar(sum(_numeros(valores[:e.posicion(ambito) + 1], estricto=False), Decimal(0)))  # type: ignore[arg-type]
    nums = _numeros(valores, estricto=False)
    if base == "CONTAR":
        return Decimal(len(nums))
    if base == "SUMA":
        return _comprobar(sum(nums, Decimal(0)))
    if base in ("MEDIANA", "DESVEST"):
        return _estadistica(base, nums)
    if not nums:
        return _promedio_vacio() if base == "PROMEDIO" else Decimal(0)
    return _comprobar({"PROMEDIO": lambda: sum(nums, Decimal(0)) / len(nums), "MAX": lambda: max(nums), "MIN": lambda: min(nums)}[base]())


def _promedio_vacio():
    _fallar("#DIV/0!", "No hay ningún número para sacar el promedio.")


# ---- Presentación del resultado -------------------------------------------------------------------------------------------------------------------


def a_texto_decimal(d: Decimal) -> str:
    """Número → texto decimal canónico (hasta 6 decimales, sin ceros de más ni notación científica), igual que los valores guardados."""
    q = d.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    t = format(q, "f")
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return "0" if t in ("", "-0", "-") else t


def a_json(v: Valor) -> Any:
    """Valor → lo que viaja por la API, sin ambigüedad: un NÚMERO es un texto decimal (`"12.5"`), un TEXTO va como {"texto": "…"}
    (así «12» escrito como texto no se confunde con el número 12), true/false, null (vacío) o {error, mensaje}."""
    if isinstance(v, Err):
        return {"error": v.codigo, "mensaje": v.mensaje}
    if isinstance(v, Decimal):
        return a_texto_decimal(v)
    if isinstance(v, str):
        return {"texto": v}
    return v


# ---- Traducción a Excel -----------------------------------------------------------------------------------------------------------------------------


class SinTraduccion(Exception):
    """La fórmula usa algo que no se puede escribir como fórmula de Excel (se exporta el valor calculado)."""


_NUMERICAS = {"ABS", "REDONDEAR", "REDONDEAR.MAS", "REDONDEAR.MENOS", "ENTERO", "POTENCIA", "RAIZ", "RESIDUO"}
_FILA_DE_CELDA = re.compile(r"[A-Z]+(\d+)")


def a_excel(nodo: Nodo, celda: Callable[[str, bool, bool], str], rango: Callable[[str, str], str]) -> str:
    """Árbol → fórmula de Excel (en inglés, con comas), para la misma fila de una hoja.
    `celda(nombre, numerico, resultado)` da la celda de esa columna en la fila actual. `numerico`: se usa en una cuenta (ahí un vacío vale 0,
    y Excel no lo hace solo con un texto vacío: quien traduce envuelve con N()). `resultado`: la referencia ES el resultado de la fórmula (o
    una rama de un SI): en Excel `=A1` sobre una celda vacía muestra 0 y la aplicación la deja vacía, así que quien traduce lo corrige con ISBLANK. `rango(nombre, ambito)` da el rango de toda la
    columna (módulo o proyecto): una lista de rangos separados por coma, SIN las filas de subtotal. Los agregados NO usan SUBTOTAL a propósito:
    Excel ignora, dentro de un SUBTOTAL, toda celda cuya fórmula contenga otro SUBTOTAL, y los subtotales de la hoja sumarían menos de lo debido."""
    def num(d: Decimal) -> str:
        return format(d.normalize(), "f")

    def ir(n: Nodo, numerico: bool = False, resultado: bool = False) -> str:
        if isinstance(n, Num):
            return num(n.valor)
        if isinstance(n, Texto):
            return '"' + n.valor.replace('"', '""') + '"'
        if isinstance(n, Logico):
            return "TRUE" if n.valor else "FALSE"
        if isinstance(n, Ref):
            return celda(n.nombre, numerico, resultado)
        if isinstance(n, Unario):
            return f"({n.op}{ir(n.x, True)})" if n.op in "+-" else f"({ir(n.x, True)}/100)"
        if isinstance(n, Binario):
            if n.op in ("+", "-", "*", "/", "^"):
                return f"({ir(n.a, True)}{n.op}{ir(n.b, True)})"
            if n.op == "&":
                return f"({ir(n.a)}&{ir(n.b)})"
            lado_numerico = isinstance(n.a, Num) or isinstance(n.b, Num)  # «[Total]>10»: el vacío cuenta como 0, no como texto
            return f"({ir(n.a, lado_numerico)}{n.op}{ir(n.b, lado_numerico)})"
        if isinstance(n, Llamada):
            fn = FUNCIONES[n.nombre]
            if fn.agregado:
                return agregado(n, fn)
            if n.nombre == "SI.CONJUNTO":
                salida = '""'
                for k in range(len(n.args) - 2, -1, -2):
                    salida = f"IF({ir(n.args[k])},{ir(n.args[k + 1], False, resultado)},{salida})"
                return salida
            if n.nombre == "CAMBIAR":
                x = ir(n.args[0])
                salida = ir(n.args[-1], False, resultado) if len(n.args) % 2 == 0 else '""'
                for k in range((len(n.args) - 3) // 2 * 2 + 1, 0, -2):
                    salida = f"IF({x}={ir(n.args[k])},{ir(n.args[k + 1], False, resultado)},{salida})"
                return salida
            if n.nombre == "CONTIENE":
                return f"ISNUMBER(FIND(UPPER({ir(n.args[1])}),UPPER({ir(n.args[0])})))"
            if n.nombre in ("TECHO", "PISO", "REDONDEAR.MULTIPLO"):
                x, m = ir(n.args[0], True), ir(n.args[1], True) if len(n.args) > 1 else "1"
                q = f"ROUND({x}/{m},9)"
                q = {"TECHO": f"(-INT(-{q}))", "PISO": f"INT({q})", "REDONDEAR.MULTIPLO": f"ROUND({q},0)"}[n.nombre]
                return f"({q}*{m})"
            if fn.excel is None:
                raise SinTraduccion(n.nombre)
            if n.nombre == "SI":  # sin «si no»: la aplicación deja vacío; Excel devolvería FALSE
                cond, si = ir(n.args[0]), ir(n.args[1], False, resultado)
                texto = f"IF({cond},{si},{ir(n.args[2], False, resultado) if len(n.args) > 2 else chr(34) * 2})"
                return f"N({texto})" if numerico and len(n.args) == 2 else texto
            if n.nombre == "SI.ERROR":
                return f"IFERROR({ir(n.args[0], False, resultado)},{ir(n.args[1], False, resultado)})"
            return f"{fn.excel}({','.join(ir(a, n.nombre in _NUMERICAS) for a in n.args)})"
        raise AssertionError(n)

    def agregado(n: Llamada, fn: Funcion) -> str:
        base = n.nombre.rsplit(".", 1)[0]
        nombre = n.args[0].nombre
        todo = rango(nombre, fn.agregado)
        if base in _AGREGADOS_BASE:
            return f"{_AGREGADOS_BASE[base]}({todo})"
        partes = todo.split(",")  # un rango por módulo
        if base == "RANGO":
            x = celda(nombre, False, False)
            mayores = "+".join(f"SUMPRODUCT(ISNUMBER({r})*({r}>{x}))" for r in partes)
            return f'IF(ISNUMBER({x}),1+{mayores},"")'
        if base == "ACUMULADO":
            encontrada = _FILA_DE_CELDA.search(celda(nombre, False, False))
            if not encontrada:
                raise SinTraduccion(n.nombre)
            fila = int(encontrada.group(1))
            hasta = []
            for r in partes:
                a, b = r.split(":")
                col, ini = a.rstrip("0123456789"), int(a.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
                fin = int(b.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
                if ini <= fila:
                    hasta.append(f"{col}{ini}:{col}{min(fin, fila)}")
            return f"SUM({','.join(hasta)})"
        # condicionales: con SUMPRODUCT y no con SUMIF, que trata «*» y «?» como comodines y no admite varios rangos
        escrito = _criterio_escrito(n.args[1])
        if escrito:
            op, v = escrito
            if v == "":
                raise SinTraduccion("criterio vacío")
            contra, vacio = (num(v), False) if isinstance(v, Decimal) else (ir(Texto(v)), False)
        else:
            op, contra = "=", ir(n.args[1])
            v = n.args[1].valor if isinstance(n.args[1], (Num, Texto)) else None
            vacio = isinstance(n.args[1], (Ref, Binario, Llamada, Unario))
        numerico = isinstance(v, Decimal)

        def condicion(r: str) -> str:
            c = f"({r}{op}{contra})"
            if op != "<>" and (numerico or op != "="):
                c = f"ISNUMBER({r})*{c}"
            else:
                c = f'({r}<>"")*{c}'
            return f'{c}*(({contra})<>"")' if vacio else c
        contar = "+".join(f"SUMPRODUCT({condicion(r)}*1)" for r in partes)
        if base == "CONTAR.SI":
            return f"({contar})"
        sumas = rango(n.args[2].nombre, fn.agregado).split(",")
        sumar = "+".join(f"SUMPRODUCT({condicion(r)}*1,{s})" for r, s in zip(partes, sumas))
        return f"({sumar})" if base == "SUMAR.SI" else f"(({sumar})/({contar}))"

    return ir(nodo, False, True)
