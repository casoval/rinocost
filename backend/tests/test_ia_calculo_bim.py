"""Etapa 2.4: agentes de cálculo (cambiar a un modelo de cálculo que ya existe) y de BIM (vincular elementos del IFC con ítems)."""
import unittest
from unittest import mock

try:
    from test_ia_propuestas import HAY_DEPS, llamar, texto
    from test_ia_tareas import TareasBase
except ImportError:
    from tests.test_ia_propuestas import HAY_DEPS, llamar, texto
    from tests.test_ia_tareas import TareasBase

if HAY_DEPS:
    from sqlalchemy import select

    from app.costos import obtener_predefinido
    from app.db import alcance
    from app.db.models import ElementoBim, Item, ModeloBim, PerfilCostos, Proyecto, PropuestaIa, VinculoBim
    from app.ia import herramientas as herr
    from app.services import bim_vinculos as bim_srv, costos as costos_srv, proyectos as srv


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class CalculoBase(TareasBase):
    def total(self):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            return str(sum(srv.total_item(i) or 0 for i in db.scalars(select(Item)).all()))

    def modelo_actual(self):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            return db.get(Proyecto, self.p1).modelo_costos


class TestCalculo(CalculoBase):
    def test_cambiar_de_modelo_muestra_el_efecto_y_coincide_con_lo_que_queda(self):
        _, iid, _ = self.con_apu()
        antes_total, antes_modelo = self.total(), self.modelo_actual()
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")])
        self.assertEqual((self.total(), self.modelo_actual()), (antes_total, antes_modelo))  # propuesta: nada cambió
        e = self.estado(pid)
        fila = e["vista_previa"]["lineas"][0]
        self.assertEqual((e["agente"], fila["cambios"]["total del presupuesto"]), ("calculo", dict(antes="1247,4", despues="1000")))
        self.assertEqual(e["vista_previa"]["cambio_total"], "-247.40")
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertEqual(float(self.total()), 1000.0)  # lo anunciado es lo que quedó
        self.assertEqual(self.item(iid)["total"], "1000.00")
        self.assertNotEqual(self.modelo_actual(), antes_modelo)

    def test_deshacer_devuelve_el_modelo_exacto_y_los_precios(self):
        self.con_apu()
        antes_total, antes_modelo = self.total(), self.modelo_actual()
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"]), ("deshecha", []))
        self.assertEqual((self.total(), self.modelo_actual()), (antes_total, antes_modelo))

    def test_deshacer_conserva_el_modelo_si_la_persona_lo_cambio_despues(self):
        self.con_apu()
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        otro = obtener_predefinido("privado_simple").a_dict()
        self.ok(self.ana.put(f"/proyectos/{self.p1}/modelo-costos", json=otro))  # la persona eligió otro
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(len(r["resultado"]["conservados"]), 1)
        self.assertEqual(self.modelo_actual()["codigo"], "privado_simple")

    def test_un_perfil_propio_se_puede_usar_y_el_de_otra_cuenta_no_existe(self):
        self.con_apu()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            propio = costos_srv.guardar_perfil(db, "Mi modelo", obtener_predefinido("privado_simple").a_dict()).id
        with self.Sesion() as db:
            alcance.fijar(db, self.beto_id)
            ajeno = costos_srv.guardar_perfil(db, "Modelo de Beto", obtener_predefinido("privado_simple").a_dict()).id
        self.rechazada("calculo", [dict(op="aplicar_modelo_calculo", modelo=f"perfil:{ajeno}")], "no existe el modelo")
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo=f"perfil:{propio}")])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertEqual(self.modelo_actual()["origen"]["clave"], f"perfil:{propio}")

    def test_validaciones(self):
        self.con_apu()
        actual = "predefinido:bolivia_b2"  # el modelo con el que se crea el proyecto
        for cambios, esperado in (([dict(op="aplicar_modelo_calculo", modelo=actual)], "ya usa ese modelo"),
                                  ([dict(op="aplicar_modelo_calculo", modelo="predefinido:no_existe")], "no existe el modelo"),
                                  ([dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo"), dict(op="aplicar_modelo_calculo", modelo="predefinido:privado_simple")], "solo un cambio"),
                                  ([dict(op="aplicar_modelo_calculo", porcentaje="99")], "modelo"),
                                  ([dict(op="fijar_precio_recurso", clave="x", recurso_id=1)], "«op» debe ser una de")):
            with self.subTest(esperado=esperado):
                self.rechazada("calculo", cambios, esperado)

    def test_si_falla_a_mitad_el_modelo_vuelve(self):
        self.con_apu()
        antes = (self.total(), self.modelo_actual())
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")])
        original = costos_srv.asignar_modelo

        def cambia_y_falla(*a, **k):
            original(*a, **k)  # el modelo llegó a cambiar…
            raise ValueError("falló a propósito")
        with mock.patch.object(costos_srv, "asignar_modelo", side_effect=cambia_y_falla):
            self.assertEqual(self.ana.post(f"/ia/propuestas/{pid}/aplicar").status_code, 422)
        self.assertEqual((self.total(), self.modelo_actual()), antes)  # …y se devolvió
        self.assertEqual(self.estado(pid)["estado"], "pendiente")

    def test_herramientas_de_lectura_del_calculo(self):
        _, iid, _ = self.con_apu()
        pid = self.proponer_agente("calculo", [dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")])
        preview = self.estado(pid)["vista_previa"]
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 2, self.p1, set(), puede_proponer=True)
            m, ok, _ = herr.ejecutar(ctx, "modelo_de_calculo", {})
            self.assertTrue(ok)
            self.assertTrue(m["datos"]["modelo"]["secciones"])
            lista, _, _ = herr.ejecutar(ctx, "listar_modelos_de_calculo", {})
            self.assertIn("predefinido:costo_directo", [x["clave"] for x in lista["datos"]["modelos"]])
            sim, ok2, _ = herr.ejecutar(ctx, "simular_modelo_de_calculo", {"modelo": "predefinido:costo_directo"})
            self.assertTrue(ok2)
            self.assertEqual(sim["datos"]["cambio"], preview["cambio_total"])  # la simulación y la propuesta dan lo mismo
            exp, ok3, _ = herr.ejecutar(ctx, "explicar_calculo_del_item", {"item_id": iid})
            self.assertTrue(ok3, exp)
            self.assertEqual((exp["datos"]["completo"], exp["datos"]["precio_unitario"]), (True, "124.74"))
            self.assertTrue(exp["datos"]["pasos"])
            self.assertNotIn("simular_modelo_de_calculo", {h.nombre for h in herr.disponibles(1, True)})  # sin acceso a perfiles no se ofrece
            self.assertIn("explicar_calculo_del_item", {h.nombre for h in herr.disponibles(1, True)})


class BimBase(CalculoBase):
    def con_modelo_bim(self, usuario_id=None, proyecto=None):
        """Un modelo «listo» con 4 muros de 15 m² (60 m²) en Planta baja y 2 losas de 4,8 m³ en Planta alta. Devuelve el id del modelo."""
        with self.Sesion() as db:
            alcance.fijar(db, usuario_id or self.ana_id)
            m = ModeloBim(proyecto_id=proyecto or self.p1, archivo="casa.ifc", esquema="IFC4", estado="listo")
            db.add(m)
            db.flush()
            for i in range(4):
                db.add(ElementoBim(modelo_id=m.id, global_id=f"MURO{i:03d}", clase="IfcWall", nombre=f"Muro {i}", tipo="Muro ladrillo 12 cm", nivel="Planta baja", materiales=["Ladrillo"],
                                   cantidades=[dict(conjunto="Qto_WallBaseQuantities", nombre="NetSideArea", tipo="area", valor=15, unidad="m2")]))
            for i in range(2):
                db.add(ElementoBim(modelo_id=m.id, global_id=f"LOSA{i:03d}", clase="IfcSlab", nombre=f"Losa {i}", tipo="Losa 20 cm", nivel="Planta alta", materiales=["Hormigón"],
                                   cantidades=[dict(conjunto="Qto_SlabBaseQuantities", nombre="NetVolume", tipo="volumen", valor=4.8, unidad="m3")]))
            db.commit()
            return m.id

    def item_b1(self, descripcion="Muro de ladrillo", unidad="m2", cantidad="60", usuario_id=None, proyecto=None):
        with self.Sesion() as db:
            alcance.fijar(db, usuario_id or self.ana_id)
            m = srv.crear_modulo(db, db.get(Proyecto, proyecto or self.p1), "Obra gruesa")
            return srv.crear_item(db, m.id, descripcion, unidad, cantidad).id

    def vinculos(self):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            return [(v.item_id, v.nombre, str(v.factor)) for v in db.scalars(select(VinculoBim)).all()]

    def cantidad(self, item_id):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            return str(db.get(Item, item_id).cantidad)

    MURO = dict(op="crear_vinculo_bim", nombre="NetSideArea", filtro=dict(clases=["IfcWall"]))


class TestBim(BimBase):
    def test_vincula_compara_con_el_b1_y_nunca_cambia_la_cantidad_del_presupuesto(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        pid = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)])
        self.assertEqual(self.vinculos(), [])  # propuesta: nada cambió
        e = self.estado(pid)
        fila = e["vista_previa"]["lineas"][0]
        self.assertEqual((e["agente"], fila["cambios"]["cantidad según el modelo"]["despues"]), ("bim", "60"))
        self.assertIn("coincide con el B-1", fila["nota"])
        self.assertIn("NO se cambia", fila["nota"])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertEqual(self.vinculos(), [(iid, "NetSideArea", "1.000000")])
        self.assertEqual(float(self.cantidad(iid)), 60.0)  # el B-1 manda
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            fila_c = next(f for f in bim_srv.comparar(db, self.p1)["items"] if f["item_id"] == iid)
        self.assertEqual((fila_c["estado"], fila_c["cantidad_modelo"]), ("coincide", 60.0))

    def test_cuando_difiere_del_b1_lo_dice_en_la_vista_previa(self):
        mid, iid = self.con_modelo_bim(), self.item_b1(cantidad="45")
        pid = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)])
        self.assertIn("difiere MUCHO del B-1", self.estado(pid)["vista_previa"]["lineas"][0]["nota"])

    def test_conteo_y_factor(self):
        mid, iid = self.con_modelo_bim(), self.item_b1("Losa", "pza", "2")
        pid = self.proponer_agente("bim", [dict(op="crear_vinculo_bim", item_id=iid, modelo_id=mid, nombre="__elementos__", filtro=dict(clases=["IfcSlab"]))])
        self.assertEqual(self.estado(pid)["vista_previa"]["lineas"][0]["cambios"]["cantidad según el modelo"]["despues"], "2")
        iid2 = self.item_b1("Revoque", "m2", "120")
        pid2 = self.proponer_agente("bim", [dict(self.MURO, item_id=iid2, modelo_id=mid, factor=2, nota="Por ambas caras")])
        self.assertEqual(self.estado(pid2)["vista_previa"]["lineas"][0]["cambios"]["cantidad según el modelo"]["despues"], "120")

    def test_deshacer_borra_el_vinculo_y_conserva_el_que_la_persona_edito(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        pid = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"], self.vinculos()), ("deshecha", [], []))
        pid2 = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid2}/aplicar"))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            db.scalars(select(VinculoBim)).first().factor = 2  # la persona lo ajustó
            db.commit()
        r2 = self.ok(self.ana.post(f"/ia/propuestas/{pid2}/deshacer"))
        self.assertEqual(len(r2["resultado"]["conservados"]), 1)
        self.assertEqual(len(self.vinculos()), 1)

    def test_validaciones(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        m3 = self.item_b1("Hormigón", "m3", "9")
        casos = (([dict(op="crear_vinculo_bim", item_id=iid, modelo_id=mid, nombre="NetSideArea", filtro={})], "al menos un criterio"),
                 ([dict(op="crear_vinculo_bim", item_id=iid, modelo_id=mid, nombre="NetSideArea", filtro=dict(clases=["IfcDoor"]))], "no coincide con ningún elemento"),
                 ([dict(op="crear_vinculo_bim", item_id=iid, modelo_id=mid, nombre="GrossVolume", filtro=dict(clases=["IfcWall"]))], "Ningún elemento trae"),
                 ([dict(op="crear_vinculo_bim", item_id=m3, modelo_id=mid, nombre="NetSideArea", filtro=dict(clases=["IfcWall"]))], "no se pueden comparar"),
                 ([dict(self.MURO, item_id=iid, modelo_id=mid, factor=0)], "mayor que cero"),
                 ([dict(self.MURO, item_id=iid, modelo_id=mid, factor=5000)], "máximo es 1000"),
                 ([dict(self.MURO, item_id=iid, modelo_id=999)], "Modelo no encontrado"),
                 ([dict(self.MURO, item_id=999, modelo_id=mid)], "no existe en este proyecto"),
                 ([dict(self.MURO, item_id=iid, modelo_id=mid), dict(self.MURO, item_id=iid, modelo_id=mid)], "ya tiene ese mismo vínculo"),
                 ([dict(op="aplicar_modelo_calculo", modelo="predefinido:costo_directo")], "«op» debe ser una de"))
        for cambios, esperado in casos:
            with self.subTest(esperado=esperado):
                self.rechazada("bim", cambios, esperado)

    def test_no_repite_un_vinculo_que_ya_existe(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        pid = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.rechazada("bim", [dict(self.MURO, item_id=iid, modelo_id=mid)], "ya tiene ese mismo vínculo")

    def test_un_modelo_o_item_de_otra_cuenta_o_proyecto_no_existe(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        mid_beto = self.con_modelo_bim(self.beto_id, self.pb)
        iid_beto = self.item_b1(usuario_id=self.beto_id, proyecto=self.pb)
        mid_p2 = self.con_modelo_bim(proyecto=self.p2)
        self.rechazada("bim", [dict(self.MURO, item_id=iid, modelo_id=mid_beto)], "Modelo no encontrado")
        self.rechazada("bim", [dict(self.MURO, item_id=iid, modelo_id=mid_p2)], "Modelo no encontrado")  # otro proyecto de la misma cuenta
        self.rechazada("bim", [dict(self.MURO, item_id=iid_beto, modelo_id=mid)], "no existe en este proyecto")
        with self.Sesion() as db:
            self.assertEqual(db.scalars(select(PropuestaIa)).all(), [])

    def test_si_falla_a_mitad_no_queda_ningun_vinculo(self):
        mid, iid, iid2 = self.con_modelo_bim(), self.item_b1(), self.item_b1("Revoque", "m2", "120")
        pid = self.proponer_agente("bim", [dict(self.MURO, item_id=iid, modelo_id=mid), dict(self.MURO, item_id=iid2, modelo_id=mid, factor=2)])
        original = bim_srv.crear_vinculo
        llamadas = []

        def segunda_falla(*a, **k):
            llamadas.append(1)
            if len(llamadas) == 2:
                raise ValueError("falló a propósito")
            return original(*a, **k)
        with mock.patch.object(bim_srv, "crear_vinculo", side_effect=segunda_falla):
            self.assertEqual(self.ana.post(f"/ia/propuestas/{pid}/aplicar").status_code, 422)
        self.assertEqual(self.vinculos(), [])  # el primero ya creado se devolvió
        self.assertEqual(self.estado(pid)["estado"], "pendiente")
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertEqual(len(self.vinculos()), 2)

    def test_herramientas_de_lectura_de_bim(self):
        mid, iid = self.con_modelo_bim(), self.item_b1()
        self.con_modelo_bim(self.beto_id, self.pb)
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 1, self.p1, set(), puede_proponer=True)
            lista, ok, _ = herr.ejecutar(ctx, "listar_modelos_bim", {})
            self.assertEqual([(m["id"], m["elementos"]) for m in lista["datos"]["modelos"]], [(mid, 6)])  # el de Beto no aparece
            op, _, _ = herr.ejecutar(ctx, "opciones_modelo_bim", {"modelo_id": mid})
            self.assertEqual([c["valor"] for c in op["datos"]["clases"]["valores"]], ["IfcSlab", "IfcWall"])
            prev, ok2, _ = herr.ejecutar(ctx, "previsualizar_vinculo_bim", {"item_id": iid, "modelo_id": mid, "filtro": {"clases": ["IfcWall"]}, "nombre": "NetSideArea"})
            self.assertTrue(ok2, prev)
            self.assertEqual((prev["datos"]["resultado"]["cantidad"], prev["datos"]["comparacion"]["estado"]), ("60.0000", "coincide"))
            sin, _, _ = herr.ejecutar(ctx, "comparar_bim_presupuesto", {"solo_sin_vinculo": True})
            self.assertEqual([i["item_id"] for i in sin["datos"]["items"]], [iid])
            cob, _, _ = herr.ejecutar(ctx, "cobertura_modelo_bim", {"modelo_id": mid})
            self.assertEqual((cob["datos"]["total"], cob["datos"]["sin_vincular"]), (6, 6))
            ajeno, ok3, _ = herr.ejecutar(ctx, "opciones_modelo_bim", {"modelo_id": self.con_modelo_bim(self.beto_id, self.pb)})
            self.assertFalse(ok3, ajeno)  # un modelo de otra cuenta «no existe»


if __name__ == "__main__":
    unittest.main()
