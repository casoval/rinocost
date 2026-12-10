"""Modo semiautomático: cola de preguntas, respuestas y memoria de lo confirmado (para todos los proyectos)."""
import unittest
from decimal import Decimal as D

from tests import test_bibliotecas_db as base


@unittest.skipUnless(base.HAY_DEPS, "Faltan dependencias (sqlalchemy/pydantic).")
class TestModoSemi(base.TestBibliotecasYVinculacion):
    def _semi(self, p=None):
        r = base.apu_srv.vincular_automatico(self.db, p or self.p, "hibrido", estimar=False)
        self.db.refresh(p or self.p)
        return r

    def _preguntas(self):
        return base.preg_srv.calcular(self.db, self.p)

    def _ids(self):
        return [q.id for q in self._preguntas().preguntas]

    def _responder(self, id_, **kw):
        base.preg_srv.responder(self.db, self.p, id_, **kw)
        self.db.refresh(self.p)

    def _lineas(self, n):
        return {l.descripcion: l for l in self._salida(n).apu.lineas}

    # ---- qué se pregunta
    def test_pregunta_por_el_item_sin_apu_y_lo_no_verde(self):
        self._con_pliego(n3=[("mano_obra", "Albañil"), ("mano_obra", "Pintor")])
        self._semi()
        ids = self._ids()
        item2 = self.items[2]
        self.assertIn(f"apu:{self.items[3].id}", ids) if self.items[3].apu is None else None
        self.assertIn("recurso:mano_obra|pintor", ids)  # «Pintor» no existe en la biblioteca
        self.assertIn(f"cantidad:{self.items[3].id}", ids)  # las cantidades del pliego no se inventan
        self.assertNotIn("recurso:mano_obra|albanil", ids)  # Albañil sí está: no hay duda
        # el ítem 2 se vinculó con confianza alta: sus líneas exactas no preguntan
        self.assertFalse([i for i in ids if i == f"cantidad:{item2.id}"])

    def test_ordenadas_por_impacto(self):
        self._con_pliego(n3=[("mano_obra", "Pintor")])
        self._semi()
        impactos = [D(q.impacto.replace(",", "")) for q in self._preguntas().preguntas]
        self.assertEqual(impactos, sorted(impactos, reverse=True))

    def test_item_sin_apu_ni_pliego_pregunta_con_opciones_vacias(self):
        self._semi()  # el ítem 3 no tiene pliego ni APU parecido
        q = next(q for q in self._preguntas().preguntas if q.id == f"apu:{self.items[3].id}")
        self.assertEqual(q.tipo, "apu")
        self.assertIn("No hay ítems parecidos", q.contexto)

    def test_vinculo_de_confianza_media_pregunta_con_candidatos(self):
        self._con_pliego(n1=[("mano_obra", "Peón")])
        base.apu_srv.vincular_item(self.db, self.items[1], self.apu1.id, "hibrido", recordar=False, confianza="media", confirmado=False)
        self.db.refresh(self.p)
        q = next(q for q in self._preguntas().preguntas if q.id == f"apu:{self.items[1].id}")
        self.assertTrue(any(o.recomendada and o.id == f"apu:{self.apu1.id}" for o in q.opciones))
        self._responder(q.id, opcion=f"apu:{self.apu1.id}")
        self.assertNotIn(q.id, self._ids())
        self.assertTrue(self.items[1].vinculo_confirmado)

    # ---- responder
    def test_responder_recurso_elige_uno_recuerda_la_equivalencia_y_pone_precio(self):
        self._con_pliego(n3=[("mano_obra", "Pintor")])
        self._semi()
        q = next(q for q in self._preguntas().preguntas if q.id == "recurso:mano_obra|pintor")
        peon = next(c for c in base.apu_srv._catalogo(self.db) if c.nombre == "Peón")
        self._responder(q.id, opcion=f"rec:{peon.id}")
        l = self._lineas(3)["Pintor"]
        self.assertEqual((l.precio_unitario, l.unidad), ("20", "Hr"))
        self.assertIn(("mano_obra", "Pintor", "Peón"), [(e.tipo, e.nombre_a, e.nombre_b) for e in base.eq_srv.listar(self.db)] +
                      [(e.tipo, e.nombre_b, e.nombre_a) for e in base.eq_srv.listar(self.db)])
        self.assertNotIn("recurso:mano_obra|pintor", self._ids())

    def test_responder_recurso_con_un_precio_nuevo_lo_aplica_a_todo_el_proyecto_y_lo_recuerda(self):
        self._con_pliego(n3=[("mano_obra", "Pintor")])
        self._semi()
        self._responder("recurso:mano_obra|pintor", valor="35")
        self.assertEqual(self._lineas(3)["Pintor"].precio_unitario, "35")
        conf = base.conf_srv.cargar(self.db)
        self.assertEqual(conf[("precio", "mano_obra|pintor", "")], D("35"))

    def test_lo_confirmado_vale_para_otro_proyecto(self):
        self._con_pliego(n3=[("mano_obra", "Pintor")])
        self._semi()
        self._responder("recurso:mano_obra|pintor", valor="35")
        otro = base.srv.crear_desde_b1(self.db, base._b1(), "Otro proyecto", None)
        base.srv.guardar_especificaciones(self.db, otro, base._esp(n3=[("mano_obra", "Pintor")]), "e.pdf")
        self._semi(otro)  # semi: no estima, pero sí usa lo que ya confirmaste
        item3 = next(i for m in otro.modulos for i in m.items if i.numero == 3)
        l = next(l for l in item3.apu.lineas if l.descripcion == "Pintor")
        self.assertEqual((l.precio_unitario, l.confianza), (D("35"), None))
        self.assertTrue(any("confirmaste antes" in a.mensaje for a in otro.alertas if a.origen == "apu"))

    def test_responder_cantidad_queda_verde_y_se_recuerda_para_un_item_igual(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        self._semi()
        q = next(q for q in self._preguntas().preguntas if q.id == f"cantidad:{self.items[3].id}")
        linea = q.lineas[0]
        self.assertEqual(linea.propuesta, "0.6")  # propone la mediana de tus APU, pero NO la aplica hasta que respondas
        self.assertIsNone(self._lineas(3)["Albañil"].cantidad)
        self._responder(q.id, valores={linea.linea_id: "0,75"})
        l = self._lineas(3)["Albañil"]
        self.assertEqual((l.cantidad, l.origen_rendimiento, l.semaforo), ("0.75", "manual", "verde"))
        self.assertEqual(self._salida(3).precio_unitario, "22.50")
        self.assertNotIn(q.id, self._ids())
        otro = base.srv.crear_desde_b1(self.db, base._b1(), "Otro", None)
        base.srv.guardar_especificaciones(self.db, otro, base._esp(n3=[("mano_obra", "Albañil")]), "e.pdf")
        self._semi(otro)
        item3 = next(i for m in otro.modulos for i in m.items if i.numero == 3)
        self.assertEqual(item3.apu.lineas[0].cantidad, D("0.75"))  # un ítem igual: ya no se pregunta

    def test_aceptar_las_propuestas_de_cantidad(self):
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        self._semi()
        base.apu_srv.estimar_pendientes(self.db, self.p)  # deja una estimación (naranja) para confirmar
        self.db.refresh(self.p)
        q = next(q for q in self._preguntas().preguntas if q.id == f"cantidad:{self.items[3].id}")
        self.assertEqual(q.lineas[0].semaforo, "naranja")
        propuesta = q.lineas[0].propuesta
        self._responder(q.id, opcion="aceptar")
        l = self._lineas(3)["Albañil"]
        self.assertEqual((D(l.cantidad), l.semaforo), (D(propuesta), "verde"))

    def test_responder_precio_con_la_propuesta(self):
        self._con_pliego(n3=[("equipo", "Grúa torre")])
        self._semi()
        base.apu_srv.estimar_pendientes(self.db, self.p)
        self.db.refresh(self.p)
        self.assertIn("precio:equipo|grua torre", self._ids())
        self._responder("precio:equipo|grua torre", opcion="estimado")
        self.assertEqual(self._lineas(3)["Grúa torre"].precio_unitario, "25")
        self.assertNotIn("precio:equipo|grua torre", self._ids())

    def test_una_respuesta_vieja_se_rechaza(self):
        with self.assertRaises(LookupError):
            self._responder("recurso:mano_obra|no existe", valor="1")
        with self.assertRaises(ValueError):
            self._responder(f"apu:{self.items[3].id}")  # sin elegir nada

    def test_omitir_y_volver_a_mostrar(self):
        self._semi()
        pid = f"apu:{self.items[3].id}"
        self.assertIn(pid, self._ids())
        base.preg_srv.omitir(self.db, self.p, pid)
        self.assertNotIn(pid, self._ids())
        self.assertEqual(self._preguntas().omitidas, 1)
        base.preg_srv.restaurar_omitidas(self.db, self.p)
        self.assertIn(pid, self._ids())

    # ---- resolver el resto en automático
    def test_resolver_el_resto_estima_lo_pendiente_y_respeta_lo_respondido(self):
        self._con_pliego(n3=[("mano_obra", "Albañil"), ("mano_obra", "Pintor"), ("equipo", "Grúa torre")])
        self._semi()
        self._responder("recurso:mano_obra|pintor", valor="35")  # la persona fija un precio
        r = base.apu_srv.estimar_pendientes(self.db, self.p)
        self.db.refresh(self.p)
        self.assertGreaterEqual(r["lineas"], 3)
        lineas = self._lineas(3)
        self.assertEqual(lineas["Pintor"].precio_unitario, "35")  # no se pisó
        self.assertIsNone(lineas["Pintor"].estimacion and lineas["Pintor"].estimacion.get("precio"))
        self.assertEqual(lineas["Grúa torre"].semaforo, "rojo")
        self.assertEqual(lineas["Albañil"].semaforo, "naranja")
        self.assertIsNotNone(self._salida(3).precio_unitario)

    def test_resolver_el_resto_sin_base_no_inventa(self):
        for b in self.db.query(base.models.Biblioteca).all():
            self.db.delete(b)
        self.db.commit()
        self._con_pliego(n3=[("mano_obra", "Albañil")])
        base.apu_srv.vincular_item(self.db, self.items[3], None, "pliego")
        r = base.apu_srv.estimar_pendientes(self.db, self.p)
        self.assertEqual(r["lineas"], 0)
        self.assertGreaterEqual(r["sin_base"], 1)

    # ---- API
    def test_api_preguntas_y_confirmaciones(self):
        from fastapi.testclient import TestClient
        from app.db.session import get_db
        from app.auth.pruebas import usuario_de_prueba
        from app.main import app
        self._con_pliego(n3=[("mano_obra", "Pintor")])
        self._semi()
        def g():
            yield self.db
        app.dependency_overrides[get_db] = g
        usuario_de_prueba(app)
        try:
            c = TestClient(app)
            j = c.get(f"/proyectos/{self.p.id}/preguntas").json()
            self.assertGreaterEqual(j["total"], 2)
            self.assertIn("recurso:mano_obra|pintor", [q["id"] for q in j["preguntas"]])
            r = c.post(f"/proyectos/{self.p.id}/preguntas/responder", json={"id": "recurso:mano_obra|pintor", "valor": "35"})
            self.assertEqual(r.status_code, 200)
            self.assertLess(r.json()["restantes"], j["total"])
            malo = c.post(f"/proyectos/{self.p.id}/preguntas/responder", json={"id": "recurso:mano_obra|nada", "valor": "1"})
            self.assertEqual(malo.status_code, 404)
            conf = c.get("/confirmaciones").json()
            self.assertEqual([(x["dato"], x["nombre"], x["valor"]) for x in conf], [("precio", "Pintor", "35")])
            self.assertEqual(c.delete(f"/confirmaciones/{conf[0]['id']}").status_code, 204)
            self.assertEqual(c.get("/confirmaciones").json(), [])
            self.assertEqual(c.post(f"/proyectos/{self.p.id}/completar-con-estimaciones").status_code, 200)
        finally:
            app.dependency_overrides.clear()


if base.HAY_DEPS:
    from app.db import models as _models
    from app.services import confirmaciones as _conf
    from app.services import equivalencias as _eq
    from app.services import preguntas as _preg
    from app.services import proyectos as _srv
    base.preg_srv, base.conf_srv, base.eq_srv, base.models = _preg, _conf, _eq, _models
    base.srv = getattr(base, "srv", _srv)
    for _n in [n for n in dir(base.TestBibliotecasYVinculacion) if n.startswith("test_")]:
        if _n not in TestModoSemi.__dict__:
            setattr(TestModoSemi, _n, None)

if __name__ == "__main__":
    unittest.main()
