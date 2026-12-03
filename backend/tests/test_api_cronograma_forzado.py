"""De punta a punta por la API: cronograma con el nuevo método, rendimiento, aviso de forzado y PDF en varios papeles/escalas."""
import io
import unittest

from tests.test_proyecto_en_blanco import HAY, Base_

if HAY:
    import pdfplumber
    from app.db.models import Apu, ApuLinea, Item


class TestApiCronogramaForzado(Base_):
    def _proyecto_con_mano_de_obra(self, n=6):
        pid = self.nuevo()["id"]
        mod = self.modulo(pid)
        # los ítems del proyecto en blanco se crean por la API; el APU con mano de obra se agrega directo en la base
        for k in range(n):
            r = self.item(mod["id"], f"ITEM {k}", "m2", "10")
            self.assertEqual(r.status_code, 201, r.text)
        with self.S() as db:
            for it in db.query(Item).all():
                apu = Apu(proyecto_id=pid, nombre=it.descripcion, unidad="m2")
                apu.lineas.append(ApuLinea(tipo="mano_obra", descripcion="Peón", unidad="h", cantidad=2, precio_unitario=12,
                                           origen_dato="manual", origen_rendimiento="manual", estado="completo"))
                db.add(apu)
                db.flush()
                it.apu_id = apu.id
            db.commit()
        return pid

    def _cuerpo(self, **kw):
        base = dict(fecha_inicio="2026-12-07", personas_por_defecto=1)
        base.update(kw)
        return base

    def test_equilibrado_responde_con_limites_y_sin_aviso_de_forzado(self):
        pid = self._proyecto_con_mano_de_obra()
        r = self.c.post(f"/proyectos/{pid}/cronograma", json=self._cuerpo(objetivo="equilibrado"))
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertEqual(out["objetivo"], "equilibrado")
        self.assertIsNotNone(out["plazo_info"])
        self.assertIsNone(out["forzado"])

    def test_bajar_el_rendimiento_devuelve_el_aviso_de_forzado(self):
        pid = self._proyecto_con_mano_de_obra()
        r = self.c.post(f"/proyectos/{pid}/cronograma", json=self._cuerpo(objetivo="cumplir_plazo", plazo_maximo=200, rendimiento_pct=40))
        self.assertEqual(r.status_code, 200, r.text)
        f = r.json()["forzado"]
        self.assertIsNotNone(f)
        self.assertEqual(f["alertas"][0]["nivel"], "alta")
        self.assertTrue(any("Bs" in c["despues"] for c in f["cambios"]))  # estima el sobrecosto con los precios del APU

    def test_valores_fuera_de_rango_se_rechazan(self):
        pid = self._proyecto_con_mano_de_obra(2)
        self.assertEqual(self.c.post(f"/proyectos/{pid}/cronograma", json=self._cuerpo(rendimiento_pct=5)).status_code, 422)
        self.assertEqual(self.c.post(f"/proyectos/{pid}/cronograma", json=self._cuerpo(objetivo="inventado")).status_code, 422)

    def test_el_pdf_acepta_papel_y_escala_y_rechaza_valores_invalidos(self):
        pid = self._proyecto_con_mano_de_obra()
        for papel, escala in (("carta", "auto"), ("a3", "semanas"), ("oficio", "dias"), ("tabloide", "una_hoja")):
            r = self.c.post(f"/proyectos/{pid}/cronograma/pdf", json=self._cuerpo(papel=papel, escala=escala, rendimiento_pct=20))
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.headers["content-type"], "application/pdf")
            with pdfplumber.open(io.BytesIO(r.content)) as doc:
                self.assertGreaterEqual(len(doc.pages), 1)
        self.assertEqual(self.c.post(f"/proyectos/{pid}/cronograma/pdf", json=self._cuerpo(papel="pliego")).status_code, 422)

    def test_el_excel_con_cronograma_se_sigue_generando(self):
        pid = self._proyecto_con_mano_de_obra(3)
        r = self.c.post(f"/proyectos/{pid}/exportar", json={"cronograma": self._cuerpo(objetivo="equilibrado")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreater(len(r.content), 1000)


if __name__ == "__main__":
    unittest.main()
