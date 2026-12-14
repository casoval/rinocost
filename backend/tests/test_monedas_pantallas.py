"""Pantallas del proyecto que reciben montos (Ajustar presupuesto, Preguntas) en la moneda del proyecto: lo escrito se pasa a bolivianos con el
cambio congelado, el motor trabaja como siempre y los mensajes salen en la misma moneda."""
import unittest
from decimal import Decimal

from tests.test_monedas_api import BaseMonedas, HAY
from tests import test_monedas_exportar as _exp  # módulo, no la clase: así no se vuelven a correr sus pruebas aquí

D = Decimal

if HAY:
    from sqlalchemy import select
    from app.db.models import ApuLinea


@unittest.skipUnless(_exp.TODO, "Faltan dependencias.")
class AjusteEnMoneda(BaseMonedas):
    armar = _exp.ExportarEnMoneda.armar  # el mismo proyecto de ejemplo (sin heredar sus pruebas)
    bob = _exp.ExportarEnMoneda.bob

    def simular(self, pid, **cuerpo):
        return self.ok(self.ana.post(f"/proyectos/{pid}/ajuste/simular", json=cuerpo))

    def test_meta_en_dolares_equivale_a_la_meta_en_bolivianos(self):
        pid, _, _ = self.armar("12")
        total = D(self.bob(pid)["total"])
        meta_usd = (total / 12 * D("0.9")).quantize(D("0.01"))
        en_usd = self.simular(pid, moneda="USD", meta={"tipo": "total", "direccion": "bajar", "valor": str(meta_usd)}, palancas={"precio:material": {}})
        en_bob = self.simular(pid, meta={"tipo": "total", "direccion": "bajar", "valor": str(meta_usd * 12)}, palancas={"precio:material": {}})
        self.assertEqual(en_usd["total_despues"], en_bob["total_despues"])
        self.assertEqual(D(en_usd["meta"]["objetivo"]), meta_usd * 12)  # el objetivo viaja en bolivianos
        self.assertTrue(en_usd["meta"]["alcanzada"])

    def test_los_mensajes_salen_en_la_moneda_de_trabajo(self):
        pid, _, _ = self.armar("12")
        total = D(self.bob(pid)["total"])
        meta = (total / 12 * D("0.9")).quantize(D("0.01"))
        r = self.simular(pid, moneda="USD", meta={"tipo": "total", "direccion": "bajar", "valor": str(meta)}, palancas={"precio:material": {}})
        self.assertIn("US$", r["meta"]["mensaje"])
        self.assertNotIn("Bs", r["meta"]["mensaje"])
        r = self.simular(pid, meta={"tipo": "total", "direccion": "bajar", "valor": str(meta * 12)}, palancas={"precio:material": {}})
        self.assertIn("Bs", r["meta"]["mensaje"])
        self.assertNotIn("US$", r["meta"]["mensaje"])

    def test_precio_referencial_en_dolares(self):
        pid, _, _ = self.armar("12")
        total = D(self.bob(pid)["total"])
        ref_usd = (total / 12 * D("0.95")).quantize(D("0.01"))
        a = self.simular(pid, moneda="USD", meta={"tipo": "referencial", "valor": "0"}, precio_referencial=str(ref_usd), palancas={"precio:material": {}})
        b = self.simular(pid, meta={"tipo": "referencial", "valor": "0"}, precio_referencial=str(ref_usd * 12), palancas={"precio:material": {}})
        self.assertEqual(a["total_despues"], b["total_despues"])

    def test_los_porcentajes_no_se_convierten(self):
        pid, _, _ = self.armar("12")
        a = self.simular(pid, moneda="USD", meta={"tipo": "porcentaje", "direccion": "bajar", "valor": "5"}, palancas={"precio:material": {}})
        b = self.simular(pid, meta={"tipo": "porcentaje", "direccion": "bajar", "valor": "5"}, palancas={"precio:material": {}})
        self.assertEqual(a["total_despues"], b["total_despues"])

    def test_precio_de_un_recurso_en_dolares(self):
        pid, _, _ = self.armar("12")
        a = self.simular(pid, moneda="USD", recursos=[{"clave": self.clave(pid, "Cemento"), "precio": "10"}])
        b = self.simular(pid, recursos=[{"clave": self.clave(pid, "Cemento"), "precio": "120"}])
        self.assertEqual(a["total_despues"], b["total_despues"])

    def clave(self, pid, nombre):
        return next(r["clave"] for r in self.ok(self.ana.get(f"/proyectos/{pid}"))["recursos"] if r["nombre"] == nombre)

    def test_aplicar_deja_los_precios_en_bolivianos(self):
        pid, _, _ = self.armar("12")
        total = D(self.bob(pid)["total"])
        meta = (total / 12 * D("0.9")).quantize(D("0.01"))
        self.ok(self.ana.post(f"/proyectos/{pid}/ajuste/aplicar", json={"moneda": "USD", "copia_previa": False,
                "meta": {"tipo": "total", "direccion": "bajar", "valor": str(meta)}, "palancas": {"precio:material": {}}}))
        nuevo = D(self.bob(pid)["total"])
        self.assertLessEqual(nuevo, meta * 12)
        self.assertGreater(nuevo, meta * 12 * D("0.97"))  # llegó cerca de la meta (en bolivianos)

    def test_precio_referencial_escrito_en_dolares_se_guarda_en_bolivianos(self):
        pid, _, _ = self.armar("12")
        p = self.ok(self.ana.patch(f"/proyectos/{pid}", json={"precio_referencial": "1000", "moneda": "USD"}))
        self.assertEqual(p["precio_referencial"], "12000.00")
        p = self.ok(self.ana.patch(f"/proyectos/{pid}", json={"precio_referencial": "5000"}))  # sin moneda: bolivianos, como siempre
        self.assertEqual(p["precio_referencial"], "5000.00")
        p = self.ok(self.ana.patch(f"/proyectos/{pid}", json={"precio_referencial": ""}))
        self.assertIsNone(p["precio_referencial"])

    def test_hoja_b2_en_pantalla_trae_las_mismas_cifras_que_el_pdf(self):
        pid, iid, _ = self.armar("11.91")
        hoja = self.ok(self.ana.get(f"/proyectos/items/{iid}/hoja-b2"))
        self.assertEqual((hoja["moneda"]["codigo"], hoja["moneda"]["simbolo"]), ("USD", "US$"))
        esperado = _exp.convertir_proyecto(self.bob(pid), "USD", "11.91")["modulos"][0]["items"][0]["precio_unitario"]
        self.assertEqual(hoja["precio_adoptado"], esperado)  # el que aparece en el B-1 y en el PDF del B-2
        en_bs = self.ok(self.ana.get(f"/proyectos/items/{iid}/hoja-b2", params={"moneda": "BOB"}))
        self.assertEqual(en_bs["moneda"]["codigo"], "BOB")
        self.assertGreater(D(en_bs["precio_adoptado"]), D(hoja["precio_adoptado"]) * 10)
        self.err(self.ana.get(f"/proyectos/items/{iid}/hoja-b2", params={"moneda": "EUR"}))

    def test_hoja_b2_de_proyecto_en_bolivianos_sin_cambios(self):
        pid, iid, _ = self.armar(tc=None)
        self.assertEqual(self.ok(self.ana.get(f"/proyectos/items/{iid}/hoja-b2"))["moneda"], {"codigo": "BOB", "simbolo": "Bs"})

    def test_moneda_desconocida_es_422(self):
        pid, _, _ = self.armar("12")
        self.err(self.ana.post(f"/proyectos/{pid}/ajuste/simular", json={"moneda": "XXX", "meta": {"tipo": "total", "valor": "5"}}))


@unittest.skipUnless(HAY, "Faltan dependencias.")
class PreguntasEnMoneda(BaseMonedas):
    def armar(self):
        pid, iid = self.proyecto_con_item()
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "material", "descripcion": "Cemento", "unidad": "Bolsa", "cantidad": "2"}))
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        return pid, iid

    def pregunta_de(self, pid, nombre):
        qs = self.ok(self.ana.get(f"/proyectos/{pid}/preguntas"))["preguntas"]
        return next(q for q in qs if nombre in q["titulo"])

    def test_el_precio_escrito_en_dolares_se_guarda_en_bolivianos_con_su_origen(self):
        pid, iid = self.armar()
        q = self.pregunta_de(pid, "Cemento")
        self.ok(self.ana.post(f"/proyectos/{pid}/preguntas/responder", json={"id": q["id"], "opcion": "nuevo", "valor": "5", "moneda": "USD"}))
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.descripcion == "Cemento")).first()
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, D(str(l.monto_origen))), (D("60"), "USD", D("5")))

    def test_el_precio_recordado_para_otros_proyectos_queda_en_bolivianos(self):
        pid, iid = self.armar()
        q = self.pregunta_de(pid, "Cemento")
        self.ok(self.ana.post(f"/proyectos/{pid}/preguntas/responder", json={"id": q["id"], "opcion": "nuevo", "valor": "5", "moneda": "USD"}))
        from app.db.models import Confirmacion  # lo que se recuerda: bolivianos, nunca dólares
        with self.S() as db:
            filas = db.scalars(select(Confirmacion)).all()
            precios = [f for f in filas if f.dato == "precio"]
            self.assertTrue(precios and all(D(str(f.valor)) == D("60") for f in precios))

    def test_sin_moneda_se_interpreta_en_bolivianos(self):
        pid, iid = self.armar()
        q = self.pregunta_de(pid, "Cemento")
        self.ok(self.ana.post(f"/proyectos/{pid}/preguntas/responder", json={"id": q["id"], "opcion": "nuevo", "valor": "5"}))
        with self.S() as db:
            l = db.scalars(select(ApuLinea).where(ApuLinea.descripcion == "Cemento")).first()
            self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen), (D("5"), None))


if __name__ == "__main__":
    unittest.main()
