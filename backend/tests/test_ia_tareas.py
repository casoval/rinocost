"""Etapa 2.3: agentes de materiales (precios de recursos), especificaciones (borradores) y cronograma (parámetros para probar)."""
import unittest
from unittest import mock

try:
    from test_ia_apu import ApuBase
    from test_ia_propuestas import HAY_DEPS, llamar, texto
except ImportError:
    from tests.test_ia_apu import ApuBase
    from tests.test_ia_propuestas import HAY_DEPS, llamar, texto

if HAY_DEPS:
    from sqlalchemy import select

    from app.db import alcance
    from app.db.models import Biblioteca, EspecificacionItem, Item, Proyecto, PropuestaIa, Recurso
    from app.ia import herramientas as herr
    from app.services import apu as apu_srv, editor_biblioteca as ed, proyectos as srv


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TareasBase(ApuBase):
    def con_mezcla(self, usuario_id=None, proyecto=None, cantidad="10"):
        """Un ítem de 10 m² con el APU «Contrapiso» (cemento Bs 1, arena, albañil). En la biblioteca el cemento cuesta Bs 1,5.
        Devuelve (item_id, recurso_id, clave del cemento)."""
        with self.Sesion() as db:
            alcance.fijar(db, usuario_id or self.ana_id)
            b = db.scalar(select(Biblioteca))  # la biblioteca de la persona (el plan gratuito permite una sola)
            a = ed.crear_apu(db, b, "Contrapiso", "m2")
            ed.agregar_linea(db, a, tipo="material", nombre="Cemento", unidad="kg", cantidad="8", precio="1")
            ed.agregar_linea(db, a, tipo="material", nombre="Arena", unidad="m3", cantidad="0.05", precio="100")
            ed.agregar_linea(db, a, tipo="mano_obra", nombre="Albañil", unidad="hr", cantidad="0.5", precio="10")
            rec = db.scalar(select(Recurso).where(Recurso.biblioteca_id == b.id, Recurso.nombre == "Cemento"))
            rec.precio_referencia = 1.5
            db.commit()
            m = srv.crear_modulo(db, db.get(Proyecto, proyecto or self.p1), "Pisos")
            it = srv.agregar_desde_biblioteca(db, m.id, [(a.id, cantidad)])[0]
            return it.id, rec.id, apu_srv.clave_recurso("material", "Cemento")

    def proponer_agente(self, agente, cambios, proyecto=None, titulo="Propuesta"):
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo=titulo, cambios=cambios), texto("Listo; apruébalo en la app.")]
        r = self.chat(proyecto_id=proyecto or self.p1, agente=agente)
        self.assertEqual(len(r["propuestas"]), 1, r)
        return r["propuestas"][0]

    def rechazada(self, agente, cambios, esperado, proyecto=None):
        self.consentir()
        self.falso.guion = [llamar("proponer_cambios", titulo="t", cambios=cambios), texto("ok")]
        self.assertEqual(self.chat(proyecto_id=proyecto or self.p1, agente=agente)["propuestas"], [])
        self.assertIn(esperado, self.ultimo_error())

    def ultimo_error(self):
        from app.db.models import AgenteAccionLog
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ultima = db.scalars(select(AgenteAccionLog).order_by(AgenteAccionLog.id.desc())).first()
            self.assertFalse(ultima.ok)
            return ultima.resumen

    def precio_de(self, clave):
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            return next(r for r in apu_srv.recursos_del_proyecto(db.get(Proyecto, self.p1)) if r.clave == clave).precio


class TestMateriales(TareasBase):
    def test_el_precio_sale_de_la_biblioteca_y_la_vista_previa_coincide_con_lo_que_queda(self):
        iid, rid, clave = self.con_mezcla()
        antes = self.item(iid)
        pid = self.proponer_agente("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)])
        self.assertEqual((self.item(iid), self.precio_de(clave)), (antes, "1"))  # propuesta: nada cambió
        e = self.estado(pid)
        fila = e["vista_previa"]["lineas"][0]
        self.assertEqual((e["agente"], fila["cambios"]["precio"]), ("materiales", dict(antes="1", despues="1,5")))
        self.assertIn("1 línea de 1 ítem", fila["nota"])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        despues = self.item(iid)
        self.assertEqual(self.precio_de(clave), "1.5")
        self.assertAlmostEqual(float(despues["total"]) - float(antes["total"]), float(e["vista_previa"]["cambio_total"]), delta=0.02)  # lo anunciado es lo que quedó
        self.assertGreater(float(despues["total"]), float(antes["total"]))

    def test_deshacer_devuelve_el_precio_y_el_total(self):
        iid, rid, clave = self.con_mezcla()
        antes = self.item(iid)
        pid = self.proponer_agente("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"]), ("deshecha", []))
        self.assertEqual((self.item(iid), self.precio_de(clave)), (antes, "1"))

    def test_deshacer_conserva_el_precio_que_la_persona_puso_despues(self):
        iid, rid, clave = self.con_mezcla()
        pid = self.proponer_agente("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.ok(self.ana.post(f"/proyectos/{self.p1}/precio-recurso", json={"clave": clave, "precio_unitario": "1,8"}))  # la persona lo cambió
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(len(r["resultado"]["conservados"]), 1)
        self.assertEqual(self.precio_de(clave), "1.8")

    def test_un_recurso_sin_precio_en_el_proyecto_recibe_el_de_la_biblioteca(self):
        iid, rid, clave = self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            apu_srv.fijar_precio_recurso(db, db.get(Proyecto, self.p1), clave, None)  # la persona dejó el cemento sin precio
        self.assertIsNone(self.precio_de(clave))
        pid = self.proponer_agente("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        self.assertEqual(self.precio_de(clave), "1.5")
        self.assertIsNotNone(self.item(iid)["total"])  # el ítem volvió a tener precio

    def test_la_ia_no_escribe_precios_y_valida_clave_recurso_y_tipo(self):
        iid, rid, clave = self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            sin_precio = Recurso(biblioteca_id=db.get(Recurso, rid).biblioteca_id, tipo="material", nombre="Cal", nombre_normalizado="cal", unidad="kg", precio_referencia=None)
            mo = Recurso(biblioteca_id=db.get(Recurso, rid).biblioteca_id, tipo="mano_obra", nombre="Peón", nombre_normalizado="peon", unidad="hr", precio_referencia=9)
            db.add_all([sin_precio, mo])
            db.commit()
            id_sin, id_mo = sin_precio.id, mo.id
        casos = (([dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid, precio="0,01")], None),  # un «precio» inventado se ignora: solo cuenta el de la biblioteca
                 ([dict(op="fijar_precio_recurso", clave="material|no existe", recurso_id=rid)], "no es un recurso de los APU de este proyecto"),
                 ([dict(op="fijar_precio_recurso", clave=clave, recurso_id=id_sin)], "no tiene precio"),
                 ([dict(op="fijar_precio_recurso", clave=clave, recurso_id=id_mo)], "es de tipo mano_obra"),
                 ([dict(op="fijar_precio_recurso", clave=clave, recurso_id=self.apu_beto)], "no existe en tus bibliotecas"),
                 ([dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid), dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)], "ya se cambia en otra operación"))
        for cambios, esperado in casos:
            with self.subTest(esperado=esperado):
                if esperado is None:
                    pid = self.proponer_agente("materiales", cambios)
                    self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
                    self.assertEqual(self.precio_de(clave), "1.5")  # el de la biblioteca, no «0,01»
                    self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
                else:
                    self.rechazada("materiales", cambios, esperado)

    def test_un_recurso_de_otra_cuenta_no_se_usa_aunque_se_conozca_su_id(self):
        iid, rid, clave = self.con_mezcla()
        _, rid_beto, _ = self.con_mezcla(self.beto_id, self.pb)
        self.rechazada("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid_beto)], "no existe en tus bibliotecas")
        with self.Sesion() as db:
            self.assertEqual(db.scalars(select(PropuestaIa)).all(), [])

    def test_si_falla_a_mitad_no_queda_nada_cambiado(self):
        iid, rid, clave = self.con_mezcla()
        antes = (self.item(iid), self.precio_de(clave))
        pid = self.proponer_agente("materiales", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)])
        original = apu_srv.fijar_precio_recurso

        def cambia_y_falla(*a, **k):
            original(*a, **k)  # el precio llegó a cambiar…
            raise ValueError("falló a propósito")
        with mock.patch.object(apu_srv, "fijar_precio_recurso", side_effect=cambia_y_falla):
            self.assertEqual(self.ana.post(f"/ia/propuestas/{pid}/aplicar").status_code, 422)
        self.assertEqual(((self.item(iid), self.precio_de(clave))), antes)  # …y se devolvió
        self.assertEqual(self.estado(pid)["estado"], "pendiente")

    def test_el_agente_de_materiales_no_puede_tocar_rendimientos_ni_especificaciones(self):
        iid, rid, clave = self.con_mezcla()
        self.rechazada("materiales", [dict(op="redactar_especificacion", item_id=iid, titulo="x", caracteristicas=["a"])], "«op» debe ser una de")
        self.rechazada("apu", [dict(op="fijar_precio_recurso", clave=clave, recurso_id=rid)], "«op» debe ser una de")

    def test_herramientas_de_lectura_de_precios(self):
        iid, rid, clave = self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 2, self.p1, set(), puede_proponer=True)
            lista, ok, _ = herr.ejecutar(ctx, "recursos_del_proyecto", {})
            self.assertTrue(ok)
            cem = next(r for r in lista["datos"]["recursos"] if r["clave"] == clave)
            self.assertEqual((cem["nombre"], cem["precio"], cem["estado"]), ("Cemento", "1", "completo"))
            busca, ok2, _ = herr.ejecutar(ctx, "buscar_recursos_biblioteca", {"texto": "cemen"})
            self.assertEqual([(r["recurso_id"], r["precio_referencia"]) for r in busca["datos"]["recursos"]], [(rid, "1.5000")])
            # lo de otra cuenta no aparece
            self.con_mezcla(self.beto_id, self.pb)
            otra, _, _ = herr.ejecutar(ctx, "buscar_recursos_biblioteca", {"texto": "cemen"})
            self.assertEqual(len(otra["datos"]["recursos"]), 1)
            self.assertNotIn("buscar_recursos_biblioteca", {h.nombre for h in herr.disponibles(1, True)})  # sin acceso a bibliotecas no se ofrece


class TestEspecificaciones(TareasBase):
    CARS = ["Material: ladrillo según el APU del ítem.", "Ejecución: a definir por el profesional responsable.", "Medición: por m2 ejecutado."]

    def test_borrador_se_aplica_se_marca_como_de_la_ia_y_se_deshace(self):
        iid, _, _ = self.con_mezcla()
        pid = self.proponer_agente("especificaciones", [dict(op="redactar_especificacion", item_id=iid, titulo="Contrapiso de cemento", caracteristicas=self.CARS)])
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertIsNone(db.get(Item, iid).especificacion)  # propuesta: nada cambió
        e = self.estado(pid)
        self.assertEqual(e["agente"], "especificaciones")
        self.assertIn("Borrador redactado por la IA", e["vista_previa"]["lineas"][0]["nota"])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        proyecto = self.ok(self.ana.get(f"/proyectos/{self.p1}"))
        item = next(it for m in proyecto["modulos"] for it in m["items"] if it["id"] == iid)
        self.assertEqual((item["tiene_especificacion"], item["caracteristicas"]), (True, self.CARS))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertEqual(db.get(Item, iid).especificacion.archivo, "Borrador de IA")
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual((r["estado"], r["resultado"]["conservados"]), ("deshecha", []))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertIsNone(db.get(Item, iid).especificacion)

    def test_deshacer_conserva_la_especificacion_si_la_persona_la_cambio(self):
        iid, _, _ = self.con_mezcla()
        pid = self.proponer_agente("especificaciones", [dict(op="redactar_especificacion", item_id=iid, titulo="Contrapiso", caracteristicas=self.CARS)])
        self.ok(self.ana.post(f"/ia/propuestas/{pid}/aplicar"))
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            db.get(Item, iid).especificacion.caracteristicas = ["Mi versión"]
            db.commit()
        r = self.ok(self.ana.post(f"/ia/propuestas/{pid}/deshacer"))
        self.assertEqual(len(r["resultado"]["conservados"]), 1)
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            self.assertEqual(db.get(Item, iid).especificacion.caracteristicas, ["Mi versión"])

    def test_nunca_reemplaza_una_especificacion_existente(self):
        iid, _, _ = self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            db.get(Item, iid).especificacion = EspecificacionItem(titulo="Del pliego", archivo="pliego.pdf", caracteristicas=["Resistencia según pliego"])
            db.commit()
        self.rechazada("especificaciones", [dict(op="redactar_especificacion", item_id=iid, titulo="x", caracteristicas=["a"])], "ya tiene especificación")

    def test_validaciones_y_aislamiento(self):
        iid, _, _ = self.con_mezcla()
        iid_beto, _, _ = self.con_mezcla(self.beto_id, self.pb)
        casos = (([dict(op="redactar_especificacion", item_id=iid, titulo="x", caracteristicas=[])], "al menos una línea"),
                 ([dict(op="redactar_especificacion", item_id=iid, titulo="x", caracteristicas=["a"] * 13)], "máximo 12"),
                 ([dict(op="redactar_especificacion", item_id=iid, caracteristicas=["a"])], "titulo"),
                 ([dict(op="redactar_especificacion", item_id=iid_beto, titulo="x", caracteristicas=["a"])], "no existe en este proyecto"),
                 ([dict(op="redactar_especificacion", item_id=iid, titulo="x", caracteristicas=["a"]), dict(op="redactar_especificacion", item_id=iid, titulo="y", caracteristicas=["b"])], "ya tiene un borrador"),
                 ([dict(op="agregar_item", modulo=1, descripcion="x", unidad="m2")], "«op» debe ser una de"))
        for cambios, esperado in casos:
            with self.subTest(esperado=esperado):
                self.rechazada("especificaciones", cambios, esperado)

    def test_herramientas_de_lectura_de_especificaciones(self):
        iid, _, _ = self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 1, self.p1, set(), puede_proponer=True)
            sin, _, _ = herr.ejecutar(ctx, "listar_items", {"solo_sin_especificacion": True})
            self.assertEqual([(i["id"], i["tiene_especificacion"]) for i in sin["datos"]["items"]], [(iid, False)])
            db.get(Item, iid).especificacion = EspecificacionItem(titulo="Del pliego", archivo="pliego.pdf", caracteristicas=["Resistencia según pliego"])
            db.commit()
            con, _, _ = herr.ejecutar(ctx, "listar_items", {"solo_sin_especificacion": True})
            self.assertEqual(con["datos"]["items"], [])
            ver, ok, _ = herr.ejecutar(ctx, "ver_especificacion_del_item", {"item_id": iid})
            self.assertTrue(ok)
            self.assertEqual(ver["datos"]["especificacion"]["caracteristicas"], ["Resistencia según pliego"])


class TestCronograma(TareasBase):
    PARAMS = dict(objetivo="manual", personas_por_defecto=2, horas_jornada=8, calendario="habiles")

    def agente(self, guion, nivel=1, propuestas=False, codigo=(200,)):
        self.consentir(nivel=nivel, propuestas=propuestas)
        self.falso.guion = guion
        return self.chat("¿cómo reduzco el plazo?", codigo=codigo, proyecto_id=self.p1, agente="cronograma")

    def test_simula_y_deja_una_sugerencia_calculada_sin_cambiar_nada(self):
        iid, _, _ = self.con_mezcla()
        antes = self.item(iid)
        r = self.agente([llamar("simular_cronograma", parametros=self.PARAMS),
                         llamar("sugerir_cronograma", titulo="Más gente", parametros=dict(self.PARAMS, personas_por_defecto=5), motivo="Acorta el plazo."), texto("Te sugiero 5 personas.")])
        self.assertEqual(len(r["sugerencias"]), 1)
        s = r["sugerencias"][0]
        self.assertEqual((s["titulo"], s["parametros"]["personas_por_defecto"], s["motivo"]), ("Más gente", 5, "Acorta el plazo."))
        self.assertGreater(s["resultado"]["dias_habiles"], 0)
        self.assertEqual(s["resultado"]["actividades"], 1)
        self.assertEqual((r["propuestas"], self.item(iid)), ([], antes))  # no propone ni cambia datos
        with self.Sesion() as db:
            self.assertEqual(db.scalars(select(PropuestaIa)).all(), [])

    def test_mas_personas_acorta_el_plazo_con_el_mismo_motor_de_la_app(self):
        self.con_mezcla(cantidad="400")  # 400 m² × 0,5 h = 200 horas-hombre: da para varios días
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 1, self.p1, set(), agente="cronograma")
            pocas, ok1, _ = herr.ejecutar(ctx, "simular_cronograma", {"parametros": dict(self.PARAMS, personas_por_defecto=1)})
            muchas, ok2, _ = herr.ejecutar(ctx, "simular_cronograma", {"parametros": dict(self.PARAMS, personas_por_defecto=5)})
        self.assertTrue(ok1 and ok2, (pocas, muchas))
        self.assertGreater(pocas["datos"]["resultado"]["dias_calendario"], muchas["datos"]["resultado"]["dias_calendario"])
        # y coincide con lo que calcula la pestaña Cronograma
        web = self.ok(self.ana.post(f"/proyectos/{self.p1}/cronograma", json=dict(self.PARAMS, personas_por_defecto=5)))
        self.assertEqual(muchas["datos"]["resultado"]["dias_calendario"], web["dias_calendario"])

    def test_parametros_no_validos_se_rechazan_con_el_motivo(self):
        self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 1, self.p1, set(), agente="cronograma")
            for params, esperado in ((dict(horas_jornada=0), "horas_jornada"), (dict(objetivo="magia"), "objetivo"), (dict(predecesoras={"1": [2]}), "no permitidos"), (dict(fecha_inicio="ayer"), "fecha_inicio")):
                with self.subTest(params=params):
                    datos, ok, resumen = herr.ejecutar(ctx, "simular_cronograma", {"parametros": params})
                    self.assertFalse(ok, datos)
                    self.assertIn(esperado, str(datos) + resumen)
            self.assertEqual(ctx.sugerencias, [])

    def test_maximo_tres_sugerencias_por_turno(self):
        self.con_mezcla()
        guion = [llamar("sugerir_cronograma", titulo=f"S{i}", parametros=dict(self.PARAMS, personas_por_defecto=i + 1)) for i in range(4)] + [texto("ok")]
        r = self.agente(guion)
        self.assertEqual([s["titulo"] for s in r["sugerencias"]], ["S0", "S1", "S2"])

    def test_cumplir_plazo_calcula_las_personas_con_el_plazo_de_la_persona(self):
        self.con_mezcla()
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 1, self.p1, set(), agente="cronograma")
            r, ok, _ = herr.ejecutar(ctx, "simular_cronograma", {"parametros": dict(objetivo="cumplir_plazo", plazo_maximo=3, tipo_plazo="calendario")})
        self.assertTrue(ok, r)
        self.assertEqual(r["datos"]["resultado"]["plazo_maximo"], 3)
        self.assertIsNotNone(r["datos"]["resultado"]["cumple_plazo"])

    def test_necesita_ver_el_proyecto_pero_no_permiso_de_proponer(self):
        self.con_mezcla()
        r = self.agente([texto("Sin acceso no puedo.")], nivel=0, codigo=(409,))
        self.assertTrue(r.get("requiere_acceso_proyecto"), r)
        self.agente([texto("Con acceso al proyecto basta.")], nivel=1, propuestas=False)  # sin permiso de proponer funciona

    def test_no_calcula_proyectos_de_otra_cuenta_ni_plantillas(self):
        self.con_mezcla(self.beto_id, self.pb)
        with self.Sesion() as db:
            alcance.fijar(db, self.ana_id)
            ctx = herr.Contexto(db, self.ana_id, 2, self.p1, set(), agente="cronograma")
            r, ok, _ = herr.ejecutar(ctx, "simular_cronograma", {"parametros": {}, "proyecto_id": self.pb})
            self.assertFalse(ok, r)  # el proyecto de Beto «no existe» para Ana


if __name__ == "__main__":
    unittest.main()
