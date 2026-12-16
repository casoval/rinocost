"""Símbolos y caracteres raros en los textos que se importan (Excel de bibliotecas, B-1…).

Dos funciones:
  limpiar(texto)        deja el texto «legible» para el programa: espacios raros, comillas curvas, guiones largos, ×, ½…
                        NO cambia < > + % Ø ° ² (son parte del nombre y se muestran como vienen).
  clave_nombre(texto)   clave para saber si dos nombres son el MISMO. A diferencia de dejar solo letras y números, los
                        símbolos que cambian el sentido cuentan: «H < 2 m» y «H > 2 m», «3x1/0» y «3x10», «2.0» y «20».
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_ESPACIOS = {"\u00a0", "\u2007", "\u202f", "\u2009", "\u2002", "\u2003", "\u2004", "\u2005", "\u2006", "\u200a", "\u3000",
             "\t", "\n", "\r", "\v", "\f"}
_INVISIBLES = {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad", "\u200e", "\u200f"}
_SIMPLES = {
    "‘": "'", "’": "'", "‚": "'", "′": "'", "`": "'", "´": "'",
    "“": '"', "”": '"', "„": '"', "″": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-", "‒": "-",
    "×": "x", "✕": "x", "∅": "Ø",
    "½": "1/2", "¼": "1/4", "¾": "3/4", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8",
    "…": "...",
}
_SUPERINDICES = {"²": "2", "³": "3"}


def limpiar(texto: str) -> str:
    t = unicodedata.normalize("NFC", texto or "")
    t = "".join(" " if c in _ESPACIOS else "" if c in _INVISIBLES else _SIMPLES.get(c, c) for c in t)
    t = "".join(c for c in t if c == " " or unicodedata.category(c) not in ("Cc", "Cf"))
    return re.sub(r" {2,}", " ", t).strip()


def sin_superindices(texto: str) -> str:
    return "".join(_SUPERINDICES.get(c, c) for c in texto)


# Orden importa: primero los de dos caracteres.
_SIGNOS = [
    ("=>", " mayoroigual "), (">=", " mayoroigual "), ("≥", " mayoroigual "),
    ("=<", " menoroigual "), ("<=", " menoroigual "), ("≤", " menoroigual "),
    (">", " mayor "), ("<", " menor "), ("+", " mas "), ("%", " porciento "), ("ø", " diam "),
    ("*", " por "), ("/", " barra "), ('"', " pulg "), ("&", " y "), ("#", " num "),
]


@lru_cache(maxsize=100_000)
def clave_nombre(texto: str) -> str:
    """Letras y números en minúscula y sin tildes, pero conservando lo que distingue ítems."""
    t = unicodedata.normalize("NFD", limpiar(texto).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    for signo, palabra in _SIGNOS:
        t = t.replace(signo, palabra)
    t = re.sub(r"(?<=\d)[.,](?=\d)", " punto ", t)        # 2.0 no es 20
    t = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " guion ", t)     # 0-2 m no es 02 m
    t = re.sub(r"(?<=\d)\s+(?=\d)", " esp ", t)           # «1 1/2» no es «11/2»
    t = t.replace("²", "2").replace("³", "3")
    return re.sub(r"[^a-z0-9]", "", t)
