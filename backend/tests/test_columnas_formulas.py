"""Columnas fórmula del presupuesto, a través de la API: cálculo, encadenado, errores visibles, ciclos, renombrado, copias y APU."""
import importlib.util
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.session import get_db
    from app.auth.pruebas import usuario_de_prueba
    from app.main import app
    from app.services import unidades
    from tests.test_ajuste import _armar
    from tests.test_columnas import Base_


class Formulas(Base_):
    """Mismo proyecto de las columnas propias: 3 ítems (2 + 1 en dos módulos), cantidad 2, precio 10 → total 20 cada uno."""

    def formula(self, titulo, texto, **config):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": "formula", "config": {"formula": texto, **config}})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["columnas"][-1]

    def calc(self, clave):
        """Resultado de la columna en cada ítem, en el orden de la pantalla."""
        return [i["calculados"].get(clave) for m in self.get()["modulos"] for i in m["items"]]


class TestCalculo(Formulas):
    def test_una_formula_con_las_columnas_fijas(self):
        c = self.formula("Reserva", "[Cantidad]*[Precio unitario]*10%")
        self.assertEqual((c["tipo"], c["config"]["formula"], c["config"]["formato"]), ("formula", "[Cantidad]*[Precio unitario]*10%", "numero"))
        self.assertEqual(self.calc(c["clave"]), ["2", "2", "2"])

    def test_el_igual_inicial_se_acepta_y_no_se_guarda(self):
        c = self.formula("Doble", "= [Total] * 2")
        self.assertEqual(c["config"]["formula"], "[Total] * 2")
        self.assertEqual(self.calc(c["clave"]), ["40", "40", "40"])

    def test_usa_las_columnas_propias_y_un_vacio_vale_cero(self):
        costo = self.columna("Costo real", "moneda")
        f = self.formula("Con IVA", "[Costo real]*1,13")
        self.assertEqual(self.calc(f["clave"]), ["0", "0", "0"])
        self.fijar(self.items[0], costo["clave"], "100")
        self.assertEqual(self.calc(f["clave"]), ["113", "0", "0"])

    def test_columnas_de_distinto_tipo(self):
        estado = self.columna("Estado", "lista", opciones=["Pendiente", "Comprado"])
        ok = self.columna("Revisado", "casilla")
        self.fijar(self.items[0], estado["clave"], "comprado")
        self.fijar(self.items[0], ok["clave"], True)
        comprado = self.formula("Comprado?", "SI([Estado]=\"Comprado\"; [Total]; 0)")
        marca = self.formula("Etiqueta", "[Estado]&\" / \"&SI([Revisado]; \"ok\"; \"falta\")")
        verdadero = self.formula("Lógica", "Y([Revisado]; [Total]>10)")
        self.assertEqual(self.calc(comprado["clave"]), ["20", "0", "0"])
        self.assertEqual(self.calc(marca["clave"]), [{"texto": "Comprado / ok"}, {"texto": " / falta"}, {"texto": " / falta"}])
        self.assertEqual(self.calc(verdadero["clave"]), [True, False, False])

    def test_incidencia_con_agregados_de_modulo_y_proyecto(self):
        inc = self.formula("Incidencia %", "[Total]/SUMA.PROYECTO([Total])*100", formato="porcentaje", decimales=1)
        self.assertEqual(self.calc(inc["clave"]), ["33.333333"] * 3)
        en_modulo = self.formula("En su módulo", "[Total]/SUMA.MODULO([Total])*100")
        self.assertEqual(self.calc(en_modulo["clave"]), ["50", "50", "100"])   # M1 tiene 2 ítems de 20; M2 tiene 1
        mayor = self.formula("Mayor", "MAX.PROYECTO([Total])-MIN.MODULO([Total])")
        self.assertEqual(self.calc(mayor["clave"]), ["0", "0", "0"])

    def test_un_agregado_de_una_columna_calculada(self):
        self.formula("Doble", "[Total]*2")
        parte = self.formula("Parte", "[Doble]/SUMA.PROYECTO([Doble])")
        self.assertEqual(self.calc(parte["clave"]), ["0.333333"] * 3)

    def test_formulas_encadenadas_en_cualquier_orden_de_pantalla(self):
        self.formula("A", "[Total]+1")
        self.formula("B", "[A]*2")
        c = self.formula("C", "[B]+[A]")
        self.c.post(f"/proyectos/columnas/{c['id']}/mover", json={"direccion": "izquierda"})
        self.c.post(f"/proyectos/columnas/{c['id']}/mover", json={"direccion": "izquierda"})   # C queda delante de A y B
        self.assertEqual([x["titulo"] for x in self.get()["columnas"]], ["C", "A", "B"])
        self.assertEqual(self.calc(c["clave"]), ["63"] * 3)                                    # (21*2) + 21: se calculó A y B primero

    def test_una_columna_oculta_sigue_calculando(self):
        a = self.formula("A", "[Total]+1")
        b = self.formula("B", "[A]*2")
        self.c.patch(f"/proyectos/columnas/{a['id']}", json={"config": {"visible": False}})
        self.assertEqual(self.calc(b["clave"]), ["42"] * 3)

    def test_los_numeros_no_pierden_exactitud(self):
        c = self.formula("Exacto", "0,1+0,2")
        self.assertEqual(self.calc(c["clave"]), ["0.3"] * 3)

    def test_no_cambia_ningun_precio_ni_total(self):
        antes = self.get()
        self.formula("Reserva", "[Total]*1000")
        despues = self.get()
        self.assertEqual(despues["total"], antes["total"])
        for ma, md in zip(antes["modulos"], despues["modulos"]):
            self.assertEqual((ma["total"], [i["total"] for i in ma["items"]]), (md["total"], [i["total"] for i in md["items"]]))


class TestErrores(Formulas):
    def test_un_error_de_calculo_se_ve_en_la_celda_no_se_inventa_un_numero(self):
        costo = self.columna("Costo real", "moneda")
        f = self.formula("Unitario", "[Total]/[Costo real]")
        self.fijar(self.items[0], costo["clave"], "4")
        r = self.calc(f["clave"])
        self.assertEqual(r[0], "5")
        self.assertEqual(r[1]["error"], "#DIV/0!")
        self.assertIn("cero", r[1]["mensaje"])

    def test_si_error_lo_resuelve(self):
        self.columna("Costo real", "moneda")
        f = self.formula("Unitario", "SI.ERROR([Total]/[Costo real]; 0)")
        self.assertEqual(self.calc(f["clave"]), ["0", "0", "0"])

    def test_el_total_de_una_columna_con_errores_es_un_error(self):
        costo = self.columna("Costo real", "moneda")
        f = self.formula("Unitario", "[Total]/[Costo real]", total="suma")
        self.fijar(self.items[0], costo["clave"], "4")
        t = self.get()["totales_extras"][f["clave"]]
        self.assertEqual(t["error"], "#DIV/0!")
        self.assertIn("2 celdas", t["mensaje"])   # no se suma «lo que sí salió» en silencio
        self.fijar(self.items[1], costo["clave"], "2")
        self.fijar(self.items[2], costo["clave"], "5")
        self.assertEqual(self.get()["totales_extras"][f["clave"]], "19.00")   # 5 + 10 + 4

    def test_una_columna_que_dejo_de_existir_da_nombre_invalido(self):
        # Se fuerza el caso (la API no deja borrar una columna usada): se renombra por debajo para simular datos viejos
        a = self.columna("Costo real", "moneda")
        f = self.formula("X", "[Costo real]+1")
        with self.S() as db:
            from app.db.models import ColumnaProyecto
            db.get(ColumnaProyecto, a["id"]).titulo = "Otro nombre"
            db.commit()
        r = self.calc(f["clave"])
        self.assertEqual(r[0]["error"], "#NOMBRE?")

    def test_totales_de_suma_y_promedio_de_una_formula(self):
        s = self.formula("S", "[Total]/4", total="suma", decimales=1)
        p = self.formula("P", "[Total]/3", total="promedio", decimales=2)
        t = self.get()["totales_extras"]
        self.assertEqual((t[s["clave"]], t[p["clave"]]), ("15.0", "6.67"))
        m1 = self.get()["modulos"][0]["totales_extras"]
        self.assertEqual((m1[s["clave"]], m1[p["clave"]]), ("10.0", "6.67"))


class TestValidacion(Formulas):
    def crear(self, titulo, texto, tipo="formula", **extra):
        return self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": tipo, "config": {"formula": texto, **extra}})

    def test_formula_vacia_o_mal_escrita(self):
        for malo in ("", "   ", "=", "2 +", "(1+2", "SUMA(1;", "NOEXISTE(1)", "[Total", "1 2", "SUMA.PROYECTO(1+2)", "ABS()"):
            r = self.crear("X", malo)
            self.assertEqual(r.status_code, 422, malo)
        self.assertEqual(self.get()["columnas"], [])

    def test_el_mensaje_dice_que_esta_mal(self):
        self.assertIn("No existe la función", self.crear("X", "SUMAR(1;2)").json()["detail"])
        self.assertIn("paréntesis", self.crear("X", "(1+2").json()["detail"])

    def test_columna_inexistente_y_lista_de_las_que_si_hay(self):
        self.columna("Costo real", "moneda")
        d = self.crear("X", "[Nada]*2").json()["detail"]
        self.assertIn("«Nada» no existe", d)
        self.assertIn("[Costo real]", d)
        self.assertIn("[Cantidad]", d)

    def test_no_puede_citarse_a_si_misma(self):
        self.assertEqual(self.crear("Loop", "[Loop]+1").status_code, 422)
        self.assertIn("a sí misma", self.crear("Loop", "[LOOP]+1").json()["detail"])

    def test_ciclos(self):
        a = self.formula("A", "[Total]")
        self.formula("B", "[A]+1")
        r = self.c.patch(f"/proyectos/columnas/{a['id']}", json={"config": {"formula": "[B]*2"}})
        self.assertEqual(r.status_code, 422)
        self.assertIn("ciclo", r.json()["detail"])
        self.formula("C", "[B]+1")
        r = self.c.patch(f"/proyectos/columnas/{a['id']}", json={"config": {"formula": "[C]*2"}})
        self.assertEqual(r.status_code, 422)                         # ciclo indirecto: A → C → B → A
        self.assertEqual(self.get()["columnas"][0]["config"]["formula"], "[Total]")   # no se guardó

    def test_opciones_invalidas(self):
        for cfg in ({"formato": "texto"}, {"decimales": 9}, {"total": "mediana"}):
            self.assertEqual(self.crear("X", "[Total]", **cfg).status_code, 422, cfg)

    def test_nombres_reservados_para_las_variables(self):
        for nombre in ("Materiales", "Mano de obra", "equipo", "Costo directo", "DESCRIPCION", "Unidad", "Cantidad"):
            self.assertEqual(self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": nombre, "tipo": "texto"}).status_code, 422, nombre)

    def test_largo_maximo(self):
        self.assertEqual(self.crear("X", "1+" * 300 + "1").status_code, 422)


class TestEditarYBorrar(Formulas):
    def test_cambiar_la_formula_recalcula_lo_que_depende_de_ella(self):
        a = self.formula("A", "[Total]+1")
        b = self.formula("B", "[A]*2")
        self.assertEqual(self.calc(b["clave"]), ["42"] * 3)
        r = self.c.patch(f"/proyectos/columnas/{a['id']}", json={"config": {"formula": "[Total]+5"}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.calc(b["clave"]), ["50"] * 3)

    def test_renombrar_reescribe_las_formulas_que_la_citan(self):
        costo = self.columna("Costo real", "moneda")
        a = self.formula("A", "[Costo real]*2+SUMA.MODULO([costo REAL])&\"[Costo real]\"")
        r = self.c.patch(f"/proyectos/columnas/{costo['id']}", json={"titulo": "Costo final"})
        self.assertEqual(r.status_code, 200, r.text)
        formula = next(c for c in r.json()["columnas"] if c["clave"] == a["clave"])["config"]["formula"]
        self.assertEqual(formula, "[Costo final]*2+SUMA.MODULO([Costo final])&\"[Costo real]\"")   # el texto entre comillas no se toca
        self.fijar(self.items[0], costo["clave"], "5")
        self.assertEqual(self.calc(a["clave"])[0], {"texto": "15[Costo real]"})   # 5×2 + 5, y la fórmula sigue funcionando con el nombre nuevo

    def test_no_se_borra_una_columna_que_usa_otra_formula(self):
        costo = self.columna("Costo real", "moneda")
        f = self.formula("Con IVA", "[Costo real]*1,13")
        r = self.c.delete(f"/proyectos/columnas/{costo['id']}")
        self.assertEqual(r.status_code, 422)
        self.assertIn("«Con IVA»", r.json()["detail"])
        self.assertEqual(len(self.get()["columnas"]), 2)
        self.assertEqual(self.c.delete(f"/proyectos/columnas/{f['id']}").status_code, 200)   # primero la que usa…
        self.assertEqual(self.c.delete(f"/proyectos/columnas/{costo['id']}").status_code, 200)  # …y luego la usada

    def test_no_se_escribe_en_una_columna_calculada(self):
        f = self.formula("Doble", "[Total]*2")
        r = self.fijar(self.items[0], f["clave"], "5")
        self.assertEqual(r.status_code, 422)
        self.assertIn("calculada", r.json()["detail"])
        r = self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": [{"item_id": self.items[0], "clave": f["clave"], "valor": "5"}]})
        self.assertEqual(r.status_code, 422)

    def test_tipos(self):
        t = self.columna("Dato", "texto")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{t['id']}", json={"tipo": "formula", "config": {"formula": "[Total]"}}).status_code, 200)  # vacía: se puede
        self.assertEqual(self.fijar(self.items[0], t["clave"], "x").status_code, 422)
        u = self.columna("Otro", "texto")
        self.fijar(self.items[0], u["clave"], "x")
        r = self.c.patch(f"/proyectos/columnas/{u['id']}", json={"tipo": "formula", "config": {"formula": "[Total]"}})
        self.assertEqual(r.status_code, 422)                         # con valores: no se convierte en silencio
        f = self.formula("F", "[Total]")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{f['id']}", json={"tipo": "texto"}).status_code, 200)

    def test_duplicar_copia_las_formulas(self):
        costo = self.columna("Costo real", "moneda")
        self.formula("Con IVA", "[Costo real]*1,13", total="suma")
        self.fijar(self.items[0], costo["clave"], "100")
        copia = self.c.post(f"/proyectos/{self.pid}/duplicar", json={"nombre": "Copia"}).json()
        cf = next(c for c in copia["columnas"] if c["titulo"] == "Con IVA")
        self.assertEqual(cf["config"]["formula"], "[Costo real]*1,13")
        self.assertEqual(copia["modulos"][0]["items"][0]["calculados"][cf["clave"]], "113")
        self.assertEqual(copia["totales_extras"][cf["clave"]], "113.00")


class TestProbar(Formulas):
    def probar(self, texto, **extra):
        r = self.c.post(f"/proyectos/{self.pid}/columnas/probar", json={"formula": texto, **extra})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_muestra_el_resultado_en_los_primeros_items_sin_guardar(self):
        r = self.probar("[Total]*2")
        self.assertTrue(r["ok"])
        self.assertEqual([m["valor"] for m in r["muestras"]], ["40", "40", "40"])
        self.assertEqual(r["muestras"][0]["numero"], 1)
        self.assertEqual(self.get()["columnas"], [])               # no se guardó nada

    def test_un_error_de_escritura_no_es_un_error_http(self):
        r = self.probar("  = [Total] * (2")
        self.assertFalse(r["ok"])
        self.assertIn("paréntesis", r["error"])
        self.assertEqual(r["posicion"], len("  = [Total] * (2"))   # dónde (al final, falta cerrar), contado en lo que se escribió, con el «=» y los espacios

    def test_columna_inexistente_y_ciclo(self):
        self.assertIn("no existe", self.probar("[Nada]")["error"])
        a = self.formula("A", "[Total]")
        self.formula("B", "[A]+1")
        r = self.probar("[B]*2", columna_id=a["id"])               # editar A para que use B
        self.assertFalse(r["ok"])
        self.assertIn("ciclo", r["error"])
        self.assertTrue(self.probar("[Total]*3", columna_id=a["id"])["ok"])

    def test_editar_la_misma_columna_no_se_considera_citarse_a_si_misma(self):
        a = self.formula("A", "[Total]")
        self.assertTrue(self.probar("[Total]+1", columna_id=a["id"])["ok"])
        self.assertFalse(self.probar("[A]+1", columna_id=a["id"])["ok"])
        self.assertFalse(self.probar("[Nueva]+1", titulo="Nueva")["ok"])

    def test_los_errores_de_celda_si_se_muestran(self):
        r = self.probar("1/0")
        self.assertTrue(r["ok"])
        self.assertEqual(r["muestras"][0]["valor"]["error"], "#DIV/0!")

    def test_ayuda(self):
        r = self.c.get("/proyectos/formulas/ayuda").json()
        self.assertGreaterEqual(len(r["funciones"]), 30)
        self.assertEqual([v["nombre"] for v in r["variables"]][:3], ["Cantidad", "Precio unitario", "Total"])
        suma = next(f for f in r["funciones"] if f["nombre"] == "SUMA")
        self.assertTrue(suma["ejemplo"] and suma["ayuda"])


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestConApu(unittest.TestCase):
    """Proyecto con APU reales (test_ajuste): Materiales, Mano de obra, Equipo y Costo directo por unidad."""

    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        with self.S() as db:
            unidades.sembrar(db)
            self.pid = _armar(db).id

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def formula(self, titulo, texto):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": "formula", "config": {"formula": texto}})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["columnas"][-1]["clave"]

    def calc(self, clave):
        p = self.c.get(f"/proyectos/{self.pid}").json()
        return {i["descripcion"]: i["calculados"][clave] for m in p["modulos"] for i in m["items"]}

    def test_costos_por_tipo_y_costo_directo(self):
        # Muro: 8×1,5 + 40×0,8 = 44 de material · 1,2×12,5 = 15 de mano de obra · 0,1×30 = 3 de equipo → 62
        mat, mo, eq, cd = (self.formula(f"Col {n}", f"[{n}]") for n in ("Materiales", "Mano de obra", "Equipo", "Costo directo"))
        self.assertEqual(self.calc(mat)["Muro"], "44")
        self.assertEqual(self.calc(mo)["Muro"], "15")
        self.assertEqual(self.calc(eq)["Muro"], "3")
        self.assertEqual(self.calc(cd)["Muro"], "62")
        self.assertEqual(self.calc(mat)["Piso"], "15")            # 10 × 1,5
        self.assertEqual(self.calc(mo)["Piso"], "11.25")          # 0,9 × 12,5
        self.assertEqual(self.calc(eq)["Piso"], "0")              # sin equipo: cero, no vacío (el APU está completo)
        self.assertEqual(self.calc(cd)["Pintura"], "11.9")        # 0,3×25 + 0,4×11

    def test_un_item_sin_apu_no_tiene_costo_directo(self):
        cd = self.formula("CD", "[Costo directo]")
        self.assertIsNone(self.calc(cd)["Global"])                # precio directo de 1000, sin APU: vacío, no 0

    def test_suma_de_los_tres_es_el_costo_directo(self):
        dif = self.formula("Diferencia", "[Materiales]+[Mano de obra]+[Equipo]-[Costo directo]")
        self.assertEqual(set(self.calc(dif).values()) - {"0"}, set())

    def test_incidencia_de_la_mano_de_obra(self):
        # participación de la mano de obra en el costo directo, por ítem
        p = self.formula("MO %", "SI.ERROR([Mano de obra]/[Costo directo]*100; 0)")
        r = self.calc(p)
        self.assertEqual(r["Muro"], "24.193548")
        self.assertEqual(r["Global"], "0")

    def test_total_del_item_y_precio_unitario(self):
        from decimal import Decimal
        t = self.formula("T", "[Cantidad]*[Precio unitario]-[Total]")
        self.assertTrue(all(abs(Decimal(v)) < Decimal("0.01") for v in self.calc(t).values()))   # [Total] es el que muestra la app (a 2 decimales)

    def test_texto_del_item(self):
        t = self.formula("Etiqueta", "MAYUSCULA([Descripción])&\" (\"&[Unidad]&\")\"")
        self.assertEqual(self.calc(t)["Muro"], {"texto": "MURO (m2)"})


if __name__ == "__main__":
    unittest.main()
