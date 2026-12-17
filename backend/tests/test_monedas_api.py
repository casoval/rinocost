"""Monedas por la API: cotizaciones, preferencias de cada persona, moneda y cambio congelado del proyecto, precios escritos en otra
moneda (con su moneda de origen) y aislamiento entre personas. Los bancos centrales se reemplazan por respuestas de ejemplo."""
import os
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas sin código al correo
import importlib.util
import unittest
from decimal import Decimal
from unittest import mock

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db.base import Base
    from app.db.models import ApuLinea, Item, Proyecto
    from app.db.session import get_db
    from app.main import app
    from app.monedas import fuentes
    from app.services import unidades
    from tests.test_monedas_fuentes import BCB_TEXTO, TODO_BIEN, _red

CLAVE = "clave-segura-123"
D = Decimal


@unittest.skipUnless(HAY, "Faltan dependencias.")
class BaseMonedas(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides.clear()
        eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(eng)
        self.S = sessionmaker(bind=eng, expire_on_commit=False, autoflush=False)
        with self.S() as db:
            unidades.sembrar(db)
            cuentas.crear_usuario(db, "admin@ejemplo.bo", "Admin", CLAVE, rol="admin")
            db.commit()

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        self.ana, self.beto = TestClient(app), TestClient(app)
        for c, n in ((self.ana, "Ana"), (self.beto, "Beto")):
            self.ok(c.post("/auth/registro", json={"correo": f"{n.lower()}@ejemplo.bo", "nombre": n, "clave": CLAVE}))
        # sin esperar entre actualizaciones, y con los bancos de ejemplo
        for p in (mock.patch("app.services.monedas.MINUTOS_ENTRE_ACTUALIZACIONES", 0), mock.patch.object(fuentes, "descargar_texto", _red(**TODO_BIEN))):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        app.dependency_overrides.clear()

    def ok(self, r, codigo=(200, 201, 204)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def err(self, r, codigo=422):
        self.assertEqual(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def actualizar(self, cliente=None):
        return self.ok((cliente or self.ana).post("/cotizaciones/actualizar"))

    def proyecto_con_item(self, cliente=None):
        c = cliente or self.ana
        p = self.ok(c.post("/proyectos", json={"nombre": "Obra"}))
        p = self.ok(c.post(f"/proyectos/{p['id']}/modulos", json={"nombre": "Obras civiles"}))
        mid = p["modulos"][0]["id"]
        p = self.ok(c.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "Muro de ladrillo", "unidad": "m2", "cantidad": "10"}))
        return p["id"], p["modulos"][0]["items"][0]["id"]

    def linea(self, item_id: int) -> ApuLinea:
        with self.S() as db:
            return db.scalars(select(ApuLinea).join(Item, Item.apu_id == ApuLinea.apu_id).where(Item.id == item_id)).first()


class Cotizaciones(BaseMonedas):
    def test_catalogo(self):
        cat = {m["codigo"]: m for m in self.ok(self.ana.get("/monedas"))}
        self.assertTrue({"BOB", "USD", "EUR", "PEN", "CLP", "ARS", "BRL", "PYG", "VES", "COP", "MXN"} <= set(cat))
        self.assertTrue(cat["USD"]["automatica"] and not cat["CLP"]["automatica"])

    def test_requiere_sesion(self):
        self.err(TestClient(app).get("/cotizaciones"), 401)

    def test_sin_cotizaciones_no_se_inventa_nada(self):
        v = {c["moneda"]: c for c in self.ok(self.ana.get("/cotizaciones"))["cotizaciones"]}
        self.assertIsNone(v["USD"]["bob_por_unidad"])
        self.assertIn("Todavía no hay", self.err(self.ana.get("/cotizaciones/efectiva", params={"moneda": "USD"}))["detail"])
        self.assertEqual(self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "BOB"}))["bob_por_unidad"], "1")

    def test_actualizar_guarda_y_lista(self):
        r = self.actualizar()
        self.assertEqual((r["omitido"], r["guardadas"], r["errores"]), (False, 6, {}))
        v = {c["moneda"]: c for c in self.ok(self.beto.get("/cotizaciones"))["cotizaciones"]}  # compartidas: Beto también las ve
        self.assertEqual((v["USD"]["bob_por_unidad"], v["USD"]["fuente"], v["USD"]["tipo"]), ("11.91", "BCB", "oficial"))
        self.assertEqual((v["PEN"]["tipo"], v["PEN"]["fuente"]), ("cruzado", "BCB+BCRP"))
        self.assertIsNone(v["CLP"]["bob_por_unidad"])  # sin fuente automática: queda vacío, no se inventa
        self.assertFalse(v["USD"]["desactualizada"])

    def test_actualizar_dos_veces_no_duplica_y_respeta_el_intervalo(self):
        self.actualizar()
        self.actualizar()
        with self.S() as db:
            from app.db.models import TipoCambio
            self.assertEqual(len(db.scalars(select(TipoCambio)).all()), 6)
        with mock.patch("app.services.monedas.MINUTOS_ENTRE_ACTUALIZACIONES", 10):
            r = self.ok(self.ana.post("/cotizaciones/actualizar"))
            self.assertTrue(r["omitido"])

    def test_si_un_banco_falla_se_informa_y_lo_demas_se_guarda(self):
        with mock.patch.object(fuentes, "descargar_texto", _red(**{**TODO_BIEN, "BCRA": fuentes.ErrorFuente("BCRA caído")})):
            r = self.actualizar()
        self.assertEqual(list(r["errores"]), ["BCRA"])
        v = {c["moneda"]: c for c in r["cotizaciones"]}
        self.assertIsNotNone(v["USD"]["bob_por_unidad"])
        self.assertIsNone(v["ARS"]["bob_por_unidad"])

    def test_el_cambio_del_dia_siguiente_se_guarda_aparte_y_manda_el_mas_nuevo(self):
        self.actualizar()
        nuevo = BCB_TEXTO.replace("11,91", "12,10").replace("11 DE DICIEMBRE", "12 DE DICIEMBRE")
        with mock.patch.object(fuentes, "descargar_texto", _red(**{**TODO_BIEN, "BCB": nuevo})):
            self.actualizar()
        self.assertEqual(self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "USD"}))["bob_por_unidad"], "12.1")


class Preferencias(BaseMonedas):
    def test_por_defecto_en_bolivianos(self):
        self.assertEqual(self.ok(self.ana.get("/configuracion/moneda")),
                         {"moneda": "BOB", "secundaria": None, "ver_ambas": False, "cambios_manuales": {}})

    def test_ver_ambas_y_solo_dolares(self):
        r = self.ok(self.ana.put("/configuracion/moneda", json={"moneda": "BOB", "secundaria": "USD", "ver_ambas": True}))
        self.assertEqual((r["moneda"], r["secundaria"], r["ver_ambas"]), ("BOB", "USD", True))
        r = self.ok(self.ana.put("/configuracion/moneda", json={"moneda": "USD", "secundaria": None, "ver_ambas": False}))  # ocultar los Bs
        self.assertEqual((r["moneda"], r["secundaria"], r["ver_ambas"]), ("USD", None, False))

    def test_validaciones(self):
        self.err(self.ana.put("/configuracion/moneda", json={"moneda": "USD", "secundaria": "USD"}))
        self.err(self.ana.put("/configuracion/moneda", json={"moneda": "USD", "ver_ambas": True}))
        self.err(self.ana.put("/configuracion/moneda", json={"moneda": "XXX"}))

    def test_cada_persona_ve_lo_suyo(self):
        self.ok(self.ana.put("/configuracion/moneda", json={"moneda": "USD"}))
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": "12,50"}))
        b = self.ok(self.beto.get("/configuracion/moneda"))
        self.assertEqual((b["moneda"], b["cambios_manuales"]), ("BOB", {}))

    def test_cambio_manual_gana_y_se_puede_volver_al_oficial(self):
        self.actualizar()
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": "12,50"}))
        e = self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "USD"}))
        self.assertEqual((e["bob_por_unidad"], e["tipo"], e["fuente"]), ("12.5", "manual", "manual"))
        self.assertEqual(self.ok(self.beto.get("/cotizaciones/efectiva", params={"moneda": "USD"}))["bob_por_unidad"], "11.91")  # el de Beto no cambia
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": ""}))
        self.assertEqual(self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "USD"}))["tipo"], "oficial")

    def test_cambio_manual_para_moneda_sin_fuente_automatica(self):
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "CLP", "valor": "0,0125"}))
        self.assertEqual(self.ok(self.ana.get("/cotizaciones/efectiva", params={"moneda": "CLP"}))["bob_por_unidad"], "0.0125")

    def test_cambio_manual_invalido(self):
        for malo in ("0", "-1", "abc"):
            self.err(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": malo}))
        self.err(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "BOB", "valor": "2"}))


class MonedaDelProyecto(BaseMonedas):
    def test_por_defecto_bolivianos_sin_cambio(self):
        pid, _ = self.proyecto_con_item()
        p = self.ok(self.ana.get(f"/proyectos/{pid}"))
        self.assertEqual((p["moneda"], p["tc_valor"], p["avisos_moneda"]), ("BOB", None, []))

    def test_congela_el_cambio_y_no_se_mueve_solo(self):
        self.actualizar()
        pid, _ = self.proyecto_con_item()
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD"}))
        self.assertEqual((r["moneda"], r["tc_valor"], r["tc_fuente"]), ("USD", "11.91", "BCB"))
        nuevo = BCB_TEXTO.replace("11,91", "12,40").replace("11 DE DICIEMBRE", "12 DE DICIEMBRE")
        with mock.patch.object(fuentes, "descargar_texto", _red(**{**TODO_BIEN, "BCB": nuevo})):
            self.actualizar()
        p = self.ok(self.ana.get(f"/proyectos/{pid}"))
        self.assertEqual((p["moneda"], p["tc_valor"]), ("USD", "11.91"))  # congelado
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD"}))  # «actualizar a la cotización actual»
        self.assertEqual(r["tc_valor"], "12.4")

    def test_cambio_escrito_para_el_proyecto(self):
        pid, _ = self.proyecto_con_item()  # sin cotizaciones guardadas: escribirlo a mano funciona igual
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        self.assertEqual((r["tc_valor"], r["tc_fuente"]), ("12", "manual"))

    def test_sin_cotizacion_ni_cambio_escrito_da_un_mensaje_claro(self):
        pid, _ = self.proyecto_con_item()
        self.assertIn("Todavía no hay", self.err(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD"}))["detail"])
        self.assertEqual(self.ok(self.ana.get(f"/proyectos/{pid}"))["moneda"], "BOB")  # no quedó a medias

    def test_usa_mi_cambio_manual_si_lo_escribi(self):
        self.actualizar()
        self.ok(self.ana.put("/configuracion/moneda/cambio", json={"moneda": "USD", "valor": "12,50"}))
        pid, _ = self.proyecto_con_item()
        self.assertEqual(self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD"}))["tc_valor"], "12.5")

    def test_volver_a_bolivianos(self):
        pid, _ = self.proyecto_con_item()
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "BOB"}))
        self.assertEqual((r["moneda"], r["tc_valor"]), ("BOB", None))

    def test_aviso_de_licitacion_publica_en_otra_moneda(self):
        pid, _ = self.proyecto_con_item()
        with self.S() as db:
            db.get(Proyecto, pid).cuce = "26-0389-00-1698236-2-1"
            db.commit()
        self.assertEqual(self.ok(self.ana.get(f"/proyectos/{pid}/moneda"))["avisos"], [])  # en bolivianos no hay nada que avisar
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        self.assertEqual([a["codigo"] for a in r["avisos"]], ["licitacion_en_otra_moneda"])
        self.assertIn("bolivianos", r["avisos"][0]["mensaje"])
        self.assertEqual(self.ok(self.ana.get(f"/proyectos/{pid}"))["avisos_moneda"][0]["codigo"], "licitacion_en_otra_moneda")  # libertad: no se bloquea

    def test_proyecto_privado_no_recibe_el_aviso(self):
        pid, _ = self.proyecto_con_item()
        self.assertEqual(self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))["avisos"], [])

    def test_aviso_de_cambio_antiguo(self):
        from datetime import date, timedelta
        pid, _ = self.proyecto_con_item()
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        with self.S() as db:
            db.get(Proyecto, pid).tc_fecha = date.today() - timedelta(days=10)
            db.commit()
        self.assertEqual([a["codigo"] for a in self.ok(self.ana.get(f"/proyectos/{pid}/moneda"))["avisos"]], ["cambio_antiguo"])

    def test_el_resumen_de_la_lista_trae_la_moneda(self):
        pid, _ = self.proyecto_con_item()
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}))
        fila = next(p for p in self.ok(self.ana.get("/proyectos")) if p["id"] == pid)
        self.assertEqual((fila["moneda"], fila["tc_valor"]), ("USD", "12"))

    def test_proyecto_ajeno_no_existe(self):
        pid, _ = self.proyecto_con_item()
        self.err(self.beto.get(f"/proyectos/{pid}/moneda"), 404)
        self.err(self.beto.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "12"}), 404)


class PreciosEnOtraMoneda(BaseMonedas):
    def preparar(self, tc="12"):
        pid, iid = self.proyecto_con_item()
        self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": tc}))
        return pid, iid

    def test_linea_escrita_en_dolares_se_guarda_en_bolivianos_con_su_origen(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "equipo", "descripcion": "Mezcladora", "unidad": "Hr",
                                                                      "cantidad": "2", "precio_unitario": "10,50", "moneda": "USD"}))
        l = self.linea(iid)
        self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, D(str(l.monto_origen))), (D("126"), "USD", D("10.5")))

    def test_escribir_en_bolivianos_borra_el_origen(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "equipo", "descripcion": "Mezcladora", "unidad": "Hr",
                                                                      "cantidad": "2", "precio_unitario": "10", "moneda": "USD"}))
        lid = self.linea(iid).id
        self.ok(self.ana.patch(f"/proyectos/apu-lineas/{lid}", json={"precio_unitario": "130"}))
        l = self.linea(iid)
        self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen, l.monto_origen), (D("130"), None, None))

    def test_precio_de_un_recurso_en_todo_el_proyecto(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "material", "descripcion": "Cemento", "unidad": "Bolsa", "cantidad": "1"}))
        clave = next(r["clave"] for r in self.ok(self.ana.get(f"/proyectos/{pid}"))["recursos"] if r["nombre"] == "Cemento")
        self.ok(self.ana.post(f"/proyectos/{pid}/precio-recurso", json={"clave": clave, "precio_unitario": "5", "moneda": "USD"}))
        l = self.linea(iid)
        self.assertEqual((D(str(l.precio_unitario)), l.moneda_origen), (D("60"), "USD"))

    def test_precio_directo_del_item(self):
        pid, iid = self.preparar("12")
        p = self.ok(self.ana.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "7,25", "moneda": "USD"}))
        self.assertEqual(p["modulos"][0]["items"][0]["precio_unitario"], "87.00")
        with self.S() as db:
            it = db.get(Item, iid)
            self.assertEqual((it.moneda_origen, D(str(it.monto_origen))), ("USD", D("7.25")))
        self.ok(self.ana.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": ""}))  # quitar el precio limpia el origen
        with self.S() as db:
            self.assertIsNone(db.get(Item, iid).moneda_origen)

    def test_moneda_desconocida_es_422(self):
        pid, iid = self.preparar("12")
        self.err(self.ana.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "5", "moneda": "XXX"}))

    def test_actualizar_el_cambio_manteniendo_bolivianos(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "equipo", "descripcion": "Mezcladora", "unidad": "Hr",
                                                                      "cantidad": "1", "precio_unitario": "10", "moneda": "USD"}))
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "13", "mantener": "bs"}))
        self.assertEqual((r["tc_valor"], r["recalculo"]), ("13", None))
        self.assertEqual(D(str(self.linea(iid).precio_unitario)), D("120"))  # los Bs no se movieron

    def test_actualizar_el_cambio_manteniendo_lo_escrito_en_dolares(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "equipo", "descripcion": "Mezcladora", "unidad": "Hr",
                                                                      "cantidad": "1", "precio_unitario": "10", "moneda": "USD"}))
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "material", "descripcion": "Cemento", "unidad": "Bolsa",
                                                                      "cantidad": "1", "precio_unitario": "60"}))  # en Bs: no debe moverse
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "13", "mantener": "origen"}))
        self.assertEqual(r["recalculo"], {"lineas_recalculadas": 1, "items_recalculados": 0, "omitidos_otra_moneda": 0})
        with self.S() as db:
            por_nombre = {l.descripcion: l for l in db.scalars(select(ApuLinea)).all()}
            self.assertEqual(D(str(por_nombre["Mezcladora"].precio_unitario)), D("130"))
            self.assertEqual(D(str(por_nombre["Cemento"].precio_unitario)), D("60"))
        # El precio del ítem sale del APU (con las cargas del modelo de costos) y se recalculó: tiene que ser EXACTAMENTE el mismo que da
        # escribir a mano 130 Bs en esa línea, y distinto del de antes (120 Bs).
        precio = lambda: self.ok(self.ana.get(f"/proyectos/{pid}"))["modulos"][0]["items"][0]["precio_unitario"]
        recalculado = precio()
        self.ok(self.ana.patch(f"/proyectos/apu-lineas/{por_nombre['Mezcladora'].id}", json={"precio_unitario": "120"}))
        con_120 = precio()
        self.assertNotEqual(recalculado, con_120)
        self.ok(self.ana.patch(f"/proyectos/apu-lineas/{por_nombre['Mezcladora'].id}", json={"precio_unitario": "130"}))
        self.assertEqual(precio(), recalculado)

    def test_actualizar_manteniendo_origen_tambien_recalcula_precios_directos(self):
        pid, iid = self.preparar("12")
        self.ok(self.ana.patch(f"/proyectos/items/{iid}/precio", json={"precio_unitario": "10", "moneda": "USD"}))
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "13", "mantener": "origen"}))
        self.assertEqual(r["recalculo"]["items_recalculados"], 1)
        self.assertEqual(self.ok(self.ana.get(f"/proyectos/{pid}"))["modulos"][0]["items"][0]["precio_unitario"], "130.00")

    def test_lo_escrito_en_otra_moneda_distinta_a_la_del_proyecto_no_se_toca_y_se_avisa(self):
        self.actualizar()
        pid, iid = self.preparar("12")
        self.ok(self.ana.post(f"/proyectos/items/{iid}/lineas", json={"tipo": "equipo", "descripcion": "Grúa", "unidad": "Hr",
                                                                      "cantidad": "1", "precio_unitario": "100", "moneda": "EUR"}))
        antes = D(str(self.linea(iid).precio_unitario))
        r = self.ok(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "valor": "13", "mantener": "origen"}))
        self.assertEqual(r["recalculo"]["omitidos_otra_moneda"], 1)
        self.assertEqual(D(str(self.linea(iid).precio_unitario)), antes)

    def test_mantener_invalido(self):
        pid, _ = self.preparar("12")
        self.err(self.ana.put(f"/proyectos/{pid}/moneda", json={"moneda": "USD", "mantener": "todo"}))


if __name__ == "__main__":
    unittest.main()
