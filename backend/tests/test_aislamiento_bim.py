"""Aislamiento de lo que llegó con la rama principal después de las cuentas: modelos BIM, vínculos con ítems y archivos .rino/.DDP.

Ana arma un proyecto con un modelo BIM y un vínculo; Beto (otra cuenta) intenta verlos, cambiarlos, borrarlos y enlazarlos.
"""
import unittest

from tests.test_aislamiento import HAY_DEPS, SECRETO, Base_

HUELLA = "a" * 64


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestBimAislado(Base_):
    def modelo_de_ana(self):
        a = self.ana
        p = self.ok(a.post("/proyectos", json={"nombre": f"Proyecto {SECRETO}"}))["id"]
        self.ok(a.post(f"/proyectos/{p}/modulos", json={"nombre": "M"}))
        mod = self.ok(a.get(f"/proyectos/{p}"))["modulos"][0]["id"]
        self.ok(a.post(f"/proyectos/modulos/{mod}/items", json={"descripcion": "Muro", "unidad": "m2", "cantidad": "10"}))
        item = self.ok(a.get(f"/proyectos/{p}"))["modulos"][0]["items"][0]["id"]
        m = self.ok(a.post(f"/proyectos/{p}/bim/importaciones", json={"archivo": f"{SECRETO}.ifc", "huella": HUELLA}))["id"]
        self.ok(a.post(f"/proyectos/{p}/bim/{m}/lote", json={"elementos": [
            {"global_id": "G1", "clase": "IfcWall", "nombre": SECRETO, "cantidades": [
                {"conjunto": "Qto", "nombre": "NetSideArea", "tipo": "area", "valor": 12.5, "factor": 1}]}]}))
        self.ok(a.post(f"/proyectos/{p}/bim/{m}/finalizar"))
        v = self.ok(a.post(f"/proyectos/{p}/bim/vinculos", json={"item_id": item, "modelo_id": m, "filtro": {"clases": ["IfcWall"]},
                                                                   "conjunto": "Qto", "nombre": "NetSideArea"}))["id"]
        return {"proyecto": p, "modelo": m, "item": item, "vinculo": v}

    def test_ana_usa_lo_suyo(self):
        d = self.modelo_de_ana()
        base = f"/proyectos/{d['proyecto']}/bim"
        self.assertEqual(len(self.ok(self.ana.get(base))), 1)
        self.assertIn(SECRETO, self.ana.get(f"{base}/{d['modelo']}/elementos").text)
        self.ok(self.ana.get(f"{base}/comparacion"))

    def test_beto_no_ve_nada_del_modelo_de_ana(self):
        d = self.modelo_de_ana()
        base = f"/proyectos/{d['proyecto']}/bim"
        for ruta in (base, f"{base}/{d['modelo']}/resumen", f"{base}/{d['modelo']}/elementos", f"{base}/{d['modelo']}/opciones",
                     f"{base}/{d['modelo']}/cobertura", f"{base}/{d['modelo']}/estados", f"{base}/comparacion"):
            r = self.beto.get(ruta)
            self.assertEqual(r.status_code, 404, f"{ruta} -> {r.status_code}")
            self.assertNotIn(SECRETO, r.text)

    def test_beto_no_puede_cambiar_ni_borrar_lo_de_ana(self):
        d = self.modelo_de_ana()
        base, b = f"/proyectos/{d['proyecto']}/bim", self.beto
        self.assertEqual(b.post(f"{base}/importaciones", json={"archivo": "x.ifc", "huella": "b" * 64}).status_code, 404)
        self.assertEqual(b.post(f"{base}/{d['modelo']}/lote", json={"elementos": [{"global_id": "G2", "clase": "IfcWall"}]}).status_code, 404)
        self.assertEqual(b.post(f"{base}/{d['modelo']}/finalizar").status_code, 404)
        self.assertEqual(b.delete(f"{base}/{d['modelo']}").status_code, 404)
        self.assertEqual(b.delete(f"{base}/vinculos/{d['vinculo']}").status_code, 404)
        self.assertEqual(b.post(f"{base}/vinculos/previsualizar", json={"modelo_id": d["modelo"], "filtro": {}}).status_code, 404)
        self.assertEqual(b.post(f"{base}/items/{d['item']}/aplicar-cantidad", json={}).status_code in (404, 422), True)
        # y lo de Ana sigue intacto
        self.assertEqual(len(self.ok(self.ana.get(base))), 1)
        self.ok(self.ana.get(f"{base}/comparacion"))

    def test_beto_no_puede_vincular_su_proyecto_con_el_modelo_o_item_de_ana(self):
        d = self.modelo_de_ana()
        pb = self.ok(self.beto.post("/proyectos", json={"nombre": "De Beto"}))["id"]
        r = self.beto.post(f"/proyectos/{pb}/bim/vinculos", json={"item_id": d["item"], "modelo_id": d["modelo"], "filtro": {}, "nombre": "x"})
        self.assertIn(r.status_code, (404, 409, 422), r.text)
        self.assertNotIn(SECRETO, r.text)
        self.assertEqual(self.ok(self.beto.get(f"/proyectos/{pb}/bim")), [])

    def test_el_aviso_de_copia_solo_lo_ve_su_dueno_y_no_nombra_lo_ajeno(self):
        """El aviso de «el .rino / el duplicado no llevan el modelo» incluye el NOMBRE del archivo del modelo: no debe filtrarse a otra cuenta."""
        from urllib.parse import unquote

        from fastapi.testclient import TestClient

        from app.main import app

        d = self.modelo_de_ana()
        ruta = f"/proyectos/{d['proyecto']}/bim/aviso-copia"
        r = self.ana.get(ruta)
        self.assertEqual(r.status_code, 200)
        self.assertIn(SECRETO, r.json()["aviso"])
        self.assertIn("1 vínculo", r.json()["aviso"])
        for destino in ("rino", "duplicado"):
            rb = self.beto.get(ruta, params={"destino": destino})
            self.assertEqual(rb.status_code, 404, destino)
            self.assertNotIn(SECRETO, rb.text)
        # el .rino de Ana avisa; el de Beto (su proyecto no tiene BIM) no menciona NADA de lo de Ana
        self.assertIn(SECRETO, unquote(self.ana.get(f"/archivos/{d['proyecto']}/rino").headers["x-avisos"]))
        pb = self.ok(self.beto.post("/proyectos", json={"nombre": "De Beto"}))["id"]
        rb = self.beto.get(f"/archivos/{pb}/rino")
        self.assertEqual(rb.status_code, 200)
        self.assertNotIn("x-avisos", rb.headers)
        self.assertIsNone(self.ok(self.beto.get(f"/proyectos/{pb}/bim/aviso-copia"))["aviso"])
        self.assertEqual(TestClient(app).get(ruta).status_code, 401)  # sin sesión, nada


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestArchivosAislados(Base_):
    def test_exportar_el_proyecto_ajeno_da_404(self):
        d = self.datos_de_ana()
        for ruta in (f"/archivos/{d['proyecto']}/rino", f"/archivos/{d['proyecto']}/ddp"):
            r = self.beto.get(ruta)
            self.assertEqual(r.status_code, 404, ruta)
            self.assertNotIn(SECRETO.encode(), r.content)
        self.assertEqual(self.ana.get(f"/archivos/{d['proyecto']}/rino").status_code, 200)

    def test_abrir_un_rino_lo_deja_a_nombre_de_quien_lo_abre(self):
        d = self.datos_de_ana()
        contenido = self.ana.get(f"/archivos/{d['proyecto']}/rino").content
        r = self.beto.post("/archivos/abrir", files={"archivo": ("copia.rino", contenido)})
        self.assertEqual(r.status_code, 201, r.text)
        nuevo = r.json()["id"]
        self.assertEqual(self.beto.get(f"/proyectos/{nuevo}").status_code, 200)
        self.assertEqual(self.ana.get(f"/proyectos/{nuevo}").status_code, 404)  # es de Beto, no de Ana
        self.assertEqual(len(self.ana.get("/proyectos").json()), 1)

    def test_sin_sesion_no_entra(self):
        from fastapi.testclient import TestClient
        from app.main import app
        anon = TestClient(app)
        self.assertEqual(anon.get("/archivos/1/rino").status_code, 401)
        self.assertEqual(anon.get("/proyectos/1/bim").status_code, 401)


if __name__ == "__main__":
    unittest.main()
