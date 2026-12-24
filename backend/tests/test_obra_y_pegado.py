"""Columnas de obra (horas-hombre, estado del APU) y pegado de cantidades y precios."""
import io
import unittest
from decimal import Decimal
from types import SimpleNamespace as N

from openpyxl import load_workbook

from app.costos import obra
from tests import test_opciones_columnas as base

D = Decimal


class TestObra(unittest.TestCase):
    def item(self, lineas, cantidad=D(10), modo="apu"):
        return N(apu=None if lineas is None else N(lineas=lineas), cantidad=cantidad, modo_precio=modo)

    def linea(self, cantidad, unidad="h", tipo="mano_obra"):
        return N(tipo=tipo, cantidad=cantidad, unidad=unidad)

    def test_horas(self):
        it = self.item([self.linea(D("1.5")), self.linea(D("0.5"), "día"), self.linea(D(9), tipo="material")])
        self.assertEqual(obra.horas_hombre(it), ("5.50", "55.00"))
        for sin_dato in (None, [], [self.linea(None)], [self.linea(D(1), tipo="equipo")]):
            self.assertEqual(obra.horas_hombre(self.item(sin_dato)), (None, None))
        self.assertEqual(obra.sumar_horas([None, "1.50", "2.00"]), "3.50")
        self.assertIsNone(obra.sumar_horas([None]))

    def test_estado(self):
        self.assertEqual(obra.estado_apu(self.item(None, modo="pendiente"), None), "Sin APU")
        self.assertEqual(obra.estado_apu(self.item([], modo="directo"), "vacio"), "Precio directo")
        self.assertEqual(obra.estado_apu(self.item([]), "incompleto"), "Con pendientes")


class TestPegar(unittest.TestCase):
    setUp, proyecto = base.TestOpciones.setUp, base.TestOpciones.proyecto

    def items(self):
        return [it for m in self.proyecto()["modulos"] for it in m["items"]]

    def pegar(self, campo, *valores):
        celdas = [{"item_id": it["id"], "valor": v} for it, v in zip(self.items(), valores)]
        return self.c.post(f"/proyectos/{self.pid}/items/pegar", json={"campo": campo, "celdas": celdas})

    def test_precio_con_apu_o_texto_no_guarda_nada(self):
        antes = self.items()
        r = self.pegar("precio", "5", "abc", "7")
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("No se pegó nada", r.json()["detail"])
        self.assertEqual([i["precio_unitario"] for i in self.items()], [i["precio_unitario"] for i in antes])

    def test_precio_directo(self):
        directos = [i for i in self.items() if i["modo_precio"] != "apu"]
        celdas = [{"item_id": i["id"], "valor": "12,5"} for i in directos]
        if not celdas:
            self.skipTest("el proyecto de prueba no tiene ítems sin APU")
        r = self.c.post(f"/proyectos/{self.pid}/items/pegar", json={"campo": "precio", "celdas": celdas})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual({i["precio_unitario"] for i in self.items() if i["id"] in {d["id"] for d in directos}}, {"12.50"})

    def test_cantidad_bloqueada_no_se_toca(self):
        bloqueados = [i for i in self.items() if i["bloqueado"]]
        if not bloqueados:
            self.skipTest("sin ítems del B-1")
        r = self.c.post(f"/proyectos/{self.pid}/items/pegar", json={"campo": "cantidad", "celdas": [{"item_id": bloqueados[0]["id"], "valor": "3"}]})
        self.assertEqual(r.status_code, 422)

    def test_cantidad_en_items_propios(self):
        m = self.proyecto()["modulos"][0]["id"]
        for n in ("A", "B"):
            self.c.post(f"/proyectos/modulos/{m}/items", json={"descripcion": n, "unidad": "m"})
        propios = [i for i in self.items() if not i["bloqueado"]]
        r = self.c.post(f"/proyectos/{self.pid}/items/pegar",
                        json={"campo": "cantidad", "celdas": [{"item_id": i["id"], "valor": v} for i, v in zip(propios, ("2,5", "4"))]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([i["cantidad_texto"] for i in self.items() if not i["bloqueado"]], ["2,5", "4"])

    def test_columnas_de_obra_salen_en_excel_y_pdf(self):
        ids = ["descripcion", "estado_apu", "horas_hombre", "parcial_horas_hombre"]
        r = self.c.put(f"/proyectos/{self.pid}/vista-columnas", json={"columnas": [{"id": i, "visible": True} for i in ids]})
        self.assertEqual(r.status_code, 200, r.text)
        hoja = load_workbook(io.BytesIO(self.c.post(f"/proyectos/{self.pid}/exportar", json={}).content))["Mi presupuesto"]
        titulos = [c.value for c in hoja[5]]
        for t in ("Estado del APU", "Horas-hombre por unidad", "Horas-hombre (parcial)"):
            self.assertIn(t, titulos)
        p = self.proyecto()
        self.assertEqual(p["horas_hombre"], obra.sumar_horas(i["horas_hombre_parcial"] for i in self.items()))
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/pdf/tabla").status_code, 200)


class TestTiposNuevos(unittest.TestCase):
    setUp, proyecto, crear = base.TestOpciones.setUp, base.TestOpciones.proyecto, base.TestOpciones.crear

    def poner(self, col, valor):
        item = self.proyecto()["modulos"][0]["items"][0]["id"]
        r = self.c.patch(f"/proyectos/items/{item}/extras", json={"valores": {col["clave"]: valor}})
        guardado = self.proyecto()["modulos"][0]["items"][0]["extras"].get(col["clave"])
        return r.status_code, guardado

    def test_enlace_solo_web_o_correo(self):
        col = self.crear("Ficha", "enlace")
        self.assertEqual(self.poner(col, "ejemplo.com/a?b=1"), (200, "https://ejemplo.com/a?b=1"))
        self.assertEqual(self.poner(col, "mailto:a@b.com"), (200, "mailto:a@b.com"))
        for mala in ("javascript:alert(1)", "file:///etc/passwd", "data:text/html,x", "dos palabras", "http:// x"):
            self.assertEqual(self.poner(col, mala)[0], 422, mala)
        hoja = load_workbook(io.BytesIO(self.c.post(f"/proyectos/{self.pid}/exportar", json={}).content))["Mi presupuesto"]
        self.assertIn("mailto:a@b.com", [c.hyperlink.target for f in hoja.iter_rows() for c in f if c.hyperlink])

    def test_seleccion_multiple(self):
        col = self.crear("Etiquetas", "multiple", config={"opciones": ["Urgente", "Importado", "Local"]})
        self.assertEqual(self.poner(col, "local; URGENTE"), (200, "Urgente; Local"))
        self.assertEqual(self.poner(col, "otra")[0], 422)
        r = self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": {"opciones": ["Urgente"]}})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("Local", r.json()["detail"])
        self.assertEqual(self.c.patch(f"/proyectos/columnas/{col['id']}", json={"config": {"opciones": ["a;b"]}}).status_code, 422)
        self.assertEqual(self.poner(col, ""), (200, None))


if __name__ == "__main__":
    unittest.main()
