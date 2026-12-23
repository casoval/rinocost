"""Exportar en la moneda del proyecto: Excel y PDF (B-1, B-2) salen en esa moneda, con el importe en letras, la nota del cambio, y SIN romper
la aritmética: el precio de cada recurso se convierte y todo se recalcula, así el B-1, el B-2 y los totales coinciden entre sí."""
import os
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas sin código al correo
import importlib.util
import io
import unittest
from decimal import Decimal

from tests.test_monedas_api import BaseMonedas, HAY

D = Decimal
if HAY and importlib.util.find_spec("openpyxl") and importlib.util.find_spec("pdfplumber"):
    import openpyxl
    import pdfplumber
    from app.exportadores.moneda_doc import convertir_proyecto
    from app.services import proyectos as srv
    TODO = True
else:
    TODO = False


def texto_pdf(contenido: bytes) -> str:
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        return "\n".join((pag.extract_text() or "") for pag in pdf.pages)


@unittest.skipUnless(TODO, "Faltan dependencias.")
class ExportarEnMoneda(BaseMonedas):
    def armar(self, tc="12"):
        """Un proyecto con un ítem con análisis (precios con muchos decimales a propósito, para que el redondeo se note) y otro con precio directo."""
        pid, iid = self.proyecto_con_item()
        for tipo, desc, uni, cant, prec in (("material", "Ladrillo", "Pza", "25", "1.3333"), ("material", "Cemento", "Bolsa", "0.37", "61.7777"),
                                            ("mano_obra", "Albañil", "Hr", "1.1", "33.3333"), ("equipo", "Mezcladora", "Hr", "0.2", "100.1234")):
            self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": tipo, "descripcion": desc, "unidad": uni, "cantidad": cant, "precio_unitario": prec}))
        mid = self.ok(self.ana.get(f"/proyectos/{pid}"))["modulos"][0]["id"]
        p = self.ok(self.ana.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "Excavación", "unidad": "m3", "cantidad": "7"}))
        iid2 = p["modulos"][0]["items"][1]["id"]
        self.ok(self.ana.patch(f"/proyectos/items/{iid2}/precio", json={"precio_unitario": "47,57"}))
        if tc:
            self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": tc}))
        return pid, iid, iid2

    def bob(self, pid):
        with self.S() as db:
            from app.db.models import Proyecto
            return srv.a_proyecto_out(db.get(Proyecto, pid)).model_dump(mode="json")

    # ------------------------------------------------------------------ la aritmética
    def test_el_documento_suma_exacto_en_la_otra_moneda(self):
        pid, _, _ = self.armar("11.91")
        en_bob = self.bob(pid)
        en_usd = convertir_proyecto(en_bob, "USD", "11.91", "BCB", "2026-12-11")
        suma_proyecto = D(0)
        for m in en_usd["modulos"]:
            suma_items = sum((D(i["total"]) for i in m["items"] if i["total"] is not None), D(0))
            self.assertEqual(D(m["total"]), suma_items)
            suma_proyecto += D(m["total"])
            for i in m["items"]:
                self.assertEqual(D(i["total"]), (D(i["cantidad"]) * D(i["precio_unitario"])).quantize(D("0.01")))  # total = cantidad × precio unitario
        self.assertEqual(D(en_usd["total"]), suma_proyecto)

    def test_cerca_de_dividir_por_el_cambio_pero_no_necesariamente_igual(self):
        pid, _, _ = self.armar("11.91")
        en_bob = self.bob(pid)
        en_usd = convertir_proyecto(en_bob, "USD", "11.91")
        for b, u in zip(en_bob["modulos"][0]["items"], en_usd["modulos"][0]["items"]):
            self.assertLess(abs(D(u["precio_unitario"]) * D("11.91") - D(b["precio_unitario"])), D("0.30"), b["descripcion"])
        self.assertLess(abs(D(en_usd["total"]) * D("11.91") - D(en_bob["total"])), D("5"))

    def test_el_b1_coincide_con_el_analisis_de_precios_convertido(self):
        pid, iid, _ = self.armar("11.91")
        en_usd = convertir_proyecto(self.bob(pid), "USD", "11.91")
        it = en_usd["modulos"][0]["items"][0]
        self.assertEqual(it["precio_unitario"], it["apu"]["precio"])  # mismo precio en el B-1 y en el análisis
        directos = sum(D(l["cantidad"]) * D(l["precio_unitario"]) for l in it["apu"]["lineas"])
        self.assertAlmostEqual(float(directos), float(it["apu"]["costo"]), delta=0.02)

    def test_en_bolivianos_no_se_toca_nada(self):
        pid, _, _ = self.armar(tc=None)
        p = self.bob(pid)
        self.assertIs(convertir_proyecto(p, "BOB", "1"), p)

    def test_no_modifica_el_original(self):
        pid, _, _ = self.armar("12")
        p = self.bob(pid)
        antes = p["total"]
        convertir_proyecto(p, "USD", "12")
        self.assertEqual(p["total"], antes)

    # ------------------------------------------------------------------ Excel
    def excel(self, pid, **cuerpo):
        r = self.ana.post(f"/proyectos/{pid}/exportar", json=cuerpo)
        self.assertEqual(r.status_code, 200, r.text[:300])
        return openpyxl.load_workbook(io.BytesIO(r.content))

    def test_excel_sale_en_la_moneda_del_proyecto(self):
        pid, _, _ = self.armar("12")
        wb = self.excel(pid)
        b1 = wb["Formulario B-1"]
        self.assertIn("dólares americanos", b1["A2"].value)
        textos = " ".join(str(c.value) for fila in b1.iter_rows() for c in fila if c.value)
        self.assertIn("Dólares Americanos", textos)  # el precio en letras
        self.assertIn("tipo de cambio de Bs 12.0000", textos)
        self.assertEqual(wb["Resumen"]["E3"].value, "Total (US$)")
        self.assertIn("Precio (US$)", [c.value for c in wb["Materiales y recursos"][3]])
        self.assertIn("Parcial (US$)", " ".join(str(c.value) for fila in wb["Análisis de precios"].iter_rows() for c in fila if c.value))

    def test_excel_precios_y_formulas_cuadran(self):
        pid, _, _ = self.armar("12")
        b1 = self.excel(pid)["Formulario B-1"]
        en_usd = convertir_proyecto(self.bob(pid), "USD", "12")
        esperado = [D(i["precio_unitario"]) for i in en_usd["modulos"][0]["items"]]
        encontrados = [D(str(b1.cell(r, 5).value)) for r in range(6, 12) if isinstance(b1.cell(r, 5).value, (int, float))]
        self.assertEqual(encontrados, esperado)
        self.assertTrue(str(b1.cell(7, 7).value).startswith("=IF(ISNUMBER(E7),ROUND(D7*E7,2)"))  # la fórmula sigue siendo cantidad × precio

    def test_excel_se_puede_pedir_en_bolivianos(self):
        pid, _, _ = self.armar("12")
        b1 = self.excel(pid, moneda="BOB")["Formulario B-1"]
        self.assertIn("bolivianos", b1["A2"].value)
        self.assertNotIn("tipo de cambio", " ".join(str(c.value) for fila in b1.iter_rows() for c in fila if c.value))

    def test_excel_de_proyecto_en_bolivianos_igual_que_antes(self):
        pid, _, _ = self.armar(tc=None)
        b1 = self.excel(pid)["Formulario B-1"]
        self.assertEqual(b1["A2"].value, "PRESUPUESTO POR ÍTEMS Y GENERAL DE LA OBRA (En bolivianos)")

    def test_excel_en_una_moneda_sin_cotizacion_es_422(self):
        pid, _, _ = self.armar("12")
        self.err(self.ana.post(f"/proyectos/{pid}/exportar", json={"moneda": "EUR"}))  # sin cotización del euro no se inventa un cambio
        self.err(self.ana.post(f"/proyectos/{pid}/exportar", json={"moneda": "XYZ"}))  # moneda que no existe

    # ------------------------------------------------------------------ PDF
    def test_pdf_b1_en_dolares(self):
        pid, _, _ = self.armar("12")
        r = self.ana.get(f"/proyectos/{pid}/pdf/b1")
        self.assertEqual(r.status_code, 200)
        t = texto_pdf(r.content)
        self.assertIn("(En dólares americanos)", t)
        self.assertIn("Dólares Americanos", t)  # el literal de cada precio y del total
        self.assertIn("tipo de cambio de Bs 12.0000", t)
        self.assertNotIn("Bolivianos", t)

    def test_pdf_b1_en_bolivianos_igual_que_antes(self):
        pid, _, _ = self.armar(tc=None)
        t = texto_pdf(self.ana.get(f"/proyectos/{pid}/pdf/b1").content)
        self.assertIn("(En bolivianos)", t)
        self.assertIn("Bolivianos", t)
        self.assertNotIn("tipo de cambio", t)

    def test_vista_previa_del_diseno_sale_en_la_moneda_del_proyecto(self):
        """La vista previa de «Diseño de formularios» con un proyecto real sale como el PDF que se descarga: en su moneda."""
        from app.exportadores.diseno import DisenoDef
        definicion = DisenoDef().model_dump(mode="json")
        pid, _, _ = self.armar("12")
        for formulario in ("b1", "b2"):
            r = self.ana.post("/disenos/vista-previa", json={"definicion": definicion, "formulario": formulario, "proyecto_id": pid})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("dólares", texto_pdf(r.content).lower(), formulario)
        # con «BOB» se pide en bolivianos, y un proyecto en bolivianos no cambia
        en_bob = self.ana.post("/disenos/vista-previa", json={"definicion": definicion, "proyecto_id": pid, "moneda": "BOB"})
        self.assertEqual(en_bob.status_code, 200)
        self.assertNotIn("dólares", texto_pdf(en_bob.content).lower())
        pid2, _ = self.proyecto_con_item()
        solo_bob = self.ana.post("/disenos/vista-previa", json={"definicion": definicion, "proyecto_id": pid2})
        self.assertNotIn("dólares", texto_pdf(solo_bob.content).lower())

    # ------------------------------------------------------------------ lo que eligió la persona en «Monedas» (una o dos monedas)
    def preferir(self, moneda="BOB", secundaria=None, ver_ambas=False):
        self.ok(self.ana.put("/configuracion/moneda", json={"moneda": moneda, "secundaria": secundaria, "ver_ambas": ver_ambas}))

    def texto(self, pid, formulario="b1", **consulta):
        r = self.ana.get(f"/proyectos/{pid}/pdf/{formulario}", params=consulta)
        self.assertEqual(r.status_code, 200, r.text[:300])
        return " ".join(texto_pdf(r.content).lower().split())  # una sola línea: las notas largas se parten al imprimir

    def test_proyecto_en_bolivianos_sale_en_la_moneda_principal_que_eligio_la_persona(self):
        pid, _, _ = self.armar(None)  # el proyecto está en bolivianos
        self.actualizar()
        self.preferir("USD")
        t = self.texto(pid)
        self.assertIn("(en dólares americanos)", t)
        self.assertIn("tipo de cambio de bs", t)
        self.assertIn("dólares americanos", " ".join(str(c.value or "") for fila in self.excel(pid)["Formulario B-1"].iter_rows() for c in fila).lower())
        # los formularios oficiales se pueden pedir en bolivianos, y el original no se toca
        self.assertIn("(en bolivianos)", self.texto(pid, moneda="BOB"))

    def test_con_dos_monedas_el_total_aparece_tambien_en_la_segunda(self):
        pid, _, _ = self.armar(None)
        self.actualizar()
        self.preferir("BOB", "USD", True)
        t = self.texto(pid)
        self.assertIn("(en bolivianos)", t)  # las cifras siguen en la principal…
        self.assertIn("equivalente en dólares americanos: us$", t)  # …y el total se ve también en la segunda
        cambio = D(self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "USD"}))["bob_por_unidad"])
        esperado = (D(self.bob(pid)["total"]) / cambio).quantize(D("0.01"), rounding="ROUND_HALF_UP")
        self.assertIn(f"{esperado:,.2f}".replace(",", "\x00").replace(".", ",").replace("\x00", "."), t)
        self.assertNotIn("equivalente", self.texto(pid, moneda="BOB"))  # pidiendo bolivianos solos, sin equivalente
        self.preferir("BOB", "USD", False)  # si ve una sola moneda, no hay equivalente
        self.assertNotIn("equivalente", self.texto(pid))

    def test_proyecto_en_dolares_con_dos_monedas_muestra_los_bolivianos_como_equivalente(self):
        pid, _, _ = self.armar("12")
        self.actualizar()
        self.preferir("BOB", "USD", True)
        t = self.texto(pid)
        self.assertIn("(en dólares americanos)", t)  # manda la moneda del proyecto, con su cambio congelado
        self.assertIn("al tipo de cambio de bs 12.0000", t)
        self.assertIn("equivalente en bolivianos: bs", t)

    def test_si_a_la_moneda_elegida_le_falta_cotizacion_sale_en_bolivianos(self):
        pid, _, _ = self.armar(None)
        self.preferir("USD")  # sin actualizar cotizaciones: no hay cambio para el dólar
        t = self.texto(pid)
        self.assertIn("(en bolivianos)", t)
        self.assertNotIn("tipo de cambio de bs", t)

    def test_pidiendo_otra_moneda_se_usa_el_cambio_de_hoy(self):
        pid, _, _ = self.armar("12")
        self.actualizar()
        t = self.texto(pid, moneda="EUR")
        self.assertIn("(en euros)", t)
        self.assertNotIn("equivalente", t)
        self.assertNotIn("al tipo de cambio de bs 12.0000", t)  # no usa el cambio congelado del dólar

    def test_la_vista_previa_y_la_hoja_del_item_siguen_las_monedas_elegidas(self):
        from app.exportadores.diseno import DisenoDef
        pid, iid, _ = self.armar(None)
        self.actualizar()
        self.preferir("USD")
        definicion = DisenoDef().model_dump(mode="json")
        ejemplo = self.ana.post("/disenos/vista-previa", json={"definicion": definicion, "formulario": "b1"})  # el proyecto de ejemplo
        self.assertEqual(ejemplo.status_code, 200, ejemplo.text[:300])
        self.assertIn("dólares americanos", " ".join(texto_pdf(ejemplo.content).lower().split()))
        item = self.ana.get(f"/proyectos/items/{iid}/pdf-b2")
        self.assertEqual(item.status_code, 200, item.text[:300])
        self.assertIn("dólares", texto_pdf(item.content).lower())

    def test_pdf_b1_forzado_a_bolivianos(self):
        pid, _, _ = self.armar("12")
        t = texto_pdf(self.ana.get(f"/proyectos/{pid}/pdf/b1", params={"moneda": "BOB"}).content)
        self.assertIn("(En bolivianos)", t)

    def test_pdf_b2_en_dolares_muestra_la_moneda_y_la_nota(self):
        pid, _, _ = self.armar("12")
        t = texto_pdf(self.ana.get(f"/proyectos/{pid}/pdf/b2").content)
        self.assertIn("Dólares Americanos", t)
        self.assertIn("tipo de cambio de Bs 12.0000", t)

    def test_pdf_b2_de_un_item(self):
        pid, iid, _ = self.armar("12")
        t = texto_pdf(self.ana.get(f"/proyectos/items/{iid}/pdf-b2").content)
        self.assertIn("Dólares Americanos", t)
        t = texto_pdf(self.ana.get(f"/proyectos/items/{iid}/pdf-b2", params={"moneda": "BOB"}).content)
        self.assertIn("Bolivianos", t)
        self.err(self.ana.get(f"/proyectos/items/{iid}/pdf-b2", params={"moneda": "EUR"}))

    def test_el_precio_del_b1_es_el_adoptado_del_b2(self):
        """Lo que el evaluador compara: el precio unitario del B-1 aparece como «adoptado» en la hoja B-2 del mismo ítem."""
        pid, iid, _ = self.armar("11.91")
        it = convertir_proyecto(self.bob(pid), "USD", "11.91")["modulos"][0]["items"][0]
        t2 = texto_pdf(self.ana.get(f"/proyectos/items/{iid}/pdf-b2").content)
        self.assertIn(f"{D(it['precio_unitario']):,.2f}".replace(",", "X").replace(".", ",").replace("X", "."), t2)


if __name__ == "__main__":
    unittest.main()
