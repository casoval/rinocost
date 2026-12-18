"""El registro de peticiones lentas escribe una línea solo cuando se pasa del umbral y no altera la respuesta."""
import asyncio
import logging
import unittest

from app.lentas import RegistroLentas


async def _app_lenta(scope, receive, send):
    await asyncio.sleep(0.03)
    await send({"type": "http.response.start", "status": 201, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def _llamar(mw):
    enviados = []

    async def send(m):
        enviados.append(m)
    await mw({"type": "http", "method": "POST", "path": "/x"}, None, send)
    return enviados


class PruebaLentas(unittest.TestCase):
    def test_registra_si_pasa_el_umbral(self):
        with self.assertLogs("uvicorn.error", level="WARNING") as cap:
            env = asyncio.run(_llamar(RegistroLentas(_app_lenta, umbral_ms=10)))
        self.assertIn("LENTA", cap.output[0])
        self.assertIn("POST /x -> 201", cap.output[0])
        self.assertEqual(env[1]["body"], b"ok")

    def test_no_registra_bajo_el_umbral_ni_apagado(self):
        for umbral in (5000, 0):
            with self.assertNoLogs("uvicorn.error", level="WARNING"):
                env = asyncio.run(_llamar(RegistroLentas(_app_lenta, umbral_ms=umbral)))
            self.assertEqual(env[0]["status"], 201)

    def test_websocket_pasa_sin_tocarse(self):
        llamado = []

        async def app(scope, receive, send):
            llamado.append(scope["type"])
        asyncio.run(RegistroLentas(app, umbral_ms=1)({"type": "websocket"}, None, None))
        self.assertEqual(llamado, ["websocket"])


if __name__ == "__main__":
    unittest.main()
