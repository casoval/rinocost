"""Calculadoras ampliadas: rango de las bibliotecas, resistencia del hormigón, ciclópeo, encofrado, tierras, perfiles, madera y capas."""
import unittest
from decimal import Decimal as D

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Apu, ApuLinea, Biblioteca, Proyecto
from app.db.session import get_db
from app.importers.spec_parser import _buscar_datos, _resistencias
from app.main import app
from app.rendimientos import biblioteca, capa, encofrado, madera, mezclas, perfiles, pliego, resistencia, tierras
from app.rendimientos.comun import ejecutar, volumen_por_unidad_item


def val(r, clave, unidad):
    return D(next(l for l in r["lineas"] if l["clave"] == clave)["valores"][unidad])


class TestConversiones(unittest.TestCase):
    def test_unidades(self):
        self.assertEqual(biblioteca.convertir(D(2), "bolsa", "kg", D(42.5)), D(85))
        self.assertEqual(biblioteca.convertir(D(1), "Bolsas", "kg"), D(50))
        self.assertEqual(biblioteca.convertir(D(1), "gal", "l"), D("3.785411784"))
        self.assertEqual(biblioteca.convertir(D(1), "m³", "l"), D(1000))
        self.assertEqual(biblioteca.convertir(D(1), "hr", "h"), D(1))
        self.assertEqual(biblioteca.convertir(D(1), "pt", "m3"), D("0.002359737"))
        self.assertIsNone(biblioteca.convertir(D(1), "kg", "m3"))     # masa y volumen no se mezclan
        self.assertIsNone(biblioteca.convertir(D(1), "glb", "kg"))    # unidad desconocida


class TestBibliotecas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(cls.engine)
        cls.S = sessionmaker(bind=cls.engine, expire_on_commit=False, autoflush=False)
        db = cls.S()
        b1, b2 = Biblioteca(nombre="Mi biblioteca"), Biblioteca(nombre="Otra")
        proyecto = Proyecto(nombre="P")
        db.add_all([b1, b2, proyecto]); db.flush()

        def apu(bib, nombre, unidad, lineas, proyecto_id=None):
            a = Apu(biblioteca_id=bib.id if bib else None, proyecto_id=proyecto_id, nombre=nombre, unidad=unidad, unidad_normalizada=unidad)
            db.add(a); db.flush()
            for t, d, u, c in lineas:
                db.add(ApuLinea(apu_id=a.id, tipo=t, descripcion=d, unidad=u, cantidad=D(c) if c is not None else None, precio_unitario=D(1), origen_dato="manual", origen_rendimiento="biblioteca"))
        apu(b1, "Hormigón armado en columnas", "m3", [("material", "Fierro corrugado", "kg", "90"), ("material", "Cemento portland", "bolsa", "7.4"), ("mano_obra", "Albañil", "hr", "6")])
        apu(b2, "H°A° columnas f'c=210", "m3", [("material", "Acero de refuerzo", "kg", "140"), ("material", "Cemento portland", "kg", "380")])
        apu(b1, "Hormigón armado en vigas", "m3", [("material", "Fierro corrugado", "kg", "110")])
        apu(b1, "Hormigón ciclópeo en cimientos", "m3", [("material", "Fierro corrugado", "kg", "5"), ("material", "Cemento portland", "bolsa", "4")])   # se excluye del acero
        apu(b1, "Fierro corrugado en columnas", "kg", [("material", "Fierro corrugado", "kg", "1.05")])                                                      # unidad kg: no entra
        apu(b1, "Hormigón armado en columnas (sin dato)", "m3", [("material", "Fierro corrugado", "glb", "3")])                                           # unidad sin equivalencia: se descarta
        apu(None, "Hormigón armado en columnas del proyecto", "m3", [("material", "Fierro corrugado", "kg", "999")], proyecto_id=proyecto.id)             # no es de biblioteca
        apu(b1, "Contrapiso de hormigón pobre", "m2", [("mano_obra", "Peón", "hr", "0.8"), ("mano_obra", "Albañil", "hr", "0.4")])
        apu(b2, "Contrapiso de hormigón", "m2", [("mano_obra", "Peón", "hr", "1.2")])
        apu(b2, "Pintura látex interior", "m2", [("material", "Pintura látex", "gal", "0.05")])
        db.commit(); db.close()

        def sesion():
            s = cls.S()
            try:
                yield s
            finally:
                s.close()
        app.dependency_overrides[get_db] = sesion
        cls.c = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)

    def test_acero_de_columnas(self):
        db = self.S()
        r = biblioteca.consulta_predefinida(db, "acero_columna")
        self.assertEqual((r["n"], r["minimo"], r["mediana"], r["maximo"], r["unidad"]), (2, "90", "115", "140", "kg"))   # solo los dos APU de hormigón en m³ con unidad convertible
        self.assertEqual(r["descartadas"], 1)                                                                          # el que usa «glb»
        self.assertEqual(sorted(m["biblioteca"] for m in r["muestras"]), ["Mi biblioteca", "Otra"])
        self.assertNotIn("999", [m["valor"] for m in r["muestras"]])                                                  # los APU de proyecto no cuentan
        db.close()

    def test_acero_de_vigas_y_sin_resultados(self):
        db = self.S()
        self.assertEqual(biblioteca.consulta_predefinida(db, "acero_viga")["mediana"], "110")
        vacio = biblioteca.consulta_predefinida(db, "acero_muro")
        self.assertEqual((vacio["n"], vacio["mediana"], vacio["muestras"]), (0, None, []))
        db.close()

    def test_cemento_convierte_bolsas_a_kg(self):
        db = self.S()
        r = biblioteca.consulta_predefinida(db, "cemento_hormigon")   # 7,4 bolsas × 50 = 370 y 380 kg; el ciclópeo se excluye
        self.assertEqual((r["n"], r["minimo"], r["maximo"]), (2, "370", "380"))   # incluye el APU abreviado «H°A° columnas»
        r42 = biblioteca.consulta_predefinida(db, "cemento_hormigon", D("42.5"))
        self.assertEqual(r42["minimo"], "314.5")   # 7,4 × 42,5
        db.close()

    def test_pintura_en_litros(self):
        db = self.S()
        r = biblioteca.consulta_predefinida(db, "pintura_litros")
        self.assertEqual(r["n"], 1)
        self.assertEqual(D(r["mediana"]).quantize(D("0.001")), D("0.189"))   # 0,05 gal × 3,785
        db.close()

    def test_similares_suma_la_mano_de_obra_de_cada_apu(self):
        db = self.S()
        r = biblioteca.similares(db, descripcion="Contrapiso de hormigón pobre", unidad="m²")
        self.assertEqual(r["n"], 2)
        self.assertEqual(sorted(m["valor"] for m in r["muestras"]), ["1.2", "1.2"])   # 0,8 + 0,4 y 1,2
        self.assertEqual(biblioteca.similares(db, descripcion="Contrapiso", unidad="m3")["n"], 0)   # otra unidad
        self.assertEqual(biblioteca.similares(db, descripcion="de la", unidad="m2")["n"], 0)         # sin palabras significativas
        db.close()

    def test_api_biblioteca(self):
        self.assertEqual(self.c.get("/rendimientos/biblioteca/acero_columna").json()["n"], 2)
        self.assertEqual(self.c.get("/rendimientos/biblioteca/inventada").status_code, 422)
        self.assertEqual(self.c.get("/rendimientos/biblioteca/acero_columna", params={"kg_bolsa": 0}).status_code, 422)
        self.assertEqual(len(self.c.get("/rendimientos/biblioteca/consultas").json()), len(biblioteca.CONSULTAS))
        r = self.c.post("/rendimientos/biblioteca/similares", json={"descripcion": "Contrapiso de hormigón pobre", "unidad": "m2"})
        self.assertEqual(r.json()["n"], 2)
        self.assertEqual(self.c.post("/rendimientos/biblioteca/similares", json={"descripcion": "x", "unidad": "m2", "tipo": "otro"}).status_code, 422)


class TestResistencia(unittest.TestCase):
    def test_rango_para_210(self):
        r = resistencia.evaluar(fck_kgcm2=D(210))
        self.assertEqual((r["cemento_minimo"], r["cemento_maximo"]), ("342.3", "384.1"))
        dentro = [c["dosificacion"] for c in r["candidatas"] if c["dentro"]]
        self.assertEqual(dentro, ["1:2:3"])   # 1,58/6 × 1.450 = 381,8
        self.assertTrue(next(c for c in r["candidatas"] if c["dosificacion"] == "1:3:5")["bajo"])

    def test_puntos_de_la_tabla(self):
        lo, hi = resistencia.cemento_por_resistencia(D(100))
        self.assertEqual((lo.quantize(D("0.1")), hi.quantize(D("0.1"))), (D("264.6"), D("285.7")))   # 50 kg ÷ 189 l y ÷ 175 l
        lo, hi = resistencia.cemento_por_resistencia(D(250))
        self.assertEqual((lo.quantize(D("0.1")), hi.quantize(D("0.1"))), (D("332.2"), D("416.7")))   # incluye el ejemplo ACI

    def test_mpa_y_limites(self):
        self.assertEqual(resistencia.evaluar(fck_mpa=D(21))["fck_kgcm2"], "214.1")
        for f in (D(50), D(400)):
            with self.assertRaises(ValueError):
                resistencia.evaluar(fck_kgcm2=f)
        with self.assertRaises(ValueError):
            resistencia.evaluar()

    def test_con_otro_factor(self):
        r = resistencia.evaluar(fck_kgcm2=D(210), factor_volumen=D("1.45"), densidad_cemento=D(1400))
        self.assertEqual(next(c for c in r["candidatas"] if c["dosificacion"] == "1:2:3")["cemento_kg_m3"], "338.3")   # 1,45/6 × 1.400


class TestPliegoResistencia(unittest.TestCase):
    def test_reconoce_la_resistencia_del_hormigon(self):
        for texto, esperado in (("El hormigón tendrá f'c = 210 kg/cm2 a los 28 días", ["210 kg/cm2"]), ("Resistencia fck=21 MPa", ["21 MPa"]), ("fc 250 kgf/cm²", ["250 kg/cm2"]),
                                ("Hormigón tipo H-21 para columnas", ["21 MPa"]), ("Hormigón H°25", ["25 MPa"]),
                                ("La resistencia característica del hormigón será de 210 kg/cm²", ["210 kg/cm2"])):
            self.assertEqual(_resistencias(texto), esperado, texto)

    def test_no_confunde_otras_resistencias(self):
        for texto in ("Capacidad portante del suelo: resistencia admisible 2 kg/cm2", "Resistencia a la compresión del ladrillo 80 kg/cm2",
                      "Mortero con resistencia de 150 kg/cm2", "Perfil H21 de acero", "f'c = 5 kg/cm2", "Resistencia del hormigón 900 kg/cm2"):
            self.assertEqual(_resistencias(texto), [], texto)

    def test_el_lector_la_guarda_como_dato_tecnico(self):
        datos = _buscar_datos([(3, "Hormigón armado con f'c = 210 kg/cm2"), (4, "Dosificación 1:2:3 para el hormigón")])
        self.assertIn(("resistencia", "210 kg/cm2", 3), {(d.tipo, d.valor, d.pagina) for d in datos})
        self.assertIn(("dosificacion", "1:2:3"), {(d.tipo, d.valor) for d in datos})

    def test_interpretar(self):
        r = pliego.interpretar([{"tipo": "resistencia", "valor": "21 MPa", "pagina": 5}, {"tipo": "resistencia", "valor": "210 kg/cm2", "pagina": 6}, {"tipo": "resistencia", "valor": "mucha", "pagina": 7}])
        self.assertEqual([(x["valor"], x["kg_cm2"], x["mpa"], x["pagina"]) for x in r["resistencias"]], [("21 MPa", "214.1", "21.0", 5), ("210 kg/cm2", "210.0", "20.6", 6)])


class TestCiclopeo(unittest.TestCase):
    def mezcla(self, pct, **kw):
        partes = mezclas.parsear_dosificacion("1:3:4")
        return ejecutar(lambda p: mezclas.calcular(tipo="hormigon", partes=partes, volumen=D(1), u_item="m3", p=p, piedra_pct=pct, **kw), mezclas.definiciones("hormigon"),
                        {"factor_volumen": D("1.54"), "densidad_cemento": D(1440)}, {"factor_volumen": "usuario", "densidad_cemento": "usuario"})

    def test_el_hormigon_se_reduce_y_aparece_la_piedra(self):
        sin, con = self.mezcla(None), self.mezcla(D(40))
        self.assertEqual(val(con, "cemento", "kg"), val(sin, "cemento", "kg") * D("0.6"))
        self.assertEqual(val(con, "piedra", "m3"), D("0.4"))
        self.assertEqual(val(con, "piedra", "m3"), D("0.4"))
        self.assertIn("40,0 % del volumen", dict((x["etiqueta"], x["valor"]) for x in con["resumen"])["Piedra desplazadora"])
        self.assertNotIn("piedra", [l["clave"] for l in sin["lineas"]])

    def test_el_minimo_de_cemento_se_compara_con_la_mezcla_no_con_el_ciclopeo(self):
        # 1,54/8 × 1.440 = 277,2 kg por m³ de mezcla, haya o no piedra
        self.assertEqual([a["codigo"] for a in self.mezcla(D(40), cemento_minimo_kg_m3=D(300))["avisos"]], ["bajo_minimo_pliego"])

    def test_porcentaje_invalido(self):
        for pct in (D(100), D(-1), D(150)):
            with self.assertRaises(ValueError):
                self.mezcla(pct)


class TestEncofrado(unittest.TestCase):
    def test_molde_por_m3(self):
        c = encofrado.contacto_por_m3
        self.assertEqual(c("columna", {"b": D("0.3"), "h": D("0.3")}).quantize(D("0.001")), D("13.333"))
        self.assertEqual(c("viga", {"b": D("0.2"), "h": D("0.4")}), D("12.5"))
        self.assertEqual(c("cimiento_aislado", {"a": D(1), "b": D(1)}), D(4))
        self.assertEqual(c("muro", {"e": D("0.2")}), D(10))
        self.assertEqual(c("losa", {"e": D("0.15")}).quantize(D("0.001")), D("6.667"))
        self.assertEqual(c("columna_circular", {"d": D("0.4")}), D(10))
        self.assertEqual(c("cimiento_corrido", {"b": D("0.4")}), D(5))
        with self.assertRaises(ValueError):
            c("columna", {"b": D("0.3")})
        with self.assertRaises(ValueError):
            c("puente", {})

    def correr(self, elemento="columna", material="madera", unidad="m3", dims=None, params=None, **kw):
        return ejecutar(lambda p: encofrado.calcular(elemento=elemento, material=material, unidad_item=unidad, dims=dims or {}, p=p, **kw), encofrado.definiciones(elemento, material), params, {k: "usuario" for k in (params or {})})

    def test_madera_por_m3_de_columna(self):
        r = self.correr(dims={"b": D("0.3"), "h": D("0.3")}, params={"madera_un_uso": D("0.083"), "usos": D(3), "puntilla": D("0.81")})
        self.assertEqual(val(r, "madera", "m3").quantize(D("0.0001")), D("0.3689"))        # 13,333 × 0,083 ÷ 3
        self.assertEqual(val(r, "madera", "pt").quantize(D("0.01")), D("156.33"))
        self.assertEqual(val(r, "puntilla", "kg"), D("10.8"))
        self.assertEqual(r["por_defecto"], [])

    def test_m2_y_usos_por_defecto_dan_rango(self):
        r = self.correr("losa", unidad="m2")
        self.assertEqual(val(r, "madera", "m3").quantize(D("0.00001")), D("0.02767"))      # 0,083 ÷ 3
        self.assertEqual(r["por_defecto"], ["madera_un_uso", "usos", "puntilla"])
        lo, hi = r["lineas"][0]["rango"]["m3"]
        self.assertEqual((D(lo).quantize(D("0.0001")), D(hi).quantize(D("0.0001"))), (D("0.0166"), D("0.0830")))   # 5 usos … 1 uso

    def test_tablero_y_desperdicio(self):
        r = self.correr(material="tablero", unidad="m2", params={"usos_tablero": D(15)}, desperdicio_pct=D(10))
        self.assertEqual(val(r, "tablero", "m2").quantize(D("0.0001")), D("0.0733"))       # 1,10 ÷ 15
        self.assertEqual([l["clave"] for l in r["lineas"]], ["tablero"])

    def test_errores(self):
        with self.assertRaises(ValueError):
            self.correr(unidad="m")
        with self.assertRaises(ValueError):
            self.correr(unidad="m3")                      # faltan las dimensiones
        with self.assertRaises(ValueError):
            encofrado.definiciones("columna", "plomo")


class TestTierras(unittest.TestCase):
    def carga(self, **kw):
        base = dict(capacidad_m3=D(1), ciclo_min=D("0.4"), unidad_item="m3")
        base.update(kw)
        params = {"eficiencia": D("0.83"), "transformacion": D(1), "llenado": D("0.9")}
        return ejecutar(lambda p: tierras.calcular_carga(p=p, **base), tierras.definiciones_carga("suelto", "media"), params, {k: "usuario" for k in params})

    def test_produccion_de_la_excavadora(self):
        r = self.carga()
        # R = 0,83 × 1 × 1 × 0,90 × 60 ÷ 0,4 = 112,05 m³/h → 0,0089245 hr/m³
        self.assertEqual(val(r, "equipo", "hr"), D("0.008925"))   # 1 ÷ 112,05 = 0,0089245…, guardado con 6 decimales
        self.assertEqual(val(r, "operador", "hr"), val(r, "equipo", "hr"))
        self.assertIn("112,05 m³/h", r["resumen"][0]["valor"])
        self.assertEqual([l["tipo"] for l in r["lineas"]], ["equipo", "mano_obra"])
        self.assertEqual([l["clave"] for l in self.carga(operador=False)["lineas"]], ["equipo"])

    def test_los_valores_por_defecto_vienen_de_las_tablas(self):
        d = {p.clave: (p.valor, p.minimo, p.maximo) for p in tierras.definiciones_carga("compacta", "facil")}
        self.assertEqual(d["eficiencia"], (D("0.83"), D("0.67"), D("0.83")))
        self.assertEqual(d["transformacion"][0], D("0.90"))
        self.assertEqual(d["llenado"], (D("1.05"), D("1.00"), D("1.10")))

    def transporte(self, **kw):
        base = dict(capacidad_m3=D(10), distancia_km=D(5), velocidad_kmh=D(30), carga_min=D(5), descarga_min=D(2), unidad_item="m3")
        base.update(kw)
        params = {"eficiencia": D("0.83"), "abundamiento": D(30)}
        return ejecutar(lambda p: tierras.calcular_transporte(p=p, **base), tierras.definiciones_transporte("tierra_comun"), params, {k: "usuario" for k in params})

    def test_volquete(self):
        r = self.transporte(produccion_carga_m3h=D(100))
        # ciclo = 5 + 2 + 2 × 5 ÷ 30 × 60 = 27 min; 60 ÷ 27 × 0,83 = 1,8444 viajes/h; 10 × 1,8444 ÷ 1,30 = 14,19 m³/h
        self.assertEqual(val(r, "equipo", "hr").quantize(D("0.0001")), D("0.0705"))
        res = {x["etiqueta"]: x["valor"] for x in r["resumen"]}
        self.assertEqual(res["Tiempo de ciclo"], "27,0 min")
        self.assertEqual(res["Producción de un volquete"], "14,19 m³ en banco por hora")
        self.assertEqual(res["Volquetes para no frenar al equipo de carga"], "8")

    def test_errores(self):
        with self.assertRaises(ValueError):
            self.carga(unidad_item="m2")
        with self.assertRaises(ValueError):
            self.transporte(velocidad_kmh=D(0))
        with self.assertRaises(ValueError):
            tierras.definiciones_transporte("marciano")

    def estados(self, de, a, enj=D(0), **kw):
        return ejecutar(lambda p: tierras.convertir_estado(de=de, a=a, abundamiento_pct=p["abundamiento"], enjutamiento_pct=enj, **kw), tierras.definiciones_transporte("tierra_comun")[1:],
                        {"abundamiento": D(30)}, {"abundamiento": "usuario"})

    def test_volumenes(self):
        self.assertEqual(val(self.estados("banco", "suelto"), "material", "m3"), D("1.3"))
        self.assertEqual(val(self.estados("compactado", "suelto", D(10)), "material", "m3").quantize(D("0.0001")), D("1.4444"))   # 1 ÷ 0,90 × 1,30
        self.assertEqual(val(self.estados("suelto", "banco"), "material", "m3").quantize(D("0.0001")), D("0.7692"))
        r = self.estados("banco", "banco")
        self.assertEqual(r["avisos"][0]["codigo"], "mismo_estado")
        self.assertTrue(any(x["etiqueta"].startswith("Viajes de volquete") for x in self.estados("banco", "suelto", capacidad_m3=D(10))["resumen"]))
        with self.assertRaises(ValueError):
            self.estados("aire", "suelto")


class TestPerfiles(unittest.TestCase):
    def test_pesos_nominales(self):
        w = perfiles.peso_unitario
        self.assertEqual(w("plancha", {"e": D(3)}), D("23.55"))
        self.assertEqual(w("redondo", {"d": D(12)}).quantize(D("0.001")), D("0.888"))
        self.assertEqual(w("cuadrado", {"a": D(20)}), D("3.14"))
        self.assertEqual(w("platina", {"b": D(50), "e": D(5)}), D("1.9625"))
        self.assertEqual(w("tubo_rectangular", {"a": D(50), "b": D(30), "e": D(2)}), D("2.3864"))
        self.assertEqual(w("tubo_redondo", {"D": D("48.3"), "e": D(3)}).quantize(D("0.01")), D("3.35"))
        self.assertEqual(w("angulo", {"a": D(50), "b": D(50), "e": D(5)}), D("3.72875"))
        self.assertEqual(w("catalogo", {"kg_m": D("9.4")}), D("9.4"))

    def test_errores(self):
        for tipo, dims in (("tubo_redondo", {"D": D(10), "e": D(5)}), ("tubo_rectangular", {"a": D(20), "b": D(30), "e": D(10)}), ("angulo", {"a": D(5), "b": D(5), "e": D(5)}),
                           ("plancha", {}), ("plancha", {"e": D(0)}), ("viga_doble_t", {})):
            with self.assertRaises(ValueError, msg=tipo):
                perfiles.peso_unitario(tipo, dims)

    def test_varias_piezas_y_desperdicio(self):
        r = ejecutar(lambda p: perfiles.calcular(componentes=[{"tipo": "tubo_rectangular", "dims": {"a": D(50), "b": D(30), "e": D(2)}, "cantidad": D(4), "descripcion": "Parante"},
                                                                {"tipo": "plancha", "dims": {"e": D(3)}, "cantidad": D("0.1")}], unidad_item="m", desperdicio_pct=D(5)), [])
        self.assertEqual(val(r, "perfil_0", "kg").quantize(D("0.0001")), D("10.0229"))   # 2,3864 × 4 × 1,05
        self.assertEqual(val(r, "perfil_1", "kg").quantize(D("0.0001")), D("2.4728"))    # 23,55 × 0,1 × 1,05
        self.assertEqual(r["resumen"][0]["valor"], "12,496 kg")
        with self.assertRaises(ValueError):
            perfiles.calcular(componentes=[], unidad_item="m")


class TestMadera(unittest.TestCase):
    def test_pies_tablares(self):
        l, res, _ = madera.calcular(ancho_cm=D(5), espesor_cm=D(10), ml_por_unidad=D(1))
        self.assertEqual(l[0].valores["m3"], D("0.005"))
        self.assertEqual(l[0].valores["pt"].quantize(D("0.0001")), D("2.1189"))      # 0,005 ÷ 0,002359737
        self.assertEqual(l[0].valores["m"], D(1))

    def test_por_piezas_y_desperdicio(self):
        l, _, _ = madera.calcular(ancho_cm=D(5), espesor_cm=D(10), piezas_por_unidad=D(2), largo_m=D(3), desperdicio_pct=D(10))
        self.assertEqual(l[0].valores["m3"], D("0.033"))       # 6 m × 0,05 × 0,10 × 1,10
        self.assertEqual(l[0].valores["m"], D("6.6"))
        with self.assertRaises(ValueError):
            madera.calcular(ancho_cm=D(5), espesor_cm=D(10))


class TestCapa(unittest.TestCase):
    def correr(self, tipo, params=None, doble=False, **kw):
        return ejecutar(lambda p: capa.calcular(tipo=tipo, unidad_item="m2", p=p, doble_encolado=doble, **kw), capa.definiciones(tipo, doble), params, {k: "usuario" for k in (params or {})})

    def test_adhesivo_por_llana(self):
        for llana, kg in ((6, "3"), (8, "4"), (10, "5"), (12, "6")):
            self.assertEqual(val(self.correr("adhesivo_llana", llana_mm=D(llana), params={"kg_por_mm_llana": D("0.5")}), "producto", "kg"), D(kg))
        r = self.correr("adhesivo_llana", doble=True, llana_mm=D(8), params={"kg_por_mm_llana": D("0.5"), "extra_doble_encolado": D(2)}, kg_saco=D(25))
        self.assertEqual(val(r, "producto", "kg"), D(6))
        self.assertEqual(val(r, "producto", "saco"), D("0.24"))

    def test_mortero_por_espesor_con_rango(self):
        r = self.correr("mortero_premezclado", espesor_mm=D(15))
        self.assertEqual(val(r, "producto", "kg"), D("33"))                              # 15 mm × 2,2
        lo, hi = r["lineas"][0]["rango"]["kg"]
        self.assertEqual((D(lo), D(hi)), (D(30), D(36)))
        self.assertEqual(r["por_defecto"], ["consumo_mm"])

    def test_otro_producto_y_errores(self):
        self.assertEqual(val(self.correr("otro", espesor_mm=D(10), consumo_propio=D("1.1"), params={"consumo_mm": D("1.1")}), "producto", "kg"), D(11))
        with self.assertRaises(ValueError):
            self.correr("otro", espesor_mm=D(10), params={"consumo_mm": D(0)})
        with self.assertRaises(ValueError):
            self.correr("adhesivo_llana")
        with self.assertRaises(ValueError):
            capa.definiciones("pegamento")
        with self.assertRaises(ValueError):
            capa.calcular(tipo="adhesivo_llana", unidad_item="m3", p={}, llana_mm=D(8))


class TestApiAmpliada(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(app)

    def setUp(self):
        from app.auth.pruebas import usuario_de_prueba
        usuario_de_prueba(app)  # sin esto solo pasaba si otra prueba dejaba la sesión puesta

    def test_opciones(self):
        o = self.c.get("/rendimientos/opciones-extra").json()
        self.assertEqual(len(o["encofrado"]["elementos"]), 9)
        self.assertEqual(len(o["tierras"]["suelos"]), 6)
        self.assertEqual(len(o["perfiles"]["tipos"]), 8)
        self.assertEqual([x["clave"] for x in o["capa"]], ["adhesivo_llana", "adhesivo_espesor", "mortero_premezclado", "otro"])

    def test_endpoints_felices(self):
        c = self.c
        casos = [
            ("encofrado", {"elemento": "columna", "unidad_item": "m3", "dims": {"b": 0.3, "h": 0.3}}, ["madera", "puntilla"]),
            ("tierras/equipo", {"capacidad_m3": 1, "ciclo_min": 0.4}, ["equipo", "operador"]),
            ("tierras/transporte", {"capacidad_m3": 10, "distancia_km": 5, "velocidad_kmh": 30, "carga_min": 5, "descarga_min": 2}, ["equipo", "operador"]),
            ("tierras/volumenes", {"de": "banco", "a": "suelto"}, ["material"]),
            ("perfiles", {"componentes": [{"tipo": "plancha", "dims": {"e": 3}, "cantidad": 1}]}, ["perfil_0"]),
            ("madera", {"ancho_cm": 5, "espesor_cm": 10, "ml_por_unidad": 1}, ["madera"]),
            ("capa", {"tipo": "adhesivo_llana", "llana_mm": 8}, ["producto"]),
            ("mezcla", {"dosificacion": "1:3:4", "unidad_item": "m3", "piedra_pct": 40}, ["cemento", "arena", "grava", "piedra"]),
        ]
        for ruta, cuerpo, claves in casos:
            r = c.post(f"/rendimientos/{ruta}", json=cuerpo)
            self.assertEqual(r.status_code, 200, (ruta, r.text))
            self.assertEqual([l["clave"] for l in r.json()["lineas"]], claves, ruta)

    def test_errores_422(self):
        c = self.c
        for ruta, cuerpo in (("encofrado", {"elemento": "columna", "unidad_item": "m3"}), ("encofrado", {"elemento": "puente"}), ("tierras/equipo", {"capacidad_m3": 1, "ciclo_min": 0.4, "material": "x"}),
                             ("tierras/transporte", {"capacidad_m3": 10, "distancia_km": 5, "velocidad_kmh": 30, "suelo": "x"}), ("tierras/volumenes", {"de": "aire", "a": "suelto"}),
                             ("perfiles", {"componentes": [{"tipo": "tubo_redondo", "dims": {"D": 10, "e": 5}, "cantidad": 1}]}), ("madera", {"ancho_cm": 5, "espesor_cm": 10}),
                             ("capa", {"tipo": "adhesivo_llana"}), ("capa", {"tipo": "otro", "espesor_mm": 5}), ("resistencia", {}), ("resistencia", {"fck_kgcm2": 50}),
                             ("mezcla", {"dosificacion": "1:3:4", "unidad_item": "m3", "piedra_pct": 100})):
            self.assertEqual(c.post(f"/rendimientos/{ruta}", json=cuerpo).status_code, 422, (ruta, cuerpo))

    def test_resistencia_endpoint(self):
        r = self.c.post("/rendimientos/resistencia", json={"fck_mpa": 21}).json()
        self.assertEqual((r["cemento_minimo"], r["cemento_maximo"]), ("341.3", "387.5"))   # 214,1 kg/cm²: entre los puntos de 200 y de 250
        self.assertEqual([c["dosificacion"] for c in r["candidatas"] if c["dentro"]], ["1:2:3"])


if __name__ == "__main__":
    unittest.main()
