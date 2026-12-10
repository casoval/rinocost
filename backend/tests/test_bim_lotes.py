"""Importación por lotes (camino del navegador) y límites de tamaño.

Lo central: el MISMO modelo importado por el navegador (valores crudos + factor) y por el servidor (leyendo el archivo)
debe dar el mismo resumen y los mismos avisos. Además: Decimal, repetidos, estados, validaciones y límites.
"""
import os
import tempfile
import threading
import unittest

from tests.test_bim_ifc import HAY, construir_ifc

if HAY:
    from fastapi.testclient import TestClient

    from app.auth.pruebas import usuario_de_prueba
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.api import bim as api_bim
    from app.db.base import Base
    from app.db.session import get_db
    from app.importers.ifc_parser import leer_ifc
    from app.main import app

HUELLA = "a" * 64
HUELLA2 = "b" * 64


def el(gid, clase="IfcWall", nivel="N1", cantidades=None, **kw):
    return {"global_id": gid, "clase": clase, "nombre": kw.get("nombre", gid), "tipo": kw.get("tipo", "T1"), "nivel": nivel,
            "materiales": kw.get("materiales", []), "cantidades": cantidades if cantidades is not None else []}


def q(nombre, valor, tipo="area", factor=1.0, conjunto="BaseQuantities"):
    return {"conjunto": conjunto, "nombre": nombre, "tipo": tipo, "valor": valor, "factor": factor}


class Base_(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)  # entra como una persona de prueba: el inicio de sesión se prueba en test_auth
        self.c = TestClient(app)
        self.pid = self.c.post("/proyectos", json={"nombre": "Casa"}).json()["id"]
        self.base = f"/proyectos/{self.pid}/bim"

    def tearDown(self):
        app.dependency_overrides.clear()

    def abrir(self, huella=HUELLA, archivo="m.ifc"):
        return self.c.post(f"{self.base}/importaciones", json={"archivo": archivo, "huella": huella, "esquema": "IFC4", "unidad_longitud": "MILLIMETRE"})

    def lote(self, mid, elementos):
        return self.c.post(f"{self.base}/{mid}/lote", json={"elementos": elementos})

    def finalizar(self, mid, **cuerpo):
        return self.c.post(f"{self.base}/{mid}/finalizar", json=cuerpo) if cuerpo else self.c.post(f"{self.base}/{mid}/finalizar")


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class FlujoPorLotes(Base_):
    def test_flujo_completo_estados_y_resumen(self):
        r = self.abrir()
        self.assertEqual(r.status_code, 201, r.text)
        mid = r.json()["id"]
        self.assertEqual((r.json()["estado"], r.json()["origen"], r.json()["elementos"]), ("importando", "navegador", 0))
        self.assertEqual(self.c.get(f"{self.base}/{mid}/resumen").status_code, 409)  # parcial: no se muestra
        self.assertEqual(self.c.get(f"{self.base}/{mid}/elementos").status_code, 409)
        a = self.lote(mid, [el("g1", cantidades=[q("NetSideArea", 10.0)]), el("g2", cantidades=[q("NetSideArea", 20.0)])])
        b = self.lote(mid, [el("g3", cantidades=[q("NetSideArea", 5.5)])])
        self.assertEqual(a.json(), {"recibidos": 2, "guardados": 2, "repetidos": 0, "total": 2})
        self.assertEqual(b.json()["total"], 3)
        f = self.finalizar(mid)
        self.assertEqual((f.status_code, f.json()["estado"], f.json()["elementos"], f.json()["avisos"]), (200, "listo", 3, []))
        g = self.c.get(f"{self.base}/{mid}/resumen").json()
        self.assertEqual(g[0]["cantidades"][0]["total"], 35.5)

    def test_mismo_modelo_por_navegador_y_por_servidor_da_lo_mismo(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "casa.ifc")
            construir_ifc(ruta)  # en milímetros
            with open(ruta, "rb") as fh:
                srv_id = self.c.post(self.base, files={"archivo": ("casa.ifc", fh, "application/octet-stream")}).json()["id"]
            leido = leer_ifc(ruta)
        # El navegador mandaría el valor CRUDO (mm) y el factor 0,001; aquí lo reconstruimos desde lo leído.
        elementos = []
        for e in leido.elementos:
            cants = []
            for c in e.cantidades:
                if c.tipo == "longitud":
                    cants.append(q(c.nombre, c.valor * 1000, "longitud", 0.001, c.conjunto))
                else:
                    cants.append(q(c.nombre, c.valor, c.tipo, 1.0, c.conjunto))
            elementos.append({"global_id": e.global_id, "clase": e.clase, "nombre": e.nombre, "tipo": e.tipo, "nivel": e.nivel,
                              "materiales": e.materiales, "cantidades": cants})
        nav_id = self.abrir().json()["id"]
        self.assertEqual(self.lote(nav_id, elementos).status_code, 200)
        self.finalizar(nav_id)
        resumen = lambda i: self.c.get(f"{self.base}/{i}/resumen").json()
        self.assertEqual(resumen(nav_id), resumen(srv_id))
        modelos = {m["id"]: m for m in self.c.get(self.base).json()}
        self.assertEqual(modelos[nav_id]["avisos"], modelos[srv_id]["avisos"])  # mismos avisos, calculados por el servidor
        self.assertEqual(modelos[nav_id]["elementos"], modelos[srv_id]["elementos"])

    def test_conversion_con_decimal_y_redondeo_half_up(self):
        mid = self.abrir().json()["id"]
        self.lote(mid, [el("g1", cantidades=[
            q("Largo", 4000.0, "longitud", 0.001), q("Bruta", 0.1, "area", 3.0), q("Medio", 1.00005, "area", 1.0),
            q("Peso", 2.5, "peso", 1000.0), q("N", 3, "conteo", 1.0)])])
        self.finalizar(mid)
        cant = {c["nombre"]: c for c in self.c.get(f"{self.base}/{mid}/elementos").json()["elementos"][0]["cantidades"]}
        self.assertEqual(cant["Largo"]["valor"], 4.0)
        self.assertEqual(cant["Bruta"]["valor"], 0.3)  # con float sería 0,30000000000000004
        self.assertEqual(cant["Medio"]["valor"], 1.0001)  # half-up, no half-even
        self.assertEqual((cant["Peso"]["valor"], cant["Peso"]["unidad"]), (2500.0, "kg"))
        self.assertEqual((cant["N"]["valor"], cant["N"]["unidad"]), (3.0, "u"))
        self.assertEqual(cant["Largo"]["unidad"], "m")  # la unidad la pone el servidor según el tipo

    def test_repetidos_en_el_lote_y_entre_lotes_se_cuentan_y_se_avisan(self):
        mid = self.abrir().json()["id"]
        a = self.lote(mid, [el("g1", cantidades=[q("A", 1.0)]), el("g1", cantidades=[q("A", 99.0)]), el("g2", cantidades=[q("A", 2.0)])])
        b = self.lote(mid, [el("g2", cantidades=[q("A", 77.0)]), el("g3", cantidades=[q("A", 3.0)])])
        self.assertEqual((a.json()["guardados"], a.json()["repetidos"]), (2, 1))
        self.assertEqual((b.json()["guardados"], b.json()["repetidos"], b.json()["total"]), (1, 1, 3))
        avisos = self.finalizar(mid).json()["avisos"]
        self.assertEqual([(x["nivel"], x["cantidad"]) for x in avisos], [("advertencia", 2)])
        self.assertIn("GlobalId", avisos[0]["mensaje"])
        total = self.c.get(f"{self.base}/{mid}/resumen").json()[0]["cantidades"][0]["total"]
        self.assertEqual(total, 6.0)  # 1 + 2 + 3: la primera ocurrencia gana

    def test_avisos_sin_cantidades_y_sin_nivel_los_calcula_el_servidor(self):
        mid = self.abrir().json()["id"]
        self.lote(mid, [el("g1", "IfcColumn"), el("g2", "IfcColumn"), el("g3", "IfcWall", nivel=None, cantidades=[q("A", 1.0)])])
        textos = {a["nivel"]: a for a in self.finalizar(mid, cantidades_con_unidad_propia=4).json()["avisos"]}
        self.assertIn("2 de 3 elementos no traen cantidades (IfcColumn: 2)", textos["advertencia"]["mensaje"])
        mensajes = " | ".join(a["mensaje"] for a in self.finalizar_avisos(mid))
        self.assertIn("1 elemento no está asignado a ningún nivel", mensajes)
        self.assertIn("4 cantidades traen su propia unidad", mensajes)

    def finalizar_avisos(self, mid):
        return next(m for m in self.c.get(self.base).json() if m["id"] == mid)["avisos"]

    def test_los_avisos_concuerdan_en_singular_y_plural(self):
        from app.importers.ifc_comun import construir_avisos

        uno = " ".join(a["mensaje"] for a in construir_avisos(5, {"IfcWall": 1}, 1, 1, 1))
        for frase in ("1 de 5 elementos no trae cantidades", "1 cantidad trae su propia unidad; se convirtió con ella",
                      "1 elemento no está asignado a ningún nivel", "1 elemento repetía un GlobalId ya leído y se ignoró"):
            self.assertIn(frase, uno)
        varios = " ".join(a["mensaje"] for a in construir_avisos(9, {"IfcWall": 2, "IfcSlab": 1}, 3, 2, 4))
        for frase in ("3 de 9 elementos no traen cantidades", "4 cantidades traen su propia unidad; se convirtieron con ella",
                      "3 elementos no están asignados a ningún nivel", "2 elementos repetían un GlobalId ya leído y se ignoraron"):
            self.assertIn(frase, varios)

    def test_modelo_vacio_es_error(self):
        mid = self.abrir().json()["id"]
        avisos = self.finalizar(mid).json()["avisos"]
        self.assertEqual(avisos[0]["nivel"], "error")


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class EstadosYRepetidos(Base_):
    def test_no_se_agrega_ni_se_finaliza_dos_veces(self):
        mid = self.abrir().json()["id"]
        self.lote(mid, [el("g1")])
        self.assertEqual(self.finalizar(mid).status_code, 200)
        self.assertEqual(self.lote(mid, [el("g2")]).status_code, 409)
        self.assertEqual(self.finalizar(mid).status_code, 409)

    def test_mismo_archivo_ya_terminado_es_409(self):
        mid = self.abrir().json()["id"]
        self.finalizar(mid)
        r = self.abrir(archivo="copia.ifc")
        self.assertEqual(r.status_code, 409)
        self.assertIn("ya está cargado", r.json()["detail"])

    def test_importacion_a_medias_se_reemplaza_al_reintentar(self):
        viejo = self.abrir().json()["id"]
        self.lote(viejo, [el("g1")])  # se cortó antes de finalizar
        nuevo = self.abrir().json()["id"]
        # (con SQLite el id puede reutilizarse: justamente por eso no debe quedar nada del intento anterior)
        modelos = self.c.get(self.base).json()
        self.assertEqual([(m["id"], m["elementos"]) for m in modelos], [(nuevo, 0)])
        self.assertEqual(self.lote(nuevo, [el("g1")]).json()["guardados"], 1)  # y no hereda lo del intento anterior

    def test_modelo_de_otro_proyecto_o_inexistente(self):
        mid = self.abrir().json()["id"]
        otro = self.c.post("/proyectos", json={"nombre": "Otra"}).json()["id"]
        self.assertEqual(self.c.post(f"/proyectos/{otro}/bim/{mid}/lote", json={"elementos": [el("g1")]}).status_code, 404)
        self.assertEqual(self.c.post(f"{self.base}/9999/finalizar").status_code, 404)
        self.assertEqual(self.c.post("/proyectos/9999/bim/importaciones", json={"archivo": "a.ifc", "huella": HUELLA}).status_code, 404)

    def test_borrar_un_modelo_a_medias(self):
        mid = self.abrir().json()["id"]
        self.lote(mid, [el("g1")])
        self.assertEqual(self.c.delete(f"{self.base}/{mid}").status_code, 204)
        self.assertEqual(self.c.get(self.base).json(), [])


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class Validaciones(Base_):
    def setUp(self):
        super().setUp()
        self.mid = self.abrir().json()["id"]

    def malo(self, **cambios):
        e = el("g1", cantidades=[q("A", 1.0)])
        e.update(cambios)
        return self.lote(self.mid, [e])

    def test_rechaza_lo_que_no_es_valido(self):
        self.assertEqual(self.abrir(huella="xyz").status_code, 422)  # huella no es SHA-256
        self.assertEqual(self.c.post(f"{self.base}/{self.mid}/lote", json={"elementos": []}).status_code, 422)
        self.assertEqual(self.malo(clase="Muro").status_code, 422)  # no es una clase IFC
        self.assertEqual(self.malo(global_id="x" * 23).status_code, 422)
        self.assertEqual(self.malo(cantidades=[q("A", 1.0, tipo="tiempo")]).status_code, 422)
        self.assertEqual(self.malo(cantidades=[q("A", 1.0, factor=0)]).status_code, 422)
        self.assertEqual(self.malo(cantidades=[q("A", 1.0, factor=-1)]).status_code, 422)
        self.assertEqual(self.malo(cantidades=[q("A", 1e20)]).status_code, 422)
        for token in ("NaN", "Infinity", "-Infinity"):  # JSON crudo: así llegaría de un cliente que no pasa por JSON.stringify
            cuerpo = ('{"elementos":[{"global_id":"g1","clase":"IfcWall","cantidades":'
                      '[{"conjunto":"c","nombre":"n","tipo":"area","valor":%s,"factor":1}]}]}' % token)
            r = self.c.post(f"{self.base}/{self.mid}/lote", content=cuerpo, headers={"content-type": "application/json"})
            self.assertEqual(r.status_code, 422, token)
        self.assertEqual(self.c.get(f"{self.base}").json()[0]["elementos"], 0)  # ningún lote malo dejó nada guardado

    def test_nombres_largos_se_recortan_sin_romper(self):
        r = self.malo(nombre="n" * 900, tipo="t" * 900, nivel="v" * 900)
        self.assertEqual(r.status_code, 200, r.text)
        self.finalizar(self.mid)
        e = self.c.get(f"{self.base}/{self.mid}/elementos").json()["elementos"][0]
        self.assertEqual((len(e["nombre"]), len(e["tipo"]), len(e["nivel"])), (255, 255, 120))

    def test_tope_de_elementos_por_modelo(self):
        anterior = api_bim.MAX_ELEMENTOS_MODELO
        api_bim.MAX_ELEMENTOS_MODELO = 3
        try:
            self.assertEqual(self.lote(self.mid, [el("g1"), el("g2")]).status_code, 200)
            r = self.lote(self.mid, [el("g3"), el("g4")])
            self.assertEqual(r.status_code, 409)
            self.assertIn("máximo de 3 elementos", r.json()["detail"])
            self.assertEqual(self.lote(self.mid, [el("g3")]).json()["total"], 3)  # lo que cabe, sí
        finally:
            api_bim.MAX_ELEMENTOS_MODELO = anterior

    def test_lote_mas_grande_que_el_maximo_es_422(self):
        r = self.lote(self.mid, [el(f"g{i}") for i in range(api_bim.MAX_LOTE + 1)])
        self.assertEqual(r.status_code, 422)


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class LimitesDeSubida(Base_):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = os.path.join(self.tmp.name, "casa.ifc")
        construir_ifc(self.ruta)
        self.tam = os.path.getsize(self.ruta)

    def tearDown(self):
        self.tmp.cleanup()
        super().tearDown()

    def subir(self):
        with open(self.ruta, "rb") as fh:
            return self.c.post(self.base, files={"archivo": ("casa.ifc", fh, "application/octet-stream")})

    def test_valores_por_defecto_son_los_documentados(self):
        self.assertEqual(api_bim.MAX_BYTES, 200 * 1024 * 1024)
        self.assertEqual(api_bim.MAX_ELEMENTOS_MODELO, 500_000)
        self.assertEqual(api_bim.MAX_LOTE, 5000)

    def test_archivo_mayor_al_maximo_es_413_y_sugiere_el_navegador(self):
        anterior = api_bim.MAX_BYTES
        api_bim.MAX_BYTES = self.tam // 2
        try:
            r = self.subir()
        finally:
            api_bim.MAX_BYTES = anterior
        self.assertEqual(r.status_code, 413)
        self.assertIn("navegador", r.json()["detail"])
        self.assertEqual(self.c.get(self.base).json(), [])

    def test_importacion_pesada_en_curso_responde_503(self):
        anterior, api_bim._ESPERA_SEG = api_bim._ESPERA_SEG, 0
        api_bim._SEMAFORO.acquire()  # simula otra importación en curso
        try:
            r = self.subir()
        finally:
            api_bim._SEMAFORO.release()
            api_bim._ESPERA_SEG = anterior
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.headers.get("retry-after"), "120")
        self.assertEqual(self.subir().status_code, 201)  # liberado el cupo, entra


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class CancelacionEnCarrera(unittest.TestCase):
    """El navegador cancela (y borra el modelo) mientras un lote o el cierre todavía viajan: debe ser un error claro (409),
    nunca un 500. Se necesitan claves foráneas activas, como en producción (SQLite lo hace en app/db/session.py)."""

    def setUp(self):
        from app.db.models import Proyecto
        from app.services import bim as srv

        self.srv = srv
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        event.listen(e, "connect", lambda c, _r: c.execute("PRAGMA foreign_keys=ON"))
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)
        with self.S() as db:
            db.add(Proyecto(nombre="P"))
            db.commit()
        self.db1, self.db2 = self.S(), self.S()  # dos sesiones: la del lote en vuelo y la de la cancelación
        self.modelo = srv.crear_importacion(self.db1, 1, "m.ifc", HUELLA, "IFC4", "METRE")

    def tearDown(self):
        self.db1.close()
        self.db2.close()

    def cancelar(self):
        otro = self.db2.get(type(self.modelo), self.modelo.id)
        self.srv.borrar_modelo(self.db2, otro)
        self.db2.commit()

    def test_lote_que_llega_tras_cancelar(self):
        self.cancelar()
        with self.assertRaises(self.srv.ImportacionInvalida) as c:
            self.srv.agregar_lote(self.db1, self.modelo, [el("g1", cantidades=[q("A", 1.0)])], 1000)
        self.assertIn("se canceló", str(c.exception))
        self.db1.execute(__import__("sqlalchemy").text("select 1"))  # la sesión sigue utilizable tras el rollback

    def test_cierre_que_llega_tras_cancelar(self):
        self.cancelar()
        with self.assertRaises(self.srv.ImportacionInvalida):
            self.srv.finalizar_importacion(self.db1, self.modelo)


if __name__ == "__main__":
    unittest.main()
