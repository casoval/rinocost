"""Llamada de voz en vivo. El navegador habla con NUESTRO servidor y el servidor con Gemini Live.

Así la clave de Gemini no sale del servidor, la persona no puede cambiar las instrucciones del modelo, las herramientas corren con
sus permisos y el TIEMPO que se cobra lo mide el servidor (no el navegador).

Cobro: al empezar se reserva lo que dura como máximo la llamada (según saldo y topes); al colgar se cobran los segundos usados y se
devuelve el resto. Si la voz nunca respondió, no se cobra. El precio es por minuto y lo fija el administrador.
"""
import math
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AgenteAccionLog, AgenteMensaje, AgenteSesion, Proyecto, UsoIa
from . import agentes, herramientas as herr, plan_ia, prompts
from . import creditos as libro
from .costos import costo_usd, creditos as a_creditos, dec
from .medicion import ErrorIa, configuracion, gastado_hoy, liberar_huerfanas
from .proveedores import Declaracion, ErrorProveedor

MIN_SEGUNDOS = 30  # con menos saldo que esto no se abre la llamada


def precio_por_minuto(cfg) -> Decimal:
    return a_creditos(dec(cfg.llamada_usd_minuto), cfg.tipo_cambio_bob_usd, cfg.margen, cfg.bs_por_credito)


def _creditos_de(cfg, segundos: int) -> Decimal:
    return a_creditos(dec(cfg.llamada_usd_minuto) * segundos / 60, cfg.tipo_cambio_bob_usd, cfg.margen, cfg.bs_por_credito)


def estado(db: Session, usuario_id: int) -> dict:
    cfg = configuracion(db)
    return dict(disponible=bool(cfg.ia_activa and cfg.llamada_activa), creditos_por_minuto=float(precio_por_minuto(cfg)),
                max_minutos=cfg.llamada_max_minutos, saldo=float(libro.saldo(db, usuario_id)))


@dataclass
class Llamada:
    uso_id: int
    sesion_id: int
    max_segundos: int
    reservado: Decimal
    creditos_por_minuto: Decimal
    modelo: str
    voz: str
    sistema: str
    herramientas: list[Declaracion]
    contexto: herr.Contexto
    usadas: list = field(default_factory=list)


def preparar(db: Session, usuario_id: int, proyecto_id: Optional[int]) -> Llamada:
    """Comprueba permisos y saldo, reserva y deja lista la llamada."""
    cfg = configuracion(db)
    if not (cfg.ia_activa and cfg.llamada_activa):
        raise ErrorIa("Las llamadas de voz no están habilitadas.", 503)
    cons = agentes.consentimiento(db, usuario_id)
    if cons is None or cons.aceptado_en is None:
        raise ErrorIa("Antes de usar la IA debes aceptar cómo se tratan tus datos.", 409, requiere_consentimiento=True)
    nivel = cons.nivel_acceso
    excluidos = set(cons.proyectos_excluidos or [])
    if nivel == 0:
        proyecto_id = None
    if proyecto_id is not None and (db.get(Proyecto, proyecto_id) is None or proyecto_id in excluidos):
        raise ErrorIa("No existe ese proyecto o lo excluiste de la IA.", 404)
    liberar_huerfanas(db, usuario_id)
    libro.asegurar_cuenta(db, usuario_id)
    plan_ia.renovar(db, usuario_id)
    if db.scalar(select(UsoIa.id).where(UsoIa.usuario_id == usuario_id, UsoIa.canal == "llamada", UsoIa.estado == "en_curso")):
        raise ErrorIa("Ya tienes una llamada abierta. Cuélgala antes de empezar otra.", 409)

    disponible = min(libro.saldo(db, usuario_id), dec(cfg.tope_solicitud_creditos), dec(cfg.tope_dia_creditos) - gastado_hoy(db, usuario_id))
    precio = precio_por_minuto(cfg)
    segundos = min(cfg.llamada_max_minutos * 60, max(0, int(disponible / precio * 60)))
    while segundos >= MIN_SEGUNDOS and _creditos_de(cfg, segundos) > disponible:
        segundos -= 1
    if segundos < MIN_SEGUNDOS:
        raise ErrorIa("No te alcanza para una llamada: revisa tu saldo y el tope diario.", 402, creditos_por_minuto=str(precio))
    reservado = _creditos_de(cfg, segundos)

    ses = AgenteSesion(usuario_id=usuario_id, proyecto_id=proyecto_id, titulo="Llamada de voz", canal="llamada")
    uso = UsoIa(usuario_id=usuario_id, agente="llamada", tarea="llamada", canal="llamada", nivel="voz", proveedor="gemini",
                modelo_id=cfg.llamada_modelo, creditos_reservados=reservado, estado="en_curso")
    db.add_all([ses, uso])
    db.flush()
    try:
        libro.mover(db, usuario_id, -reservado, "reserva", uso_id=uso.id, referencia="llamada", clave=f"reserva:{uso.id}")
    except libro.SaldoInsuficiente as e:
        db.rollback()
        raise ErrorIa("Saldo insuficiente para la llamada.", 402) from e
    db.commit()

    puede = bool(cons.permite_propuestas) and nivel >= 1 and proyecto_id is not None
    ctx = herr.Contexto(db, usuario_id, nivel, proyecto_id, excluidos, puede_proponer=puede, sesion_id=ses.id, agente="asistente")
    _, base = prompts.cargar("llamada")
    return Llamada(uso.id, ses.id, segundos, reservado, precio, cfg.llamada_modelo, cfg.llamada_voz,
                   agentes._sistema(base, nivel, proyecto_id, puede), [d for d in herr.declaraciones(nivel, puede) if d.nombre != "sugerir_cronograma"] if nivel > 0 else [], ctx)


def usar_herramienta(db: Session, ll: Llamada, nombre: str, args: dict) -> dict:
    contenido, ok, resumen = herr.ejecutar(ll.contexto, nombre, args)
    db.add(AgenteAccionLog(usuario_id=ll.contexto.usuario_id, sesion_id=ll.sesion_id, herramienta=nombre[:40], argumentos=args, ok=ok, resumen=resumen))
    db.commit()
    ll.usadas.append(nombre)
    return contenido


def anotar(db: Session, ll: Llamada, rol: str, texto: str) -> None:
    """Lo que se dijo queda como una conversación más (el audio no se guarda)."""
    db.add(AgenteMensaje(sesion_id=ll.sesion_id, usuario_id=ll.contexto.usuario_id, rol=rol, texto=texto, uso_id=ll.uso_id))
    db.commit()


def finalizar(db: Session, ll: Llamada, segundos: int, respondio: bool, tokens_entrada: int = 0, tokens_salida: int = 0,
              error: Optional[str] = None) -> dict:
    db.rollback()  # si algo falló a medias, se parte de una sesión limpia
    cfg = configuracion(db)
    uid = ll.contexto.usuario_id
    uso = db.get(UsoIa, ll.uso_id)
    segundos = max(0, min(segundos, ll.max_segundos)) if respondio else 0
    cobro = min(_creditos_de(cfg, segundos), ll.reservado) if segundos else Decimal(0)
    if uso is not None and uso.estado == "en_curso":
        libro.mover(db, uid, ll.reservado, "liberacion", uso_id=uso.id, referencia="Fin de la llamada", clave=f"liberacion:{uso.id}")
        if cobro > 0:
            libro.mover(db, uid, -cobro, "consumo", uso_id=uso.id, referencia=f"llamada/{segundos}s", clave=f"consumo:{uso.id}")
        uso.tokens_entrada, uso.tokens_salida, uso.creditos = tokens_entrada, tokens_salida, cobro
        uso.costo_usd = costo_usd(segundos, 0, dec(cfg.llamada_usd_minuto) / 60 * 1_000_000, 0)
        uso.estado, uso.duracion_ms = ("error" if error and not respondio else "ok"), segundos * 1000
        uso.error = (error or "")[:300] or None
    ses = db.get(AgenteSesion, ll.sesion_id)
    if ses is not None:
        if not db.scalar(select(AgenteMensaje.id).where(AgenteMensaje.sesion_id == ses.id).limit(1)) and not ll.contexto.propuestas_creadas:
            db.delete(ses)
        else:
            ses.actualizado_en = datetime.now(timezone.utc)
    db.commit()
    return dict(segundos=segundos, creditos=float(cobro), saldo=float(libro.saldo(db, uid)))


# ---- Gemini Live -------------------------------------------------------------------------------------------

@asynccontextmanager
async def _gemini_live(ll: Llamada):
    from google import genai
    from google.genai import types

    clave = os.environ.get("GEMINI_API_KEY", "")
    if not clave:
        raise ErrorProveedor("Falta configurar GEMINI_API_KEY en el servidor.")
    cliente = genai.Client(api_key=clave)
    herramientas = [types.Tool(function_declarations=[
        types.FunctionDeclaration(name=h.nombre, description=h.descripcion, parameters_json_schema=h.parametros, behavior="BLOCKING")
        for h in ll.herramientas])] if ll.herramientas else None
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"], system_instruction=ll.sistema, tools=herramientas,
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=ll.voz))),
        input_audio_transcription=types.AudioTranscriptionConfig(), output_audio_transcription=types.AudioTranscriptionConfig(),
        # Sensibilidad baja (ajuste probado en Medic Bolivia): el ruido de fondo no interrumpe al asistente.
        realtime_input_config=types.RealtimeInputConfig(automatic_activity_detection=types.AutomaticActivityDetection(
            start_of_speech_sensitivity="START_SENSITIVITY_LOW", end_of_speech_sensitivity="END_SENSITIVITY_LOW",
            prefix_padding_ms=300, silence_duration_ms=500)))
    async with cliente.aio.live.connect(model=ll.modelo, config=config) as sesion:
        yield sesion


abrir_sesion = _gemini_live
