"""Un Gemini Live de mentira que habla el protocolo real por WebSocket: así las pruebas usan el SDK de Google sin salir a internet.

Guion: saluda al recibir el primer texto; al oír audio transcribe una pregunta y pide la herramienta `resumen_proyecto`; con su
resultado contesta. `recibido` guarda todo lo que mandó el servidor.
"""
import asyncio
import base64
import json
import threading

from unittest import mock

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

AUDIO = base64.b64encode(b"\x00\x10" * 2400).decode()  # 0,1 s a 24 kHz


def _habla(texto, **extra):
    return [{"serverContent": {"modelTurn": {"role": "model", "parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": AUDIO}}]}}},
            {"serverContent": {"outputTranscription": {"text": texto}}},
            {"serverContent": {"turnComplete": True}, "usageMetadata": {"promptTokenCount": 100, "responseTokenCount": 50}, **extra}]


class GeminiLiveFalso:
    def __init__(self, herramienta=("resumen_proyecto", {})):
        self.herramienta = herramienta
        self.recibido: list[dict] = []
        self._listo = threading.Event()
        self._hilo = threading.Thread(target=self._correr, daemon=True)

    async def _atender(self, ws):
        oido = False
        async for crudo in ws:
            m = json.loads(crudo)
            self.recibido.append(m)
            salida = []
            if "setup" in m:
                salida = [{"setupComplete": {}}]
            elif "toolResponse" in m or "tool_response" in m:
                salida = _habla("Tu proyecto tiene un módulo.")
            elif (r := m.get("realtimeInput") or m.get("realtime_input")) is not None:
                if r.get("text"):
                    salida = _habla("Hola, ¿en qué te ayudo?")
                elif not oido:
                    oido = True
                    nombre, args = self.herramienta
                    salida = [{"serverContent": {"inputTranscription": {"text": "¿Cómo va mi proyecto?"}}},
                              {"toolCall": {"functionCalls": [{"id": "f1", "name": nombre, "args": args}]}}]
            for s in salida:
                await ws.send(json.dumps(s))

    def _correr(self):
        async def principal():
            self._fin = asyncio.Event()
            self._bucle = asyncio.get_running_loop()
            async with serve(self._atender, "127.0.0.1", 0, max_size=None) as s:
                self.url = f"ws://127.0.0.1:{s.sockets[0].getsockname()[1]}"
                self._listo.set()
                await self._fin.wait()
        asyncio.run(principal())

    def __enter__(self):
        self._hilo.start()
        assert self._listo.wait(5)
        # El SDK siempre usa wss://: aquí (solo en pruebas) se le apunta al servidor local sin cifrar.
        self.redireccion = mock.patch("google.genai.live.ws_connect", lambda _uri, **kw: connect(self.url, additional_headers=kw.get("additional_headers")))
        self.redireccion.start()
        return self

    def __exit__(self, *_):
        self.redireccion.stop()
        self._bucle.call_soon_threadsafe(self._fin.set)
        self._hilo.join(5)
