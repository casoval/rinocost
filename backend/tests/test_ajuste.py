"""Ajuste del presupuesto a un precio referencial: simulación, búsqueda del % libre y aplicación."""
import importlib.util
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from decimal import Decimal

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.costos import obtener_predefinido
    from app.db.base import Base
    from app.db.models import Apu, ApuLinea, Item, Modulo, Proyecto
    from app.db.session import get_db
    from app.auth.pruebas import usuario_de_prueba
    from app.main import app
    from app.schemas import AjusteIn
    from app.services import ajuste as aj
    from app.services import apu as apu_srv
    from app.services import proyectos as srv


def _linea(tipo, nombre, cant, precio):
    return ApuLinea(tipo=tipo, descripcion=nombre, unidad="u", cantidad=Decimal(cant), precio_unitario=Decimal(precio),
                    origen_dato="biblioteca", origen_rendimiento="biblioteca", estado="completo")


def _armar(db, con_modelo=True):
    p = Proyecto(nombre="Obra", modelo_costos=obtener_predefinido("bolivia_b2").a_dict() if con_modelo else None)
    db.add(p)
    db.flush()
    datos = [
        ("M01", [("Muro", "m2", "100", [("material", "Cemento", "8", "1.50"), ("material", "Ladrillo", "40", "0.80"),
                                          ("mano_obra", "Albañil", "1.2", "12.5"), ("equipo", "Mezcladora", "0.1", "30")]),
                 ("Piso", "m2", "50", [("material", "Cemento", "10", "1.50"), ("mano_obra", "Albañil", "0.9", "12.5")])]),
        ("M02", [("Pintura", "m2", "200", [("material", "Pintura", "0.3", "25"), ("mano_obra", "Pintor", "0.4", "11")])]),
    ]
    n = 0
    for i, (cod, items) in enumerate(datos):
        m = Modulo(proyecto_id=p.id, codigo=cod, nombre=f"Modulo {cod}", orden=i)
        db.add(m)
        db.flush()
        for j, (nombre, uni, cant, lineas) in enumerate(items):
            n += 1
            apu = Apu(proyecto_id=p.id, nombre=nombre, unidad=uni, lineas=[_linea(*l) for l in lineas])
            db.add(apu)
            db.flush()
            it = Item(modulo_id=m.id, numero=n, orden=j, descripcion=nombre, descripcion_original=nombre, unidad=uni,
                      unidad_normalizada=uni, cantidad=Decimal(cant), cantidad_texto=cant, apu_id=apu.id, modo_precio="apu")
            db.add(it)
            db.flush()
            db.refresh(it)
            apu_srv.recalcular_item(it)
    m2 = p.modulos[1] if len(p.modulos) > 1 else None
    db.add(Item(modulo_id=m2.id, numero=n + 1, orden=9, descripcion="Global", descripcion_original="Global", unidad="glb",
                unidad_normalizada="glb", cantidad=Decimal("1"), cantidad_texto="1", modo_precio="directo", precio_unitario=Decimal("1000")))
    db.commit()
    db.refresh(p)
    return p


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        self.db = self.S()
        self.p = _armar(self.db)

        def get_db_():
            d = self.S()
            try:
                yield d
            finally:
                d.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()

    def total(self):
        self.db.expire_all()
        return Decimal(srv.a_proyecto_out(self.db.get(Proyecto, self.p.id)).total)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Simular(Base_):
    def test_sin_cambios_no_cambia_nada(self):
        r = aj.simular(self.p, AjusteIn())
        self.assertEqual(Decimal(r.total_antes), Decimal(r.total_despues))
        self.assertEqual(Decimal(r.total_antes), self.total())
        self.assertFalse(any(i.cambia for i in r.items))
        self.assertEqual(r.lineas_cambiadas, 0)

    def test_atajo_rapido_coincide_con_calcular(self):
        modelo = aj.costos_srv.modelo_del_proyecto(self.p)
        coef = aj._Coeficientes(modelo)
        for d in ({"material": Decimal("123.4567"), "mano_obra": Decimal("55.5"), "equipo": Decimal("3.333")},):
            real = aj.calcular(modelo, d["material"], d["mano_obra"], d["equipo"]).precio
            self.assertEqual(coef.precio(d), real)

    def test_precio_materiales_menos_10(self):
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}}))
        self.assertLess(Decimal(r.total_despues), Decimal(r.total_antes))
        mat = next(c for c in r.conceptos if c.codigo == "materiales.directo")
        self.assertAlmostEqual(float(mat.despues) / float(mat.antes), 0.9, places=3)
        mo = next(c for c in r.conceptos if c.codigo == "mano_obra.directo")
        self.assertEqual(mo.antes, mo.despues)  # lo que no se marcó no se mueve

    def test_los_conceptos_suman_el_total(self):
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"rend:mano_obra": {"pct": "-20"}, "modelo:util": {"valor": "7"}}}))
        for lado in ("antes", "despues"):
            self.assertAlmostEqual(sum(float(getattr(c, lado)) for c in r.conceptos), float(getattr(r, f"total_{lado}")), places=2)

    def test_meta_porcentaje_con_palancas_libres(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "5"},
            "palancas": {"precio:material": {}, "rend:mano_obra": {}}}))
        objetivo = Decimal(r.total_antes) * Decimal("0.95")
        self.assertTrue(r.meta.alcanzada)
        self.assertLessEqual(Decimal(r.total_despues), objetivo)
        self.assertGreater(Decimal(r.total_despues), objetivo - Decimal("60"))  # queda casi justo, no de más
        self.assertIsNotNone(r.meta.pct_libre)
        self.assertLess(Decimal(r.meta.pct_libre), 0)

    def test_meta_total_menor_que(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "total", "direccion": "bajar", "valor": "50000"}, "palancas": {"modelo:util": {}, "modelo:gg": {}}}))
        self.assertTrue(r.meta.alcanzada)
        self.assertLessEqual(Decimal(r.total_despues), Decimal("50000"))

    def test_meta_monto_y_palanca_fija_mas_libre(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "monto", "direccion": "bajar", "valor": "3000"},
            "palancas": {"precio:mano_obra": {"pct": "-5"}, "precio:material": {}}}))
        self.assertTrue(r.meta.alcanzada)
        fija = next(p for p in r.palancas if p.clave == "precio:mano_obra")
        self.assertFalse(fija.libre)
        self.assertEqual(Decimal(fija.pct), -5)
        self.assertLessEqual(Decimal(r.total_despues), Decimal(r.total_antes) - 3000)

    def test_subir(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "porcentaje", "direccion": "subir", "valor": "8"}, "palancas": {"modelo:util": {}}}))
        self.assertTrue(r.meta.alcanzada)
        self.assertGreaterEqual(Decimal(r.total_despues), Decimal(r.total_antes) * Decimal("1.08"))
        self.assertGreater(Decimal(r.meta.pct_libre), 0)

    def test_inalcanzable_lo_dice_y_no_cambia(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "90"}, "palancas": {"modelo:util": {}}}))
        self.assertFalse(r.meta.alcanzada)
        self.assertIsNotNone(r.meta.minimo_alcanzable)
        self.assertEqual(r.total_despues, r.total_antes)

    def test_sin_palancas_libres_avisa(self):
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "5"}, "palancas": {"precio:material": {"pct": "-1"}}}))
        self.assertFalse(r.meta.alcanzada)
        self.assertIn("Deja una palanca", r.meta.mensaje)

    def test_referencial_con_regla_85(self):
        total = self.total()
        r = aj.simular(self.p, AjusteIn.model_validate({
            "meta": {"tipo": "referencial", "valor": "1"}, "precio_referencial": str(total * Decimal("0.9")),
            "palancas": {"precio:material": {}}}))
        self.assertTrue(r.meta.alcanzada)
        self.assertTrue(r.referencial.excede_antes)
        self.assertFalse(r.referencial.excede_despues)
        self.assertLessEqual(Decimal(r.total_despues), total * Decimal("0.9") * Decimal("0.99"))

    def test_recurso_puntual_manda_sobre_lo_general(self):
        clave = apu_srv.clave_recurso("material", "Cemento")
        r = aj.simular(self.p, AjusteIn.model_validate({
            "palancas": {"precio:material": {"pct": "-50"}}, "recursos": [{"clave": clave, "precio": "1.50"}]}))
        sin = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-50"}}}))
        self.assertGreater(Decimal(r.total_despues), Decimal(sin.total_despues))  # el cemento no bajó
        self.assertEqual(len(r.recursos), 1)
        self.assertEqual(r.recursos[0].lineas, 2)

    def test_items_excluidos_no_cambian(self):
        it = self.p.modulos[0].items[0]
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}, "items_excluidos": [it.id]}))
        fila = next(i for i in r.items if i.id == it.id)
        self.assertFalse(fila.cambia)
        self.assertTrue(any(i.cambia for i in r.items))

    def test_precio_directo(self):
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:directo": {"pct": "-10"}}}))
        cambiados = [i for i in r.items if i.cambia]
        self.assertEqual(len(cambiados), 1)
        self.assertEqual(cambiados[0].precio_despues, "900.00")

    def test_modelo_absoluto_y_aviso_de_rango(self):
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"modelo:util": {"valor": "2"}}}))
        p = r.palancas[0]
        self.assertEqual(Decimal(p.despues), 2)
        self.assertIsNotNone(p.aviso)  # el rango de referencia de la utilidad es 5–10 %

    def test_errores_claros(self):
        for cuerpo in ({"palancas": {"inventada": {}}}, {"palancas": {"modelo:nada": {}}}, {"palancas": {"precio:material": {"pct": "-150"}}},
                       {"palancas": {"precio:material": {"pct": "abc"}}}, {"items_excluidos": [999999]},
                       {"recursos": [{"clave": "material|no existe", "precio": "1"}]}, {"meta": {"tipo": "referencial"}}):
            with self.assertRaises(ValueError, msg=cuerpo):
                aj.simular(self.p, AjusteIn.model_validate(cuerpo))

    def test_proyecto_sin_modelo_no_permite_palancas_del_modelo(self):
        with self.S() as db:
            q = _armar(db, con_modelo=False)
            with self.assertRaises(ValueError):
                aj.simular(q, AjusteIn.model_validate({"palancas": {"modelo:util": {}}}))
            r = aj.simular(q, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}}))
            self.assertTrue(any("no tiene modelo" in a for a in r.avisos))

    def test_cemento_con_dos_precios_por_dejar_items_fuera(self):
        cem = apu_srv.clave_recurso("material", "Cemento")
        piso = self.p.modulos[0].items[1]
        r = aj.simular(self.p, AjusteIn.model_validate({"recursos": [{"clave": cem, "precio_pct": "-20"}], "items_excluidos": [piso.id]}))
        self.assertEqual(len(r.precios_divididos), 1)
        d = r.precios_divididos[0]
        self.assertEqual((d.nombre, d.items_cambian, d.items_fuera, d.numeros_fuera), ("Cemento", 1, 1, [piso.numero]))
        self.assertEqual(d.precios, ["1.2", "1.5"])
        # lo mismo si el cambio es general (precio de materiales) en vez de puntual
        r2 = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}, "items_excluidos": [piso.id]}))
        self.assertIn("Cemento", [x.nombre for x in r2.precios_divididos])

    def test_sin_exclusiones_o_sin_cambio_no_hay_aviso_de_precios(self):
        cem = apu_srv.clave_recurso("material", "Cemento")
        piso = self.p.modulos[0].items[1]
        self.assertEqual(aj.simular(self.p, AjusteIn.model_validate({"recursos": [{"clave": cem, "precio_pct": "-20"}]})).precios_divididos, [])
        # el ítem excluido no usa pintura: la pintura no queda dividida
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}, "items_excluidos": [piso.id]}))
        self.assertNotIn("Pintura", [x.nombre for x in r.precios_divididos])
        # nada cambia en el recurso (cantidad, no precio): sin aviso
        self.assertEqual(aj.simular(self.p, AjusteIn.model_validate({"palancas": {"rend:material": {"pct": "-10"}}, "items_excluidos": [piso.id]})).precios_divididos, [])

    def test_recursos_disponibles_de_todos_los_tipos_ordenados_por_peso(self):
        r = aj.simular(self.p, AjusteIn())
        tipos = {x.tipo for x in r.recursos_disponibles}
        self.assertEqual(tipos, {"material", "mano_obra", "equipo"})
        pesos = [Decimal(x.peso) for x in r.recursos_disponibles]
        self.assertEqual(pesos, sorted(pesos, reverse=True))
        cemento = next(x for x in r.recursos_disponibles if x.nombre == "Cemento")
        self.assertEqual(cemento.usos, 2)
        # el peso de todos los recursos suma lo que cuestan los ítems con análisis (el ítem de precio escrito a mano no tiene recursos)
        con_apu = Decimal(r.total_antes) - Decimal("1000")
        self.assertAlmostEqual(float(sum(pesos)), float(con_apu), delta=2.0)
        self.assertAlmostEqual(float(sum(Decimal(x.peso_pct) for x in r.recursos_disponibles)), float(con_apu / Decimal(r.total_antes) * 100), delta=0.1)

    def test_recursos_disponibles_respeta_los_items_excluidos(self):
        piso = self.p.modulos[0].items[1]
        r = aj.simular(self.p, AjusteIn.model_validate({"items_excluidos": [piso.id]}))
        self.assertEqual(next(x for x in r.recursos_disponibles if x.nombre == "Cemento").usos, 1)

    def test_vista_por_recurso(self):
        r = aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:mano_obra": {"pct": "-10"}}}))
        mo = [x for x in r.recursos_cambio if x.tipo == "mano_obra"]
        self.assertTrue(mo and all(x.cambia for x in mo))
        self.assertTrue(all(not x.cambia for x in r.recursos_cambio if x.tipo != "mano_obra"))
        alba = next(x for x in mo if x.nombre == "Albañil")
        self.assertAlmostEqual(float(alba.precio_despues) / float(alba.precio_antes), 0.9, places=3)
        self.assertEqual(alba.cantidad_antes, alba.cantidad_despues)
        self.assertEqual(Decimal(alba.diferencia), Decimal(alba.importe_despues) - Decimal(alba.importe_antes))
        orden = [x.tipo for x in r.recursos_cambio]  # materiales, mano de obra y equipo, en bloques
        self.assertEqual(orden, sorted(orden, key=["material", "mano_obra", "equipo"].index))

    def test_simular_no_guarda(self):
        antes = self.total()
        aj.simular(self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-30"}}}))
        self.assertEqual(self.total(), antes)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Aplicar(Base_):
    def test_aplicar_deja_el_total_simulado(self):
        cuerpo = AjusteIn.model_validate({"meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "6"},
                                          "palancas": {"precio:material": {}, "rend:mano_obra": {}, "modelo:util": {"valor": "8"}},
                                          "copia_previa": False})
        sim = aj.simular(self.p, cuerpo)
        out = aj.aplicar(self.db, self.p, cuerpo)
        self.assertEqual(Decimal(out.proyecto.total), Decimal(sim.total_despues))
        self.assertGreater(out.lineas_cambiadas, 0)
        self.assertEqual(self.p.modelo_costos["secciones"][4]["pasos"][0]["porcentaje"], "8")
        self.assertIsNone(out.copia_id)

    def test_copia_previa_guarda_el_original(self):
        antes = self.total()
        cuerpo = AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}}, "copia_previa": True})
        out = aj.aplicar(self.db, self.p, cuerpo)
        copia = self.db.get(Proyecto, out.copia_id)
        self.assertIn("antes del ajuste", copia.nombre)
        self.assertEqual(Decimal(srv.a_proyecto_out(copia).total), antes)
        self.assertLess(Decimal(out.proyecto.total), antes)

    def test_la_flecha_circular_devuelve_la_cantidad_original(self):
        # Un precio sin marca de confianza ya cuenta como «de la persona» en esta app (no tiene valor por defecto al que volver);
        # por eso la red de seguridad de los precios es la copia previa. Las cantidades sí vuelven.
        linea = self.p.modulos[0].items[0].apu.lineas[0]
        precio0, cant0 = linea.precio_unitario, linea.cantidad
        aj.aplicar(self.db, self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-10"}, "rend:material": {"pct": "-10"}},
                                                             "copia_previa": False}))
        self.db.refresh(linea)
        self.assertNotEqual(linea.precio_unitario, precio0)
        self.assertEqual(linea.origen_rendimiento, "manual")
        apu_srv.restablecer_linea(self.db, linea.id, ["cantidad"], aplicar_precio_a_recurso=False)
        self.db.refresh(linea)
        self.assertEqual(Decimal(linea.cantidad), Decimal(cant0))
        self.assertEqual(linea.origen_rendimiento, "biblioteca")

    def test_precio_directo_se_aplica(self):
        aj.aplicar(self.db, self.p, AjusteIn.model_validate({"palancas": {"precio:directo": {"pct": "-10"}}, "copia_previa": False}))
        g = next(i for m in self.p.modulos for i in m.items if i.descripcion == "Global")
        self.assertEqual(Decimal(g.precio_unitario), Decimal("900.00"))

    def test_nada_que_aplicar_o_inalcanzable_da_error(self):
        with self.assertRaises(ValueError):
            aj.aplicar(self.db, self.p, AjusteIn())
        with self.assertRaises(ValueError):
            aj.aplicar(self.db, self.p, AjusteIn.model_validate({"meta": {"tipo": "porcentaje", "valor": "90"}, "palancas": {"modelo:util": {}}}))

    def test_guarda_el_precio_referencial(self):
        aj.aplicar(self.db, self.p, AjusteIn.model_validate({"palancas": {"precio:material": {"pct": "-1"}}, "precio_referencial": "12345,50",
                                                             "copia_previa": False}))
        self.assertEqual(Decimal(self.p.precio_referencial), Decimal("12345.50"))


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Api(Base_):
    def test_simular_y_aplicar_por_api(self):
        cuerpo = {"meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "4"}, "palancas": {"precio:material": {}}, "copia_previa": False}
        r = self.c.post(f"/proyectos/{self.p.id}/ajuste/simular", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        sim = r.json()
        self.assertTrue(sim["meta"]["alcanzada"])
        r = self.c.post(f"/proyectos/{self.p.id}/ajuste/aplicar", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["proyecto"]["total"], sim["total_despues"])

    def test_aplicar_conserva_las_columnas_propias_y_su_copia_previa_tambien(self):
        col = self.c.post(f"/proyectos/{self.p.id}/columnas", json={"titulo": "Observaciones", "tipo": "texto"}).json()["columnas"][0]
        item_id = self.c.get(f"/proyectos/{self.p.id}").json()["modulos"][0]["items"][0]["id"]
        self.assertEqual(self.c.patch(f"/proyectos/items/{item_id}/extras", json={"valores": {col["clave"]: "revisar con el cliente"}}).status_code, 200)
        cuerpo = {"meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "4"}, "palancas": {"precio:material": {}}}  # con copia previa
        r = self.c.post(f"/proyectos/{self.p.id}/ajuste/aplicar", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreater(r.json()["items_cambiados"], 0)  # de verdad se ajustó algo
        valores = lambda proy: {i["id"]: i["extras"] for m in proy["modulos"] for i in m["items"] if i["id"] == item_id}  # noqa: E731
        despues = r.json()["proyecto"]
        self.assertEqual([c["clave"] for c in despues["columnas"]], [col["clave"]])
        self.assertEqual(valores(despues), {item_id: {col["clave"]: "revisar con el cliente"}})
        copia = self.c.get(f"/proyectos/{r.json()['copia_id']}").json()  # la copia «antes del ajuste» trae las columnas y sus valores
        self.assertEqual([c["titulo"] for c in copia["columnas"]], ["Observaciones"])
        self.assertEqual(copia["modulos"][0]["items"][0]["extras"], {col["clave"]: "revisar con el cliente"})

    def test_errores_son_422_y_404(self):
        r = self.c.post(f"/proyectos/{self.p.id}/ajuste/simular", json={"palancas": {"xx": {}}})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.c.post("/proyectos/9999/ajuste/simular", json={}).status_code, 404)

    def test_precio_referencial_se_guarda_y_se_ve(self):
        r = self.c.patch(f"/proyectos/{self.p.id}", json={"precio_referencial": "250000,00"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["precio_referencial"], "250000.00")
        self.assertEqual(self.c.patch(f"/proyectos/{self.p.id}", json={"precio_referencial": "-5"}).status_code, 422)
        self.assertIsNone(self.c.patch(f"/proyectos/{self.p.id}", json={"precio_referencial": ""}).json()["precio_referencial"])

    def test_el_precio_referencial_viaja_a_la_copia_pero_no_a_la_plantilla(self):
        from app.services import plantillas
        self.p.precio_referencial = Decimal("20000")
        self.db.commit()
        copia = srv.duplicar(self.db, self.p, "Copia")
        self.assertEqual(Decimal(copia.precio_referencial), Decimal("20000"))
        molde = plantillas.desde_proyecto(self.db, self.p, "Molde")
        self.assertIsNone(molde.precio_referencial)
        nuevo = plantillas.aplicar(self.db, molde, "Obra nueva")
        self.assertIsNone(nuevo.precio_referencial)
        self.assertEqual(Decimal(self.p.precio_referencial), Decimal("20000"))  # el original no cambia

    def test_no_disponible_en_plantilla(self):
        self.p.es_plantilla = True
        self.db.commit()
        self.assertEqual(self.c.post(f"/proyectos/{self.p.id}/ajuste/simular", json={}).status_code, 422)


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Rapidez(Base_):
    def test_proyecto_grande_responde_rapido(self):
        import time
        from app.db.models import Modulo
        m = Modulo(proyecto_id=self.p.id, codigo="M99", nombre="Grande", orden=9)
        self.db.add(m)
        self.db.flush()
        for k in range(400):
            apu = Apu(proyecto_id=self.p.id, nombre=f"A{k}", unidad="m2", lineas=[
                _linea("material", f"Mat{k % 30}", "2", "3.1"), _linea("material", f"Mat{(k + 1) % 30}", "1.5", "7"),
                _linea("mano_obra", "Albañil", "1.1", "12.5"), _linea("mano_obra", "Ayudante", "1.1", "9"), _linea("equipo", "Herr", "0.2", "5")])
            self.db.add(apu)
            self.db.flush()
            it = Item(modulo_id=m.id, numero=100 + k, orden=k, descripcion=f"I{k}", descripcion_original=f"I{k}", unidad="m2",
                      unidad_normalizada="m2", cantidad=Decimal(k + 1), cantidad_texto="1", apu_id=apu.id, modo_precio="apu")
            self.db.add(it)
            self.db.flush()
            self.db.refresh(it)
            apu_srv.recalcular_item(it)
        self.db.commit()
        self.db.refresh(self.p)
        t0 = time.time()
        r = aj.simular(self.p, AjusteIn.model_validate({"meta": {"tipo": "porcentaje", "direccion": "bajar", "valor": "7"},
                                                        "palancas": {"precio:material": {}, "rend:mano_obra": {}, "modelo:gg": {}}}))
        dt = time.time() - t0
        self.assertTrue(r.meta.alcanzada)
        self.assertLess(dt, 4.0, f"tardó {dt:.2f} s")
        print(f"\n  simular 400 ítems: {dt:.2f} s")


if __name__ == "__main__":
    unittest.main()
