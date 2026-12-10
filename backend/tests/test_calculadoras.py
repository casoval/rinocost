"""Calculadoras de mezclas, cobertura, piezas, muros, lineales, razón y cuadrilla (cálculo, API y aplicación a líneas del APU)."""
import unittest
from decimal import Decimal as D

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.costos import obtener_predefinido
from app.db.base import Base
from app.db.models import Apu, Item, Modulo, Proyecto
from app.db.session import get_db
from app.auth.pruebas import usuario_de_prueba
from app.main import app
from app.rendimientos import cobertura, cuadrilla, mezclas, piezas, pliego, razon
from app.rendimientos.comun import ejecutar, resolver_parametros, volumen_por_unidad_item

NOM = {"factor_volumen": D("1.54"), "densidad_cemento": D(1440)}


def mezcla(dosif="1:2:3", unidad="m3", tipo="hormigon", params=NOM, origenes=None, **kw):
    partes = mezclas.parsear_dosificacion(dosif)
    vol, _ = volumen_por_unidad_item(unidad, kw.pop("espesor_m", None), kw.pop("seccion_m2", None))
    return ejecutar(lambda p: mezclas.calcular(tipo=tipo, partes=partes, volumen=vol, u_item=unidad, p=p, **kw), mezclas.definiciones(tipo), params, origenes or {k: "usuario" for k in (params or {})})


def val(r, clave, unidad):
    return D(next(l for l in r["lineas"] if l["clave"] == clave)["valores"][unidad])


class TestMezclas(unittest.TestCase):
    def test_parsear_dosificacion(self):
        self.assertEqual(mezclas.parsear_dosificacion("1:2:3"), [D(1), D(2), D(3)])
        self.assertEqual(mezclas.parsear_dosificacion("1 : 4"), [D(1), D(4)])
        self.assertEqual(mezclas.parsear_dosificacion("1-3-5"), [D(1), D(3), D(5)])
        self.assertEqual(mezclas.parsear_dosificacion("1:2,5:4"), [D(1), D("2.5"), D(4)])
        for malo in ("", "1", "1:0", "abc", "1:2:3:4", "1:-2", "1::2", ":1:2", "1:2:"):
            with self.assertRaises(ValueError, msg=malo):
                mezclas.parsear_dosificacion(malo)

    def test_hormigon_1_2_3(self):
        # 1,54 × 1/6 × 1.440 = 369,6 kg de cemento = 7,392 bolsas; arena 1,54 × 2/6; grava 1,54 × 3/6
        r = mezcla()
        self.assertEqual(val(r, "cemento", "kg"), D("369.6"))
        self.assertEqual(val(r, "cemento", "bolsa"), D("7.392"))
        self.assertEqual(val(r, "arena", "m3"), D("0.513333"))
        self.assertEqual(val(r, "grava", "m3"), D("0.77"))
        self.assertEqual(r["por_defecto"], [])
        self.assertIn("369,60 kg", r["lineas"][0]["formula"])

    def test_mortero_1_4_da_la_arena_de_la_tabla_fuente(self):
        # La tabla de morteros de la que sale el factor 1,45 da 1,16 m³ de arena por m³ de mortero 1:4: 1,45 × 4/5 = 1,16
        r = mezcla("1:4", tipo="mortero", params={"factor_volumen": D("1.45"), "densidad_cemento": D(1450)})
        self.assertEqual(val(r, "arena", "m3"), D("1.16"))
        self.assertEqual([l["clave"] for l in r["lineas"]], ["cemento", "arena"])

    def test_contrapiso_por_m2_usa_el_espesor(self):
        r = mezcla("1:2:3", unidad="m2", espesor_m=D("0.05"))
        self.assertEqual(val(r, "cemento", "kg"), D("18.48"))

    def test_por_ml_usa_la_seccion(self):
        r = mezcla("1:2:3", unidad="m", seccion_m2=D("0.1"))
        self.assertEqual(val(r, "cemento", "kg"), D("36.96"))

    def test_desperdicio_y_agua(self):
        r = mezcla(desperdicio_pct=D(5), relacion_agua_cemento=D("0.5"))
        self.assertEqual(val(r, "cemento", "kg"), D("388.08"))
        self.assertEqual(val(r, "agua", "l"), D("194.04"))
        self.assertEqual(val(r, "agua", "m3"), D("0.19404"))

    def test_bolsa_de_otro_peso(self):
        self.assertEqual(val(mezcla(kg_bolsa=D(42.5)), "cemento", "bolsa"), D("8.696471"))

    def test_cemento_minimo_del_pliego(self):
        self.assertEqual(mezcla(cemento_minimo_kg_m3=D(350))["avisos"], [])
        r = mezcla("1:3:5", cemento_minimo_kg_m3=D(350))  # 1,54/9 × 1.440 = 246,4 kg/m³
        self.assertEqual([a["codigo"] for a in r["avisos"]], ["bajo_minimo_pliego"])
        self.assertIn("246,4 kg/m³", r["avisos"][0]["mensaje"])

    def test_supuestos_por_defecto_dan_rango(self):
        r = mezcla(params=None)
        self.assertEqual(r["por_defecto"], ["factor_volumen", "densidad_cemento"])
        self.assertEqual(val(r, "cemento", "kg"), D("381.833333"))  # 1,58/6 × 1.450
        lo, hi = r["lineas"][0]["rango"]["kg"]
        self.assertEqual((D(lo), D(hi)), (D("326.666667"), D("437.5")))  # 1,40/6 × 1.400 ... 1,75/6 × 1.500
        self.assertEqual({s["origen"] for s in r["supuestos"]}, {"defecto"})

    def test_un_supuesto_del_usuario_sale_de_la_lista_por_defecto(self):
        r = mezcla(params={"factor_volumen": D("1.60")}, origenes={"factor_volumen": "usuario"})
        self.assertEqual(r["por_defecto"], ["densidad_cemento"])
        r = mezcla(params={"factor_volumen": D("1.60")}, origenes={"factor_volumen": "pliego"})
        self.assertEqual([s["origen"] for s in r["supuestos"]], ["pliego", "defecto"])

    def test_origen_invalido_y_datos_faltantes(self):
        with self.assertRaises(ValueError):
            resolver_parametros(mezclas.definiciones("hormigon"), {"factor_volumen": 1.5}, {"factor_volumen": "magia"})
        with self.assertRaises(ValueError):
            volumen_por_unidad_item("m2", None, None)
        with self.assertRaises(ValueError):
            volumen_por_unidad_item("pza", None, None)
        with self.assertRaises(ValueError):
            mezclas.definiciones("pegamento")


class TestCobertura(unittest.TestCase):
    def correr(self, tipo="latex_interior", params=None, unidad="m2", **kw):
        origenes = {k: "usuario" for k in (params or {})}
        return ejecutar(lambda p: cobertura.calcular(tipo=tipo, unidad_item=unidad, p=p, **kw), cobertura.definiciones(tipo), params, origenes)

    def test_litros_por_m2(self):
        r = self.correr(params={"rendimiento": D(12), "manos": D(2), "desperdicio": D(10)})
        self.assertEqual(val(r, "producto", "l"), D("0.183333"))  # 2 ÷ 12 × 1,10
        self.assertEqual(val(r, "producto", "gal").quantize(D("0.0001")), D("0.0484"))
        self.assertEqual(r["por_defecto"], [])

    def test_rendimiento_total_no_multiplica_por_las_manos(self):
        r = self.correr(params={"rendimiento": D(6), "manos": D(2), "desperdicio": D(0)}, rendimiento_por_mano=False)
        self.assertEqual(val(r, "producto", "l"), D("0.166667"))

    def test_rango_de_los_supuestos_por_defecto(self):
        r = self.correr()
        self.assertEqual(r["por_defecto"], ["rendimiento", "manos", "desperdicio"])
        lo, hi = r["lineas"][0]["rango"]["l"]
        self.assertEqual((D(lo), D(hi)), (D("0.175"), D("0.36")))  # 2 ÷ 12 × 1,05 ... 3 ÷ 10 × 1,20

    def test_otro_producto_exige_el_rendimiento(self):
        with self.assertRaises(ValueError):
            self.correr("otro")
        r = self.correr("otro", rendimiento_propio=D(8), descripcion="Epóxico")
        self.assertEqual(r["lineas"][0]["descripcion"], "Epóxico")
        self.assertEqual(r["por_defecto"], ["manos", "desperdicio"])

    def test_solo_m2_y_tipo_valido(self):
        with self.assertRaises(ValueError):
            self.correr(unidad="m3")
        with self.assertRaises(ValueError):
            cobertura.definiciones("lava")


class TestPiezas(unittest.TestCase):
    def test_piezas_por_m2_con_junta(self):
        self.assertEqual(piezas.piezas_por_m2(D(300), D(300), D(3)).quantize(D("0.0001")), D("10.8922"))
        self.assertEqual(piezas.piezas_por_m2(D(300), D(300)).quantize(D("0.001")), D("11.111"))

    def test_traslape_de_calamina(self):
        self.assertEqual(piezas.piezas_por_m2(D(1000), D(800), D(0), D(100), D(50)).quantize(D("0.00001")), D("1.48148"))
        with self.assertRaises(ValueError):
            piezas.piezas_por_m2(D(1000), D(800), D(0), D(1000), D(0))

    def test_fragua_coincide_con_la_ficha(self):
        # Ficha Sika: 30×30, espesor 8 mm, junta 3 mm → 0,27 kg/m²; 60×60 → 0,13
        self.assertEqual(piezas.fragua_kg_m2(D(300), D(300), D(3), D(8), D("1.7")).quantize(D("0.001")), D("0.272"))
        self.assertEqual(piezas.fragua_kg_m2(D(600), D(600), D(3), D(8), D("1.7")).quantize(D("0.001")), D("0.136"))

    def calcular(self, **kw):
        base = dict(largo_mm=D(300), ancho_mm=D(300), junta_mm=D(3), descripcion="Cerámica 30×30")
        base.update(kw)
        colocacion = base.pop("colocacion", "recta")
        asiento = base.pop("asiento", None)
        defs = piezas.definiciones_piezas(colocacion, base.get("espesor_pieza_mm") is not None, asiento is not None)
        params = base.pop("params", None)
        return ejecutar(lambda p: piezas.calcular_piezas(p=p, asiento=asiento, **base), defs, params, {k: "usuario" for k in (params or {})})

    def test_piso_ceramico_compuesto(self):
        r = self.calcular(espesor_pieza_mm=D(8), asiento={"partes": mezclas.parsear_dosificacion("1:4"), "espesor_m": D("0.02")},
                          params={"desperdicio_piezas": D(10), "densidad_fragua": D("1.7"), "factor_volumen": D("1.45"), "densidad_cemento": D(1450)})
        self.assertEqual([l["clave"] for l in r["lineas"]], ["piezas", "fragua", "asiento_cemento", "asiento_arena"])
        self.assertEqual(val(r, "piezas", "pza").quantize(D("0.001")), D("11.981"))
        self.assertEqual(val(r, "fragua", "kg").quantize(D("0.001")), D("0.272"))
        self.assertEqual(val(r, "asiento_arena", "m3"), D("0.0232"))  # 1,45 × 4/5 × 0,02 m
        self.assertIn("(asiento)", next(l for l in r["lineas"] if l["clave"] == "asiento_cemento")["descripcion"])
        self.assertEqual(r["por_defecto"], [])

    def test_desperdicio_por_colocacion(self):
        self.assertEqual(self.calcular(colocacion="diagonal")["supuestos"][0]["valor"], "15")
        self.assertEqual(self.calcular(colocacion="espiga")["supuestos"][0]["valor"], "20")
        with self.assertRaises(ValueError):
            piezas.definiciones_piezas("zigzag", False, False)

    def test_sin_junta_no_hay_fragua(self):
        r = self.calcular(junta_mm=D(0), espesor_pieza_mm=D(8))
        self.assertEqual([l["clave"] for l in r["lineas"]], ["piezas"])
        self.assertEqual(r["avisos"][0]["codigo"], "sin_junta")

    def muro(self, **kw):
        base = dict(largo_mm=D(250), ancho_mm=D(120), alto_mm=D(60), junta_mm=D(10), aparejo="soga")
        base.update(kw)
        mezcla_ = base.pop("mezcla", None)
        params = base.pop("params", {"desperdicio_ladrillo": D(10), "factor_volumen": D("1.45"), "densidad_cemento": D(1450)})
        return ejecutar(lambda p: piezas.calcular_muro(p=p, mezcla=mezcla_, **base), piezas.definiciones_muro(mezcla_ is not None), params, {k: "usuario" for k in params})

    def test_muro_de_ladrillo_en_soga(self):
        r = self.muro()
        self.assertEqual(val(r, "ladrillos", "pza").quantize(D("0.001")), D("60.440"))  # 1e6 ÷ (260 × 70) = 54,945 × 1,10
        self.assertEqual(val(r, "mortero", "m3").quantize(D("0.00001")), D("0.02110"))  # 0,12 − 54,945 × 0,0018

    def test_muro_en_canto_y_tizon(self):
        self.assertEqual(val(self.muro(aparejo="canto"), "mortero", "m3").quantize(D("0.00001")), D("0.00675"))  # 0,06 − 29,586 × 0,0018
        self.assertEqual(val(self.muro(aparejo="tizon"), "ladrillos", "pza").quantize(D("0.001")), D("120.879"))  # tizón: cara 120×60 → 1e6 ÷ (130 × 70) = 109,89 × 1,10

    def test_muro_con_mezcla_de_junta(self):
        r = self.muro(mezcla={"partes": mezclas.parsear_dosificacion("1:4")})
        claves = [l["clave"] for l in r["lineas"]]
        self.assertEqual(claves, ["ladrillos", "mortero", "mortero_cemento", "mortero_arena"])
        mortero = val(r, "mortero", "m3")
        self.assertEqual(val(r, "mortero_arena", "m3").quantize(D("0.000001")), (mortero * D("1.45") * 4 / 5).quantize(D("0.000001")))

    def test_aparejo_invalido(self):
        with self.assertRaises(ValueError):
            self.muro(aparejo="inglés")

    def test_lineal(self):
        l, res, _ = piezas.calcular_lineal(separacion_m=D("0.6"))
        self.assertEqual(l[0].valores["m"].quantize(D("0.0001")), D("1.6667"))
        l, _, _ = piezas.calcular_lineal(separacion_m=D("0.6"), direcciones=2, largo_pieza_m=D(3))
        self.assertEqual(l[0].valores["m"].quantize(D("0.0001")), D("3.3333"))
        self.assertEqual(l[0].valores["pza"].quantize(D("0.0001")), D("1.1111"))
        with self.assertRaises(ValueError):
            piezas.calcular_lineal(separacion_m=D("0.6"), direcciones=3)


class TestRazonYCuadrilla(unittest.TestCase):
    def test_razon(self):
        l, _, _ = razon.calcular(base_cantidad=D(100), base_etiqueta="fierro (kg)", factor=D("0.02"), unidad="kg", descripcion="Alambre de amarre", desperdicio_pct=D(5))
        self.assertEqual(l[0].valores["kg"], D("2.1"))
        self.assertIn("100,0000 (fierro (kg)) × 0,0200", l[0].formula)
        with self.assertRaises(ValueError):
            razon.calcular(base_cantidad=D(1), base_etiqueta="", factor=D(0), unidad="kg", descripcion="x")
        with self.assertRaises(ValueError):
            razon.calcular(base_cantidad=D(1), base_etiqueta="", factor=D(1), unidad="kg", descripcion="x", tipo="otro")

    def test_cuadrilla(self):
        lineas, resumen, _ = cuadrilla.calcular(produccion_por_jornada=D(12), unidad_item="m2", oficios=[("Albañil", D(1)), ("Ayudante", D(2))],
                                                equipos=[("Mezcladora", D(1), None), ("Vibradora", D(1), D(4))], cantidad_item=D(120))
        hr = {l.descripcion: l.valores["hr"].quantize(D("0.0001")) for l in lineas}
        self.assertEqual(hr, {"Albañil": D("0.6667"), "Ayudante": D("1.3333"), "Mezcladora": D("0.6667"), "Vibradora": D("0.3333")})
        self.assertEqual([l.tipo for l in lineas], ["mano_obra", "mano_obra", "equipo", "equipo"])
        self.assertEqual(dict(resumen)["Duración de la cuadrilla"], "10,00 jornadas para 120,00 m2")
        self.assertEqual(dict(resumen)["Horas-hombre por unidad"], "2,0000")

    def test_cuadrilla_errores(self):
        with self.assertRaises(ValueError):
            cuadrilla.calcular(produccion_por_jornada=D(10), unidad_item="m2", oficios=[])
        with self.assertRaises(ValueError):
            cuadrilla.calcular(produccion_por_jornada=D(0), unidad_item="m2", oficios=[("x", D(1))])


class TestPliego(unittest.TestCase):
    def test_interpretar(self):
        datos = [{"tipo": "dosificacion", "valor": "1:2:3", "pagina": 12}, {"tipo": "dosificacion", "valor": "1:2:3", "pagina": 13},
                 {"tipo": "dosificacion", "valor": "1:4", "pagina": 14}, {"tipo": "espesor", "valor": "5 cm", "pagina": 12},
                 {"tipo": "espesor", "valor": "20 mm", "pagina": 12}, {"tipo": "cemento_minimo", "valor": "350 kg/m3", "pagina": 15},
                 {"tipo": "rendimiento_declarado", "valor": "5 m2 por día", "pagina": 20}, {"tipo": "rendimiento_declarado", "valor": "12 m2 por litro", "pagina": 21},
                 {"tipo": "rendimiento_declarado", "valor": "40 m2 por galón", "pagina": 21}, {"tipo": "rendimiento_declarado", "valor": "3 m3 por hora", "pagina": 22}]
        r = pliego.interpretar(datos)
        self.assertEqual([d["valor"] for d in r["dosificaciones"]], ["1:2:3", "1:4"])  # sin repetidos
        self.assertEqual(r["dosificaciones"][0]["pagina"], 12)
        self.assertEqual([e["metros"] for e in r["espesores"]], ["0.05", "0.02"])
        self.assertEqual(r["cemento_minimo"], {"kg_m3": "350", "pagina": 15})
        self.assertEqual([x["por"] for x in r["rendimientos"]], ["jornada", "litro", "galon", "hora"])
        self.assertEqual(r["rendimientos"][0]["unidad"], "m2")

    def test_datos_mal_formados_no_rompen(self):
        r = pliego.interpretar([{"tipo": [], "valor": "x"}, {"tipo": {}, "valor": None}, {"tipo": 5}, {"tipo": "espesor", "valor": "5 cm", "pagina": {"a": 1}},
                                {"tipo": "espesor", "valor": "6 cm", "pagina": True}])
        self.assertEqual([(e["valor"], e["pagina"]) for e in r["espesores"]], [("5 cm", None), ("6 cm", None)])

    def test_numeros_absurdos_dan_error_claro_y_no_500(self):
        import app.api.rendimientos as api_r
        from fastapi import HTTPException
        for mal in ("1E+400", "1E+30", "NaN", "Infinity"):
            with self.assertRaises(ValueError, msg=mal):
                resolver_parametros(mezclas.definiciones("hormigon"), {"factor_volumen": D(mal)}, {})
        for mal in ("-1", "0"):   # negativos y cero los rechaza el propio cálculo
            with self.assertRaises(ValueError, msg=mal):
                mezcla(params={"factor_volumen": D(mal), "densidad_cemento": D(1440)})
        with self.assertRaises(HTTPException) as e:   # un error aritmético se traduce a 422
            api_r._convertir(lambda: D("1E+400").quantize(D("0.0001")))
        self.assertEqual(e.exception.status_code, 422)

    def test_ignora_lo_que_no_entiende(self):
        r = pliego.interpretar([{"tipo": "dosificacion", "valor": "9", "pagina": 1}, {"tipo": "espesor", "valor": "mucho", "pagina": 1}, {"tipo": "otro", "valor": "x", "pagina": 1}])
        self.assertEqual(r, {"dosificaciones": [], "espesores": [], "cemento_minimo": None, "rendimientos": [], "resistencias": []})


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, expire_on_commit=False, autoflush=False)

        def sesion():
            s = cls.S()
            try:
                yield s
            finally:
                s.close()
        app.dependency_overrides[get_db] = sesion
        usuario_de_prueba(app)
        cls.c = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)

    def _item(self):
        db = self.S()
        p = Proyecto(nombre="P", modelo_costos=obtener_predefinido("bolivia_b2").a_dict())
        db.add(p); db.flush()
        mod = Modulo(proyecto_id=p.id, codigo="M1", nombre="Obra gruesa", orden=0)
        db.add(mod); db.flush()
        apu = Apu(proyecto_id=p.id, nombre="Contrapiso", unidad="m2", unidad_normalizada="m2")
        db.add(apu); db.flush()
        it = Item(modulo_id=mod.id, numero=1, orden=0, descripcion="Contrapiso", descripcion_original="Contrapiso", unidad="m2", unidad_normalizada="m2",
                  cantidad=D("100"), cantidad_texto="100", apu_id=apu.id, precio_unitario=D("100"), modo_precio="apu")
        db.add(it); db.commit()
        i = it.id
        db.close()
        return i

    def lineas(self, proyecto, item_id):
        for m in proyecto["modulos"]:
            for it in m["items"]:
                if it["id"] == item_id:
                    return {l["descripcion"]: l for l in it["apu"]["lineas"]}
        self.fail("ítem no encontrado")

    def test_opciones(self):
        o = self.c.get("/rendimientos/opciones").json()
        self.assertEqual([x["clave"] for x in o["mezcla"]], ["hormigon", "mortero"])
        self.assertEqual(o["cobertura"][-1]["clave"], "otro")
        self.assertEqual([x["clave"] for x in o["colocacion"]], ["recta", "diagonal", "espiga"])

    def test_mezcla_endpoint(self):
        cuerpo = {"dosificacion": "1:2:3", "unidad_item": "m2", "espesor_m": 0.05, "params": {"factor_volumen": 1.54, "densidad_cemento": 1440},
                  "origenes": {"factor_volumen": "usuario", "densidad_cemento": "usuario"}}
        r = self.c.post("/rendimientos/mezcla", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        j = r.json()
        self.assertEqual(j["lineas"][0]["valores"]["kg"], "18.480000")
        self.assertIsNone(j["lineas"][0]["rango"])
        self.assertEqual(j["por_defecto"], [])
        sin = self.c.post("/rendimientos/mezcla", json={"dosificacion": "1:2:3", "unidad_item": "m3"}).json()
        self.assertEqual(sin["por_defecto"], ["factor_volumen", "densidad_cemento"])
        self.assertIsNotNone(sin["lineas"][0]["rango"])

    def test_errores_422(self):
        for ruta, cuerpo in (("mezcla", {"dosificacion": "1:2:3", "unidad_item": "m2"}),                       # falta el espesor
                             ("mezcla", {"dosificacion": "uno", "unidad_item": "m3"}),
                             ("cobertura", {"tipo": "otro", "unidad_item": "m2"}),                              # falta el rendimiento
                             ("cobertura", {"tipo": "latex_interior", "unidad_item": "m3"}),
                             ("piezas", {"largo_mm": 300, "ancho_mm": 300, "colocacion": "zigzag"}),
                             ("piezas", {"largo_mm": 300, "ancho_mm": 300, "traslape_largo_mm": 300}),
                             ("muro", {"largo_mm": 250, "ancho_mm": 120, "alto_mm": 60, "aparejo": "x"}),
                             ("lineal", {"separacion_m": 0}),
                             ("razon", {"base_cantidad": 1, "factor": 0.1, "tipo": "otro"}),
                             ("cuadrilla", {"produccion_por_jornada": 10, "oficios": []}),
                             ("mezcla", {"dosificacion": "1:2:3", "unidad_item": "m3", "params": {"factor_volumen": 1.5}, "origenes": {"factor_volumen": "magia"}})):
            self.assertEqual(self.c.post(f"/rendimientos/{ruta}", json=cuerpo).status_code, 422, (ruta, cuerpo))

    def test_piezas_y_muro_compuestos(self):
        r = self.c.post("/rendimientos/piezas", json={"largo_mm": 300, "ancho_mm": 300, "junta_mm": 3, "espesor_pieza_mm": 8,
                                                      "asiento": {"dosificacion": "1:4", "espesor_m": 0.02}}).json()
        self.assertEqual([l["clave"] for l in r["lineas"]], ["piezas", "fragua", "asiento_cemento", "asiento_arena"])
        self.assertIn("desperdicio_piezas", r["por_defecto"])
        m = self.c.post("/rendimientos/muro", json={"largo_mm": 250, "ancho_mm": 120, "alto_mm": 60, "mezcla": {"dosificacion": "1:4"}}).json()
        self.assertEqual([l["clave"] for l in m["lineas"]], ["ladrillos", "mortero", "mortero_cemento", "mortero_arena"])

    def test_cobertura_lineal_razon_cuadrilla(self):
        c = self.c.post("/rendimientos/cobertura", json={"tipo": "latex_interior", "unidad_item": "m2"}).json()
        self.assertEqual(set(c["lineas"][0]["valores"]), {"l", "gal"})
        l = self.c.post("/rendimientos/lineal", json={"separacion_m": 0.6}).json()
        self.assertEqual(l["lineas"][0]["valores"]["m"], "1.666667")
        r = self.c.post("/rendimientos/razon", json={"base_cantidad": 100, "factor": 0.02, "unidad": "kg", "descripcion": "Alambre", "desperdicio_pct": 5}).json()
        self.assertEqual(r["lineas"][0]["valores"]["kg"], "2.100000")
        q = self.c.post("/rendimientos/cuadrilla", json={"produccion_por_jornada": 12, "unidad_item": "m2", "oficios": [{"descripcion": "Albañil", "personas": 1}]}).json()
        self.assertEqual(q["lineas"][0]["tipo"], "mano_obra")
        self.assertEqual(q["supuestos"], [])

    def test_interpretar_datos_endpoint(self):
        r = self.c.post("/rendimientos/interpretar-datos", json={"datos": [{"tipo": "espesor", "valor": "5 cm", "pagina": 3}]}).json()
        self.assertEqual(r["espesores"][0]["metros"], "0.05")

    def test_agregar_linea_calculada_queda_verde_con_su_formula(self):
        item = self._item()
        cuerpo = {"tipo": "material", "descripcion": "Cemento portland", "unidad": "bolsa", "cantidad": "0.369600", "precio_unitario": "60",
                  "origen_rendimiento": "calculado", "formula": "1,54 × 1/6 × 1.440 kg/m³ × 0,0500 m³ = 18,48 kg"}
        r = self.c.post(f"/proyectos/items/{item}/lineas", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text)
        l = self.lineas(r.json(), item)["Cemento portland"]
        self.assertEqual((l["origen_rendimiento"], l["formula"], l["semaforo"]), ("calculado", cuerpo["formula"], "verde"))

    def test_agregar_linea_con_supuestos_por_defecto_queda_naranja(self):
        item = self._item()
        calc = self.c.post("/rendimientos/mezcla", json={"dosificacion": "1:2:3", "unidad_item": "m2", "espesor_m": 0.05}).json()
        lin = calc["lineas"][0]
        lo, hi = lin["rango"]["bolsa"]
        cuerpo = {"tipo": "material", "descripcion": "Cemento portland", "unidad": "bolsa", "cantidad": lin["valores"]["bolsa"], "precio_unitario": "60",
                  "origen_rendimiento": "referencial", "formula": lin["formula"],
                  "estimacion": {"minimo": lo, "maximo": hi, "n": 3, "nota": "supuestos por defecto: factor_volumen, densidad_cemento"}}
        l = self.lineas(self.c.post(f"/proyectos/items/{item}/lineas", json=cuerpo).json(), item)["Cemento portland"]
        self.assertEqual(l["semaforo"], "naranja")
        self.assertEqual(l["estimacion"]["cantidad"]["minimo"], lo)
        self.assertTrue(l["origen_cantidad"].startswith("Valor de referencia que elegiste"))

    def test_estimacion_con_rango_absurdo_se_rechaza_y_el_invertido_se_ordena(self):
        item = self._item()
        base = {"tipo": "material", "descripcion": "Cemento portland", "unidad": "bolsa", "cantidad": "1", "origen_rendimiento": "referencial"}
        for minimo, maximo in (("NaN", "2"), ("1", "Infinity"), ("-1", "2"), ("abc", "2")):
            r = self.c.post(f"/proyectos/items/{item}/lineas", json={**base, "estimacion": {"minimo": minimo, "maximo": maximo}})
            self.assertGreaterEqual(r.status_code, 400, (minimo, maximo))
            self.assertLess(r.status_code, 500, (minimo, maximo))
        r = self.c.post(f"/proyectos/items/{item}/lineas", json={**base, "estimacion": {"minimo": "5", "maximo": "2", "n": "x"}})
        self.assertGreaterEqual(r.status_code, 400)  # «n» no entero
        r = self.c.post(f"/proyectos/items/{item}/lineas", json={**base, "estimacion": {"minimo": "5", "maximo": "2"}})
        self.assertEqual(r.status_code, 200, r.text)
        e = self.lineas(r.json(), item)["Cemento portland"]["estimacion"]["cantidad"]
        self.assertEqual((e["minimo"], e["maximo"]), ("2", "5"))

    def test_agregar_linea_con_origen_invalido(self):
        item = self._item()
        r = self.c.post(f"/proyectos/items/{item}/lineas", json={"tipo": "material", "descripcion": "X", "cantidad": "1", "origen_rendimiento": "magia"})
        self.assertGreaterEqual(r.status_code, 400)

    def test_duplicar_proyecto_y_plantilla_conservan_formula_estimacion_y_color(self):
        """Una línea nacida de una calculadora no pierde su fórmula ni su color al duplicar el proyecto o pasar por una plantilla."""
        item = self._item()
        verde = {"tipo": "material", "descripcion": "Fragua", "unidad": "kg", "cantidad": "0.272", "precio_unitario": "5",
                 "origen_rendimiento": "calculado", "formula": "(300 + 300) ÷ (300 × 300) × 3 × 8 × 1,70 = 0,272 kg"}
        naranja = {"tipo": "material", "descripcion": "Cemento portland", "unidad": "bolsa", "cantidad": "0.381833", "precio_unitario": "60",
                   "origen_rendimiento": "referencial", "formula": "1,58 × 1/6 × 1450 kg/m³ × 0,05 m³ = 19,09 kg",
                   "estimacion": {"minimo": "0.327", "maximo": "0.438", "nota": "supuestos por defecto"}}
        self.c.post(f"/proyectos/items/{item}/lineas", json=verde)
        p = self.c.post(f"/proyectos/items/{item}/lineas", json=naranja).json()
        original = {l["descripcion"]: l for l in self.lineas(p, item).values()}

        def comparar(proyecto, etiqueta):
            item_copia = next(it for m in proyecto["modulos"] for it in m["items"] if it["descripcion"] == "Contrapiso")
            for nombre in ("Fragua", "Cemento portland"):
                a = original[nombre]
                b = next(l for l in item_copia["apu"]["lineas"] if l["descripcion"] == nombre)
                for campo in ("formula", "origen_rendimiento", "semaforo", "cantidad", "estimacion"):
                    self.assertEqual(a[campo], b[campo], f"{etiqueta}: {nombre}.{campo}")
            self.assertEqual(self.lineas(proyecto, item_copia["id"])["Cemento portland"]["semaforo"], "naranja")

        copia = self.c.post(f"/proyectos/{p['id']}/duplicar", json={})
        self.assertEqual(copia.status_code, 201, copia.text)
        comparar(copia.json(), "duplicar")
        plantilla = self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": p["id"], "nombre": "Con calculadoras"})
        self.assertEqual(plantilla.status_code, 201, plantilla.text)
        nuevo = self.c.post(f"/plantillas/{plantilla.json()['id']}/aplicar", json={"nombre": "Desde plantilla"})
        self.assertEqual(nuevo.status_code, 201, nuevo.text)
        comparar(nuevo.json(), "plantilla")


if __name__ == "__main__":
    unittest.main()
