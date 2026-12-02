"""Llevar y traer entre bibliotecas: exportar a Excel, fusionar un Excel, copiar ítems, orden de prioridad y precio con el modelo."""
import io
import unittest

from tests.test_editor_biblioteca_db import HAY, Base_

if HAY:
    from openpyxl import load_workbook


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestIntercambio(Base_):
    def armar(self, nombre="Origen"):
        bid = self.bib(nombre)
        a = self.item(bid, "MURO DE LADRILLO", "m2")
        self.linea(a["id"], tipo="material", nombre="Ladrillo", unidad="Pza", cantidad=40, precio_unitario=1.5)
        self.linea(a["id"], tipo="mano_obra", nombre="Albañil", unidad="Hr", cantidad=1, precio_unitario=20)
        self.linea(a["id"], tipo="equipo", nombre="Mezcladora", unidad="Hr", cantidad=0.1, precio_unitario=30)
        return bid, a["id"]

    # ---- resumen por tipo
    def test_la_biblioteca_dice_cuantos_recursos_tiene_de_cada_tipo(self):
        bid, _ = self.armar()
        b = next(x for x in self.c.get("/bibliotecas").json() if x["id"] == bid)
        self.assertEqual((b["materiales"], b["mano_obra"], b["equipo"]), (1, 1, 1))

    # ---- exportar y traer de vuelta
    def test_exportar_y_fusionar_en_otra_biblioteca_da_el_mismo_item(self):
        bid, _ = self.armar()
        r = self.c.get(f"/bibliotecas/{bid}/exportar.xlsx")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Origen.xlsx", r.headers["content-disposition"])
        filas = list(load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True))
        self.assertEqual(filas[1][:5], ("MURO DE LADRILLO", "m2", "Material", "Ladrillo", "Pza"))
        self.assertIsNone(filas[2][0])  # el nombre del ítem solo va en su primera fila

        otra = self.bib("Destino")
        f = self.c.post(f"/bibliotecas/{otra}/fusionar-excel", files={"archivo": ("o.xlsx", r.content)})
        self.assertEqual(f.status_code, 201, f.text)
        self.assertEqual(f.json()["agregados"], 1)
        items = self.c.get(f"/bibliotecas/{otra}/apus").json()
        self.assertEqual([(i["nombre"], i["lineas"], i["costo"]) for i in items], [("MURO DE LADRILLO", 3, "83.00")])
        self.assertEqual(len(self.c.get(f"/bibliotecas/{otra}/recursos").json()), 3)

    def test_fusionar_dos_veces_no_duplica_ni_pisa(self):
        bid, _ = self.armar()
        contenido = self.c.get(f"/bibliotecas/{bid}/exportar.xlsx").content
        otra = self.bib("Destino")
        self.c.post(f"/bibliotecas/{otra}/fusionar-excel", files={"archivo": ("o.xlsx", contenido)})
        r = self.c.post(f"/bibliotecas/{otra}/fusionar-excel", files={"archivo": ("o.xlsx", contenido)}).json()
        self.assertEqual(r["agregados"], 0)
        self.assertTrue(any("ya estaba" in m for m in r["omitidos"]))
        self.assertEqual(len(self.c.get(f"/bibliotecas/{otra}/apus").json()), 1)

    def test_fusionar_reutiliza_recursos_que_ya_existian(self):
        bid, _ = self.armar()
        contenido = self.c.get(f"/bibliotecas/{bid}/exportar.xlsx").content
        otra = self.bib("Destino")
        self.c.post(f"/bibliotecas/{otra}/recursos", json={"tipo": "material", "nombre": "LADRILLO", "unidad": "Pza", "precio_referencia": "2"})
        self.c.post(f"/bibliotecas/{otra}/fusionar-excel", files={"archivo": ("o.xlsx", contenido)})
        mats = self.c.get(f"/bibliotecas/{otra}/recursos", params={"tipo": "material"}).json()
        self.assertEqual(len(mats), 1)
        self.assertEqual(mats[0]["usos"], 1)
        self.assertEqual(float(mats[0]["precio_referencia"]), 2.0)  # lo que ya tenía la persona no se toca

    def test_un_archivo_que_no_es_excel_da_error_claro(self):
        otra = self.bib("Destino")
        r = self.c.post(f"/bibliotecas/{otra}/fusionar-excel", files={"archivo": ("x.xlsx", b"no es un excel")})
        self.assertIn(r.status_code, (400, 422))

    # ---- copiar ítems entre bibliotecas
    def test_copiar_un_item_trae_sus_lineas_y_recursos_y_queda_independiente(self):
        bid, aid = self.armar()
        otra = self.bib("Destino")
        buscar = self.c.get(f"/bibliotecas/{otra}/apus-de-otras", params={"q": "ladrillo"}).json()
        self.assertEqual([(x["nombre"], x["biblioteca_nombre"], x["costo"]) for x in buscar], [("MURO DE LADRILLO", "Origen", "83.00")])
        self.assertEqual(self.c.get(f"/bibliotecas/{bid}/apus-de-otras", params={"q": "ladrillo"}).json(), [])  # no ofrece los propios

        r = self.c.post(f"/bibliotecas/{otra}/apus/copiar", json={"apu_ids": [aid]})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["agregados"], 1)
        copia = self.c.get(f"/bibliotecas/{otra}/apus").json()[0]
        self.assertEqual((copia["lineas"], copia["costo"]), (3, "83.00"))
        self.assertEqual(len(self.c.get(f"/bibliotecas/{otra}/recursos").json()), 3)

        # cambiar la copia no toca el original
        det = self.c.get(f"/bibliotecas/apus/{copia['id']}").json()
        self.c.patch(f"/bibliotecas/lineas/{det['lineas'][0]['id']}", json={"precio_unitario": "10"})
        self.assertEqual(self.c.get(f"/bibliotecas/{bid}/apus").json()[0]["costo"], "83.00")

    def test_copiar_dos_veces_o_uno_propio_se_omite_con_aviso(self):
        bid, aid = self.armar()
        otra = self.bib("Destino")
        self.c.post(f"/bibliotecas/{otra}/apus/copiar", json={"apu_ids": [aid]})
        r = self.c.post(f"/bibliotecas/{otra}/apus/copiar", json={"apu_ids": [aid]}).json()
        self.assertEqual(r["agregados"], 0)
        self.assertEqual(len(r["omitidos"]), 1)
        propio = self.c.post(f"/bibliotecas/{bid}/apus/copiar", json={"apu_ids": [aid]}).json()
        self.assertEqual(propio["agregados"], 0)
        self.assertEqual(self.c.post(f"/bibliotecas/{otra}/apus/copiar", json={"apu_ids": []}).status_code, 422)
        self.assertEqual(self.c.post(f"/bibliotecas/{otra}/apus/copiar", json={"apu_ids": [99999]}).json()["agregados"], 0)

    # ---- orden de prioridad
    def test_orden_asigna_1_2_3_y_deja_las_no_nombradas_detras(self):
        a, b, c = self.bib("A"), self.bib("B"), self.bib("C")
        r = self.c.post("/bibliotecas/orden", json={"ids": [c, a]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([(x["nombre"], x["prioridad"]) for x in r.json()], [("C", 1), ("A", 2), ("B", 3)])
        self.assertEqual(self.c.post("/bibliotecas/orden", json={"ids": [999]}).status_code, 404)

    # ---- precio con el modelo de cálculo
    def test_el_precio_con_modelo_sale_del_costo_directo_y_el_desglose(self):
        bid, aid = self.armar()
        sin = self.c.get(f"/bibliotecas/{bid}/apus").json()[0]
        self.assertIsNone(sin["precio"])
        con = self.c.get(f"/bibliotecas/{bid}/apus", params={"modelo": "predefinido:bolivia_b2"}).json()[0]
        self.assertEqual(con["costo"], "83.00")
        self.assertGreater(float(con["precio"]), 83.0)
        directo = self.c.get(f"/bibliotecas/{bid}/apus", params={"modelo": "predefinido:costo_directo"}).json()[0]
        self.assertEqual(directo["precio"], "83.00")

        d = self.c.get(f"/bibliotecas/apus/{aid}/calculo", params={"modelo": "predefinido:bolivia_b2"}).json()
        self.assertTrue(d["completo"])
        self.assertEqual(d["precio"].split(".")[0], con["precio"].split(".")[0])
        self.assertEqual(d["directos"], {"material": "60.00", "mano_obra": "20.00", "equipo": "3.00"})
        self.assertTrue(any("CARGAS" in l["etiqueta"].upper() for l in d["desglose"]))

    def test_item_incompleto_no_inventa_precio_y_modelo_inexistente_da_404(self):
        bid, _ = self.armar()
        a = self.item(bid, "ITEM VACIO", "m2")
        self.linea(a["id"], tipo="material", nombre="Algo", unidad="Kg")  # sin cantidad ni precio
        d = self.c.get(f"/bibliotecas/apus/{a['id']}/calculo", params={"modelo": "predefinido:bolivia_b2"}).json()
        self.assertFalse(d["completo"])
        self.assertIsNone(d["precio"])
        fila = next(i for i in self.c.get(f"/bibliotecas/{bid}/apus", params={"modelo": "predefinido:bolivia_b2"}).json() if i["id"] == a["id"])
        self.assertIsNone(fila["precio"])
        self.assertEqual(self.c.get(f"/bibliotecas/{bid}/apus", params={"modelo": "perfil:999"}).status_code, 404)
        self.assertEqual(self.c.get(f"/bibliotecas/apus/{a['id']}/calculo", params={"modelo": "xx:1"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
