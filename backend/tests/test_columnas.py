"""Columnas propias del presupuesto: crear, validar valores por tipo, totales, editar, pegar desde Excel, duplicar y exportar (API con base en memoria)."""
import importlib.util
import io
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "openpyxl"))
if HAY:
    from decimal import Decimal

    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.models import ColumnaProyecto
    from app.db.session import get_db
    from app.importers.b1_parser import ItemB1, ModuloB1, ResultadoB1
    from app.auth.pruebas import usuario_de_prueba
    from app.main import app
    from app.services import proyectos as srv
    from app.services import unidades


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        with self.S() as db:
            unidades.sembrar(db)

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)
        self.c = TestClient(app)
        # Un proyecto con dos módulos y tres ítems propios (cantidad 2, precio 10 → total 20 cada uno).
        self.p = self.c.post("/proyectos", json={"nombre": "Casa"}).json()
        self.pid = self.p["id"]
        self.m1 = self.c.post(f"/proyectos/{self.pid}/modulos", json={"nombre": "Obra gruesa"}).json()["modulos"][-1]["id"]
        self.m2 = self.c.post(f"/proyectos/{self.pid}/modulos", json={"nombre": "Acabados"}).json()["modulos"][-1]["id"]
        for mid, desc in ((self.m1, "Excavación"), (self.m1, "Zapatas"), (self.m2, "Pintura")):
            it = self.c.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": desc, "unidad": "m2", "cantidad": "2"}).json()
        self.items = [i["id"] for m in self.get()["modulos"] for i in m["items"]]
        for iid in self.items:
            self.assertEqual(self.c.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "10"}).status_code, 200)

    def tearDown(self):
        app.dependency_overrides.clear()

    # ---- ayudas
    def get(self):
        return self.c.get(f"/proyectos/{self.pid}").json()

    def columna(self, titulo, tipo, **config):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": tipo, "config": config or None})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["columnas"][-1]

    def fijar(self, item_id, clave, valor):
        return self.c.patch(f"/proyectos/items/{item_id}/extras", json={"valores": {clave: valor}})

    def extras(self, item_id):
        p = self.get()
        return next(i["extras"] for m in p["modulos"] for i in m["items"] if i["id"] == item_id)


class TestCrearColumnas(Base_):
    def test_un_proyecto_nuevo_no_tiene_columnas(self):
        self.assertEqual(self.get()["columnas"], [])
        self.assertEqual(self.get()["totales_extras"], {})

    def test_crea_columnas_con_valores_por_defecto_segun_el_tipo(self):
        t = self.columna("Observaciones", "texto_largo")
        self.assertEqual((t["titulo"], t["tipo"], t["en_uso"]), ("Observaciones", "texto_largo", 0))
        self.assertTrue(t["clave"].startswith("c_"))
        self.assertEqual((t["config"]["visible"], t["config"]["ancho"]), (True, 260))
        n = self.columna("Costo real", "moneda")
        self.assertEqual((n["config"]["decimales"], n["config"]["total"]), (2, "suma"))
        self.assertEqual(self.columna("Avance", "porcentaje")["config"]["total"], "ninguno")

    def test_las_columnas_conservan_el_orden_de_creacion(self):
        for t in ("Uno", "Dos", "Tres"):
            self.columna(t, "texto")
        self.assertEqual([c["titulo"] for c in self.get()["columnas"]], ["Uno", "Dos", "Tres"])

    def test_nombre_obligatorio_unico_y_sin_corchetes(self):
        self.columna("Proveedor", "texto")
        malos = ["   ", "proveedor", "PROVEEDOR ", "Cantidad", "precio unitario", "Total", "[Costo]", "Costo]"]
        for titulo in malos:
            r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": titulo, "tipo": "texto"})
            self.assertEqual(r.status_code, 422, titulo)
        self.assertEqual(len(self.get()["columnas"]), 1)

    def test_tipo_desconocido(self):
        self.assertEqual(self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "X", "tipo": "grafico"}).status_code, 422)

    def test_una_lista_necesita_opciones(self):
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "Estado", "tipo": "lista"})
        self.assertEqual(r.status_code, 422)
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "Estado", "tipo": "lista", "config": {"opciones": ["  ", ""]}})
        self.assertEqual(r.status_code, 422)
        c = self.columna("Estado", "lista", opciones=["Pendiente", " En obra ", "pendiente", "Listo"])
        self.assertEqual(c["config"]["opciones"], ["Pendiente", "En obra", "Listo"])  # sin repetidos (ignora mayúsculas) y sin espacios de más

    def test_config_invalida(self):
        for cfg in ({"decimales": 9}, {"decimales": -1}, {"decimales": "2"}, {"total": "maximo"}, {"ancho": 10}, {"ancho": 900}, {"visible": "si"}):
            r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "N", "tipo": "numero", "config": cfg})
            self.assertEqual(r.status_code, 422, cfg)

    def test_limite_de_columnas(self):
        for i in range(30):
            self.columna(f"C{i}", "texto")
        r = self.c.post(f"/proyectos/{self.pid}/columnas", json={"titulo": "Una más", "tipo": "texto"})
        self.assertEqual(r.status_code, 422)

    def test_proyecto_inexistente(self):
        self.assertEqual(self.c.post("/proyectos/999/columnas", json={"titulo": "X", "tipo": "texto"}).status_code, 404)


class TestValores(Base_):
    def test_texto_se_limpia_y_vacio_borra(self):
        c = self.columna("Proveedor", "texto")
        self.assertEqual(self.fijar(self.items[0], c["clave"], "  Ferretería   El   Sol ").status_code, 200)
        self.assertEqual(self.extras(self.items[0]), {c["clave"]: "Ferretería El Sol"})
        self.assertEqual(self.get()["columnas"][0]["en_uso"], 1)
        self.fijar(self.items[0], c["clave"], "   ")
        self.assertEqual(self.extras(self.items[0]), {})
        self.assertEqual(self.get()["columnas"][0]["en_uso"], 0)
        self.fijar(self.items[0], c["clave"], "algo")
        self.fijar(self.items[0], c["clave"], None)
        self.assertEqual(self.extras(self.items[0]), {})

    def test_texto_largo_conserva_saltos_de_linea_y_tiene_limite(self):
        c = self.columna("Notas", "texto_largo")
        self.fijar(self.items[0], c["clave"], "línea 1\r\nlínea 2")
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "línea 1\nlínea 2")
        self.assertEqual(self.fijar(self.items[0], c["clave"], "x" * 3001).status_code, 422)
        t = self.columna("Corto", "texto")
        self.assertEqual(self.fijar(self.items[0], t["clave"], "x" * 301).status_code, 422)

    def test_numeros_con_formato_boliviano(self):
        c = self.columna("Costo", "moneda")
        casos = {"12": "12", "12,5": "12.5", "1.250,50": "1250.5", "1,250.50": "1250.5", "Bs 3,25": "3.25", "-3,5": "-3.5",
                 "(12)": "-12", "−7": "-7", "0,0000001": "0", "5%": "5", "10.000": "10000", "0": "0"}
        for texto, esperado in casos.items():
            self.assertEqual(self.fijar(self.items[0], c["clave"], texto).status_code, 200, texto)
            self.assertEqual(self.extras(self.items[0]).get(c["clave"]), esperado, texto)
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "0")  # el último caso: un cero es un valor, no vacío

    def test_numero_acepta_numeros_json(self):
        c = self.columna("Cant aux", "numero")
        self.fijar(self.items[0], c["clave"], 12.5)
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "12.5")
        self.fijar(self.items[0], c["clave"], 3)
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "3")

    def test_numero_invalido_no_guarda_nada(self):
        c = self.columna("Costo", "moneda")
        self.fijar(self.items[0], c["clave"], "5")
        for malo in ("abc", "12abc", "1e5", "NaN", "inf", "1,2,3,4x", "10000000000000000", True):
            r = self.fijar(self.items[0], c["clave"], malo)
            self.assertEqual(r.status_code, 422, malo)
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "5")  # el valor anterior sigue ahí

    def test_fechas(self):
        c = self.columna("Cotizado el", "fecha")
        for texto, esperado in {"15/03/2026": "2026-03-15", "2026-3-5": "2026-03-05", "1-2-26": "2026-02-01", "5.12.2026": "2026-12-05"}.items():
            self.fijar(self.items[0], c["clave"], texto)
            self.assertEqual(self.extras(self.items[0])[c["clave"]], esperado, texto)
        for malo in ("31/02/2026", "ayer", "2026/03/15", "13/13/2026", "0202-12-03", "03/12/0202", "1/1/1850", "1/1/2300"):
            self.assertEqual(self.fijar(self.items[0], c["clave"], malo).status_code, 422, malo)
        self.assertIn("no parece correcto", self.fijar(self.items[0], c["clave"], "0202-12-03").json()["detail"])

    def test_casilla(self):
        c = self.columna("Revisado", "casilla")
        for si in (True, "sí", "SI", "x", "1", "true"):
            self.fijar(self.items[0], c["clave"], si)
            self.assertIs(self.extras(self.items[0])[c["clave"]], True, si)
        for no in (False, "no", "0", ""):
            self.fijar(self.items[0], c["clave"], True)
            self.fijar(self.items[0], c["clave"], no)
            self.assertEqual(self.extras(self.items[0]), {}, no)  # sin marcar = sin valor
        self.assertEqual(self.fijar(self.items[0], c["clave"], "quizás").status_code, 422)

    def test_lista_acepta_solo_sus_opciones_sin_importar_mayusculas(self):
        c = self.columna("Estado", "lista", opciones=["Pendiente", "En obra"])
        self.fijar(self.items[0], c["clave"], "  en   OBRA ")
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "En obra")
        self.assertEqual(self.fijar(self.items[0], c["clave"], "Terminado").status_code, 422)

    def test_varios_valores_a_la_vez_es_todo_o_nada(self):
        a, b = self.columna("A", "texto"), self.columna("B", "numero")
        r = self.c.patch(f"/proyectos/items/{self.items[0]}/extras", json={"valores": {a["clave"]: "hola", b["clave"]: "xyz"}})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.extras(self.items[0]), {})
        r = self.c.patch(f"/proyectos/items/{self.items[0]}/extras", json={"valores": {a["clave"]: "hola", b["clave"]: "2"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.extras(self.items[0]), {a["clave"]: "hola", b["clave"]: "2"})

    def test_columna_o_item_inexistente(self):
        self.assertEqual(self.fijar(self.items[0], "c_nada", "x").status_code, 404)
        self.assertEqual(self.fijar(99999, "c_nada", "x").status_code, 404)

    def test_los_items_del_b1_aceptan_columnas_propias_sin_alterar_sus_campos(self):
        it = ItemB1(numero=1, descripcion="RETIRO", descripcion_original="RETIRO", unidad="m²", unidad_normalizada="m2",
                    cantidad=Decimal("2"), cantidad_texto="2", orden=1, pagina=1, modulo_codigo="M01")
        with self.S() as db:
            pid = srv.crear_desde_b1(db, ResultadoB1(modulos=[ModuloB1("M01", "PRELIMINARES", 1, [it])], alertas=[], estrategia="t"), "B1", None).id
        col = self.c.post(f"/proyectos/{pid}/columnas", json={"titulo": "Observación", "tipo": "texto"}).json()["columnas"][0]
        item = self.c.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]
        self.assertTrue(item["bloqueado"])
        r = self.c.patch(f"/proyectos/items/{item['id']}/extras", json={"valores": {col["clave"]: "revisar con el cliente"}})
        self.assertEqual(r.status_code, 200, r.text)
        despues = r.json()["modulos"][0]["items"][0]
        self.assertEqual(despues["extras"], {col["clave"]: "revisar con el cliente"})
        for campo in ("descripcion", "unidad", "cantidad", "cantidad_texto", "numero", "precio_unitario", "total", "bloqueado"):
            self.assertEqual(despues[campo], item[campo], campo)


class TestTotales(Base_):
    def test_suma_y_promedio_por_modulo_y_proyecto(self):
        costo = self.columna("Costo real", "moneda")
        avance = self.columna("Avance", "porcentaje", total="promedio", decimales=1)
        for iid, v in zip(self.items, ("10,50", "20", "5")):
            self.fijar(iid, costo["clave"], v)
        self.fijar(self.items[0], avance["clave"], "50")
        self.fijar(self.items[1], avance["clave"], "75")
        p = self.get()
        m1, m2 = p["modulos"]
        self.assertEqual(m1["totales_extras"], {costo["clave"]: "30.50", avance["clave"]: "62.5"})
        self.assertEqual(m2["totales_extras"], {costo["clave"]: "5.00", avance["clave"]: None})  # sin datos = sin promedio
        self.assertEqual(p["totales_extras"], {costo["clave"]: "35.50", avance["clave"]: "62.5"})

    def test_solo_las_numericas_con_total_aparecen(self):
        self.columna("Nota", "texto")
        self.columna("Sin total", "numero", total="ninguno")
        self.assertEqual(self.get()["totales_extras"], {})

    def test_los_decimales_redondean_el_total_pero_no_el_valor(self):
        c = self.columna("Costo", "numero", decimales=1)
        self.fijar(self.items[0], c["clave"], "1,25")
        self.fijar(self.items[1], c["clave"], "1,25")
        p = self.get()
        self.assertEqual(p["totales_extras"][c["clave"]], "2.5")
        self.assertEqual(self.extras(self.items[0])[c["clave"]], "1.25")

    def test_las_columnas_propias_nunca_cambian_los_precios_ni_los_totales(self):
        antes = self.get()
        costo = self.columna("Costo real", "moneda")
        for iid in self.items:
            self.fijar(iid, costo["clave"], "999999")
        despues = self.get()
        self.assertEqual(despues["total"], antes["total"])
        for ma, md in zip(antes["modulos"], despues["modulos"]):
            self.assertEqual(ma["total"], md["total"])
            for ia, idd in zip(ma["items"], md["items"]):
                self.assertEqual((ia["precio_unitario"], ia["total"]), (idd["precio_unitario"], idd["total"]))


class TestEditarMoverBorrar(Base_):
    def test_renombrar_conserva_los_valores(self):
        c = self.columna("Proveedor", "texto")
        self.fijar(self.items[0], c["clave"], "Sol")
        r = self.c.patch(f"/proyectos/columnas/{c['id']}", json={"titulo": "Proveedor principal"})
        self.assertEqual(r.status_code, 200, r.text)
        nueva = r.json()["columnas"][0]
        self.assertEqual((nueva["titulo"], nueva["clave"]), ("Proveedor principal", c["clave"]))
        self.assertEqual(self.extras(self.items[0]), {c["clave"]: "Sol"})

    def test_renombrar_no_puede_repetir_otra_columna_pero_si_la_propia(self):
        a, b = self.columna("A", "texto"), self.columna("B", "texto")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{b['id']}", json={"titulo": "a"}).status_code, 422)
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{b['id']}", json={"titulo": "b"}).status_code, 200)

    def test_cambio_de_config_parcial_conserva_el_resto(self):
        c = self.columna("Costo", "moneda", decimales=3, total="promedio")
        r = self.c.patch(f"/proyectos/columnas/{c['id']}", json={"config": {"visible": False}})
        cfg = r.json()["columnas"][0]["config"]
        self.assertEqual((cfg["visible"], cfg["decimales"], cfg["total"]), (False, 3, "promedio"))

    def test_cambios_de_tipo_dentro_del_mismo_grupo(self):
        t = self.columna("Obs", "texto")
        self.fijar(self.items[0], t["clave"], "abc")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{t['id']}", json={"tipo": "texto_largo"}).status_code, 200)
        self.assertEqual(self.extras(self.items[0])[t["clave"]], "abc")
        n = self.columna("Costo", "moneda")
        self.fijar(self.items[0], n["clave"], "7,5")
        r = self.c.patch(f"/proyectos/columnas/{n['id']}", json={"tipo": "porcentaje"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.extras(self.items[0])[n["clave"]], "7.5")

    def test_texto_largo_a_texto_no_se_puede_si_algun_valor_no_cabe(self):
        t = self.columna("Obs", "texto_largo")
        self.fijar(self.items[0], t["clave"], "x" * 500)
        r = self.c.patch(f"/proyectos/columnas/{t['id']}", json={"tipo": "texto"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.get()["columnas"][0]["tipo"], "texto_largo")

    def test_cambiar_a_otro_grupo_solo_si_esta_vacia(self):
        c = self.columna("Dato", "texto")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{c['id']}", json={"tipo": "fecha"}).status_code, 200)  # vacía: se puede
        self.fijar(self.items[0], c["clave"], "15/03/2026")
        r = self.c.patch(f"/proyectos/columnas/{c['id']}", json={"tipo": "numero"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("1 valor", r.json()["detail"])

    def test_no_se_puede_quitar_una_opcion_en_uso(self):
        c = self.columna("Estado", "lista", opciones=["A", "B"])
        self.fijar(self.items[0], c["clave"], "A")
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{c['id']}", json={"config": {"opciones": ["B", "C"]}}).status_code, 422)
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{c['id']}", json={"config": {"opciones": ["A", "C"]}}).status_code, 200)

    def test_mover_izquierda_y_derecha(self):
        a, b, c3 = (self.columna(t, "texto") for t in ("A", "B", "C"))
        orden = lambda r: [c["titulo"] for c in r.json()["columnas"]]  # noqa: E731
        self.assertEqual(orden(self.c.post(f"/proyectos/columnas/{c3['id']}/mover", json={"direccion": "izquierda"})), ["A", "C", "B"])
        self.assertEqual(orden(self.c.post(f"/proyectos/columnas/{a['id']}/mover", json={"direccion": "izquierda"})), ["A", "C", "B"])  # ya es la primera
        self.assertEqual(orden(self.c.post(f"/proyectos/columnas/{a['id']}/mover", json={"direccion": "derecha"})), ["C", "A", "B"])
        self.assertEqual(self.c.post(f"/proyectos/columnas/{a['id']}/mover", json={"direccion": "arriba"}).status_code, 422)

    def test_borrar_quita_la_columna_y_sus_valores_y_no_reaparecen(self):
        c = self.columna("Proveedor", "texto")
        for iid in self.items:
            self.fijar(iid, c["clave"], "Sol")
        r = self.c.delete(f"/proyectos/columnas/{c['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["columnas"], [])
        for iid in self.items:
            self.assertEqual(self.extras(iid), {})
        nueva = self.columna("Proveedor", "texto")  # mismo nombre, clave distinta: no hereda nada
        self.assertNotEqual(nueva["clave"], c["clave"])
        self.assertEqual(self.get()["columnas"][0]["en_uso"], 0)

    def test_columna_inexistente(self):
        self.assertEqual(self.c.patch("/proyectos/columnas/999", json={"titulo": "X"}).status_code, 404)
        self.assertEqual(self.c.delete("/proyectos/columnas/999").status_code, 404)
        self.assertEqual(self.c.post("/proyectos/columnas/999/mover", json={"direccion": "derecha"}).status_code, 404)

    def test_borrar_el_proyecto_borra_sus_columnas(self):
        self.columna("A", "texto")
        self.assertEqual(self.c.delete(f"/proyectos/{self.pid}").status_code, 204)
        with self.S() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(ColumnaProyecto)), 0)


class TestPegar(Base_):
    def celdas(self, *filas):
        return [{"item_id": i, "clave": k, "valor": v} for i, k, v in filas]

    def test_pega_un_bloque(self):
        a, b = self.columna("Proveedor", "texto"), self.columna("Costo", "moneda")
        celdas = self.celdas((self.items[0], a["clave"], "Sol"), (self.items[0], b["clave"], "1.200,5"),
                             (self.items[1], a["clave"], "Luna"), (self.items[1], b["clave"], "300"))
        r = self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": celdas})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.extras(self.items[0]), {a["clave"]: "Sol", b["clave"]: "1200.5"})
        self.assertEqual(self.get()["totales_extras"][b["clave"]], "1500.50")

    def test_una_celda_mala_cancela_todo_y_dice_cual(self):
        a, b = self.columna("Proveedor", "texto"), self.columna("Costo", "moneda")
        celdas = self.celdas((self.items[0], a["clave"], "Sol"), (self.items[0], b["clave"], "abc"), (self.items[1], b["clave"], "xyz"))
        r = self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": celdas})
        self.assertEqual(r.status_code, 422)
        self.assertIn("No se pegó nada", r.json()["detail"])
        self.assertIn("«abc»", r.json()["detail"])
        self.assertEqual(self.extras(self.items[0]), {})  # ni siquiera lo válido

    def test_con_muchos_errores_resume(self):
        b = self.columna("Costo", "moneda")
        celdas = self.celdas(*[(iid, b["clave"], "mal") for iid in self.items] * 3)
        detalle = self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": celdas}).json()["detail"]
        self.assertIn("y 4 más", detalle)

    def test_no_se_puede_pegar_en_items_de_otro_proyecto(self):
        otro = self.c.post("/proyectos", json={"nombre": "Otro"}).json()["id"]
        mo = self.c.post(f"/proyectos/{otro}/modulos", json={"nombre": "M"}).json()["modulos"][0]["id"]
        ajeno = self.c.post(f"/proyectos/modulos/{mo}/items", json={"descripcion": "X", "unidad": "m", "cantidad": "1"}).json()["modulos"][0]["items"][0]["id"]
        a = self.columna("A", "texto")
        r = self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": self.celdas((ajeno, a["clave"], "x"))})
        self.assertEqual(r.status_code, 404)

    def test_vacio_y_exceso(self):
        a = self.columna("A", "texto")
        self.assertEqual(self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": []}).status_code, 422)
        grande = self.celdas(*[(self.items[0], a["clave"], "x")] * 5001)
        self.assertEqual(self.c.post(f"/proyectos/{self.pid}/extras/pegar", json={"celdas": grande}).status_code, 422)


class TestDuplicarYExportar(Base_):
    def preparar(self):
        self.costo = self.columna("Costo real", "moneda")
        self.estado = self.columna("Estado", "lista", opciones=["Pendiente", "Listo"])
        self.fecha = self.columna("Cotizado", "fecha")
        self.ok = self.columna("Revisado", "casilla")
        self.avance = self.columna("Avance", "porcentaje", total="promedio", decimales=0)
        self.obs = self.columna("Observaciones", "texto_largo")
        for iid, v in zip(self.items, ("100", "250,5", "40")):
            self.fijar(iid, self.costo["clave"], v)
        self.fijar(self.items[0], self.estado["clave"], "Listo")
        self.fijar(self.items[0], self.fecha["clave"], "15/03/2026")
        self.fijar(self.items[0], self.ok["clave"], True)
        self.fijar(self.items[0], self.avance["clave"], "40")
        self.fijar(self.items[1], self.avance["clave"], "60")
        self.fijar(self.items[0], self.obs["clave"], "Pedir\nfactura")

    def test_duplicar_copia_columnas_y_valores_de_forma_independiente(self):
        self.preparar()
        copia = self.c.post(f"/proyectos/{self.pid}/duplicar", json={"nombre": "Copia"}).json()
        self.assertEqual([c["titulo"] for c in copia["columnas"]], [c["titulo"] for c in self.get()["columnas"]])
        self.assertEqual([c["clave"] for c in copia["columnas"]], [c["clave"] for c in self.get()["columnas"]])
        item_copia = copia["modulos"][0]["items"][0]
        self.assertEqual(item_copia["extras"], self.extras(self.items[0]))
        self.assertEqual(copia["totales_extras"], self.get()["totales_extras"])
        # cambiar la copia no toca el original (ni al revés)
        self.assertEqual(self.c.patch(f"/proyectos/items/{item_copia['id']}/extras", json={"valores": {self.costo["clave"]: "1"}}).status_code, 200)
        self.assertEqual(self.extras(self.items[0])[self.costo["clave"]], "100")
        cid = copia["columnas"][0]["id"]
        self.assertEqual(self.c.delete(f"/proyectos/columnas/{cid}").status_code, 200)
        self.assertEqual(len(self.get()["columnas"]), 6)

    def test_las_plantillas_guardan_y_aplican_las_columnas(self):
        self.preparar()
        r = self.c.post("/plantillas/desde-proyecto", json={"proyecto_id": self.pid, "nombre": "Mi plantilla"})
        self.assertEqual(r.status_code, 201, r.text)
        r = self.c.post(f"/plantillas/{r.json()['id']}/aplicar", json={"nombre": "Casa nueva"})
        self.assertEqual(r.status_code, 201, r.text)
        nuevo = r.json()
        self.assertEqual([c["titulo"] for c in nuevo["columnas"]], [c["titulo"] for c in self.get()["columnas"]])
        self.assertEqual(nuevo["modulos"][0]["items"][0]["extras"], self.extras(self.items[0]))

    def test_excel_trae_la_hoja_mi_presupuesto_solo_si_hay_columnas(self):
        r = self.c.post(f"/proyectos/{self.pid}/exportar", json={})
        self.assertNotIn("Mi presupuesto", load_workbook(io.BytesIO(r.content)).sheetnames)
        self.preparar()
        r = self.c.post(f"/proyectos/{self.pid}/exportar", json={})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames[:2], ["Formulario B-1", "Mi presupuesto"])
        ws = wb["Mi presupuesto"]
        cab = [c.value for c in ws[5]]
        self.assertEqual(cab[6:], ["Costo real", "Estado", "Cotizado", "Revisado", "Avance", "Observaciones"])
        fila = next(f for f in ws.iter_rows(min_row=6) if f[1].value == "Excavación")
        self.assertEqual([c.value for c in fila[6:]][:1], [100.0])
        self.assertEqual(fila[7].value, "Listo")
        self.assertEqual(fila[8].value.date().isoformat(), "2026-03-15")  # una fecha real, no texto
        self.assertEqual(fila[9].value, "Sí")
        self.assertAlmostEqual(fila[10].value, 0.40)  # el porcentaje va como 40 % real
        self.assertEqual(fila[11].value, "Pedir\nfactura")
        formulas = [c.value for f in ws.iter_rows(min_row=6) for c in f if isinstance(c.value, str) and c.value.startswith("=")]
        self.assertTrue(any(f.startswith("=IFERROR(SUBTOTAL(9,G") for f in formulas), formulas)   # suma viva de «Costo real»
        self.assertTrue(any(f.startswith("=IFERROR(SUBTOTAL(1,K") for f in formulas), formulas)   # promedio vivo de «Avance»

    def test_el_formulario_b1_y_el_b2_no_llevan_columnas_propias(self):
        self.preparar()
        for solo in ("b1", "b2"):
            r = self.c.post(f"/proyectos/{self.pid}/exportar", json={"solo": solo})
            self.assertEqual(r.status_code, 200)
            wb = load_workbook(io.BytesIO(r.content))
            self.assertNotIn("Mi presupuesto", wb.sheetnames, solo)
            texto = " ".join(str(c.value) for ws in wb.worksheets for f in ws.iter_rows() for c in f if c.value is not None)
            self.assertNotIn("Costo real", texto, solo)


if __name__ == "__main__":
    unittest.main()
