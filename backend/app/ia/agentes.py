"""El agente de chat: conversa, usa herramientas de lectura según el acceso que la persona dio, y todo pasa por la medición de créditos.

Cada paso (una llamada al modelo) se estima, reserva y cobra por separado. El bucle de herramientas está acotado (MAX_PASOS); en el último
paso se le quitan las herramientas al modelo para que responda con lo que ya tiene.
La sesión la crea y guarda el servidor; el cliente solo puede referirse a una sesión que sea suya (si no, «no existe»).
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AgenteAccionLog, AgenteMensaje, AgenteSesion, ConsentimientoIa, Proyecto
from . import herramientas as herr, prompts
from .medicion import ErrorIa, ejecutar, libro
from .proveedores import Llamada, Mensaje, Resultado

MAX_PASOS = 5
MAX_LLAMADAS_POR_PASO = 4
MAX_HISTORIAL = 20  # mensajes previos que se le reenvían al modelo
MAX_MENSAJE = 4000
MAX_SALIDA = 1500
AGENTE = "asistente"


def consentimiento(db: Session, usuario_id: int) -> Optional[ConsentimientoIa]:
    return db.scalar(select(ConsentimientoIa).where(ConsentimientoIa.usuario_id == usuario_id))


def _sistema(version_texto: str, nivel: int, proyecto_id: Optional[int]) -> str:
    alcance = {0: "No tienes acceso a la base de datos de la persona: solo a lo que ella escribe en esta conversación.",
               1: "Puedes leer únicamente el proyecto de esta conversación.",
               2: "Puedes leer todos los proyectos y bibliotecas de la persona."}[nivel]
    proyecto = f"El proyecto de esta conversación tiene id {proyecto_id}." if proyecto_id else "Esta conversación no tiene un proyecto asociado."
    return f"{version_texto}\n\nContexto de esta conversación\n- {alcance}\n- {proyecto}\n- Fecha: {datetime.now(timezone.utc):%Y-%m-%d}."


def _sesion(db: Session, usuario_id: int, sesion_id: Optional[int], proyecto_id: Optional[int], texto: str, cons: ConsentimientoIa) -> AgenteSesion:
    if sesion_id is not None:
        s = db.get(AgenteSesion, sesion_id)  # ya filtrado por dueño: la de otra persona «no existe»
        if s is None:
            raise ErrorIa("No existe esa conversación.", 404)
        return s
    if proyecto_id is not None:
        if db.get(Proyecto, proyecto_id) is None or proyecto_id in (cons.proyectos_excluidos or []):
            raise ErrorIa("No existe ese proyecto o lo excluiste de la IA.", 404)
    s = AgenteSesion(usuario_id=usuario_id, proyecto_id=proyecto_id, titulo=" ".join(texto.split())[:60])
    db.add(s)
    db.flush()
    return s


def conversar(db: Session, usuario_id: int, texto: str, *, sesion_id: Optional[int] = None, proyecto_id: Optional[int] = None, nivel_modelo: str = "rapido") -> dict:
    texto = (texto or "").strip()
    if not texto:
        raise ErrorIa("Escribe un mensaje.", 422)
    if len(texto) > MAX_MENSAJE:
        raise ErrorIa(f"El mensaje es muy largo (máximo {MAX_MENSAJE} caracteres).", 422)
    cons = consentimiento(db, usuario_id)
    if cons is None or cons.aceptado_en is None:
        raise ErrorIa("Antes de usar la IA debes aceptar cómo se tratan tus datos.", 409, requiere_consentimiento=True)

    ses = _sesion(db, usuario_id, sesion_id, proyecto_id, texto, cons)
    nivel = cons.nivel_acceso
    ctx = herr.Contexto(db, usuario_id, nivel, ses.proyecto_id, set(cons.proyectos_excluidos or []))
    version, base = prompts.cargar(AGENTE)
    sistema = _sistema(base, nivel, ses.proyecto_id)
    previos = db.scalars(select(AgenteMensaje).where(AgenteMensaje.sesion_id == ses.id).order_by(AgenteMensaje.id.desc()).limit(MAX_HISTORIAL)).all()
    mensajes = [Mensaje(m.rol, m.texto) for m in reversed(previos)] + [Mensaje("user", texto)]

    usadas: list[str] = []
    cobrado, ultimo = Decimal(0), None
    try:
        for paso in range(1, MAX_PASOS + 1):
            decls = herr.declaraciones(nivel) if (nivel > 0 and paso < MAX_PASOS) else None  # último paso: sin herramientas, a responder
            ultimo = ejecutar(db, usuario_id, agente=AGENTE, tarea="chat", nivel=nivel_modelo, sistema=sistema, mensajes=mensajes, max_salida=MAX_SALIDA, herramientas=decls)
            cobrado += ultimo.creditos
            if not ultimo.llamadas:
                break
            mensajes.append(Mensaje("model", ultimo.texto, llamadas=ultimo.llamadas, crudo=ultimo.crudo))
            resultados = []
            for ll in ultimo.llamadas[:MAX_LLAMADAS_POR_PASO]:
                contenido, ok, resumen = herr.ejecutar(ctx, ll.nombre, ll.args)
                db.add(AgenteAccionLog(usuario_id=usuario_id, sesion_id=ses.id, herramienta=ll.nombre[:40], argumentos=ll.args, ok=ok, resumen=resumen))
                usadas.append(ll.nombre)
                resultados.append(Resultado(ll.nombre, contenido, ll.id))
            mensajes.append(Mensaje("user", resultados=resultados))
    except ErrorIa as e:
        if cobrado > 0:
            e.extra["creditos_cobrados"] = str(cobrado)  # los pasos anteriores sí se hicieron y se cobraron
        db.commit()  # conserva el registro de acciones ya hechas
        raise

    respuesta = (ultimo.texto or "").strip() or "No tengo una respuesta para eso."
    db.add(AgenteMensaje(sesion_id=ses.id, usuario_id=usuario_id, rol="user", texto=texto))
    db.add(AgenteMensaje(sesion_id=ses.id, usuario_id=usuario_id, rol="model", texto=respuesta, uso_id=ultimo.uso_id,
                         meta={"prompt": f"{AGENTE}@{version}", "pasos": paso, "herramientas": usadas, "creditos": str(cobrado), "nivel_modelo": nivel_modelo}))
    ses.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return dict(sesion_id=ses.id, respuesta=respuesta, pasos=paso, herramientas_usadas=usadas, creditos=cobrado, saldo=libro.saldo(db, usuario_id))
