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
from . import auto, herramientas as herr, plan_ia, prompts
from .medicion import ErrorIa, ejecutar, libro
from .proveedores import Llamada, Mensaje, Resultado

MAX_PASOS = 5
# Cada agente: su prompt versionado, su tope de pasos y de salida. «presupuesto», «apu», «materiales», «especificaciones», «calculo» y «bim» hacen su tarea PROPONIENDO cambios; «cronograma» solo calcula y sugiere parámetros.
AGENTES = {"asistente": dict(max_pasos=MAX_PASOS, max_salida=1500, exige_proyecto=False, exige_propuestas=False),
           "presupuesto": dict(max_pasos=8, max_salida=3000, exige_proyecto=True, exige_propuestas=True, nivel_min=2),
           "apu": dict(max_pasos=8, max_salida=3000, exige_proyecto=True, exige_propuestas=True, nivel_min=2),
           "materiales": dict(max_pasos=8, max_salida=3000, exige_proyecto=True, exige_propuestas=True, nivel_min=2),
           "especificaciones": dict(max_pasos=8, max_salida=4000, exige_proyecto=True, exige_propuestas=True),
           "calculo": dict(max_pasos=8, max_salida=3000, exige_proyecto=True, exige_propuestas=True),
           "bim": dict(max_pasos=10, max_salida=3000, exige_proyecto=True, exige_propuestas=True),
           # El de cronograma no cambia datos (deja parámetros para probar en la pantalla): no pide permiso de proponer, pero sí leer el proyecto.
           "cronograma": dict(max_pasos=8, max_salida=2500, exige_proyecto=True, exige_propuestas=False, nivel_min=1)}
MAX_LLAMADAS_POR_PASO = 4
MAX_HISTORIAL = 20  # mensajes previos que se le reenvían al modelo
MAX_MENSAJE = 4000
MAX_SALIDA = 1500
AGENTE = "asistente"  # el de la conversación libre


def consentimiento(db: Session, usuario_id: int) -> Optional[ConsentimientoIa]:
    return db.scalar(select(ConsentimientoIa).where(ConsentimientoIa.usuario_id == usuario_id))


def _sistema(version_texto: str, nivel: int, proyecto_id: Optional[int], puede_proponer: bool = False) -> str:
    alcance = {0: "No tienes acceso a la base de datos de la persona: solo a lo que ella escribe en esta conversación.",
               1: "Puedes leer únicamente el proyecto de esta conversación.",
               2: "Puedes leer todos los proyectos y bibliotecas de la persona."}[nivel]
    proyecto = f"El proyecto de esta conversación tiene id {proyecto_id}." if proyecto_id else "Esta conversación no tiene un proyecto asociado."
    cambios = ("Puedes PROPONER cambios con proponer_cambios; la persona los revisa y aprueba, y tú no cambias nada directamente." if puede_proponer
               else "No tienes permiso para proponer cambios: solo puedes leer y explicar.")
    return f"{version_texto}\n\nContexto de esta conversación\n- {alcance}\n- {cambios}\n- {proyecto}\n- Fecha: {datetime.now(timezone.utc):%Y-%m-%d}."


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


def conversar(db: Session, usuario_id: int, texto: str, *, sesion_id: Optional[int] = None, proyecto_id: Optional[int] = None, nivel_modelo: str = "rapido",
              agente: str = AGENTE) -> dict:
    if agente not in AGENTES:
        raise ErrorIa("Ese agente no existe.", 422)
    cfg_agente = AGENTES[agente]
    texto = (texto or "").strip()
    if not texto:
        raise ErrorIa("Escribe un mensaje.", 422)
    if len(texto) > MAX_MENSAJE:
        raise ErrorIa(f"El mensaje es muy largo (máximo {MAX_MENSAJE} caracteres).", 422)
    cons = consentimiento(db, usuario_id)
    if cons is None or cons.aceptado_en is None:
        raise ErrorIa("Antes de usar la IA debes aceptar cómo se tratan tus datos.", 409, requiere_consentimiento=True)

    plan_ia.renovar(db, usuario_id)  # entrega los créditos del complemento de IA que correspondan antes de calcular el saldo
    nivel = cons.nivel_acceso
    puede = bool(cons.permite_propuestas) and nivel >= 1
    if cfg_agente["exige_propuestas"] and not puede:
        raise ErrorIa("Este agente propone cambios que tú apruebas. Actívalo en Asistente → Privacidad y acceso (permitir propuestas, con acceso al proyecto).", 409, requiere_permiso_propuestas=True)
    if nivel < cfg_agente.get("nivel_min", 0):
        que = "tus bibliotecas (acceso a todos tus proyectos y bibliotecas)" if cfg_agente["nivel_min"] >= 2 else "el proyecto (acceso al proyecto)"
        raise ErrorIa(f"Este agente necesita ver {que}. Actívalo en Asistente → Privacidad y acceso. No se cobró nada.", 409, requiere_acceso_proyecto=True)
    ses = _sesion(db, usuario_id, sesion_id, proyecto_id, texto, cons)
    if cfg_agente["exige_proyecto"] and ses.proyecto_id is None:
        raise ErrorIa("Elige el proyecto sobre el que trabajará este agente.", 422)
    ctx = herr.Contexto(db, usuario_id, nivel, ses.proyecto_id, set(cons.proyectos_excluidos or []), puede_proponer=puede, sesion_id=ses.id, agente=agente)
    version, base = prompts.cargar(agente)
    sistema = _sistema(base, nivel, ses.proyecto_id, puede)
    max_pasos, max_salida = cfg_agente["max_pasos"], cfg_agente["max_salida"]
    previos = db.scalars(select(AgenteMensaje).where(AgenteMensaje.sesion_id == ses.id).order_by(AgenteMensaje.id.desc()).limit(MAX_HISTORIAL)).all()
    mensajes = [Mensaje(m.rol, m.texto) for m in reversed(previos)] + [Mensaje("user", texto)]
    automatico = nivel_modelo == "auto"  # el sistema elige el nivel (reglas en ia/auto.py); si no, lo fijó la persona
    if automatico:
        nivel_modelo = auto.resolver(db, usuario_id, agente, len(texto) + sum(len(m.texto) for m in previos), max_salida, ses.id)

    usadas: list[str] = []
    cobrado, ultimo = Decimal(0), None
    try:
        for paso in range(1, max_pasos + 1):
            decls = herr.declaraciones(nivel, puede) if (nivel > 0 and paso < max_pasos) else None  # último paso: sin herramientas, a responder
            ultimo = ejecutar(db, usuario_id, agente=agente, tarea="chat", nivel=nivel_modelo, sistema=sistema, mensajes=mensajes, max_salida=max_salida, herramientas=decls)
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
            # Cada llamada del modelo necesita su respuesta, también las que pasan del tope (no se ejecutan).
            for ll in ultimo.llamadas[MAX_LLAMADAS_POR_PASO:]:
                resultados.append(Resultado(ll.nombre, {"error": f"No se ejecutó: máximo {MAX_LLAMADAS_POR_PASO} consultas por paso. Pídela de nuevo."}, ll.id))
            mensajes.append(Mensaje("user", resultados=resultados))
    except ErrorIa as e:
        if cobrado > 0:
            e.extra["creditos_cobrados"] = str(cobrado)  # los pasos anteriores sí se hicieron y se cobraron
        if ctx.propuestas_creadas:
            e.extra["propuestas"] = list(ctx.propuestas_creadas)  # ya quedaron guardadas: la persona puede revisarlas
        if ctx.sugerencias:
            e.extra["sugerencias"] = list(ctx.sugerencias)
        db.commit()  # conserva el registro de acciones ya hechas
        raise

    respuesta = (ultimo.texto or "").strip() or "No tengo una respuesta para eso."
    db.add(AgenteMensaje(sesion_id=ses.id, usuario_id=usuario_id, rol="user", texto=texto))
    db.add(AgenteMensaje(sesion_id=ses.id, usuario_id=usuario_id, rol="model", texto=respuesta, uso_id=ultimo.uso_id,
                         meta={"prompt": f"{agente}@{version}", "pasos": paso, "herramientas": usadas, "creditos": str(cobrado), "nivel_modelo": nivel_modelo, "automatico": automatico,
                                                                                 "propuestas": list(ctx.propuestas_creadas), "sugerencias": len(ctx.sugerencias)}))
    ses.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return dict(sesion_id=ses.id, respuesta=respuesta, pasos=paso, herramientas_usadas=usadas, creditos=cobrado, saldo=libro.saldo(db, usuario_id),
                propuestas=list(ctx.propuestas_creadas), sugerencias=list(ctx.sugerencias), nivel_usado=nivel_modelo, automatico=automatico)
