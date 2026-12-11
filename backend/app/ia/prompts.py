"""Prompts versionados: viven en archivos (ia/prompts/<nombre>.md), no incrustados en el código. La primera línea es «version: N»."""
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent / "prompts"


@lru_cache(maxsize=None)
def cargar(nombre: str) -> tuple[str, str]:
    """(versión, texto). Al cambiar un prompt se sube la versión: cada mensaje del agente guarda con cuál se generó."""
    primera, _, resto = (_DIR / f"{nombre}.md").read_text(encoding="utf-8").partition("\n")
    if not primera.startswith("version:"):
        raise ValueError(f"El prompt {nombre} debe empezar con «version: N».")
    return primera.split(":", 1)[1].strip(), resto.strip()
