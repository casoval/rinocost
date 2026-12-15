"""Nivel automático: el sistema elige Rápido, Medio o Experto según la tarea (reglas en ia/auto.py). Ninguna prueba llama a internet."""
import unittest
from unittest import mock

try:
    from test_ia_agentes import Agente, texto
    from test_ia_creditos import HAY_DEPS
except ImportError:  # al correr con «python -m unittest tests.test_ia_auto»
    from tests.test_ia_agentes import Agente, texto
    from tests.test_ia_creditos import HAY_DEPS

if HAY_DEPS:
    from sqlalchemy import select

    from app.db.models import AgenteMensaje, UsoIa
    from app.ia import auto
    from app.ia.medicion import ErrorIa

TODOS = {"rapido", "estandar", "experto"}


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestReglas(unittest.TestCase):
    def test_cada_agente_empieza_en_su_nivel_base(self):
        for agente in ("asistente", "materiales"):
            self.assertEqual(auto.nivel_deseado(agente, 100), "rapido", agente)
        for agente in ("especificaciones", "apu", "presupuesto", "calculo", "cronograma", "bim"):
            self.assertEqual(auto.nivel_deseado(agente, 100), "estandar", agente)
        self.assertEqual(auto.nivel_deseado("agente-nuevo", 100), "rapido")  # lo que no se conoce empieza en lo más económico

    def test_una_conversacion_larga_sube_un_nivel_por_umbral_sin_pasar_del_experto(self):
        chico, grande = auto.UMBRALES
        self.assertEqual([auto.nivel_deseado("asistente", t) for t in (chico - 1, chico, grande - 1, grande)], ["rapido", "estandar", "estandar", "experto"])
        self.assertEqual([auto.nivel_deseado("apu", t) for t in (chico - 1, chico, grande * 10)], ["estandar", "experto", "experto"])

    def test_el_piso_impide_bajar_pero_no_subir(self):
        self.assertEqual(auto.nivel_deseado("asistente", 10, piso="estandar"), "estandar")
        self.assertEqual(auto.nivel_deseado("apu", 10, piso="rapido"), "estandar")
        self.assertEqual(auto.nivel_deseado("asistente", 10, piso="no-existe"), "rapido")

    def test_si_el_nivel_esta_apagado_usa_el_mas_cercano_primero_hacia_abajo(self):
        self.assertEqual(auto.elegir({"rapido", "experto"}, "apu", 10), "rapido")  # pide Medio; baja a Rápido
        self.assertEqual(auto.elegir({"rapido", "estandar"}, "bim", 10 ** 6), "estandar")  # pide Experto; baja a Medio
        self.assertEqual(auto.elegir({"estandar"}, "asistente", 10), "estandar")  # pide Rápido; no hay abajo, sube
        self.assertEqual(auto.elegir({"experto"}, "asistente", 10), "experto")

    def test_sin_ningun_nivel_encendido_avisa_con_un_mensaje_claro(self):
        with self.assertRaises(ErrorIa) as c:
            auto.elegir(set(), "asistente", 10)
        self.assertEqual(c.exception.codigo, 409)

    def test_si_no_alcanza_el_saldo_baja_y_si_ninguno_alcanza_deja_el_pedido(self):
        self.assertEqual(auto.elegir(TODOS, "apu", 10, cabe=lambda n: n == "rapido"), "rapido")
        self.assertEqual(auto.elegir(TODOS, "apu", 10, cabe=lambda n: False), "estandar")  # que la medición avise «saldo insuficiente»


class Auto(Agente):
    def setUp(self):
        super().setUp()
        self.activar("estandar")
        self.activar("experto")

    def usados(self):
        with self.Sesion() as db:
            return [u.nivel for u in db.scalars(select(UsoIa).order_by(UsoIa.id))]


class TestAutoEnElChat(Auto):
    def test_una_consulta_del_dia_a_dia_va_al_nivel_rapido_y_lo_dice(self):
        self.consentir()
        r = self.chat(mensaje="hola", nivel="auto")
        self.assertEqual((r["nivel_usado"], r["automatico"]), ("rapido", True))
        self.assertEqual(self.usados(), ["rapido"])
        self.assertEqual(self.falso.llamadas[0]["nivel"], "rapido")

    def test_un_analisis_de_cronograma_va_al_nivel_medio(self):
        self.consentir(nivel=1)
        self.falso.guion = [texto("ok")]
        r = self.chat(mensaje="¿cómo reduzco el plazo?", nivel="auto", proyecto_id=self.p1, agente="cronograma")
        self.assertEqual((r["nivel_usado"], r["automatico"]), ("estandar", True))
        self.assertEqual(self.usados(), ["estandar"])

    def test_el_nivel_manual_se_respeta_y_no_figura_como_automatico(self):
        self.consentir()
        r = self.chat(mensaje="hola", nivel="experto")
        self.assertEqual((r["nivel_usado"], r["automatico"]), ("experto", False))

    def test_sin_indicar_nivel_todo_sigue_como_antes(self):
        self.consentir()
        r = self.chat(mensaje="hola")
        self.assertEqual((r["nivel_usado"], r["automatico"]), ("rapido", False))

    def test_un_nivel_inventado_se_rechaza(self):
        self.consentir()
        self.chat(mensaje="hola", nivel="magico", codigo=(422,))
        self.assertEqual(self.falso.llamadas, [])

    def test_en_una_conversacion_el_automatico_no_baja_de_lo_que_ya_uso(self):
        self.consentir()
        with mock.patch.object(auto, "UMBRALES", (10, 10 ** 9)):  # con tan poco texto ya pide el nivel Medio
            sesion = self.chat(mensaje="hola, ¿me ayudas con algo?", nivel="auto")["sesion_id"]
        self.assertEqual(self.usados(), ["estandar"])
        r = self.chat(mensaje="ok", nivel="auto", sesion_id=sesion)  # ahora pediría Rápido, pero la conversación ya iba en Medio
        self.assertEqual(r["nivel_usado"], "estandar")

    def test_si_la_persona_cambia_a_mano_el_piso_se_reinicia(self):
        self.consentir()
        with mock.patch.object(auto, "UMBRALES", (10, 10 ** 9)):
            sesion = self.chat(mensaje="hola, ¿me ayudas con algo?", nivel="auto")["sesion_id"]
        self.chat(mensaje="gracias", nivel="rapido", sesion_id=sesion)
        self.assertEqual(self.chat(mensaje="ok", nivel="auto", sesion_id=sesion)["nivel_usado"], "rapido")

    def test_la_respuesta_guarda_que_fue_automatica_y_con_que_nivel(self):
        self.consentir()
        self.chat(mensaje="hola", nivel="auto")
        with self.Sesion() as db:
            meta = db.scalars(select(AgenteMensaje).where(AgenteMensaje.rol == "model")).one().meta
        self.assertEqual((meta["automatico"], meta["nivel_modelo"]), (True, "rapido"))

    def test_si_el_nivel_pedido_esta_apagado_usa_el_mas_cercano(self):
        self.activar("estandar", activo=False)
        self.consentir(nivel=1)
        r = self.chat(mensaje="¿cómo reduzco el plazo?", nivel="auto", proyecto_id=self.p1, agente="cronograma")
        self.assertEqual(r["nivel_usado"], "rapido")

    def test_si_el_saldo_no_alcanza_para_el_nivel_pedido_baja_en_vez_de_fallar(self):
        self.activar("estandar", precio_salida_usd=100_000)  # una tarea de este agente reservaría muchísimo más que el saldo de Ana
        self.consentir(nivel=1)
        r = self.chat(mensaje="¿cómo reduzco el plazo?", nivel="auto", proyecto_id=self.p1, agente="cronograma")
        self.assertEqual(r["nivel_usado"], "rapido")


class TestEstimacion(Auto):
    def estimar(self, codigo=(200,), **q):
        r = self.ana.get("/ia/estimar", params=q)
        self.assertIn(r.status_code, codigo, r.text[:300])
        return r.json()

    def test_con_auto_la_estimacion_dice_que_nivel_se_usaria(self):
        e = self.estimar(nivel="auto", caracteres=100, agente="asistente")
        self.assertEqual((e["nivel"], e["automatico"]), ("rapido", True))
        e = self.estimar(nivel="auto", caracteres=100, agente="cronograma")
        self.assertEqual((e["nivel"], e["automatico"]), ("estandar", True))
        self.assertGreater(e["creditos_maximo"], 0)

    def test_la_estimacion_de_un_nivel_fijo_no_cambia(self):
        e = self.estimar(nivel="experto", caracteres=100)
        self.assertEqual((e["nivel"], e["automatico"]), ("experto", False))
        self.estimar(nivel="magico", codigo=(422,))

    def test_con_la_conversacion_la_estimacion_respeta_el_piso(self):
        self.consentir()
        with mock.patch.object(auto, "UMBRALES", (10, 10 ** 9)):
            sesion = self.chat(mensaje="hola, ¿me ayudas con algo?", nivel="auto")["sesion_id"]
        self.assertEqual(self.estimar(nivel="auto", caracteres=5, sesion_id=sesion)["nivel"], "estandar")
        self.assertEqual(self.estimar(nivel="auto", caracteres=5)["nivel"], "rapido")  # sin conversación no hay piso


if __name__ == "__main__":
    unittest.main()
