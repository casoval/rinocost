"""Normalización de nombres de ítems y recursos de construcción.

Convierte "PROV. Y COLOC. TUBERIA PVC DN 50 DESAGUE" y "Provisión y colocado de tubería PVC DN 50
para desagüe" en formas comparables, y separa las ESPECIFICACIONES CRÍTICAS (espesor, diámetro,
dosificación...) que no deben mezclarse: e=5 cm no es e=15 cm aunque el resto del nombre coincida.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

from ..importers.simbolos import limpiar


def sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


# ---- abreviaturas y sinónimos del rubro ------------------------------------------------------

_GRADO = r"(?:[°º]\.?|o\.|\.)"  # el signo de grado, con o sin punto, o la «o» con punto
_ABREVIATURAS = [
    # «H°A°», «Hº. Aº.», «H.A.», «HO. AO.» (la «o» por el grado, muy común al digitar) son hormigón armado; igual «H°C°».
    (re.compile(rf"\bh\s*{_GRADO}\s*a(?:{_GRADO}|o\b\.?)?(?![a-z])"), " hormigon armado "),
    (re.compile(rf"\bh\s*{_GRADO}\s*c(?:{_GRADO}|o\b\.?)?(?![a-z])"), " hormigon ciclopeo "),
    (re.compile(r"\bc\s*/\s*"), " con "),
    (re.compile(r"\bs\s*/\s*"), " sobre "),
    (re.compile(r"\bp\s*/\s*"), " para "),
    (re.compile(r"\bprov\.?(?=\s|$)"), " suministro "),
    (re.compile(r"\bcoloc\.?(?=\s|$)"), " instalacion "),
    (re.compile(r"\binst\.?(?=\s|$)"), " instalacion "),
    (re.compile(r"\binc\.?(?=\s|$)"), " incluye "),
]
_FRASES = [
    (re.compile(r"\bcielo\s+falso\b"), " cielo raso "),
    (re.compile(r"\bmamposteria\s+(?:de\s+)?ladrillo\b"), " muro ladrillo "),
    (re.compile(r"\bmuro\s+(?:de\s+)?ladrillo\b"), " muro ladrillo "),
    (re.compile(r"\bpintura\s+al\s+oleo\b"), " pintura oleo "),
]
_PALABRAS = {
    "concreto": "hormigon", "ceramico": "ceramica", "caneria": "tuberia", "remocion": "retiro",
    "extraccion": "retiro", "provision": "suministro", "colocado": "instalacion", "colocacion": "instalacion",
    "montaje": "instalacion",
}
_VACIAS = {"de", "del", "la", "el", "los", "las", "con", "para", "por", "en", "y", "e", "o", "un", "una", "al",
           "sobre", "sin", "su", "se", "no"}
_IGNORABLES = {"dn", "awg", "psi", "mm", "cm", "kg", "lt", "plg", "pulg", "mm2", "m2", "m3"}  # las cubren las specs
_DEBILES = {"suministro", "instalacion", "incluye", "material", "nacional", "tipo"}  # pesan poco al comparar
PESO_DEBIL = 0.35


# ---- especificaciones críticas ------------------------------------------------------------------

_N = r"(\d+(?:[.,]\d+)?)"


def _num(s: str) -> str:
    return s.replace(",", ".")


def especificaciones_criticas(base: str) -> dict[str, str]:
    """`base` = texto en minúscula y sin tildes."""
    out: dict[str, str] = {}
    if m := re.search(rf"(<=|=<|≤|>=|=>|≥|<|>)\s*{_N}", base):  # «H < 2 m» no es «H > 2 m»
        op = {"=<": "<=", "≤": "<=", "=>": ">=", "≥": ">="}.get(m.group(1), m.group(1))
        out["limite"] = f"{op}{_num(m.group(2))}"
    m = re.search(rf"\be\s*=\s*{_N}\s*(cm|mm)\b", base) or re.search(rf"\bespesor\s*(?:de\s*)?=?\s*{_N}\s*(cm|mm)\b", base)
    if m:
        mm = float(_num(m.group(1))) * (10 if m.group(2) == "cm" else 1)
        out["espesor"] = f"{mm:g}mm"
    if m := re.search(r"\bdn\s*=?\s*(\d+)\b", base):
        out["dn"] = m.group(1)
    if m := re.search(rf"(?:\bd\s*=\s*|\bdiametro\s*(?:de\s*)?=?\s*|ø\s*)(\d+/\d+|{_N})", base):
        out["diametro"] = _num(m.group(1))
    if m := re.search(r"\b(?:n\s*[°º]?\s*)?(\d+)\s*awg\b", base):
        out["awg"] = m.group(1)
    if m := re.search(rf"\b{_N}\s*mm(?:2|²)", base):
        out["seccion"] = _num(m.group(1))
    if m := re.search(r"\bclase\s*(\d+)\b", base):
        out["clase"] = m.group(1)
    if m := re.search(r"\b(\d{3,4})\s*psi\b", base):
        out["psi"] = m.group(1)
    if m := re.search(r"(?<![\d:])(\d{1,2}\s*:\s*\d(?:\s*:\s*\d)?)(?![\d:])", base):
        out["dosificacion"] = re.sub(r"\s+", "", m.group(1))
    if m := re.search(r"\b(\d+)\s*(?:-|a)\s*(\d+)\s*m\b", base):
        out["profundidad"] = f"{m.group(1)}-{m.group(2)}"
    if m := re.search(r"\b(\d{1,2})\s*h\b", base):
        out["hueco"] = m.group(1)
    if m := re.search(rf"{_N}\s*x\s*{_N}(?:\s*x\s*{_N})?", base):
        out["medida"] = "x".join(_num(g) for g in m.groups() if g)
    if m := re.search(r"\b(\d+)(?:a|\s*amp\w*)\b", base):  # "15A", "15 amp" (no "0 a 2 m")
        out["amperaje"] = m.group(1)
    if m := re.search(r"\b(\d+)\s*v\b", base):
        out["voltaje"] = m.group(1)
    if m := re.search(r"\b(\d+(?:/\d+)?)\s*(?:plg|pulg)\b", base):
        out["pulgadas"] = m.group(1)
    elif m := re.search(r"(?<![\w/])(\d+\s+\d+/\d+|\d+/\d+|\d+)\s*(?:\"|”|″|“|'')", base):  # 3/4", 1 1/2”, 4"
        out["pulgadas"] = re.sub(r"\s+", " ", m.group(1))
    return out


# ---- texto preparado y puntaje ------------------------------------------------------------------


@dataclass(frozen=True)
class Texto:
    original: str
    tokens: tuple[str, ...]
    specs: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    @property
    def dict_specs(self) -> dict[str, str]:
        return dict(self.specs)


@lru_cache(maxsize=8192)
def preparar(nombre: str) -> Texto:
    base = sin_tildes(limpiar(nombre or "").lower())
    specs = especificaciones_criticas(base)
    t = base
    for rx, rep in _ABREVIATURAS + _FRASES:
        t = rx.sub(rep, t)
    tokens = []
    for palabra in re.findall(r"[a-z]+", t):
        if len(palabra) < 2 or palabra in _VACIAS:
            continue
        if len(palabra) > 5 and palabra.endswith("es"):
            palabra = palabra[:-2]
        elif len(palabra) > 3 and palabra.endswith("s") and not palabra.endswith("ss"):
            palabra = palabra[:-1]
        palabra = _PALABRAS.get(palabra, palabra)
        if palabra in _IGNORABLES:
            continue
        tokens.append(palabra)
    return Texto(original=nombre, tokens=tuple(tokens), specs=tuple(sorted(specs.items())))


# Palabras que nombran revestimientos del mismo tipo: «cerámica» y «porcelanato» se parecen entre sí mucho más que a «mármol».
_FAMILIAS_AFINES = [{"ceramica", "porcelanato", "gres", "azulejo"}]
AFINIDAD = 0.86  # pasa el umbral de coincidencia de _dice, que la cuenta como una palabra casi igual (con el descuento de 0,9)


def _son_afines(a: str, b: str) -> bool:
    return any(a in f and b in f for f in _FAMILIAS_AFINES)


def _peso(token: str) -> float:
    return PESO_DEBIL if token in _DEBILES else 1.0


def _dice(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    total = sum(map(_peso, a)) + sum(map(_peso, b))
    if total == 0:
        return 0.0
    usados: set[int] = set()
    coincide = 0.0
    for t in a:
        mejor, mejor_r = None, 0.0
        for j, u in enumerate(b):
            if j in usados:
                continue
            r = 1.0 if t == u else max(SequenceMatcher(None, t, u).ratio(), AFINIDAD if _son_afines(t, u) else 0.0)
            if r > mejor_r:
                mejor, mejor_r = j, r
        if mejor is not None and mejor_r >= 0.84:  # tolera errores de tipeo (EOLICO / HEOLICO)
            usados.add(mejor)
            coincide += min(_peso(t), _peso(b[mejor])) * (1.0 if mejor_r == 1.0 else 0.9)
    return 2 * coincide / total


@dataclass
class Puntaje:
    valor: float
    conflictos: list[str]
    faltantes: list[str]


_QUITAR = {"retiro", "demolicion", "picado", "desmontaje", "desmontado"}  # «remocion» ya se cuenta como «retiro»
_EJECUCION = {"manual", "maquina"}


def _conflictos_de_texto(a: "Texto", b: "Texto") -> list[str]:
    """Diferencias de sentido que el parecido de palabras no ve: no es lo mismo retirar que colocar, ni a mano que a máquina."""
    out: list[str] = []
    quita_a, quita_b = any(t in _QUITAR for t in a.tokens), any(t in _QUITAR for t in b.tokens)
    if quita_a != quita_b:
        out.append("Acción: se pide retirar o demoler y el candidato no lo hace" if quita_a
                   else "Acción: el candidato retira o demuele y no se pide")
    ea, eb = _EJECUCION & set(a.tokens), _EJECUCION & set(b.tokens)
    if ea and eb and ea != eb:
        out.append(f"Ejecución: se pide {next(iter(ea))} y el candidato es {next(iter(eb))}")
    return out


ETIQUETAS = {"espesor": "Espesor", "dn": "Diámetro nominal (DN)", "diametro": "Diámetro", "awg": "Calibre AWG",
             "seccion": "Sección", "clase": "Clase", "psi": "Resistencia (psi)", "dosificacion": "Dosificación",
             "profundidad": "Profundidad", "hueco": "Tipo de ladrillo (huecos)", "medida": "Medidas",
             "amperaje": "Amperaje", "voltaje": "Voltaje", "pulgadas": "Pulgadas", "limite": "Límite (< o >)"}


def puntaje(a: Texto, b: Texto) -> Puntaje:
    """Qué tan parecidos son dos nombres (0 a 1). `a` es lo que se busca y `b` el candidato."""
    sa, sb = a.dict_specs, b.dict_specs
    conflictos = [f"{ETIQUETAS.get(k, k)}: se pide {sa[k]} y el candidato indica {sb[k]}"
                  for k in sa if k in sb and sa[k] != sb[k]]
    faltantes = [f"el candidato no indica {ETIQUETAS.get(k, k).lower()} ({sa[k]})" for k in sa if k not in sb]
    # «D=3/4» y «3/4 plg» dicen lo mismo con distinta forma: se comparan como una sola medida (3/4 contra 5/8 es un conflicto)
    claves_diametro = ("diametro", "pulgadas")
    dim_a = {sa[k] for k in claves_diametro if k in sa}
    dim_b = {sb[k] for k in claves_diametro if k in sb}
    ya_contado = any(k in sa and k in sb and sa[k] != sb[k] for k in claves_diametro)
    if dim_a and dim_b and not (dim_a & dim_b) and not ya_contado:
        conflictos.append(f"Diámetro: se pide {sorted(dim_a)[0]} y el candidato indica {sorted(dim_b)[0]}")
    conflictos += _conflictos_de_texto(a, b)
    if a.tokens == b.tokens and not conflictos:
        base = 1.0
    else:
        dice = _dice(a.tokens, b.tokens)
        secuencia = SequenceMatcher(None, " ".join(a.tokens), " ".join(b.tokens)).ratio()  # tolera tipeos
        base = 0.65 * dice + 0.35 * secuencia
    valor = max(0.0, base - 0.30 * len(conflictos) - 0.04 * len(faltantes))
    return Puntaje(round(valor, 3), conflictos, faltantes)
