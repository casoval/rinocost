"""Nivel «automático»: el sistema elige el nivel (Rápido, Medio o Experto) según la tarea y el tamaño de la conversación.

Son reglas fijas, sin llamadas extra al modelo: elegir no cuesta nada y el resultado es predecible. Pensado para quien empieza;
quien conoce los niveles puede elegirlo a mano.

1. Cada agente tiene un nivel base (BASE): las consultas del día a día van al más económico; el análisis de APU, presupuesto,
   cronograma o modelo BIM, a uno más capaz.
2. Si la conversación es larga, sube un nivel por cada umbral que pasa (UMBRALES, en caracteres).
3. Dentro de una conversación nunca baja del nivel que ya se usó en automático (el «piso»): la calidad no cambia a mitad de camino.
4. Si ese nivel está apagado, o no alcanza el saldo o el tope por tarea, se usa el más cercano hacia abajo y, solo si no hay, hacia arriba.
"""
from typing import Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AgenteMensaje, ModeloIa
from . import creditos as libro
from .costos import dec
from .medicion import ErrorIa, configuracion, estimar
from .semillas import NIVELES

# Nivel base de cada agente. Un agente que no figure aquí empieza en el más económico.
BASE = {
    "asistente": "rapido", "materiales": "rapido",
    "especificaciones": "estandar", "apu": "estandar", "presupuesto": "estandar", "calculo": "estandar", "cronograma": "estandar", "bim": "estandar",
}
# Caracteres de la conversación (lo escrito, más lo anterior) desde los que sube un nivel.
UMBRALES = (8_000, 25_000)
# El prompt y las herramientas también cuentan como entrada; es el mismo margen que usa «Esta tarea cuesta hasta…».
MARGEN_PROMPT = 2_500


def nivel_deseado(agente: str, tamano: int, piso: Optional[str] = None) -> str:
    """El nivel que pide la tarea, sin mirar qué hay encendido ni cuánto saldo queda."""
    i = NIVELES.index(BASE.get(agente, "rapido")) + sum(1 for u in UMBRALES if tamano >= u)
    if piso in NIVELES:
        i = max(i, NIVELES.index(piso))
    return NIVELES[min(i, len(NIVELES) - 1)]


def elegir(activos, agente: str, tamano: int, piso: Optional[str] = None, cabe: Optional[Callable[[str], bool]] = None) -> str:
    """El nivel que se usará: el deseado si está encendido y alcanza; si no, el más cercano (primero hacia abajo, luego hacia arriba)."""
    d = NIVELES.index(nivel_deseado(agente, tamano, piso))
    orden = [NIVELES[d], *NIVELES[:d][::-1], *NIVELES[d + 1:]]
    candidatos = [n for n in orden if n in activos]
    if not candidatos:
        raise ErrorIa("La IA no tiene ningún nivel disponible por ahora.", 409)
    for n in candidatos:
        if cabe is None or cabe(n):
            return n
    return candidatos[0]  # ninguno alcanza: que sea la medición la que avise «saldo insuficiente» con su mensaje claro


def piso_de_la_sesion(db: Session, sesion_id: Optional[int], usuario_id: int) -> Optional[str]:
    """El nivel de la última respuesta de la conversación, si fue elegido en automático (si la persona lo eligió a mano, no hay piso)."""
    if sesion_id is None:
        return None
    m = db.scalar(select(AgenteMensaje).where(AgenteMensaje.sesion_id == sesion_id, AgenteMensaje.usuario_id == usuario_id, AgenteMensaje.rol == "model")
                  .order_by(AgenteMensaje.id.desc()).limit(1))
    meta = (m.meta or {}) if m else {}
    return meta.get("nivel_modelo") if meta.get("automatico") else None


def resolver(db: Session, usuario_id: int, agente: str, tamano: int, max_salida: int, sesion_id: Optional[int] = None) -> str:
    """Lo mismo para el envío real y para «esta consulta cuesta hasta X», así la estimación y el cobro hablan del mismo nivel."""
    activos = set(db.scalars(select(ModeloIa.nivel).where(ModeloIa.activo.is_(True))))
    tope, saldo = dec(configuracion(db).tope_solicitud_creditos), libro.saldo(db, usuario_id)

    def cabe(n: str) -> bool:
        maximo = estimar(db, n, tamano + MARGEN_PROMPT, max_salida)["creditos"]
        return maximo <= saldo and maximo <= tope

    return elegir(activos, agente, tamano, piso_de_la_sesion(db, sesion_id, usuario_id), cabe)
