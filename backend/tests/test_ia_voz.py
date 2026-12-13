"""Voz: notas de voz (transcripción medida) y llamada en vivo (SDK real contra un Gemini Live falso, cobro por tiempo, permisos)."""
import os
import unittest
from unittest import mock

try:
    from test_ia_creditos import HAY_DEPS, PRECIOS
    from test_ia_agentes import Agente
except ImportError:
    from tests.test_ia_creditos import HAY_DEPS, PRECIOS
    from tests.test_ia_agentes import Agente

if HAY_DEPS:
    import importlib.util
    from decimal import Decimal

    from sqlalchemy import select
    from starlette.websockets import WebSocketDisconnect

    from app.db.models import AgenteMensaje, AgenteSesion, ConfiguracionIa, UsoIa
    from app.ia import creditos as libro
    from app.ia.proveedores import RespuestaIA

HAY_LIVE = HAY_DEPS and all(importlib.util.find_spec(m) for m in ("websockets", "google.genai"))
if HAY_LIVE:
    try:
        from gemini_live_falso import GeminiLiveFalso
    except ImportError:
        from tests.gemini_live_falso import GeminiLiveFalso

AUDIO = b"\x1a\x45\xdf\xa3" + b"x" * 4000


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestNotaDeVoz(Agente):
    def enviar(self, datos=AUDIO, tipo="audio/webm;codecs=opus", codigo=200):
        r = self.ana.post("/ia/voz", files={"audio": ("nota.webm", datos, tipo)})
        self.assertEqual(r.status_code, codigo, r.text[:300])
        return r.json()

    def test_transcribe_cobra_y_marca_el_canal(self):
        self.consentir()
        self.falso.guion = [RespuestaIA("¿Cuánto cemento lleva?", 300, 20)]
        r = self.enviar()
        self.assertEqual(r["texto"], "¿Cuánto cemento lleva?")
        self.assertGreater(r["creditos"], 0)
        self.assertEqual(self.falso.llamadas[0]["mensajes"][0].audio, (AUDIO, "audio/webm"))
        with self.Sesion() as db:
            u = db.scalar(select(UsoIa))
            self.assertEqual((u.agente, u.canal, u.estado), ("voz", "nota_voz", "ok"))
            self.assertEqual(db.scalars(select(AgenteMensaje)).all(), [])  # nada se envía solo

    def test_sin_aceptar_formato_malo_o_demasiado_grande_no_se_llama_al_modelo(self):
        self.assertTrue(self.enviar(codigo=409)["requiere_consentimiento"])
        self.consentir()
        self.enviar(tipo="video/mp4", codigo=422)
        self.enviar(datos=b"x", codigo=422)
        self.enviar(datos=b"x" * 3_000_001, codigo=413)
        self.assertEqual(self.falso.llamadas, [])


@unittest.skipUnless(HAY_LIVE, "Faltan dependencias para la llamada.")
class TestLlamada(Agente):
    def setUp(self):
        super().setUp()
        self.gemini = GeminiLiveFalso()
        self.gemini.__enter__()
        self.addCleanup(self.gemini.__exit__)
        entorno = mock.patch.dict(os.environ, {"GEMINI_API_KEY": "clave-falsa"})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.encender()

    def encender(self, activa=True):
        with self.Sesion() as db:
            db.get(ConfiguracionIa, 1).llamada_activa = activa
            db.commit()

    def conectar(self, cliente=None, origen="http://testserver", proyecto=None):
        ruta = "/ia/llamada/ws" + (f"?proyecto_id={proyecto}" if proyecto else "")
        return (cliente or self.ana).websocket_connect(ruta, headers={"origin": origen})

    def hasta(self, ws, tipo):
        """Lee hasta el aviso `tipo`; devuelve (avisos, bytes de audio)."""
        avisos, audio = [], 0
        while True:
            m = ws.receive()
            if m.get("bytes"):
                audio += len(m["bytes"])
                continue
            self.assertNotEqual(m["type"], "websocket.close", avisos)
            import json
            avisos.append(json.loads(m["text"]))
            if avisos[-1]["tipo"] == tipo:
                return avisos, audio

    def saldo(self):
        with self.Sesion() as db:
            return libro.saldo(db, self.ana_id)

    def test_llamada_completa_usa_herramientas_guarda_el_texto_y_cobra_el_tiempo(self):
        self.consentir()
        antes = self.saldo()
        with self.conectar(proyecto=self.p1) as ws:
            avisos, _ = self.hasta(ws, "lista")
            self.assertGreater(avisos[-1]["max_segundos"], 0)
            _, audio = self.hasta(ws, "texto")  # el saludo
            self.assertEqual(audio, 4800)
            ws.send_bytes(b"\x00\x00" * 1600)
            avisos, _ = self.hasta(ws, "texto")
            avisos += self.hasta(ws, "texto")[0]
            self.assertEqual([a["rol"] for a in avisos if a["tipo"] == "texto"], ["user", "model"])
            ws.send_json({"tipo": "colgar"})
            fin = self.hasta(ws, "fin")[0][-1]
        self.assertEqual(fin["motivo"], "colgada")
        self.assertGreater(fin["creditos"], 0)
        self.assertEqual(self.saldo(), antes - Decimal(str(fin["creditos"])))
        self.assertEqual(self.acciones(), [("resumen_proyecto", True)])
        setup = self.gemini.recibido[0]["setup"]
        self.assertIn("gemini-3.8-live", setup["model"])
        self.assertIn("BLOCKING", str(setup["tools"]))
        self.assertIn(str(self.p1), str(setup.get("systemInstruction") or setup.get("system_instruction")))
        with self.Sesion() as db:
            u = db.scalar(select(UsoIa))
            self.assertEqual((u.canal, u.estado, u.tokens_entrada, u.tokens_salida), ("llamada", "ok", 200, 100))
            self.assertEqual(db.scalar(select(AgenteSesion)).canal, "llamada")
            self.assertEqual(len(db.scalars(select(AgenteMensaje)).all()), 3)

    def test_la_herramienta_no_puede_leer_el_proyecto_de_otra_cuenta(self):
        self.consentir(nivel=2)
        self.gemini.herramienta = ("resumen_proyecto", {"proyecto_id": self.pb})
        with self.conectar(proyecto=self.p1) as ws:
            self.hasta(ws, "texto")
            ws.send_bytes(b"\x00\x00" * 1600)
            self.hasta(ws, "texto")
            self.hasta(ws, "texto")
            ws.send_json({"tipo": "colgar"})
            self.hasta(ws, "fin")
        self.assertEqual(self.acciones(), [("resumen_proyecto", False)])
        self.assertNotIn("Obra de Beto", str(self.gemini.recibido))

    def test_el_servidor_corta_al_llegar_al_tiempo_que_alcanza_el_saldo(self):
        self.consentir()
        with self.Sesion() as db:
            db.get(ConfiguracionIa, 1).llamada_usd_minuto = 1  # 13,92 créditos/min
            db.get(ConfiguracionIa, 1).tope_solicitud_creditos = Decimal("7")
            db.commit()
        with mock.patch("app.ia.llamada.MIN_SEGUNDOS", 1), self.Sesion() as db:
            from app.ia import llamada
            ll = llamada.preparar(db, self.ana_id, None)
            self.assertEqual(ll.max_segundos, 30)  # 7 créditos ÷ 13,92 por minuto
            self.assertEqual(self.saldo(), Decimal("43.04"))  # 50 − 6,96
            self.assertEqual(llamada.finalizar(db, ll, 999, True)["segundos"], 30)  # nunca más de lo reservado
        self.assertEqual(self.saldo(), Decimal("43.04"))  # 50 − 6,96

    def test_si_gemini_no_contesta_no_se_cobra(self):
        self.consentir()
        antes = self.saldo()
        self.gemini.url = "ws://127.0.0.1:1"  # nadie escucha ahí
        with self.conectar() as ws:
            fin = self.hasta(ws, "fin")[0][-1]
        self.assertEqual((fin["motivo"], fin["creditos"]), ("error", 0))
        self.assertEqual(self.saldo(), antes)

    def test_rechazos_sin_sesion_otro_origen_apagada_sin_permiso_sin_saldo_o_proyecto_ajeno(self):
        def error(**kw):
            with self.conectar(**kw) as ws:
                return ws.receive_json()["codigo"]
        with self.assertRaises(WebSocketDisconnect):
            with self.conectar(origen="https://otro.sitio") as ws:
                ws.receive_json()
        self.ana.get("/ia/saldo")
        self.assertEqual(error(), 409)  # no aceptó la privacidad
        self.consentir()
        self.assertEqual(error(proyecto=self.pb), 404)
        self.encender(False)
        self.assertEqual(error(), 503)
        self.encender()
        from fastapi.testclient import TestClient
        from app.main import app
        self.assertEqual(error(cliente=TestClient(app)), 401)
        self.consentir(self.beto)
        self.assertEqual(error(cliente=self.beto), 402)
        self.assertEqual(self.gemini.recibido, [])

    def test_estado_y_ajustes_del_administrador(self):
        r = self.ok(self.ana.get("/ia/llamada"))
        self.assertTrue(r["disponible"])
        self.assertAlmostEqual(r["creditos_por_minuto"], 0.4176)  # 0,03 × 6,96 × 2
        cfg = self.ok(self.admin.get("/admin/ia/configuracion"))
        self.assertEqual(cfg["llamada_modelo"], "gemini-3.8-live")
        cfg["llamada_max_minutos"] = 30
        self.assertEqual(self.admin.put("/admin/ia/configuracion", json=cfg).status_code, 422)


if __name__ == "__main__":
    unittest.main()
