"""Canal (WebSocket) de la llamada de voz.

Navegador → servidor: audio PCM 16 bits mono a 16 kHz (binario) y {"tipo": "colgar"}.
Servidor → navegador: audio PCM a 24 kHz (binario) y avisos JSON: lista, texto, interrumpido, propuestas, error, fin.
"""
import asyncio
import json
import logging
import math
import time
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from ..auth import ajustes, servicio
from ..db import alcance
from ..db.session import get_db
from ..ia import llamada as srv
from ..ia.medicion import ErrorIa

router = APIRouter(prefix="/ia/llamada", tags=["ia"])
log = logging.getLogger(__name__)

MAX_SIMULTANEAS = 5  # el servidor es compartido (un solo proceso)
TIEMPO_CONEXION = 15
_BYTES_POR_SEG = 32_000  # PCM 16 kHz de 16 bits
_abiertas: set[int] = set()
_LOCALES = {"localhost", "127.0.0.1", "::1"}


def _origen_valido(ws: WebSocket) -> bool:
    """La cookie viaja sola: sin esta comprobación otra página podría abrir llamadas a nombre de la persona."""
    origen = urlsplit(ws.headers.get("origin", "")).hostname
    destino = urlsplit("//" + ws.headers.get("host", "")).hostname
    return bool(origen) and (origen == destino or (origen in _LOCALES and destino in _LOCALES))


@router.websocket("/ws")
async def llamada_en_vivo(ws: WebSocket, proyecto_id: Optional[int] = None, db: Session = Depends(get_db)):
    if not _origen_valido(ws):
        await ws.close(code=1008)
        return
    await ws.accept()

    def autenticar():
        u = servicio.usuario_de_token(db, ws.cookies.get(ajustes.NOMBRE_COOKIE))
        if u is None or not u.activo:
            return None
        alcance.fijar(db, u.id)  # desde aquí solo se ven los datos de esta persona
        return u.id

    async def rechazar(mensaje: str, codigo: int):
        await ws.send_json({"tipo": "error", "mensaje": mensaje, "codigo": codigo})
        await ws.close()

    uid = await asyncio.to_thread(autenticar)
    if uid is None:
        return await rechazar("Inicia sesión para continuar.", 401)
    if uid in _abiertas:
        return await rechazar("Ya tienes una llamada abierta. Cuélgala antes de empezar otra.", 409)
    if len(_abiertas) >= MAX_SIMULTANEAS:
        return await rechazar("Hay muchas llamadas en este momento. Intenta en unos minutos.", 429)
    _abiertas.add(uid)
    try:
        try:
            ll = await asyncio.to_thread(srv.preparar, db, uid, proyecto_id)
        except ErrorIa as e:
            return await rechazar(e.mensaje, e.codigo)
        await _conducir(ws, db, ll)
    finally:
        _abiertas.discard(uid)


async def _conducir(ws: WebSocket, db: Session, ll: srv.Llamada) -> None:
    st = dict(inicio=None, respondio=False, entrada=0, salida=0, persona="", ia="", motivo="colgada", error=None)
    base_datos = asyncio.Lock()  # una sola sesión de base: se usa de a una operación

    async def en_base(fn, *args):
        async with base_datos:
            return await asyncio.shield(asyncio.to_thread(fn, db, ll, *args))

    async def avisar(dato: dict):
        try:
            await ws.send_json(dato)
        except Exception:  # noqa: BLE001 — el navegador ya se fue
            pass

    async def volcar():
        for clave, rol in (("persona", "user"), ("ia", "model")):
            t, st[clave] = st[clave].strip(), ""
            if t:
                await en_base(srv.anotar, rol, t)
                await avisar({"tipo": "texto", "rol": rol, "texto": t})

    async def del_navegador(gemini):
        from google.genai import types
        recibidos = 0
        while True:
            m = await ws.receive()
            if m["type"] == "websocket.disconnect":
                return
            if datos := m.get("bytes"):
                recibidos += len(datos)
                # Nunca más audio que el tiempo transcurrido (con margen): el costo real no puede superar lo cobrado.
                if len(datos) > 64_000 or recibidos > _BYTES_POR_SEG * (time.monotonic() - st["inicio"] + 3) * 1.5:
                    st["motivo"] = "audio_invalido"
                    return
                await gemini.send_realtime_input(audio=types.Blob(data=datos, mime_type="audio/pcm;rate=16000"))
            elif texto := m.get("text"):
                try:
                    if json.loads(texto).get("tipo") == "colgar":
                        return
                except (ValueError, AttributeError):
                    pass

    async def de_gemini(gemini):
        from google.genai import types
        while True:
            hubo = False
            async for m in gemini.receive():
                hubo = True
                if (u := m.usage_metadata) is not None:  # solo informativo: se cobra por tiempo
                    st["entrada"] += u.prompt_token_count or 0
                    st["salida"] += (u.response_token_count or 0) + (u.thoughts_token_count or 0)
                if (c := m.server_content) is not None:
                    if c.interrupted:
                        await avisar({"tipo": "interrumpido"})
                    for p in (c.model_turn.parts or []) if c.model_turn else []:
                        if p.inline_data and p.inline_data.data:
                            st["respondio"] = True
                            await ws.send_bytes(p.inline_data.data)
                    if c.input_transcription and c.input_transcription.text:
                        st["persona"] += c.input_transcription.text
                    if c.output_transcription and c.output_transcription.text:
                        st["ia"] += c.output_transcription.text
                    if c.turn_complete or c.interrupted:
                        await volcar()
                if m.tool_call and m.tool_call.function_calls:
                    antes = len(ll.contexto.propuestas_creadas)
                    respuestas = []
                    for f in m.tool_call.function_calls[:4]:
                        r = await en_base(srv.usar_herramienta, f.name, dict(f.args or {}))
                        respuestas.append(types.FunctionResponse(id=f.id, name=f.name, response=r))
                    await gemini.send_tool_response(function_responses=respuestas)
                    if len(ll.contexto.propuestas_creadas) > antes:
                        await avisar({"tipo": "propuestas", "ids": list(ll.contexto.propuestas_creadas)})
            if not hubo:
                raise ConnectionError("Gemini cerró la llamada.")

    tareas: list[asyncio.Task] = []
    try:
        contexto = srv.abrir_sesion(ll)
        gemini = await asyncio.wait_for(contexto.__aenter__(), TIEMPO_CONEXION)
        try:
            st["inicio"] = time.monotonic()
            await avisar({"tipo": "lista", "max_segundos": ll.max_segundos, "creditos_por_minuto": float(ll.creditos_por_minuto)})
            await gemini.send_realtime_input(text="Saluda en una frase corta y pregunta en qué ayudas.")
            tareas = [asyncio.create_task(del_navegador(gemini)), asyncio.create_task(de_gemini(gemini))]
            hechas, _ = await asyncio.wait(tareas, timeout=ll.max_segundos, return_when=asyncio.FIRST_COMPLETED)
            if not hechas:
                st["motivo"] = "tiempo"
            for t in hechas:
                if (e := t.exception()) is not None and not isinstance(e, WebSocketDisconnect):
                    raise e
        finally:
            for t in tareas:
                t.cancel()
            await asyncio.gather(*tareas, return_exceptions=True)
            try:
                await asyncio.wait_for(contexto.__aexit__(None, None, None), 5)
            except Exception:  # noqa: BLE001
                log.warning("No se pudo cerrar la sesión de voz con limpieza.")
    except Exception as e:  # noqa: BLE001 — el detalle va al registro del servidor, no a la persona
        log.exception("Falló la llamada de voz")
        st["motivo"], st["error"] = "error", str(e)
    finally:
        segundos = math.ceil(time.monotonic() - st["inicio"]) if st["inicio"] is not None else 0
        try:
            await volcar()
        except Exception:  # noqa: BLE001
            log.exception("No se pudo guardar el final de la conversación")
        cierre = await en_base(srv.finalizar, segundos, st["respondio"], st["entrada"], st["salida"], st["error"])
        await avisar({"tipo": "fin", "motivo": st["motivo"], "sesion_id": ll.sesion_id, "propuestas": list(ll.contexto.propuestas_creadas), **cierre})
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass
