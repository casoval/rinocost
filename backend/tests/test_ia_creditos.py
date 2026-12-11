"""IA: costos, libro de créditos, ciclo medido de una tarea y endpoints (etapa 1.1). Ninguna prueba llama a internet."""
import importlib.util
import unittest
from datetime import timedelta
from decimal import Decimal

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))
from app.ia import costos

if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db import alcance
    from app.db.base import Base
    from app.db.models import Auditoria, CreditoMovimiento, UsoIa
    from app.db.session import get_db
    from app.ia import creditos as libro, medicion, proveedores, semillas
    from app.ia.proveedores import FalsoProveedor, Mensaje
    from app.main import app
    from app.planes import servicio as planes
    from app.services import unidades

D = Decimal
CLAVE = "clave-segura-123"
PRECIOS = dict(modelo_id="modelo-de-prueba", precio_entrada_usd=0.30, precio_salida_usd=2.50, activo=True, nota=None)


class TestCostos(unittest.TestCase):
    def test_costo_se_calcula_con_los_tokens_y_el_precio_por_millon(self):
        # (1000 × 0,30 + 500 × 2,50) / 1.000.000 = 0,00155
        self.assertEqual(costos.costo_usd(1000, 500, "0.30", "2.50"), D("0.001550"))

    def test_creditos_aplican_cambio_y_margen_y_redondean_hacia_arriba(self):
        # 0,00155 × 6,96 × 2 = 0,021576 → 0,0216 (nunca de menos)
        self.assertEqual(costos.creditos(D("0.00155"), "6.96", "2", "1"), D("0.0216"))

    def test_bs_por_credito_escala_el_precio(self):
        self.assertEqual(costos.creditos(D("1"), "7", "2", "2"), D("7.0000"))

    def test_estimar_tokens_sobreestima(self):
        self.assertGreaterEqual(costos.estimar_tokens("x" * 300), 100)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides.clear()  # otras pruebas pueden dejar un usuario de prueba «pegado»; aquí se entra de verdad por /auth/login
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False, autoflush=False)
        with self.Sesion() as db:
            unidades.sembrar(db)
            planes.sembrar(db)
            semillas.sembrar(db)
            self.admin_id = cuentas.crear_usuario(db, "admin@ejemplo.bo", "Admin", CLAVE, rol="admin").id
            self.ana_id = cuentas.crear_usuario(db, "ana@ejemplo.bo", "Ana", CLAVE).id
            self.beto_id = cuentas.crear_usuario(db, "beto@ejemplo.bo", "Beto", CLAVE).id
            db.commit()
        self.falso = FalsoProveedor(tokens_entrada=1000, tokens_salida=500)
        proveedores.registrar("gemini", self.falso)
        self.addCleanup(proveedores.registrar, "gemini", None)

        def get_db_():
            db = self.Sesion()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = get_db_
        self.addCleanup(app.dependency_overrides.clear)
        self.admin, self.ana, self.beto = TestClient(app), TestClient(app), TestClient(app)
        for c, correo in ((self.admin, "admin@ejemplo.bo"), (self.ana, "ana@ejemplo.bo"), (self.beto, "beto@ejemplo.bo")):
            self.ok(c.post("/auth/login", json={"correo": correo, "clave": CLAVE}))

    def ok(self, r, codigo=(200, 201, 204)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def activar(self, nivel="rapido", **cambios):
        return self.ok(self.admin.put(f"/admin/ia/modelos/{nivel}", json={**PRECIOS, **cambios}))

    def recargar(self, usuario_id, creditos, **kw):
        return self.ok(self.admin.post(f"/admin/ia/usuarios/{usuario_id}/creditos", json={"creditos": creditos, **kw}))

    def tarea(self, db, usuario_id=None, **kw):
        args = dict(agente="asistente", tarea="prueba", nivel="rapido", sistema="sistema", mensajes=[Mensaje("user", "hola")], max_salida=1000)
        return medicion.ejecutar(db, usuario_id or self.ana_id, **{**args, **kw})


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestLibro(Base_):
    def test_recarga_y_consumo_dejan_movimientos_y_saldo_coherente(self):
        with self.Sesion() as db:
            libro.mover(db, self.ana_id, 10, "recarga", clave="r1")
            libro.mover(db, self.ana_id, -3, "consumo")
            db.commit()
            suma = db.scalar(select(func.sum(CreditoMovimiento.creditos)).where(CreditoMovimiento.usuario_id == self.ana_id))
            self.assertEqual(libro.saldo(db, self.ana_id), D("7.0000"))
            self.assertEqual(D(str(suma)).quantize(D("0.0001")), D("7.0000"))  # el saldo es la suma del libro

    def test_el_saldo_nunca_queda_negativo(self):
        with self.Sesion() as db:
            libro.mover(db, self.ana_id, 5, "recarga")
            with self.assertRaises(libro.SaldoInsuficiente):
                libro.mover(db, self.ana_id, -5.0001, "consumo")
            self.assertEqual(libro.saldo(db, self.ana_id), D("5.0000"))

    def test_la_misma_clave_no_acredita_dos_veces(self):
        with self.Sesion() as db:
            a = libro.mover(db, self.ana_id, 10, "recarga", clave="pago-77")
            b = libro.mover(db, self.ana_id, 10, "recarga", clave="pago-77")
            db.commit()
            self.assertEqual(a.id, b.id)
            self.assertEqual(libro.saldo(db, self.ana_id), D("10.0000"))

    def test_el_bono_de_bienvenida_se_da_una_sola_vez(self):
        self.ok(self.admin.put("/admin/ia/configuracion", json={**self.ok(self.admin.get("/admin/ia/configuracion")), "bono_bienvenida_creditos": 2}))
        for _ in range(3):
            self.assertEqual(self.ok(self.ana.get("/ia/saldo"))["saldo"], 2.0)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestEjecutar(Base_):
    def test_ciclo_completo_reserva_libera_y_cobra_lo_real(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        with self.Sesion() as db:
            r = self.tarea(db)
            esperado = costos.creditos(costos.costo_usd(1000, 500, "0.30", "2.50"), "6.96", "2", "1")
            self.assertEqual(r.creditos, esperado)
            self.assertEqual(r.saldo, D("5") - esperado)
            self.assertEqual((r.tokens_entrada, r.tokens_salida), (1000, 500))
            tipos = [m.tipo for m in db.scalars(select(CreditoMovimiento).where(CreditoMovimiento.usuario_id == self.ana_id).order_by(CreditoMovimiento.id))]
            self.assertEqual(tipos, ["recarga", "reserva", "liberacion", "consumo"])
            u = db.get(UsoIa, r.uso_id)
            self.assertEqual((u.estado, u.tokens_entrada, u.tokens_salida, u.modelo_id), ("ok", 1000, 500, "modelo-de-prueba"))  # los tokens reales quedan registrados

    def test_si_el_modelo_falla_no_se_cobra_nada(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        self.falso.error = RuntimeError("503 de prueba")
        with self.Sesion() as db:
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)
            self.assertEqual(c.exception.codigo, 502)
            self.assertEqual(libro.saldo(db, self.ana_id), D("5.0000"))
            self.assertEqual(db.scalar(select(UsoIa.estado)), "error")

    def test_sin_saldo_no_se_llama_al_modelo(self):
        self.activar()
        with self.Sesion() as db:
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)
            self.assertEqual(c.exception.codigo, 402)
        self.assertEqual(self.falso.llamadas, [])

    def test_nivel_apagado_o_ia_desactivada(self):
        with self.Sesion() as db:
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)  # los modelos arrancan apagados
            self.assertEqual(c.exception.codigo, 409)
        self.activar()
        self.recargar(self.ana_id, 5)
        self.ok(self.admin.put("/admin/ia/configuracion", json={**self.ok(self.admin.get("/admin/ia/configuracion")), "ia_activa": False}))
        with self.Sesion() as db:
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)
            self.assertEqual(c.exception.codigo, 503)

    def test_tope_por_tarea(self):
        self.activar()
        self.recargar(self.ana_id, 500)
        self.ok(self.admin.put("/admin/ia/configuracion", json={**self.ok(self.admin.get("/admin/ia/configuracion")), "tope_solicitud_creditos": 0.01}))
        with self.Sesion() as db:
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)
            self.assertEqual(c.exception.codigo, 422)
        self.assertEqual(self.falso.llamadas, [])

    def test_tope_diario(self):
        self.activar()
        self.recargar(self.ana_id, 500)
        with self.Sesion() as db:
            maximo = medicion.estimar(db, "rapido", 20, 1000)["creditos"]
        cfg = self.ok(self.admin.get("/admin/ia/configuracion"))
        self.ok(self.admin.put("/admin/ia/configuracion", json={**cfg, "tope_dia_creditos": float(maximo * 2)}))  # caben dos tareas, no tres
        with self.Sesion() as db:
            self.tarea(db)
            self.tarea(db)
            with self.assertRaises(medicion.ErrorIa) as c:
                self.tarea(db)
            self.assertEqual(c.exception.codigo, 429)

    def test_el_cobro_nunca_supera_lo_reservado(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        self.falso.tokens_salida = 10_000_000  # el modelo «gasta» mucho más de lo permitido
        with self.Sesion() as db:
            maximo = medicion.estimar(db, "rapido", 20, 1000)["creditos"]
            r = self.tarea(db)
            self.assertEqual(r.creditos, maximo)
            self.assertGreaterEqual(libro.saldo(db, self.ana_id), 0)

    def test_dos_tareas_no_pueden_gastar_el_mismo_saldo(self):
        self.activar()
        with self.Sesion() as db:
            maximo = medicion.estimar(db, "rapido", 20, 1000)["creditos"]
            libro.mover(db, self.ana_id, maximo * D("1.5"), "recarga")  # alcanza para una reserva, no para dos
            db.commit()
            libro.mover(db, self.ana_id, -maximo, "reserva")
            with self.assertRaises(libro.SaldoInsuficiente):
                libro.mover(db, self.ana_id, -maximo, "reserva")

    def test_una_tarea_perdida_libera_su_reserva(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        with self.Sesion() as db:
            u = UsoIa(usuario_id=self.ana_id, agente="asistente", nivel="rapido", proveedor="gemini", modelo_id="m", creditos_reservados=D("2"), estado="en_curso")
            db.add(u)
            db.flush()
            libro.mover(db, self.ana_id, -2, "reserva", uso_id=u.id, clave=f"reserva:{u.id}")
            u.fecha = u.fecha - timedelta(minutes=medicion.HUERFANA_MIN + 1)
            db.commit()
            self.assertEqual(medicion.liberar_huerfanas(db, self.ana_id), 1)
            self.assertEqual(libro.saldo(db, self.ana_id), D("5.0000"))
            self.assertEqual(medicion.liberar_huerfanas(db, self.ana_id), 0)  # no se libera dos veces

    def test_sin_tokens_informados_no_hay_cobro_inventado(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        self.falso.tokens_entrada, self.falso.tokens_salida = 0, 0
        with self.Sesion() as db:
            self.assertEqual(self.tarea(db).creditos, D("0"))  # sin tokens informados no hay cobro inventado: el conteo real manda


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestApi(Base_):
    def test_cada_persona_ve_solo_su_saldo_y_sus_movimientos(self):
        self.activar()
        self.recargar(self.ana_id, 5, referencia="pago QR 001")
        self.assertEqual(self.ok(self.ana.get("/ia/saldo"))["saldo"], 5.0)
        self.assertEqual(self.ok(self.beto.get("/ia/saldo"))["saldo"], 0.0)
        self.assertEqual(len(self.ok(self.ana.get("/ia/movimientos"))), 1)
        self.assertEqual(self.ok(self.beto.get("/ia/movimientos")), [])
        with self.Sesion() as db:
            self.tarea(db)
        self.assertEqual(len(self.ok(self.ana.get("/ia/uso"))), 1)
        self.assertEqual(self.ok(self.beto.get("/ia/uso")), [])

    def test_el_filtro_por_dueno_cubre_las_tablas_de_ia(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        with self.Sesion() as db:
            self.tarea(db)
            alcance.fijar(db, self.beto_id)
            for t in (CreditoMovimiento, UsoIa):
                self.assertEqual(db.scalars(select(t)).all(), [], t.__name__)

    def test_solo_el_administrador_administra_la_ia(self):
        for ruta in ("/admin/ia/configuracion", "/admin/ia/modelos", "/admin/ia/consumo"):
            self.assertEqual(self.ana.get(ruta).status_code, 403, ruta)
        self.assertEqual(self.ana.post(f"/admin/ia/usuarios/{self.ana_id}/creditos", json={"creditos": 100}).status_code, 403)
        self.assertEqual(self.ana.put("/admin/ia/modelos/rapido", json=PRECIOS).status_code, 403)
        self.assertEqual(TestClient(app).get("/ia/saldo").status_code, 401)

    def test_no_se_activa_un_modelo_sin_definir_o_gratis(self):
        r = self.admin.put("/admin/ia/modelos/experto", json={**PRECIOS, "modelo_id": "(definir)"})
        self.assertEqual(r.status_code, 422)
        r = self.admin.put("/admin/ia/modelos/rapido", json={**PRECIOS, "precio_entrada_usd": 0, "precio_salida_usd": 0})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.admin.put("/admin/ia/modelos/inexistente", json=PRECIOS).status_code, 404)

    def test_acreditar_con_clave_es_idempotente_y_queda_auditado(self):
        a = self.recargar(self.ana_id, 10, clave="pago-1", referencia="QR 1")
        b = self.recargar(self.ana_id, 10, clave="pago-1", referencia="QR 1")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(self.ok(self.ana.get("/ia/saldo"))["saldo"], 10.0)
        with self.Sesion() as db:
            self.assertGreaterEqual(db.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.accion == "IA_CREDITOS_RECARGA")), 1)

    def test_un_ajuste_no_puede_dejar_saldo_negativo_ni_una_recarga_restar(self):
        self.recargar(self.ana_id, 3)
        self.assertEqual(self.admin.post(f"/admin/ia/usuarios/{self.ana_id}/creditos", json={"tipo": "ajuste", "creditos": -5}).status_code, 422)
        self.assertEqual(self.admin.post(f"/admin/ia/usuarios/{self.ana_id}/creditos", json={"tipo": "recarga", "creditos": -1}).status_code, 422)
        self.recargar(self.ana_id, -2, tipo="ajuste")
        self.assertEqual(self.ok(self.ana.get("/ia/saldo"))["saldo"], 1.0)

    def test_saldo_informa_si_la_ia_esta_disponible(self):
        self.assertFalse(self.ok(self.ana.get("/ia/saldo"))["ia_disponible"])  # arranca apagada
        self.activar()
        s = self.ok(self.ana.get("/ia/saldo"))
        self.assertEqual((s["ia_disponible"], s["niveles"]), (True, ["rapido"]))

    def test_probar_modelo_no_cobra_a_nadie(self):
        self.activar()
        r = self.ok(self.admin.post("/admin/ia/modelos/rapido/probar"))
        self.assertEqual((r["tokens_entrada"], r["tokens_salida"]), (1000, 500))
        self.assertGreater(r["creditos_equivalentes"], 0)
        with self.Sesion() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(UsoIa)), 0)

    def test_consumo_suma_costo_real_y_cobro(self):
        self.activar()
        self.recargar(self.ana_id, 5)
        with self.Sesion() as db:
            self.tarea(db)
            self.tarea(db, agente="apu")
        c = self.ok(self.admin.get("/admin/ia/consumo"))
        self.assertEqual({g["agente"] for g in c["grupos"]}, {"asistente", "apu"})
        self.assertAlmostEqual(c["costo_usd_total"], 0.00155 * 2, places=6)
        self.assertGreater(c["creditos_cobrados_total"], c["costo_usd_total"])  # el margen se ve
