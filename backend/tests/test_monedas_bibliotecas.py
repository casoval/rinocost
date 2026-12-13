"""Bibliotecas en otra moneda: lo que la persona escribe en dólares se convierte con SU cambio de hoy, se guarda en bolivianos junto con lo que
escribió, y se puede recalcular al cambio de hoy. Lo escrito en bolivianos no se toca. Cada persona usa su propio cambio."""
import unittest
from decimal import Decimal

from tests.test_monedas_api import BaseMonedas, HAY

D = Decimal

if HAY:
    from sqlalchemy import select
    from app.db.models import ApuLinea, Recurso


@unittest.skipUnless(HAY, "Faltan dependencias.")
class BibliotecaEnOtraMoneda(BaseMonedas):
    def setUp(self):
        super().setUp()
        self.actualizar()  # dólar oficial = 11,91
        self.bib = self.ok(self.ana.post("/bibliotecas", json={"nombre": "Mi biblioteca"}))["id"]

    def recurso(self, **kw):
        return self.ok(self.ana.post(f"/bibliotecas/{self.bib}/recursos", json={"tipo": "equipo", "nombre": "Grúa", "unidad": "Hr", **kw}))

    def en_bd(self, rid):
        with self.S() as db:
            r = db.get(Recurso, rid)
            return D(str(r.precio_referencia)), r.moneda_origen, None if r.monto_origen is None else D(str(r.monto_origen))

    def test_recurso_escrito_en_dolares(self):
        r = self.recurso(precio_referencia="10", moneda="USD")
        self.assertEqual(r["precio_referencia"], "119.1")  # 10 × 11,91
        self.assertEqual(self.en_bd(r["id"]), (D("119.1"), "USD", D("10")))

    def test_recurso_en_bolivianos_no_tiene_origen(self):
        r = self.recurso(precio_referencia="50")
        self.assertEqual(self.en_bd(r["id"]), (D("50"), None, None))

    def test_usa_el_cambio_manual_de_la_persona_no_el_de_otra(self):
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": "12,50"}))
        r = self.recurso(precio_referencia="10", moneda="USD")
        self.assertEqual(r["precio_referencia"], "125")
        self.assertEqual(self.en_bd(r["id"])[0], D("125"))
        bib_beto = self.ok(self.beto.post("/bibliotecas", json={"nombre": "De Beto"}))["id"]
        rb = self.ok(self.beto.post(f"/bibliotecas/{bib_beto}/recursos", json={"tipo": "equipo", "nombre": "Grúa", "unidad": "Hr", "precio_referencia": "10", "moneda": "USD"}))
        self.assertEqual(rb["precio_referencia"], "119.1")  # Beto usa el oficial

    def test_sin_cotizacion_ni_cambio_es_422_y_no_se_guarda_nada(self):
        r = self.recurso(precio_referencia="1")
        self.err(self.ana.post(f"/bibliotecas/{self.bib}/recursos", json={"tipo": "equipo", "nombre": "Otra", "unidad": "Hr", "precio_referencia": "5", "moneda": "CLP"}))
        self.assertEqual(len(self.ok(self.ana.get(f"/bibliotecas/{self.bib}/recursos"))), 1)
        self.assertEqual(r["precio_referencia"], "1")

    def test_cambiar_el_precio_del_recurso_se_propaga_a_las_lineas_con_su_origen(self):
        r = self.recurso(precio_referencia="1")
        apu = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/apus", json={"nombre": "Montaje", "unidad": "m"}))
        self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": r["id"], "cantidad": "2"}))
        self.ok(self.ana.patch(f"/bibliotecas/recursos/{r['id']}", json={"precio_referencia": "10", "moneda": "USD"}))
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.recurso_id == r["id"])).first()
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, D(str(l.monto_origen))), (D("119.1"), "USD", D("10")))

    def test_linea_con_precio_escrito_en_dolares_y_luego_en_bolivianos(self):
        apu = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/apus", json={"nombre": "Montaje", "unidad": "m"}))
        self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"tipo": "equipo", "nombre": "Soldadora", "unidad": "Hr", "cantidad": "1", "precio_unitario": "20", "moneda": "USD"}))
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.descripcion == "Soldadora")).first()
            lid = l.id
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen), (D("238.2"), "USD"))
        self.ok(self.ana.patch(f"/bibliotecas/lineas/{lid}", json={"precio_unitario": "300"}))
        with self.S() as db:
            l = db.get(ApuLinea, lid)
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, l.monto_origen), (D("300"), None, None))

    def test_linea_que_hereda_el_precio_del_recurso_hereda_tambien_su_origen(self):
        r = self.recurso(precio_referencia="10", moneda="USD")
        apu = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/apus", json={"nombre": "Montaje", "unidad": "m"}))
        self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": r["id"], "cantidad": "1"}))
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.recurso_id == r["id"])).first()
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, D(str(l.monto_origen))), (D("119.1"), "USD", D("10")))

    def test_duplicar_y_copiar_conservan_el_origen(self):
        r = self.recurso(precio_referencia="10", moneda="USD")
        apu = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/apus", json={"nombre": "Montaje", "unidad": "m"}))
        self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": r["id"], "cantidad": "1"}))
        copia = self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/duplicar"))
        with self.S() as db:
            ls = db.scalars(select(ApuLinea).where(ApuLinea.apu_id == copia["id"])).all()
            self.assertEqual([l.moneda_origen for l in ls], ["USD"])
        otra = self.ok(self.ana.post("/bibliotecas", json={"nombre": "Otra"}))["id"]
        rc = self.ok(self.ana.post(f"/bibliotecas/{otra}/recursos/copiar", json={"recurso_id": r["id"]}))
        self.assertEqual(self.en_bd(rc["id"]), (D("119.1"), "USD", D("10")))

    def test_actualizar_al_cambio_de_hoy_solo_toca_lo_escrito_en_esa_moneda(self):
        en_usd = self.recurso(precio_referencia="10", moneda="USD")
        en_bs = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/recursos", json={"tipo": "material", "nombre": "Cemento", "unidad": "Bolsa", "precio_referencia": "60"}))
        apu = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/apus", json={"nombre": "Montaje", "unidad": "m"}))
        self.ok(self.ana.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": en_usd["id"], "cantidad": "1"}))
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": "13"}))  # el dólar cambió
        r = self.ok(self.ana.post(f"/bibliotecas/{self.bib}/actualizar-cambio", json={"moneda": "USD"}))
        self.assertEqual((r["recursos"], r["lineas"], r["cambio"]), (1, 1, "13"))
        self.assertEqual(self.en_bd(en_usd["id"])[0], D("130"))  # US$ 10 al cambio nuevo
        self.assertEqual(self.en_bd(en_bs["id"]), (D("60"), None, None))  # lo de bolivianos, intacto
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.recurso_id == en_usd["id"])).first()
            self.assertEqual(D(str(l.precio_unitario)), D("130"))

    def test_actualizar_cambio_validaciones(self):
        self.err(self.ana.post(f"/bibliotecas/{self.bib}/actualizar-cambio", json={"moneda": "BOB"}))
        self.err(self.ana.post(f"/bibliotecas/{self.bib}/actualizar-cambio", json={"moneda": "XXX"}))
        self.err(self.beto.post(f"/bibliotecas/{self.bib}/actualizar-cambio", json={"moneda": "USD"}), 404)  # la biblioteca es de Ana


if __name__ == "__main__":
    unittest.main()
