"""Etapa 2.2: el agente de APU y rendimientos. Propone vincular APU a ítems sin precio y ajustar rendimientos; la persona aprueba, rechaza o deshace."""
import unittest
from unittest import mock

try:
    from test_ia_propuestas import HAY_DEPS, Propuestas, llamar, texto
except ImportError:  # al correr con «python -m unittest tests.test_ia_apu»
    from tests.test_ia_propuestas import HAY_DEPS, Propuestas, llamar, texto

if HAY_DEPS:
    from sqlalchemy import select

    from app.db import alcance
    from app.db.models import Apu, ApuLinea, Equivalencia, Item, Proyecto, PropuestaIa
    from app.ia import herramientas as herr
    from app.services import apu as apu_srv, proyectos as srv


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class ApuBase(Propuestas):
    def con_apu(self, usuario_id=None, proyecto=None):
        """Un ítem de 10 m² con el APU «Muro de ladrillo» ya vinculado (50 pza × Bs 2). Devuelve (modulo_id, item_id, linea_id)."""
        with self.Sesion() as db:
            alcance.fijar(db, usuario_id or self.ana_id)
            m = srv.crear_modulo(db, db.get(Proyecto, proyecto or self.p1), "Obra gruesa")
            apu = db.scalar(select(Apu).where(Apu.biblioteca_id.is_not(None)))
            it = srv.agregar_desde_biblioteca(db, m.id, [(apu.id, "10")])[0]
            return m.id, it.id, it.apu.lineas[0].id

    def sin_apu(self):
        """Un ítem de 10 m² sin precio ni APU. Devuelve (modulo_id, item_id)."""
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            m = srv.crear_modulo(db, db.get(Proyecto, self.p1), "Preliminares")
            return m.id, srv.crear_item(db, m.id, "Muro de ladrillo visto", "m2", "10").id

    def proponer_apu(self, cambios, proyecto=None):
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="Ajuste de APU", cambios=cambios), texto("Propuse los ajustes; apruébalos en la app.")]
        r = self.chat(proyecto_id=proyecto or self.p1, agente="apu")
        self.assertEqual(len(r["propuestas"]), 1, r)
        return r["propuestas"][0]

    def item(self, item_id):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            it = db.get(Item, item_id)
            return dict(apu_id=it.apu_id, modo=it.modo_precio, precio=None if it.precio_unitario is None else str(it.precio_unitario), total=str(srv.total_item(it)) if srv.total_item(it) is not None else None)

    def linea(self, linea_id):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            l = db.get(ApuLinea, linea_id)
            return dict(cantidad=str(l.cantidad), origen=l.origen_rendimiento)


class TestVincularApu(ApuBase):
    def test_vista_previa_y_aplicar_coinciden_con_lo_que_calcula_la_app(self):
        _, iid = self.sin_apu()
        pid = self.proponer_apu([dict(op="vincular_apu", item_id=iid, apu_id=self.apu)])
        self.assertEqual(self.item(iid)["apu_id"], None)  # propuesta: nada cambió
        e = self.estado(pid)
        self.assertEqual((e["agente"], e["vista_previa"]["lineas"][0]["precio_unitario"], e["vista_previa"]["total_estimado"]), ("apu", "124.74", "1247.40"))
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        despues = self.item(iid)
        self.assertEqual((despues["modo"], despues["total"]), ("apu", "1247.40"))
        self.assertIsNotNone(despues["apu_id"])

    def test_no_cambia_el_modo_de_recursos_ni_ensena_equivalencias(self):
        _, iid = self.sin_apu()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            antes = db.get(Proyecto, self.p1).modo_recursos
        pid = self.proponer_apu([dict(op="vincular_apu", item_id=iid, apu_id=self.apu)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertEqual(db.get(Proyecto, self.p1).modo_recursos, antes)
            self.assertEqual(db.scalars(select(Equivalencia)).all(), [])  # solo la persona «enseña» equivalencias

    def test_deshacer_deja_el_item_sin_apu_y_sin_precio(self):
        _, iid = self.sin_apu()
        pid = self.proponer_apu([dict(op="vincular_apu", item_id=iid, apu_id=self.apu)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"]), ("deshecha", []))
        self.assertEqual(self.item(iid), dict(apu_id=None, modo="pendiente", precio=None, total=None))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertEqual(db.scalars(select(Apu).where(Apu.proyecto_id == self.p1)).all(), [])  # no quedó ningún APU huérfano

    def test_deshacer_conserva_el_apu_si_la_persona_lo_trabajo_despues(self):
        _, iid = self.sin_apu()
        pid = self.proponer_apu([dict(op="vincular_apu", item_id=iid, apu_id=self.apu)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            lid = db.get(Item, iid).apu.lineas[0].id
        self.ok(self.ana.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "55"}))  # la persona ajustó el rendimiento
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(len(r["resultado"]["conservados"]), 1)
        self.assertIsNotNone(self.item(iid)["apu_id"])  # su trabajo sigue ahí

    def test_no_pisa_un_precio_que_la_persona_fijo(self):
        _, iid = self.sin_apu()
        self.ok(self.ana.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "99"}))
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=[dict(op="vincular_apu", item_id=iid, apu_id=self.apu)]), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])
        self.assertIn("precio fijado", self.ultimo_error())

    def test_un_item_que_ya_tiene_apu_se_ajusta_con_rendimientos_no_con_vincular(self):
        _, iid, _ = self.con_apu()
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=[dict(op="vincular_apu", item_id=iid, apu_id=self.apu)]), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])
        self.assertIn("editar_rendimiento", self.ultimo_error())

    def ultimo_error(self):
        from app.db.models import AgenteAccionLog
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ultima = db.scalars(select(AgenteAccionLog).order_by(AgenteAccionLog.id.desc())).first()
            self.assertFalse(ultima.ok)
            return ultima.resumen


class TestEditarRendimiento(ApuBase):
    def test_vista_previa_muestra_antes_despues_y_el_efecto_en_el_precio_y_coincide_al_aplicar(self):
        _, iid, lid = self.con_apu()
        antes = self.item(iid)
        pid = self.proponer_apu([dict(op="editar_rendimiento", linea_id=lid, cantidad="60")])
        self.assertEqual(self.item(iid), antes)  # propuesta: nada cambió
        fila = self.estado(pid)["vista_previa"]["lineas"][0]
        self.assertEqual(fila["cambios"]["cantidad"], dict(antes="50", despues="60"))
        self.assertEqual(fila["cambios"]["precio del ítem"]["antes"], "124.74")
        cambio = self.estado(pid)["vista_previa"]["cambio_total"]
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        despues = self.item(iid)
        self.assertEqual(f"{float(despues['precio']):.2f}", fila["cambios"]["precio del ítem"]["despues"])  # lo que se vio es lo que quedó
        self.assertAlmostEqual(float(despues["total"]) - float(antes["total"]), float(cambio), delta=0.02)
        self.assertEqual(self.linea(lid), dict(cantidad="60.000000", origen="manual"))

    def test_deshacer_devuelve_la_linea_exactamente_como_estaba(self):
        _, iid, lid = self.con_apu()
        antes_item, antes_linea = self.item(iid), self.linea(lid)
        pid = self.proponer_apu([dict(op="editar_rendimiento", linea_id=lid, cantidad="60")])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"]), ("deshecha", []))
        self.assertEqual((self.item(iid), self.linea(lid)), (antes_item, antes_linea))  # incluido el origen «biblioteca»

    def test_deshacer_conserva_lo_que_la_persona_cambio_despues(self):
        _, iid, lid = self.con_apu()
        pid = self.proponer_apu([dict(op="editar_rendimiento", linea_id=lid, cantidad="60")])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.ok(self.ana.patch(f"/proyectos/apu-lineas/{lid}", json={"cantidad": "70"}))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(len(r["resultado"]["conservados"]), 1)
        self.assertEqual(self.linea(lid)["cantidad"], "70.000000")

    def test_si_falla_a_mitad_se_revierte_todo(self):
        _, iid, lid = self.con_apu()
        _, iid2 = self.sin_apu()
        antes = (self.item(iid), self.linea(lid), self.item(iid2))
        pid = self.proponer_apu([dict(op="editar_rendimiento", linea_id=lid, cantidad="60"), dict(op="vincular_apu", item_id=iid2, apu_id=self.apu)])
        original = apu_srv.vincular_item

        def falla(*a, **k):
            raise ValueError("falló a propósito")
        with mock.patch.object(apu_srv, "vincular_item", side_effect=falla):
            r = self.ana.post(f"/ia/propuestas/{pid}/aplicar")
        self.assertEqual(r.status_code, 422)
        self.assertEqual((self.item(iid), self.linea(lid), self.item(iid2)), antes)  # el rendimiento ya cambiado se devolvió
        self.assertEqual(self.estado(pid)["estado"], "pendiente")
        self.assertIsNotNone(original)
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))  # sin el fallo se aplica completa
        self.assertEqual(self.linea(lid)["cantidad"], "60.000000")
        self.assertIsNotNone(self.item(iid2)["apu_id"])

    def test_dos_ediciones_de_la_misma_linea_o_sin_cantidad_se_rechazan(self):
        _, _, lid = self.con_apu()
        for cambios, esperado in (([dict(op="editar_rendimiento", linea_id=lid, cantidad="1"), dict(op="editar_rendimiento", linea_id=lid, cantidad="2")], "ya se edita"),
                                  ([dict(op="editar_rendimiento", linea_id=lid)], "falta la cantidad"),
                                  ([dict(op="editar_rendimiento", linea_id=lid, cantidad="-3")], "Cantidad no válida")):
            with self.subTest(esperado=esperado):
                self.consentir()
                self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=cambios), texto("ok")]
                self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])
                self.assertIn(esperado, self.ultimo_error())

    def ultimo_error(self):
        return TestVincularApu.ultimo_error(self)


class TestAlcanceYAgentes(ApuBase):
    def test_cada_agente_solo_usa_las_operaciones_de_su_tarea(self):
        _, iid = self.sin_apu()
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=[dict(op="vincular_apu", item_id=iid, apu_id=self.apu)]), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=self.p1, agente="presupuesto")["propuestas"], [])  # el de presupuesto no vincula APU
        self.assertIn("«op» debe ser una de", TestVincularApu.ultimo_error(self))
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=[dict(op="agregar_item", modulo=1, descripcion="x", unidad="m2")]), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])  # el de APU no agrega ítems
        self.assertIn("«op» debe ser una de", TestVincularApu.ultimo_error(self))

    def test_una_linea_o_apu_de_otra_cuenta_no_existe(self):
        _, _, lid_beto = self.con_apu(self.beto_id, self.pb)
        self.consentir()
        _, iid = self.sin_apu()
        for cambios in ([dict(op="editar_rendimiento", linea_id=lid_beto, cantidad="1")], [dict(op="vincular_apu", item_id=iid, apu_id=self.apu_beto)]):
            self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=cambios), texto("ok")]
            self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])
        with self.Sesion() as db:
            self.assertEqual(db.scalars(select(PropuestaIa)).all(), [])

    def test_una_linea_de_otro_proyecto_de_la_misma_cuenta_no_se_toca(self):
        _, _, lid = self.con_apu(proyecto=self.p2)
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=[dict(op="editar_rendimiento", linea_id=lid, cantidad="1")]), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=self.p1, agente="apu")["propuestas"], [])
        self.assertIn("no existe en los APU de este proyecto", TestVincularApu.ultimo_error(self))

    def test_sin_permiso_de_proponer_el_agente_no_arranca(self):
        self.consentir(propuestas=False)
        r = self.ana.post("/ia/chat", json={"mensaje": "revisa los rendimientos", "proyecto_id": self.p1, "agente": "apu"})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.json().get("requiere_permiso_propuestas"), r.text)

    def test_estimar_conoce_al_agente_apu(self):
        self.consentir()
        e = self.ok(self.ana.get("/ia/estimar?nivel=rapido&caracteres=200&agente=apu"))
        self.assertGreater(e["creditos_maximo"], 0)


class TestHerramientasDeLectura(ApuBase):
    def contexto(self, db, usuario_id=None):
        return herr.Contexto(db, usuario_id or self.ana_id, 2, self.p1, set(), puede_proponer=True)

    def test_lineas_por_revisar_trae_las_estimadas_o_sin_cantidad_solo_de_este_proyecto(self):
        _, iid, lid = self.con_apu()
        self.con_apu(proyecto=self.p2)
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            l = db.get(ApuLinea, lid)
            l.confianza, l.cantidad = "estimada", None  # una línea estimada y sin cantidad
            db.commit()
            datos, ok, _ = herr.ejecutar(self.contexto(db), "lineas_por_revisar", {})
        self.assertTrue(ok, datos)
        filas = datos["datos"]["lineas"]
        self.assertEqual([(f["linea_id"], f["item_id"]) for f in filas], [(lid, iid)])  # la del otro proyecto no aparece
        self.assertEqual(filas[0]["confianza"], "estimada")

    def test_ver_apu_biblioteca_y_filtro_sin_apu(self):
        self.sin_apu()
        self.con_apu()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = self.contexto(db)
            datos, ok, _ = herr.ejecutar(ctx, "ver_apu_biblioteca", {"apu_id": self.apu})
            self.assertTrue(ok)
            self.assertEqual(datos["datos"]["apu"]["lineas"][0]["descripcion"], "Ladrillo")
            ajeno, ok2, _ = herr.ejecutar(ctx, "ver_apu_biblioteca", {"apu_id": self.apu_beto})
            self.assertFalse(ok2)  # el APU de otra cuenta «no existe»
            lista, _, _ = herr.ejecutar(ctx, "listar_items", {"solo_sin_apu": True})
            self.assertEqual([i["tiene_apu"] for i in lista["datos"]["items"]], [False])

    def test_con_acceso_solo_al_proyecto_no_se_ofrece_leer_bibliotecas(self):
        nombres = {h.nombre for h in herr.disponibles(1, True)}
        self.assertIn("lineas_por_revisar", nombres)
        self.assertNotIn("ver_apu_biblioteca", nombres)


if __name__ == "__main__":
    unittest.main()
