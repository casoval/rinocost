"""Código correlativo: sigue el patrón que ya usa la biblioteca (cod-0001 → cod-0002). Sin códigos previos no inventa ninguno."""
import re
from collections import Counter
from typing import Iterable, Optional

_PATRON = re.compile(r"^(.*?)(\d+)$")


def siguiente(preferidos: Iterable[Optional[str]], todos: Optional[Iterable[Optional[str]]] = None) -> Optional[str]:
    """`preferidos`: códigos del grupo (o tipo) donde se crea; `todos`: los de toda la biblioteca, para no repetir."""
    preferidos = [c for c in preferidos if c]
    todos = [c for c in (todos if todos is not None else preferidos) if c]
    base = [m for c in preferidos if (m := _PATRON.match(c))] or [m for c in todos if (m := _PATRON.match(c))]
    if not base:
        return None
    prefijo = Counter(m[1] for m in base).most_common(1)[0][0]
    numeros = [m for c in todos if (m := _PATRON.match(c)) and m[1] == prefijo]
    ultimo = max(numeros, key=lambda m: int(m[2]))
    return f"{prefijo}{int(ultimo[2]) + 1:0{len(ultimo[2])}d}"[:40]
