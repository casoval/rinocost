"""Correcciones del agente: acceso a bibliotecas, listados paginados y respuesta a todas las llamadas."""
import unittest

try:
    from test_ia_apu import ApuBase, llamar, texto
    from test_ia_propuestas import HAY_DEPS
except ImportError:
    from tests.test_ia_apu import ApuBase, llamar, texto
    from tests.test_ia_propuestas import HAY_DEPS

if HAY_DEPS:
    from app.db import alcance
    from app.db.models import Proyecto
    from app.ia import herramientas as herr
    from app.ia.proveedores import Llamada, RespuestaIA
    from app.services import proyectos as srv


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestCorrecciones(ApuBase):
    def test_sin_acceso_a_bibliotecas_no_se_llama_al_modelo(self):
        self.consentir(nivel=1)
        for agente in ("presupuesto", "apu", "materiales"):
            r = self.chat(proyecto_id=self.p1, agente=agente, codigo=(409,))
            self.assertTrue(r["requiere_acceso_proyecto"])
        self.assertEqual(self.falso.llamadas, [])

    def test_listados_largos_se_pueden_recorrer_completos(self):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            m = srv.crear_modulo(db, db.get(Proyecto, self.p1), "Obra")
            for i in range(120):
                srv.crear_item(db, m.id, f"Revestimiento cerámico esmaltado en muros interiores de baños, incluye mortero y fragüe, tipo {i}" * 2, "m2", "10")
            ctx = herr.Contexto(db, self.ana_id, 2, self.p1)
            vistos, desde = [], 0
            while desde is not None:
                r, ok, resumen = herr.ejecutar(ctx, "listar_items", {"limite": 50, "desde": desde})
                self.assertTrue(ok, resumen)
                vistos += [x["id"] for x in r["datos"]["items"]]
                desde = r["datos"]["siguiente_desde"]
        self.assertGreaterEqual(len(vistos), 120)
        self.assertEqual(len(vistos), len(set(vistos)))

    def test_cada_llamada_recibe_respuesta_aunque_pase_del_tope(self):
        self.consentir()
        muchas = [Llamada("resumen_proyecto", {}, f"c{i}") for i in range(6)]
        self.falso.guion = [RespuestaIA("", 200, 50, llamadas=muchas), texto("listo")]
        r = self.chat(proyecto_id=self.p1, agente="apu")
        self.assertEqual(len(r["herramientas_usadas"]), 4)
        ultimo = self.falso.llamadas[-1]
        mensajes = ultimo["mensajes"] if isinstance(ultimo, dict) else ultimo.mensajes
        self.assertEqual([x.id for x in mensajes[-1].resultados], [f"c{i}" for i in range(6)])


if __name__ == "__main__":
    unittest.main()
