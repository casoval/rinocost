"""Vínculos entre elementos del IFC e ítems, comparación con el B-1, cobertura y «usar la cantidad del modelo».

Se usa la casa de prueba (frontend/src/bim/__fixtures__/casa3d.ifc), cuyos números se verifican a mano:
  muros: sur 6 m, este 4 m, norte 6 m, oeste 4 m, de 3 m de alto y 0,2 de espesor  -> área lateral 18+12+18+12 = 60 m², volumen 12 m³
  losas (2): 24 m² y 4,8 m³ cada una · columnas (3): 3 m de largo y 0,27 m³ cada una
  Planta baja: 4 muros, losa de entrepiso y 2 columnas · Planta alta: losa de cubierta y 1 columna
"""
import os
import unittest
from decimal import Decimal

from tests.test_bim_ifc import HAY

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "bim", "__fixtures__")
CASA3D = os.path.join(FIXTURES, "casa3d.ifc")
CASA = os.path.join(FIXTURES, "casa.ifc")
LISTO = HAY and os.path.exists(CASA3D)

if LISTO:
    from fastapi.testclient import TestClient

    from app.auth.pruebas import usuario_de_prueba
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.models import Item, Modulo
    from app.db.session import get_db
    from app.main import app
    from app.services import bim_vinculos as srv


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class Base_(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        event.listen(e, "connect", lambda c, _r: c.execute("PRAGMA foreign_keys=ON"))  # como en producción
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
        self.mod = self.c.post(f"/proyectos/{self.pid}/modulos", json={"nombre": "Obra gruesa"}).json()["modulos"][0]["id"]
        self.base = f"/proyectos/{self.pid}/bim"
        self.mid = self.subir(self.pid, CASA3D)

    def tearDown(self):
        app.dependency_overrides.clear()

    def subir(self, pid, ruta):
        with open(ruta, "rb") as fh:
            r = self.c.post(f"/proyectos/{pid}/bim", files={"archivo": (os.path.basename(ruta), fh, "application/octet-stream")})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def item(self, desc="Ítem", unidad="m2", cantidad="60", proyecto=None, bloqueado=False):
        """Ítem propio por la API, o ítem del B-1 (bloqueado) directo en la base."""
        if not bloqueado:
            r = self.c.post(f"/proyectos/modulos/{self.mod}/items", json={"descripcion": desc, "unidad": unidad, "cantidad": cantidad})
            self.assertEqual(r.status_code, 201, r.text)
            return max(i["id"] for m in r.json()["modulos"] for i in m["items"])
        with self.S() as db:
            modulo = db.get(Modulo, self.mod)
            it = Item(modulo_id=modulo.id, numero=900 + len(modulo.items), orden=900, descripcion=desc, descripcion_original=desc, unidad=unidad,
                      unidad_normalizada=srv.normalizar_unidad(unidad) if hasattr(srv, "normalizar_unidad") else unidad.lower(),
                      cantidad=Decimal(cantidad), cantidad_texto=cantidad, bloqueado=True, origen="b1")
            db.add(it)
            db.commit()
            return it.id

    def vincular(self, item_id, filtro, nombre, conjunto=None, factor=1, modelo=None, nota=None):
        return self.c.post(f"{self.base}/vinculos", json={"item_id": item_id, "modelo_id": modelo or self.mid, "filtro": filtro, "conjunto": conjunto,
                                                          "nombre": nombre, "factor": factor, "nota": nota})

    def fila(self, item_id):
        return next(f for f in self.c.get(f"{self.base}/comparacion").json()["items"] if f["item_id"] == item_id)

    def cantidad_en_base(self, item_id):
        with self.S() as db:
            it = db.get(Item, item_id)
            return it.cantidad, it.origen


MUROS = {"clases": ["IfcWall"]}


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class Calculo(Base_):
    def test_los_numeros_a_mano_de_la_casa(self):
        for clases, nombre, esperado in ((["IfcWall"], "NetSideArea", 60.0), (["IfcWall"], "NetVolume", 12.0), (["IfcSlab"], "NetArea", 48.0),
                                         (["IfcColumn"], "NetVolume", 0.81), (["IfcColumn"], "Length", 9.0)):
            r = self.c.post(f"{self.base}/vinculos/previsualizar", json={"modelo_id": self.mid, "filtro": {"clases": clases}, "nombre": nombre})
            self.assertEqual(r.json()["resultado"]["cantidad"], esperado, (clases, nombre))

    def test_previsualizar_dice_que_cantidades_hay_y_en_cuantos_elementos(self):
        r = self.c.post(f"{self.base}/vinculos/previsualizar", json={"modelo_id": self.mid, "filtro": MUROS}).json()
        self.assertEqual(r["elementos"], 4)
        self.assertIsNone(r["resultado"])
        q = {c["nombre"]: c for c in r["cantidades"]}
        self.assertEqual((q["NetSideArea"]["total"], q["NetSideArea"]["en_elementos"], q["NetSideArea"]["unidad"]), (60.0, 4, "m2"))
        self.assertEqual(q["__elementos__"]["total"], 4.0)  # contar elementos siempre se ofrece

    def test_filtros_por_nivel_tipo_material_y_elementos_sueltos(self):
        def total(filtro, nombre):
            return self.c.post(f"{self.base}/vinculos/previsualizar", json={"modelo_id": self.mid, "filtro": filtro, "nombre": nombre}).json()["resultado"]["cantidad"]
        self.assertEqual(total({"clases": ["IfcColumn"], "niveles": ["Planta alta"]}, "__elementos__"), 1.0)
        self.assertEqual(total({"clases": ["IfcColumn"], "niveles": ["Planta baja"]}, "__elementos__"), 2.0)
        self.assertEqual(total({"tipos": ["Muro ladrillo 12 cm"]}, "NetSideArea"), 60.0)
        self.assertEqual(total({"materiales": ["Ladrillo"]}, "__elementos__"), 4.0)  # el material lo heredan los muros de su tipo
        self.assertEqual(total({"tipos": [""], "clases": ["IfcSlab"]}, "__elementos__"), 2.0)  # "" = sin tipo
        elementos = self.c.get(f"{self.base}/{self.mid}/elementos", params={"clase": "IfcWall", "limite": 2}).json()["elementos"]
        gids = [e["global_id"] for e in elementos]
        self.assertEqual(total({"global_ids": gids}, "NetSideArea"), sum(c["valor"] for e in elementos for c in e["cantidades"] if c["nombre"] == "NetSideArea"))
        self.assertEqual(total({"global_ids": ["NOEXISTE"]}, "__elementos__"), 0.0)

    def test_el_factor_multiplica(self):
        it = self.item("Revoque de muros (ambas caras)", "m2", "120")
        self.assertEqual(self.vincular(it, MUROS, "NetSideArea", factor=2).status_code, 201)
        self.assertEqual(self.fila(it)["cantidad_modelo"], 120.0)
        self.assertEqual(self.fila(it)["estado"], "coincide")

    def test_unidad_compatible_o_se_dice_que_no(self):
        for unidad, nombre, esperado in (("m2", "NetSideArea", 60.0), ("m3", "NetVolume", 12.0), ("ml", "Length", 20.0), ("pza", "__elementos__", 4.0)):
            it = self.item(f"Ítem {unidad}", unidad, "1")
            self.assertEqual(self.vincular(it, MUROS, nombre).status_code, 201, unidad)
            self.assertEqual(self.fila(it)["cantidad_modelo"], esperado, unidad)
        malo = self.item("Muro en m3 pero con área", "m3", "12")
        self.vincular(malo, MUROS, "NetSideArea")
        f = self.fila(malo)
        self.assertEqual((f["estado"], f["cantidad_modelo"], f["diferencia"]), ("revisar", None, None))  # no se inventa una diferencia
        self.assertIn("no se pueden comparar", f["vinculos"][0]["aviso"])

    def test_kilos_a_toneladas(self):
        self.assertEqual(srv.factor_a_unidad("peso", "tn"), Decimal("0.001"))
        self.assertEqual(srv.factor_a_unidad("peso", "kg"), Decimal(1))
        self.assertIsNone(srv.factor_a_unidad("area", "m3"))
        self.assertIsNone(srv.factor_a_unidad("longitud", "glb"))

    def test_cantidad_que_algunos_elementos_no_traen(self):
        casa = self.subir(self.pid, CASA)  # tiene una columna sin ninguna cantidad
        it = self.item("Hormigón", "m3", "3,6")
        self.vincular(it, {"clases": ["IfcWall", "IfcColumn"]}, "NetVolume", modelo=casa)
        v = self.fila(it)["vinculos"][0]
        self.assertEqual((v["cantidad"], v["elementos"], v["con_cantidad"], v["sin_cantidad"]), (3.6, 3, 2, 1))
        self.assertIn("1 de 3 elementos no traen", v["aviso"])  # nada se completa en silencio
        sola = self.item("Columna sola", "m3", "1")
        self.vincular(sola, {"clases": ["IfcColumn"]}, "NetVolume", modelo=casa)
        f = self.fila(sola)
        self.assertEqual((f["estado"], f["cantidad_modelo"]), ("revisar", None))  # ninguna trae: no es «0», es «no se sabe»

    def test_filtro_que_no_encuentra_nada_es_cero_con_aviso(self):
        it = self.item("Puertas", "pza", "5")
        self.vincular(it, {"clases": ["IfcDoor"]}, "__elementos__")
        f = self.fila(it)
        self.assertEqual((f["cantidad_modelo"], f["estado"]), (0.0, "difiere_mucho"))
        self.assertIn("Ningún elemento", f["vinculos"][0]["aviso"])


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class Comparacion(Base_):
    def estado(self, b1, esperado, dif=None, pct=None):
        it = self.item("Muro", "m2", b1) if b1 is not None else self.item("Muro sin cantidad", "m2", "")
        self.vincular(it, MUROS, "NetSideArea")
        f = self.fila(it)
        self.assertEqual(f["estado"], esperado, f"B-1={b1}")
        if dif is not None:
            self.assertEqual((f["diferencia"], f["porcentaje"]), (dif, pct))

    def test_semaforo(self):
        self.estado("60", "coincide", 0.0, 0.0)
        self.estado("59", "coincide", 1.0, 1.69)  # 1,69 % ≤ 2 %
        self.estado("58", "difiere_poco", 2.0, 3.45)
        self.estado("66", "difiere_poco", -6.0, -9.09)  # el modelo es MENOR que el B-1: diferencia negativa
        self.estado("50", "difiere_mucho", 10.0, 20.0)
        self.estado(None, "sin_b1")

    def test_los_umbrales_se_informan(self):
        r = self.c.get(f"{self.base}/comparacion").json()
        self.assertEqual(r["umbrales"], {"coincide": 2.0, "poco": 10.0})

    def test_los_items_sin_vinculo_aparecen_y_el_resumen_suma(self):
        a, b, c = self.item("A", "m2", "60"), self.item("B", "m2", "10"), self.item("C", "m3", "1")
        self.vincular(a, MUROS, "NetSideArea")
        self.vincular(b, MUROS, "NetSideArea")
        r = self.c.get(f"{self.base}/comparacion").json()
        res = r["resumen"]
        self.assertEqual((res["items"], res["vinculados"], res["coincide"], res["difiere_mucho"], res["sin_vinculo"]), (3, 2, 1, 1, 1))
        self.assertEqual(sum(res[e] for e in srv.ESTADOS), res["items"])
        self.assertEqual(self.fila(c)["estado"], "sin_vinculo")

    def test_dos_vinculos_en_un_item_se_suman(self):
        it = self.item("Hormigón total", "m3", "17,61")
        self.vincular(it, {"clases": ["IfcWall"]}, "NetVolume")  # 12
        self.vincular(it, {"clases": ["IfcSlab"]}, "NetVolume")  # 9,6
        self.vincular(it, {"clases": ["IfcColumn"]}, "NetVolume")  # 0,81
        f = self.fila(it)
        self.assertEqual((f["cantidad_modelo"], len(f["vinculos"])), (22.41, 3))
        self.assertEqual(f["estado"], "difiere_mucho")

    def test_un_vinculo_sin_calcular_vuelve_el_item_revisar(self):
        it = self.item("Mezcla", "m2", "60")
        self.vincular(it, MUROS, "NetSideArea")
        self.vincular(it, {"clases": ["IfcSlab"]}, "NetVolume")  # volumen en un ítem de m2: no comparable
        f = self.fila(it)
        self.assertEqual(f["estado"], "revisar")  # el total parcial no es confiable

    def test_el_b1_manda_nunca_cambia(self):
        it = self.item("Muro B-1", "m2", "58", bloqueado=True)
        self.vincular(it, MUROS, "NetSideArea")
        self.assertEqual(self.fila(it)["estado"], "difiere_poco")
        self.assertEqual(self.cantidad_en_base(it), (Decimal("58.0000"), "b1"))

    def test_editar_y_borrar_un_vinculo(self):
        it = self.item("Muro", "m2", "60")
        vid = self.vincular(it, MUROS, "NetSideArea").json()["id"]
        r = self.c.put(f"{self.base}/vinculos/{vid}", json={"item_id": it, "modelo_id": self.mid, "filtro": {"clases": ["IfcSlab"]}, "nombre": "NetArea", "factor": 1})
        self.assertEqual((r.status_code, r.json()["cantidad"]), (200, 48.0))
        self.assertEqual(self.c.delete(f"{self.base}/vinculos/{vid}").status_code, 204)
        self.assertEqual(self.fila(it)["estado"], "sin_vinculo")
        self.assertEqual(self.c.delete(f"{self.base}/vinculos/{vid}").status_code, 404)


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class Validaciones(Base_):
    def test_rechaza_lo_invalido(self):
        it = self.item("Muro", "m2", "60")
        casos = [
            ("sin criterio (vincularía todo)", {"filtro": {}, "nombre": "NetSideArea"}, 422),
            ("filtro con listas vacías", {"filtro": {"clases": []}, "nombre": "NetSideArea"}, 422),
            ("sin cantidad", {"filtro": MUROS, "nombre": "  "}, 422),
            ("factor cero", {"filtro": MUROS, "nombre": "NetSideArea", "factor": 0}, 422),
            ("factor negativo", {"filtro": MUROS, "nombre": "NetSideArea", "factor": -2}, 422),
            ("ítem inexistente", {"filtro": MUROS, "nombre": "NetSideArea", "item_id": 99999}, 404),
            ("modelo inexistente", {"filtro": MUROS, "nombre": "NetSideArea", "modelo_id": 99999}, 404),
            ("demasiados elementos sueltos", {"filtro": {"global_ids": [f"g{i}" for i in range(srv.MAX_GLOBAL_IDS + 1)]}, "nombre": "x"}, 422),
        ]
        for nombre, extra, codigo in casos:
            cuerpo = {"item_id": it, "modelo_id": self.mid, "filtro": MUROS, "nombre": "NetSideArea", **extra}
            self.assertEqual(self.c.post(f"{self.base}/vinculos", json=cuerpo).status_code, codigo, nombre)
        nan = '{"item_id": %d, "modelo_id": %d, "filtro": {"clases": ["IfcWall"]}, "nombre": "x", "factor": NaN}' % (it, self.mid)
        self.assertEqual(self.c.post(f"{self.base}/vinculos", content=nan, headers={"content-type": "application/json"}).status_code, 422)
        self.assertEqual(self.c.get(f"{self.base}/comparacion").json()["resumen"]["vinculados"], 0)  # nada quedó guardado

    def test_item_y_modelo_de_otro_proyecto(self):
        otro = self.c.post("/proyectos", json={"nombre": "Otro"}).json()["id"]
        otro_mod = self.c.post(f"/proyectos/{otro}/modulos", json={"nombre": "M"}).json()["modulos"][0]["id"]
        ajeno = max(i["id"] for m in self.c.post(f"/proyectos/modulos/{otro_mod}/items", json={"descripcion": "x", "unidad": "m2", "cantidad": "1"}).json()["modulos"] for i in m["items"])
        propio = self.item("Mío", "m2", "1")
        self.assertEqual(self.vincular(ajeno, MUROS, "NetSideArea").status_code, 404)
        modelo_ajeno = self.subir(otro, CASA)
        self.assertEqual(self.vincular(propio, MUROS, "NetSideArea", modelo=modelo_ajeno).status_code, 404)

    def test_un_modelo_a_medias_no_se_vincula(self):
        a_medias = self.c.post(f"{self.base}/importaciones", json={"archivo": "x.ifc", "huella": "c" * 64}).json()["id"]
        it = self.item("Muro", "m2", "60")
        self.assertEqual(self.vincular(it, MUROS, "NetSideArea", modelo=a_medias).status_code, 409)

    def test_borrar_el_modelo_o_el_item_borra_sus_vinculos(self):
        a, b = self.item("A", "m2", "60"), self.item("B", "m2", "60")
        self.vincular(a, MUROS, "NetSideArea")
        self.vincular(b, MUROS, "NetSideArea")
        self.assertEqual(self.c.delete(f"/proyectos/items/{a}").status_code, 200)
        self.assertEqual(self.c.get(f"{self.base}/comparacion").json()["resumen"]["vinculados"], 1)
        self.assertEqual(self.c.delete(f"{self.base}/{self.mid}").status_code, 204)
        r = self.c.get(f"{self.base}/comparacion").json()
        self.assertEqual((r["resumen"]["vinculados"], self.fila(b)["estado"]), (0, "sin_vinculo"))


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class UsarCantidadDelModelo(Base_):
    def test_en_un_item_propio_pone_la_cantidad_y_lo_marca_ifc(self):
        it = self.item("Muro de ladrillo", "m2", "")
        self.vincular(it, MUROS, "NetSideArea")
        r = self.c.post(f"{self.base}/items/{it}/aplicar-cantidad")
        self.assertEqual((r.status_code, r.json()["cantidad"]), (200, "60"))
        self.assertEqual(self.cantidad_en_base(it), (Decimal("60.0000"), "ifc"))
        self.assertEqual(self.fila(it)["estado"], "coincide")

    def test_con_decimales_usa_coma_como_el_resto_de_la_app(self):
        it = self.item("Columnas", "m3", "")
        self.vincular(it, {"clases": ["IfcColumn"]}, "NetVolume")
        self.assertEqual(self.c.post(f"{self.base}/items/{it}/aplicar-cantidad").json()["cantidad"], "0,81")
        self.assertEqual(self.cantidad_en_base(it)[0], Decimal("0.8100"))

    def test_un_item_del_b1_responde_409_y_no_se_toca(self):
        it = self.item("Muro B-1", "m2", "58", bloqueado=True)
        self.vincular(it, MUROS, "NetSideArea")
        r = self.c.post(f"{self.base}/items/{it}/aplicar-cantidad")
        self.assertEqual(r.status_code, 409)
        self.assertIn("B-1 manda", r.json()["detail"])
        self.assertEqual(self.cantidad_en_base(it), (Decimal("58.0000"), "b1"))

    def test_no_se_aplica_lo_que_no_se_pudo_calcular_ni_sin_vinculos(self):
        sin = self.item("Sin vínculo", "m2", "")
        self.assertEqual(self.c.post(f"{self.base}/items/{sin}/aplicar-cantidad").status_code, 409)
        malo = self.item("Unidad rara", "m3", "5")
        self.vincular(malo, MUROS, "NetSideArea")
        r = self.c.post(f"{self.base}/items/{malo}/aplicar-cantidad")
        self.assertEqual(r.status_code, 409)
        self.assertIn("no se pueden comparar", r.json()["detail"])
        self.assertEqual(self.cantidad_en_base(malo)[0], Decimal("5.0000"))
        self.assertEqual(self.c.post(f"{self.base}/items/99999/aplicar-cantidad").status_code, 404)


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class CoberturaYEstados(Base_):
    def test_cobertura_dice_que_falta_por_vincular(self):
        r0 = self.c.get(f"{self.base}/{self.mid}/cobertura").json()
        self.assertEqual((r0["total"], r0["vinculados"], r0["sin_vincular"]), (9, 0, 9))
        self.vincular(self.item("Muros", "m2", "60"), MUROS, "NetSideArea")
        self.vincular(self.item("Columnas de planta baja", "pza", "2"), {"clases": ["IfcColumn"], "niveles": ["Planta baja"]}, "__elementos__")
        r = self.c.get(f"{self.base}/{self.mid}/cobertura").json()
        self.assertEqual((r["total"], r["vinculados"], r["sin_vincular"]), (9, 6, 3))
        por = {c["clase"]: (c["total"], c["vinculados"], c["sin_vincular"]) for c in r["clases"]}
        self.assertEqual(por, {"IfcWall": (4, 4, 0), "IfcColumn": (3, 2, 1), "IfcSlab": (2, 0, 2)})
        self.assertEqual([c["clase"] for c in r["clases"]][0], "IfcSlab")  # lo que más falta, primero

    def test_un_elemento_vinculado_dos_veces_cuenta_una_sola_vez(self):
        self.vincular(self.item("Muros", "m2", "60"), MUROS, "NetSideArea")
        self.vincular(self.item("Revoque", "m2", "120"), MUROS, "NetSideArea", factor=2)
        self.assertEqual(self.c.get(f"{self.base}/{self.mid}/cobertura").json()["vinculados"], 4)

    def test_estados_por_elemento_para_pintar_el_visor(self):
        self.vincular(self.item("Muros", "m2", "60"), MUROS, "NetSideArea")  # coincide
        self.vincular(self.item("Losas", "m2", "30"), {"clases": ["IfcSlab"]}, "NetArea")  # 48 vs 30: difiere mucho
        e = self.c.get(f"{self.base}/{self.mid}/estados").json()
        self.assertEqual({k: len(v) for k, v in e.items()}, {"coincide": 4, "difiere_mucho": 2})

    def test_con_varios_vinculos_gana_el_peor_estado(self):
        bueno, malo = self.item("Muros bien", "m2", "60"), self.item("Revoque mal", "m2", "10")
        self.vincular(bueno, MUROS, "NetSideArea")
        self.vincular(malo, MUROS, "NetSideArea")
        e = self.c.get(f"{self.base}/{self.mid}/estados").json()
        self.assertEqual({k: len(v) for k, v in e.items()}, {"difiere_mucho": 4})

    def test_modelo_ajeno_o_a_medias(self):
        self.assertEqual(self.c.get(f"{self.base}/99999/cobertura").status_code, 404)
        a_medias = self.c.post(f"{self.base}/importaciones", json={"archivo": "x.ifc", "huella": "d" * 64}).json()["id"]
        self.assertEqual(self.c.get(f"{self.base}/{a_medias}/estados").status_code, 409)


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class OpcionesYCompatibilidad(Base_):
    def test_opciones_para_armar_un_filtro(self):
        o = self.c.get(f"{self.base}/{self.mid}/opciones").json()
        self.assertEqual({c["valor"]: c["elementos"] for c in o["clases"]}, {"IfcColumn": 3, "IfcSlab": 2, "IfcWall": 4})
        self.assertEqual([n["valor"] for n in o["niveles"]], ["Planta alta", "Planta baja"])
        self.assertEqual(o["materiales"], [{"valor": "Ladrillo", "elementos": 4}])
        self.assertEqual(o["tipos"][0], {"valor": "", "elementos": 5})  # losas y columnas no tienen tipo: se ofrece «sin tipo»
        self.assertIn({"valor": "Muro ladrillo 12 cm", "elementos": 4}, o["tipos"])
        self.assertEqual(self.c.get(f"{self.base}/99999/opciones").status_code, 404)

    def test_niveles_se_ordenan_como_los_lee_una_persona(self):
        casa = self.subir(self.pid, CASA)
        self.assertEqual([n["valor"] for n in self.c.get(f"{self.base}/{casa}/opciones").json()["niveles"]], ["Planta baja"])

    def test_cada_cantidad_dice_si_es_comparable_con_la_unidad_del_item(self):
        en_m2, en_m3, en_pza = self.item("A", "m2", "1"), self.item("B", "m3", "1"), self.item("C", "pza", "1")
        def compat(item_id):
            r = self.c.post(f"{self.base}/vinculos/previsualizar", json={"modelo_id": self.mid, "filtro": MUROS, "item_id": item_id}).json()
            return {q["nombre"]: q["compatible"] for q in r["cantidades"]}
        self.assertEqual((compat(en_m2)["NetSideArea"], compat(en_m2)["NetVolume"], compat(en_m2)["Length"]), (True, False, False))
        self.assertEqual((compat(en_m3)["NetVolume"], compat(en_m3)["NetSideArea"]), (True, False))
        self.assertEqual((compat(en_pza)["__elementos__"], compat(en_pza)["NetVolume"]), (True, False))
        sin_item = self.c.post(f"{self.base}/vinculos/previsualizar", json={"modelo_id": self.mid, "filtro": MUROS}).json()
        self.assertTrue(all(q["compatible"] is None for q in sin_item["cantidades"]))


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class ConLoDemasDelProyecto(Base_):
    """Lo que ya existía en la app (borrar, duplicar, guardar y abrir .rino) debe seguir funcionando cuando el proyecto tiene un modelo BIM y
    vínculos, y lo que NO viaja con el proyecto debe estar dicho y fijado aquí, no ocurrir por sorpresa."""

    def armar(self):
        it = self.item("Muro de ladrillo", "m2", "60")
        self.assertEqual(self.vincular(it, MUROS, "NetSideArea").status_code, 201)
        return it

    def conteo(self, tabla):
        from sqlalchemy import text
        with self.S() as db:
            return db.execute(text(f"select count(*) from {tabla}")).scalar()

    def test_borrar_un_proyecto_con_modelo_y_vinculos_no_deja_nada(self):
        self.armar()
        self.assertEqual((self.conteo("modelo_bim"), self.conteo("elemento_bim"), self.conteo("vinculo_bim")), (1, 9, 1))
        self.assertEqual(self.c.delete(f"/proyectos/{self.pid}").status_code, 204)
        self.assertEqual((self.conteo("modelo_bim"), self.conteo("elemento_bim"), self.conteo("vinculo_bim")), (0, 0, 0))

    def test_borrar_un_modulo_con_items_vinculados_borra_solo_esos_vinculos(self):
        self.armar()
        otro = self.c.post(f"/proyectos/{self.pid}/modulos", json={"nombre": "Acabados"}).json()["modulos"][-1]["id"]
        it2 = max(i["id"] for m in self.c.post(f"/proyectos/modulos/{otro}/items", json={"descripcion": "Pintura", "unidad": "m2", "cantidad": "5"}).json()["modulos"] for i in m["items"])
        self.vincular(it2, {"clases": ["IfcSlab"]}, "NetArea")
        self.assertEqual(self.c.delete(f"/proyectos/modulos/{self.mod}").status_code, 200)
        self.assertEqual(self.conteo("vinculo_bim"), 1)  # quedó el de «Pintura»
        self.assertEqual(self.conteo("modelo_bim"), 1)  # el modelo no se toca

    def test_duplicar_un_proyecto_no_falla_y_no_copia_el_modelo(self):
        self.armar()
        r = self.c.post(f"/proyectos/{self.pid}/duplicar")
        self.assertEqual(r.status_code, 201, r.text)
        copia = r.json()["id"]
        self.assertEqual(self.c.get(f"/proyectos/{copia}/bim").json(), [])  # el modelo y los vínculos NO se duplican (hay que volver a importarlo)
        self.assertEqual(len(self.c.get(f"/proyectos/{self.pid}/bim").json()), 1)  # el original sigue intacto
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/bim/comparacion").json()["resumen"]["vinculados"], 1)

    def test_guardar_y_abrir_rino_no_falla_y_no_incluye_el_modelo(self):
        it = self.armar()
        r = self.c.get(f"/archivos/{self.pid}/rino")
        self.assertEqual(r.status_code, 200)
        abierto = self.c.post("/archivos/abrir", files={"archivo": ("casa.rino", r.content, "application/octet-stream")})
        self.assertEqual(abierto.status_code, 201, abierto.text)
        nuevo = abierto.json()["id"]
        self.assertEqual(self.c.get(f"/proyectos/{nuevo}/bim").json(), [])  # el .rino NO lleva el modelo ni los vínculos
        self.assertEqual(self.c.get(f"/proyectos/{nuevo}/bim/comparacion").json()["resumen"]["vinculados"], 0)
        copia = next(i for m in self.c.get(f"/proyectos/{nuevo}").json()["modulos"] for i in m["items"])
        self.assertEqual((copia["descripcion"], copia["cantidad"]), ("Muro de ladrillo", "60.0000"))  # lo que sí viaja, intacto
        self.assertEqual(self.fila(it)["estado"], "coincide")  # y el proyecto original no cambió

    def test_un_item_que_vino_del_modelo_conserva_su_origen_al_guardar_y_abrir(self):
        it = self.item("Columnas", "m3", "")
        self.vincular(it, {"clases": ["IfcColumn"]}, "NetVolume")
        self.assertEqual(self.c.post(f"{self.base}/items/{it}/aplicar-cantidad").status_code, 200)
        r = self.c.get(f"/archivos/{self.pid}/rino")
        nuevo = self.c.post("/archivos/abrir", files={"archivo": ("c.rino", r.content, "application/octet-stream")}).json()["id"]
        copia = next(i for m in self.c.get(f"/proyectos/{nuevo}").json()["modulos"] for i in m["items"])
        self.assertEqual((copia["cantidad"], copia["origen"]), ("0.8100", "ifc"))


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class AvisoAlCopiar(Base_):
    """El .rino y el duplicado no llevan los modelos BIM ni sus vínculos: se AVISA, nunca se pierden en silencio."""

    def vacio(self):
        return self.c.post("/proyectos", json={"nombre": "Sin BIM"}).json()["id"]

    def aviso(self, pid, destino="duplicado"):
        r = self.c.get(f"/proyectos/{pid}/bim/aviso-copia", params={"destino": destino})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["aviso"]

    def encabezado_rino(self, pid):
        from urllib.parse import unquote
        r = self.c.get(f"/archivos/{pid}/rino")
        self.assertEqual(r.status_code, 200)
        h = r.headers.get("x-avisos")
        return None if h is None else unquote(h)

    def test_sin_modelos_no_hay_nada_que_avisar(self):
        pid = self.vacio()
        self.assertIsNone(self.aviso(pid, "duplicado"))
        self.assertIsNone(self.aviso(pid, "rino"))
        self.assertIsNone(self.encabezado_rino(pid))  # el .rino de un proyecto sin BIM sale como siempre, sin avisos nuevos

    def test_un_modelo_sin_vinculos(self):
        self.assertEqual(self.aviso(self.pid, "rino"),
                         "Este proyecto tiene 1 modelo BIM («casa3d.ifc»). El archivo .rino NO lo incluye: al abrirlo habrá que volver a importar el modelo.")
        self.assertEqual(self.aviso(self.pid, "duplicado"),
                         "El original tiene 1 modelo BIM («casa3d.ifc»). La copia NO lo incluye: habrá que volver a importar el modelo en la copia.")

    def test_con_vinculos_dice_cuantos_y_que_hay_que_rehacer(self):
        self.vincular(self.item("A", "m2", "60"), MUROS, "NetSideArea")
        self.assertIn("1 modelo BIM («casa3d.ifc») y 1 vínculo con ítems. El archivo .rino NO los incluye", self.aviso(self.pid, "rino"))
        self.assertIn("volver a importar el modelo y vincular de nuevo", self.aviso(self.pid, "rino"))
        self.vincular(self.item("B", "m3", "12"), MUROS, "NetVolume")
        self.assertIn("y 2 vínculos con ítems", self.aviso(self.pid, "duplicado"))

    def test_varios_modelos_y_el_recorte_de_la_lista(self):
        for f in ("casa.ifc", "complejo.ifc"):
            self.subir(self.pid, os.path.join(FIXTURES, f))
        a = self.aviso(self.pid, "rino")
        self.assertIn("3 modelos BIM («casa3d.ifc», «casa.ifc», «complejo.ifc»)", a)
        self.assertIn("volver a importar los modelos", a)
        self.subir(self.pid, os.path.join(FIXTURES, "pulgadas.ifc"))
        a = self.aviso(self.pid, "rino")
        self.assertIn("4 modelos BIM («casa3d.ifc», «casa.ifc», «complejo.ifc» y 1 más)", a)  # no se llena el mensaje con nombres

    def test_un_modelo_a_medias_no_cuenta(self):
        pid = self.vacio()
        self.c.post(f"/proyectos/{pid}/bim/importaciones", json={"archivo": "x.ifc", "huella": "e" * 64})
        self.assertIsNone(self.aviso(pid, "rino"))  # lo que no terminó de importarse no es un modelo que se pierda

    def test_el_rino_lleva_el_mismo_aviso_en_el_encabezado(self):
        self.vincular(self.item("A", "m2", "60"), MUROS, "NetSideArea")
        self.assertEqual(self.encabezado_rino(self.pid), self.aviso(self.pid, "rino"))  # un solo texto, con tildes y «» intactos

    def test_destino_invalido_y_proyecto_inexistente(self):
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/bim/aviso-copia", params={"destino": "nube"}).status_code, 422)
        self.assertEqual(self.c.get("/proyectos/99999/bim/aviso-copia").status_code, 404)
        self.assertEqual(self.c.get("/archivos/99999/rino").status_code, 404)

    def test_el_aviso_no_cambia_lo_que_ya_funcionaba(self):
        it = self.item("Muro", "m2", "60")
        self.vincular(it, MUROS, "NetSideArea")
        r = self.c.get(f"/archivos/{self.pid}/rino")
        abierto = self.c.post("/archivos/abrir", files={"archivo": ("c.rino", r.content, "application/octet-stream")})
        self.assertEqual(abierto.status_code, 201)  # el archivo es el mismo de antes: abre igual
        ddp = self.c.get(f"/archivos/{self.pid}/ddp")  # PRESCOM es un formato de presupuesto: BIM no le corresponde y no se menciona
        self.assertIn(ddp.status_code, (200, 422))
        from urllib.parse import unquote
        self.assertNotIn("BIM", unquote(ddp.headers.get("x-avisos", "")))


@unittest.skipUnless(LISTO, "Faltan dependencias o el modelo de prueba.")
class ApiAuxiliar(Base_):
    def test_elementos_por_global_id_y_huella_del_modelo(self):
        todos = self.c.get(f"{self.base}/{self.mid}/elementos").json()["elementos"]
        dos = [todos[0]["global_id"], todos[3]["global_id"]]
        r = self.c.get(f"{self.base}/{self.mid}/elementos", params=[("global_id", g) for g in dos]).json()
        self.assertEqual(sorted(e["global_id"] for e in r["elementos"]), sorted(dos))
        m = self.c.get(self.base).json()[0]
        self.assertRegex(m["huella"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
