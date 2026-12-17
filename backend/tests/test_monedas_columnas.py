"""Columnas propias de dinero en la moneda del proyecto: se guardan en bolivianos y salen convertidas en el Excel."""
import io
import unittest

from openpyxl import load_workbook

from test_monedas_api import BaseMonedas


class ColumnasEnMoneda(BaseMonedas):
    def test_escribir_pegar_y_exportar_en_dolares(self):
        self.actualizar()
        pid, item = self.proyecto_con_item()
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD"}))
        p = self.ok(self.ana.post(f"/proyectos/{pid}/columnas", json={"titulo": "Flete", "tipo": "moneda"}))
        clave = p["columnas"][0]["clave"]
        p = self.ok(self.ana.patch(f"/proyectos/items/{item}/extras", json={"valores": {clave: "10"}, "moneda": "USD"}))
        self.assertEqual(float(p["modulos"][0]["items"][0]["extras"][clave]), 119.1)
        p = self.ok(self.ana.post(f"/proyectos/{pid}/extras/pegar",
                                  json={"celdas": [{"item_id": item, "clave": clave, "valor": "2"}], "moneda": "USD"}))
        self.assertEqual(float(p["modulos"][0]["items"][0]["extras"][clave]), 23.82)
        r = self.ana.post(f"/proyectos/{pid}/exportar", json={})
        self.assertEqual(r.status_code, 200, r.text)
        ws = load_workbook(io.BytesIO(r.content))["Mi presupuesto"]
        col = next(c.column for c in ws[5] if c.value == "Flete")
        self.assertIn(2.0, [ws.cell(f, col).value for f in range(6, ws.max_row + 1)])


if __name__ == "__main__":
    unittest.main()
