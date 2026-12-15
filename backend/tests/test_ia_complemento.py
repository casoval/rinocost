"""Complemento de IA: planes «ia» con créditos mensuales, que se contratan aparte del plan de la cuenta."""
import importlib.util
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")
from datetime import timedelta

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))

if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db.base import Base
    from app.db.models import ConfiguracionIa, CreditoMovimiento, ModeloIa, Plan, Suscripcion
    from app.db.session import get_db
    from app.ia import creditos as libro, plan_ia, semillas
    from app.main import app
    from app.planes import servicio
    from app.services import unidades

CLAVE = "clave-segura-123"


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides.clear()
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False, autoflush=False)
        with self.Sesion() as db:
            unidades.sembrar(db)
            servicio.sembrar(db)
            semillas.sembrar(db)
            cuentas.crear_usuario(db, "admin@ejemplo.bo", "Admin", CLAVE, rol="admin")
            db.commit()

        def get_db_():
            db = self.Sesion()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = get_db_
        self.admin, self.ana = TestClient(app), TestClient(app)
        self.ok(self.admin.post("/auth/login", json={"correo": "admin@ejemplo.bo", "clave": CLAVE}))
        self.ok(self.ana.post("/auth/registro", json={"correo": "ana@ejemplo.bo", "nombre": "Ana", "clave": CLAVE}))
        self.id_ana = self.ok(self.ana.get("/auth/yo"))["id"]
        self.plan = {p["codigo"]: p["id"] for p in self.ok(self.admin.get("/admin/planes"))}

    def tearDown(self):
        app.dependency_overrides.clear()

    def ok(self, r, codigo=(200, 201, 204)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def acreditar(self, plan, meses=1):
        return self.ok(self.admin.post("/admin/suscripciones", json={"usuario_id": self.id_ana, "plan_id": self.plan[plan], "meses": meses}))

    def encender_ia(self, nivel=True, general=True):
        with self.Sesion() as db:
            db.get(ConfiguracionIa, 1).ia_activa = general
            m = db.scalar(select(ModeloIa).where(ModeloIa.nivel == "rapido"))
            m.modelo_id, m.precio_entrada_usd, m.precio_salida_usd, m.activo = "x-modelo", 0.3, 2.5, nivel
            db.commit()

    def saldo(self):
        return self.ok(self.ana.get("/ia/saldo"))["saldo"]

    def renovar(self, sus, dias):
        """Entrega lo que corresponde `dias` días después del inicio de la suscripción; devuelve los créditos entregados."""
        with self.Sesion() as db:
            s = db.get(Suscripcion, sus["id"])
            r = plan_ia.renovar(db, self.id_ana, servicio.con_zona(s.inicio) + timedelta(days=dias))
            db.commit()
            return float(r)


class TestSiembra(Base_):
    def test_tres_complementos_de_ia_con_precio_y_creditos(self):
        with self.Sesion() as db:
            filas = {p.codigo: (p.tipo, float(p.precio_mensual), float(p.creditos_mensuales)) for p in db.scalars(select(Plan).where(Plan.tipo == "ia"))}
        self.assertEqual(filas, {"ia_inicial": ("ia", 50.0, 55.0), "ia_plus": ("ia", 100.0, 115.0), "ia_total": ("ia", 200.0, 240.0)})

    def test_los_planes_base_siguen_siendo_base_y_sin_creditos(self):
        with self.Sesion() as db:
            for p in db.scalars(select(Plan).where(Plan.codigo.in_(["gratis", "independiente", "profesional", "empresa"]))):
                self.assertEqual((p.tipo, float(p.creditos_mensuales)), ("base", 0.0))

    def test_sembrar_otra_vez_no_duplica_ni_pisa_cambios(self):
        self.ok(self.admin.put(f"/admin/planes/{self.plan['ia_plus']}", json={"nombre": "IA Plus", "precio_mensual": 90, "creditos_mensuales": 130}))
        with self.Sesion() as db:
            self.assertEqual(servicio.sembrar(db), 0)
            p = db.scalar(select(Plan).where(Plan.codigo == "ia_plus"))
            self.assertEqual((float(p.precio_mensual), float(p.creditos_mensuales)), (90.0, 130.0))

    def test_el_administrador_puede_crear_otro_complemento(self):
        p = self.ok(self.admin.post("/admin/planes", json={"codigo": "ia_extra", "nombre": "IA Extra", "precio_mensual": 150, "creditos_mensuales": 170, "tipo": "ia"}))
        self.assertEqual((p["tipo"], p["creditos_mensuales"]), ("ia", 170.0))

    def test_creditos_negativos_se_rechazan(self):
        r = self.admin.put(f"/admin/planes/{self.plan['ia_plus']}", json={"nombre": "IA Plus", "precio_mensual": 100, "creditos_mensuales": -1})
        self.assertEqual(r.status_code, 422)


class TestContratar(Base_):
    def test_el_complemento_no_cambia_el_plan_de_la_cuenta(self):
        self.acreditar("independiente", 3)
        self.acreditar("ia_plus", 1)
        e = self.ok(self.ana.get("/suscripcion"))
        self.assertEqual((e["estado"], e["plan"]["codigo"]), ("vigente", "independiente"))
        self.assertEqual((e["ia"]["nombre"], e["ia"]["creditos_mensuales"]), ("IA Plus", 115.0))

    def test_solo_con_el_complemento_la_cuenta_sigue_en_el_plan_gratis_y_con_sus_limites(self):
        self.acreditar("ia_inicial", 1)
        e = self.ok(self.ana.get("/suscripcion"))
        self.assertEqual((e["estado"], e["plan"]["codigo"], e["uso"]["proyectos"]["limite"]), ("gratis", "gratis", 1))
        self.assertEqual(e["ia"]["nombre"], "IA Inicial")

    def test_cambiar_de_complemento_reemplaza_solo_al_complemento(self):
        self.acreditar("independiente", 3)
        a = self.acreditar("ia_inicial", 1)
        self.acreditar("ia_total", 1)
        e = self.ok(self.ana.get("/suscripcion"))
        self.assertEqual((e["plan"]["codigo"], e["ia"]["nombre"]), ("independiente", "IA Total"))
        estados = {s["plan_id"]: s["estado"] for s in self.ok(self.admin.get(f"/admin/suscripciones?usuario_id={self.id_ana}"))}
        self.assertEqual((estados[self.plan["independiente"]], estados[self.plan["ia_inicial"]], estados[self.plan["ia_total"]]), ("activa", "reemplazada", "activa"))
        self.assertEqual(a["creditos_mensuales"], 55.0)

    def test_renovar_el_mismo_complemento_sigue_donde_terminaba(self):
        a, b = self.acreditar("ia_plus", 1), self.acreditar("ia_plus", 1)
        self.assertEqual(b["inicio"], a["fin"])

    def test_el_catalogo_marca_el_complemento_actual_y_el_plan_actual_por_separado(self):
        self.encender_ia()
        self.acreditar("profesional", 1)
        self.acreditar("ia_plus", 1)
        actuales = {p["codigo"] for p in self.ok(self.ana.get("/planes")) if p["es_actual"]}
        self.assertEqual(actuales, {"profesional", "ia_plus"})
        ia = next(p for p in self.ok(self.ana.get("/planes")) if p["codigo"] == "ia_plus")
        self.assertEqual((ia["tipo"], ia["creditos_mensuales"]), ("ia", 115.0))


class TestCatalogo(Base_):
    def codigos(self):
        return {p["codigo"] for p in self.ok(self.ana.get("/planes"))}

    def test_sin_la_configuracion_de_ia_sembrada_el_catalogo_sigue_funcionando(self):
        with self.Sesion() as db:
            db.delete(db.get(ConfiguracionIa, 1))
            db.commit()
        self.assertTrue({"gratis", "independiente"} <= self.codigos())
        self.assertFalse({"ia_plus"} & self.codigos())

    def test_con_la_ia_apagada_no_se_ofrece_el_complemento(self):
        self.assertTrue({"gratis", "independiente"} <= self.codigos())
        self.assertFalse({"ia_inicial", "ia_plus", "ia_total"} & self.codigos())

    def test_con_la_ia_encendida_pero_sin_ningun_nivel_activo_tampoco(self):
        self.encender_ia(nivel=False)
        self.assertFalse({"ia_inicial", "ia_plus", "ia_total"} & self.codigos())

    def test_con_un_nivel_activo_pero_la_ia_apagada_tampoco(self):
        self.encender_ia(general=False)
        self.assertFalse({"ia_inicial", "ia_plus", "ia_total"} & self.codigos())

    def test_con_la_ia_funcionando_se_ofrecen_los_tres(self):
        self.encender_ia()
        self.assertTrue({"ia_inicial", "ia_plus", "ia_total"} <= self.codigos())

    def test_el_administrador_siempre_los_ve_para_editarlos(self):
        self.assertTrue({"ia_inicial", "ia_plus", "ia_total"} <= set(self.plan))

    def test_quien_ya_lo_tiene_conserva_sus_creditos_aunque_se_apague_la_oferta(self):
        self.acreditar("ia_plus", 1)
        self.assertEqual(self.saldo(), 115.0)
        self.assertFalse({"ia_plus"} & self.codigos())


class TestCreditos(Base_):
    def test_al_activar_entrega_el_primer_mes_y_verlo_dos_veces_no_acredita_dos_veces(self):
        self.acreditar("ia_plus", 1)
        self.assertEqual(self.saldo(), 115.0)
        self.assertEqual(self.saldo(), 115.0)

    def test_los_meses_se_entregan_al_empezar_cada_uno_y_nunca_mas_de_los_contratados(self):
        s = self.acreditar("ia_inicial", 3)
        self.assertEqual(self.saldo(), 55.0)
        self.assertEqual(self.renovar(s, 10), 0.0)    # el mes 2 todavía no empieza
        self.assertEqual(self.renovar(s, 40), 55.0)   # empezó el mes 2
        self.assertEqual(self.renovar(s, 40), 0.0)    # repetirlo no acredita otra vez
        self.assertEqual(self.renovar(s, 400), 55.0)  # pasó todo el periodo: solo faltaba el mes 3
        self.assertEqual(self.saldo(), 165.0)

    def test_si_la_persona_vuelve_tarde_recibe_los_meses_atrasados_de_una_vez(self):
        s = self.acreditar("ia_inicial", 3)
        self.assertEqual(self.renovar(s, 70), 110.0)

    def test_cambiar_los_creditos_del_plan_despues_no_altera_lo_ya_vendido(self):
        s = self.acreditar("ia_inicial", 3)
        self.ok(self.admin.put(f"/admin/planes/{self.plan['ia_inicial']}", json={"nombre": "IA Inicial", "precio_mensual": 50, "creditos_mensuales": 1}))
        self.assertEqual(self.renovar(s, 40), 55.0)

    def test_cancelar_detiene_las_entregas_nuevas_y_conserva_lo_entregado(self):
        s = self.acreditar("ia_inicial", 3)
        self.ok(self.admin.post(f"/admin/suscripciones/{s['id']}/cancelar"))
        self.assertEqual(self.renovar(s, 70), 0.0)
        self.assertEqual(self.saldo(), 55.0)

    def test_un_plan_base_nunca_entrega_creditos(self):
        s = self.acreditar("profesional", 3)
        self.assertEqual(self.renovar(s, 70), 0.0)
        self.assertEqual(self.saldo(), 0.0)

    def test_queda_en_el_libro_con_una_referencia_legible(self):
        self.acreditar("ia_plus", 1)
        self.saldo()
        with self.Sesion() as db:
            m = db.scalar(select(CreditoMovimiento).where(CreditoMovimiento.clave.like("plan:%")))
            self.assertEqual((m.tipo, float(m.creditos), m.referencia), ("recarga", 115.0, "IA Plus · mes 1 de 1"))

    def test_el_estimador_ve_el_saldo_del_complemento(self):
        self.acreditar("ia_inicial", 1)
        with self.Sesion() as db:
            from app.db.models import ModeloIa
            for n in ("rapido",):
                m = db.scalar(select(ModeloIa).where(ModeloIa.nivel == n))
                m.modelo_id, m.precio_entrada_usd, m.precio_salida_usd, m.activo = "x-modelo", 0.3, 2.5, True
            db.commit()
        e = self.ok(self.ana.get("/ia/estimar?nivel=rapido&caracteres=100"))
        self.assertEqual(e["saldo"], 55.0)


class TestPanel(Base_):
    def test_el_listado_de_personas_muestra_el_plan_de_la_cuenta_y_aparte_el_complemento(self):
        self.acreditar("independiente", 1)
        self.acreditar("ia_plus", 1)
        fila = next(u for u in self.ok(self.admin.get("/admin/usuarios")) if u["id"] == self.id_ana)
        self.assertEqual((fila["plan_codigo"], fila["ia_nombre"]), ("independiente", "IA Plus"))

    def test_las_estadisticas_cuentan_cada_plan_y_los_ingresos_incluyen_al_complemento(self):
        self.acreditar("independiente", 1)
        self.acreditar("ia_plus", 1)
        est = self.ok(self.admin.get("/admin/estadisticas"))
        personas = {p["codigo"]: p["personas"] for p in est["planes"]}
        self.assertEqual((personas["independiente"], personas["ia_plus"], personas["gratis"]), (1, 1, 1))  # gratis = el administrador
        self.assertEqual((est["suscripciones_vigentes"], est["complementos_ia_vigentes"]), (1, 1))
        self.assertEqual(est["ingresos"]["total"], 130.0)


if __name__ == "__main__":
    unittest.main()
