"""Registro de las peticiones lentas, para saber con datos (y no a ojo) qué endpoints pesan en producción.

Escribe una línea en el log de uvicorn por cada petición HTTP que tarde más de RINOCOST_LENTO_MS (1000 por defecto; 0 la apaga):
    LENTA 1634 ms POST /proyectos/modulos/3/items -> 201
Es un middleware ASGI puro: no toca WebSockets ni lee el cuerpo, y cuesta un par de lecturas del reloj por petición.
"""
import logging
import os
import time

_log = logging.getLogger("uvicorn.error")
UMBRAL_MS = int(os.environ.get("RINOCOST_LENTO_MS", "1000") or 0)


class RegistroLentas:
    def __init__(self, app, umbral_ms: int = UMBRAL_MS):
        self.app, self.umbral = app, umbral_ms

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.umbral <= 0:
            return await self.app(scope, receive, send)
        inicio, estado = time.perf_counter(), [0]

        async def enviar(mensaje):
            if mensaje["type"] == "http.response.start":
                estado[0] = mensaje["status"]
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        finally:
            ms = (time.perf_counter() - inicio) * 1000
            if ms >= self.umbral:
                _log.warning("LENTA %d ms %s %s -> %s", ms, scope["method"], scope["path"], estado[0] or "?")
