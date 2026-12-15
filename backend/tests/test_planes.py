"""Planes, descuentos, promociones, suscripciones y límites (etapa 0.3)."""
import importlib.util
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas por el registro antiguo (sin código al correo)
from datetime import datetime, timedelta, timezone
from decimal import Decimal

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))
from app.planes import precios
from app.planes.precios import Promo, cotizar, sumar_meses

if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db.base import Base
    from app.db.models import Auditoria, Plan, Promocion, Suscripcion
    from app.db.session import get_db
    from app.main import app
    from app.planes import servicio
    from app.services import unidades

D = Decimal
CLAVE = "clave-segura-123"


class TestPrecios(unittest.TestCase):
    def test_sin_descuentos(self):
        c = cotizar("30", 1)
        self.assertEqual((c.lista, c.total, c.ahorro), (D("30.00"), D("30.00"), D("0.00")))

    def test_descuento_por_duracion(self):
        c = cotizar("30", 12, 17)
        self.assertEqual((c.lista, c.descuento_duracion, c.total), (D("360.00"), D("61.20"), D("298.80")))

    def test_acumulan_duracion_y_promocion(self):
        c = cotizar("30", 3, 5, Promo("porcentaje", D(20)), "acumular")
        self.assertEqual((c.lista, c.descuento_duracion, c.descuento_promocion, c.total), (D("90.00"), D("4.50"), D("17.10"), D("68.40")))

    def test_los_descuentos_suman_exacto(self):
        for pm in ("33.33", "70", "179.99"):
            for m, pct in ((1, 0), (3, 5), (6, 10), (12, 17)):
                for promo in (None, Promo("porcentaje", D("12.5")), Promo("monto", D("7"))):
                    c = cotizar(pm, m, pct, promo)
                    self.assertEqual(c.lista - c.descuento_duracion - c.descuento_promocion, c.total)

    def test_modo_mayor_toma_solo_el_mejor(self):
        # duración 10 % contra promoción 20 %: gana la promoción y no se suman
        c = cotizar("100", 6, 10, Promo("porcentaje", D(20)), "mayor")
        self.assertEqual(c.total, D("480.00"))
        # duración 17 % contra promoción 5 %: gana la duración
        c = cotizar("100", 12, 17, Promo("porcentaje", D(5)), "mayor")
        self.assertEqual((c.total, c.descuento_promocion), (D("996.00"), D("0.00")))

    def test_promocion_en_monto_y_nunca_negativo(self):
        self.assertEqual(cotizar("30", 1, 0, Promo("monto", D(10))).total, D("20.00"))
        self.assertEqual(cotizar("30", 1, 0, Promo("monto", D(999))).total, D("0.00"))

    def test_entradas_invalidas(self):
        for args in (("-1", 1), ("30", 0), ("30", 1, 101), ("30", 1, 0, Promo("porcentaje", D(101)))):
            with self.assertRaises(precios.ErrorPrecio):
                cotizar(*args)

    def test_sumar_meses_ajusta_fin_de_mes(self):
        self.assertEqual(sumar_meses(datetime(2026, 1, 31), 1), datetime(2026, 2, 28))
        self.assertEqual(sumar_meses(datetime(2026, 11, 30), 3), datetime(2027, 2, 28))
        self.assertEqual(sumar_meses(datetime(2026, 12, 15), 12), datetime(2027, 12, 15))


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False, autoflush=False)
        with self.Sesion() as db:
            unidades.sembrar(db)
            servicio.sembrar(db)
            cuentas.crear_usuario(db, "admin@ejemplo.bo", "Admin", CLAVE, rol="admin")
            db.commit()

        def get_db_():
            db = self.Sesion()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = get_db_
        self.admin, self.ana, self.beto = TestClient(app), TestClient(app), TestClient(app)
        self.ok(self.admin.post("/auth/login", json={"correo": "admin@ejemplo.bo", "clave": CLAVE}))
        for c, correo in ((self.ana, "ana@ejemplo.bo"), (self.beto, "beto@ejemplo.bo")):
            self.ok(c.post("/auth/registro", json={"correo": correo, "nombre": correo[:3], "clave": CLAVE}))
        self.id_ana = self.ok(self.ana.get("/auth/yo"))["id"]
        self.plan = {p["codigo"]: p["id"] for p in self.ok(self.admin.get("/admin/planes"))}

    def tearDown(self):
        app.dependency_overrides.clear()

    def ok(self, r, codigo=(200, 201, 204)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def acreditar(self, usuario_id, plan="independiente", meses=1, **kw):
        return self.ok(self.admin.post("/admin/suscripciones", json={"usuario_id": usuario_id, "plan_id": self.plan[plan], "meses": meses, **kw}))


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestSiembra(Base_):
    def test_planes_y_duraciones_iniciales(self):
        self.assertEqual(sorted(self.plan), ["empresa", "gratis", "ia_inicial", "ia_plus", "ia_total", "independiente", "profesional"])
        self.assertEqual([d["meses"] for d in self.ok(self.admin.get("/admin/duraciones"))], [1, 3, 6, 12])

    def test_sembrar_dos_veces_no_duplica_ni_pisa_cambios(self):
        self.ok(self.admin.put(f"/admin/planes/{self.plan['independiente']}", json={"nombre": "Indep", "precio_mensual": 45}))
        with self.Sesion() as db:
            self.assertEqual(servicio.sembrar(db), 0)
            self.assertEqual(float(db.scalar(select(Plan.precio_mensual).where(Plan.codigo == "independiente"))), 45.0)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestAdmin(Base_):
    def test_solo_el_admin_entra(self):
        for ruta in ("/admin/planes", "/admin/duraciones", "/admin/promociones", "/admin/configuracion", "/admin/suscripciones", "/admin/auditoria"):
            self.assertEqual(self.ana.get(ruta).status_code, 403, ruta)
            self.assertEqual(TestClient(app).get(ruta).status_code, 401, ruta)
        self.assertEqual(self.ana.put(f"/admin/planes/{self.plan['gratis']}", json={"nombre": "X", "precio_mensual": 1}).status_code, 403)
        self.assertEqual(self.ana.post("/admin/suscripciones", json={"usuario_id": self.id_ana, "plan_id": self.plan["empresa"], "meses": 12}).status_code, 403)

    def test_editar_plan_y_queda_en_auditoria(self):
        pid = self.plan["profesional"]
        self.ok(self.admin.put(f"/admin/planes/{pid}", json={"nombre": "Profesional", "precio_mensual": 85, "max_proyectos": 150}))
        self.assertEqual(next(p for p in self.ok(self.admin.get("/admin/planes")) if p["id"] == pid)["max_proyectos"], 150)
        reg = self.ok(self.admin.get("/admin/auditoria?accion=PLAN_EDITADO"))[0]
        self.assertEqual((reg["detalle"]["antes"]["precio_mensual"], reg["detalle"]["despues"]["precio_mensual"]), (70.0, 85.0))

    def test_el_plan_gratis_no_se_desactiva(self):
        r = self.admin.put(f"/admin/planes/{self.plan['gratis']}", json={"nombre": "Gratis", "precio_mensual": 0, "activo": False})
        self.assertEqual(r.status_code, 422)

    def test_crear_plan_nuevo_y_codigo_repetido(self):
        self.ok(self.admin.post("/admin/planes", json={"codigo": "grande", "nombre": "Grande", "precio_mensual": 300}))
        self.assertEqual(self.admin.post("/admin/planes", json={"codigo": "grande", "nombre": "Otro", "precio_mensual": 1}).status_code, 409)

    def test_cambiar_descuento_de_duracion(self):
        self.ok(self.admin.put("/admin/duraciones", json={"meses": 12, "descuento_pct": 25}))
        c = self.ok(self.admin.get(f"/admin/cotizar?plan_id={self.plan['independiente']}&meses=12"))
        self.assertEqual((c["lista"], c["descuento_duracion"], c["total"]), (360.0, 90.0, 270.0))

    def test_duracion_desactivada_no_se_ofrece(self):
        self.ok(self.admin.put("/admin/duraciones", json={"meses": 6, "descuento_pct": 10, "activo": False}))
        self.assertEqual(self.admin.get(f"/admin/cotizar?plan_id={self.plan['independiente']}&meses=6").status_code, 422)

    def test_validaciones_de_promocion(self):
        malas = [{"nombre": "X", "tipo": "porcentaje", "valor": 150}, {"nombre": "X", "tipo": "monto", "valor": 5, "plan_id": 9999},
                 {"nombre": "X", "tipo": "monto", "valor": 5, "usuario_id": 9999},
                 {"nombre": "X", "tipo": "monto", "valor": 5, "inicio": "2026-12-10T00:00:00", "fin": "2026-12-01T00:00:00"},
                 {"nombre": "X", "tipo": "regalo", "valor": 5}]
        for m in malas:
            self.assertEqual(self.admin.post("/admin/promociones", json=m).status_code, 422, m)

    def test_configuracion(self):
        self.ok(self.admin.put("/admin/configuracion", json={"combinar_descuentos": "mayor", "dias_gracia": 3}))
        self.assertEqual(self.ok(self.admin.get("/admin/configuracion")), {"combinar_descuentos": "mayor", "dias_gracia": 3})
        self.assertEqual(self.admin.put("/admin/configuracion", json={"combinar_descuentos": "x", "dias_gracia": 3}).status_code, 422)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestPromociones(Base_):
    def cot(self, plan="independiente", meses=1, usuario=None):
        q = f"/admin/cotizar?plan_id={self.plan[plan]}&meses={meses}" + (f"&usuario_id={usuario}" if usuario else "")
        return self.ok(self.admin.get(q))

    def promo(self, **kw):
        return self.ok(self.admin.post("/admin/promociones", json={"nombre": "Promo", "tipo": "porcentaje", "valor": 20, **kw}))

    def test_promocion_general(self):
        self.promo()
        self.assertEqual(self.cot()["total"], 24.0)

    def test_fuera_de_fechas_no_aplica(self):
        ayer, manana = (datetime.now() - timedelta(days=1)).isoformat(), (datetime.now() + timedelta(days=1)).isoformat()
        self.promo(inicio=manana)  # aún no empieza
        self.promo(fin=ayer)  # ya terminó
        self.assertEqual(self.cot()["total"], 30.0)
        self.promo(inicio=ayer, fin=manana)
        self.assertEqual(self.cot()["total"], 24.0)

    def test_solo_el_plan_indicado(self):
        self.promo(plan_id=self.plan["empresa"])
        self.assertEqual(self.cot("independiente")["total"], 30.0)
        self.assertEqual(self.cot("empresa")["total"], 144.0)

    def test_individual_gana_sobre_general_aunque_sea_menor(self):
        self.promo(nombre="General", valor=50)
        self.promo(nombre="Para Ana", valor=10, usuario_id=self.id_ana)
        self.assertEqual(self.cot()["promocion"], "General")  # sin persona: la general
        c = self.cot(usuario=self.id_ana)
        self.assertEqual((c["promocion"], c["total"]), ("Para Ana", 27.0))
        self.assertEqual(self.cot(usuario=self.ok(self.beto.get("/auth/yo"))["id"])["promocion"], "General")

    def test_entre_varias_generales_gana_la_mejor(self):
        self.promo(nombre="Chica", valor=10)
        self.promo(nombre="Grande", valor=30)
        self.assertEqual(self.cot()["promocion"], "Grande")

    def test_modo_mayor_no_anota_promocion_que_no_gano(self):
        self.ok(self.admin.put("/admin/configuracion", json={"combinar_descuentos": "mayor", "dias_gracia": 7}))
        self.promo(valor=5)
        c = self.cot(meses=12)  # la duración (17 %) gana a la promoción (5 %)
        self.assertEqual((c["promocion"], c["descuento_promocion"]), (None, 0.0))

    def test_desactivar_promocion(self):
        pid = self.promo()["id"]
        self.ok(self.admin.delete(f"/admin/promociones/{pid}"))
        self.assertEqual(self.cot()["total"], 30.0)
        self.assertTrue(self.ok(self.admin.get("/admin/promociones"))[0]["activa"] is False)  # queda el historial

    def test_el_usuario_ve_su_precio_con_promocion_y_no_la_de_otro(self):
        self.promo(nombre="Para Ana", valor=50, usuario_id=self.id_ana)
        mio = lambda c: next(p for p in self.ok(c.get("/planes")) if p["codigo"] == "independiente")["opciones"][0]
        self.assertEqual(mio(self.ana)["total"], 15.0)
        self.assertEqual(mio(self.beto)["total"], 30.0)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestSuscripciones(Base_):
    def estado(self, c):
        return self.ok(c.get("/suscripcion"))

    def test_sin_suscripcion_es_gratis(self):
        e = self.estado(self.ana)
        self.assertEqual((e["estado"], e["plan"]["codigo"]), ("gratis", "gratis"))
        self.assertEqual(e["uso"]["proyectos"], {"usados": 0, "limite": 1})

    def test_acreditar_guarda_el_precio_aplicado(self):
        self.ok(self.admin.post("/admin/promociones", json={"nombre": "Promo", "tipo": "porcentaje", "valor": 20}))
        s = self.acreditar(self.id_ana, meses=3)
        self.assertEqual((s["precio_lista"], s["descuento_duracion"], s["descuento_promocion"], s["precio_final"]), (90.0, 4.5, 17.1, 68.4))
        self.assertEqual(self.estado(self.ana)["plan"]["codigo"], "independiente")
        # cambiar el precio del plan después no toca lo ya cobrado
        self.ok(self.admin.put(f"/admin/planes/{self.plan['independiente']}", json={"nombre": "Indep", "precio_mensual": 999}))
        self.assertEqual(self.ok(self.admin.get(f"/admin/suscripciones?usuario_id={self.id_ana}"))[0]["precio_final"], 68.4)

    def test_no_se_contrata_el_gratis_ni_planes_inexistentes(self):
        self.assertEqual(self.admin.post("/admin/suscripciones", json={"usuario_id": self.id_ana, "plan_id": self.plan["gratis"], "meses": 1}).status_code, 422)
        self.assertEqual(self.admin.post("/admin/suscripciones", json={"usuario_id": self.id_ana, "plan_id": 9999, "meses": 1}).status_code, 422)
        self.assertEqual(self.admin.post("/admin/suscripciones", json={"usuario_id": 9999, "plan_id": self.plan["empresa"], "meses": 1}).status_code, 404)
        self.assertEqual(self.admin.post("/admin/suscripciones", json={"usuario_id": self.id_ana, "plan_id": self.plan["empresa"], "meses": 7}).status_code, 422)

    def test_renovar_el_mismo_plan_extiende_desde_el_fin(self):
        a = self.acreditar(self.id_ana, meses=1)
        b = self.acreditar(self.id_ana, meses=1)
        self.assertEqual(b["inicio"], a["fin"])

    def test_cambiar_de_plan_reemplaza_la_anterior(self):
        self.acreditar(self.id_ana, "independiente", 6)
        self.acreditar(self.id_ana, "profesional", 1)
        estados = {s["plan_id"]: s["estado"] for s in self.ok(self.admin.get(f"/admin/suscripciones?usuario_id={self.id_ana}"))}
        self.assertEqual(estados, {self.plan["independiente"]: "reemplazada", self.plan["profesional"]: "activa"})
        self.assertEqual(self.estado(self.ana)["plan"]["codigo"], "profesional")

    def test_cancelar_vuelve_a_gratis(self):
        s = self.acreditar(self.id_ana)
        self.ok(self.admin.post(f"/admin/suscripciones/{s['id']}/cancelar"))
        self.assertEqual(self.estado(self.ana)["plan"]["codigo"], "gratis")
        self.assertEqual(self.admin.post(f"/admin/suscripciones/{s['id']}/cancelar").status_code, 422)

    def test_vencida_con_gracia_y_luego_gratis(self):
        with self.Sesion() as db:
            serv = servicio
            s, _ = serv.activar(db, self.id_ana, self.plan["independiente"], 1, momento=datetime.now(timezone.utc) - timedelta(days=35))
            db.commit()
            fin = s.fin
            self.assertEqual(serv.situacion(db, self.id_ana, momento=fin - timedelta(days=1)).estado, "vigente")
            self.assertEqual(serv.situacion(db, self.id_ana, momento=fin + timedelta(days=3)).estado, "en_gracia")
            self.assertEqual(serv.situacion(db, self.id_ana, momento=fin + timedelta(days=8)).estado, "gratis")

    def test_acreditar_queda_en_auditoria(self):
        s = self.acreditar(self.id_ana, referencia="pago en efectivo")
        reg = self.ok(self.admin.get("/admin/auditoria?accion=SUSCRIPCION_ACREDITADA"))[0]
        self.assertEqual((reg["objeto"], reg["detalle"]["referencia"]), (f"suscripcion:{s['id']}", "pago en efectivo"))

    def test_la_persona_no_ve_suscripciones_de_otros(self):
        self.acreditar(self.id_ana, "empresa", 12)
        self.assertEqual(self.estado(self.beto)["plan"]["codigo"], "gratis")


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestLimites(Base_):
    def test_gratis_permite_uno_de_cada_cosa_y_bloquea_el_segundo(self):
        a = self.ana
        self.ok(a.post("/proyectos", json={"nombre": "P1"}))
        self.ok(a.post("/plantillas", json={"nombre": "T1"}))
        self.ok(a.post("/bibliotecas", json={"nombre": "B1"}))
        for ruta, cuerpo, recurso in (("/proyectos", {"nombre": "P2"}, "proyectos"), ("/plantillas", {"nombre": "T2"}, "plantillas"),
                                      ("/bibliotecas", {"nombre": "B2"}, "bibliotecas")):
            r = a.post(ruta, json=cuerpo)
            self.assertEqual(r.status_code, 403, ruta)
            self.assertEqual((r.json()["codigo"], r.json()["recurso"], r.json()["limite"]), ("LIMITE_PLAN", recurso, 1))
        self.assertEqual(len(a.get("/proyectos").json()), 1)  # el bloqueado no se guardó

    def test_los_limites_son_por_persona(self):
        self.ok(self.ana.post("/proyectos", json={"nombre": "P1"}))
        self.ok(self.beto.post("/proyectos", json={"nombre": "P1"}))

    def test_subir_de_plan_levanta_el_limite(self):
        self.ok(self.ana.post("/proyectos", json={"nombre": "P1"}))
        self.assertEqual(self.ana.post("/proyectos", json={"nombre": "P2"}).status_code, 403)
        self.acreditar(self.id_ana, "independiente", 1)
        self.ok(self.ana.post("/proyectos", json={"nombre": "P2"}))

    def test_limite_del_plan_editado_por_el_admin(self):
        self.acreditar(self.id_ana, "independiente", 1)
        self.ok(self.admin.put(f"/admin/planes/{self.plan['independiente']}", json={"nombre": "Indep", "precio_mensual": 30, "max_proyectos": 2}))
        self.ok(self.ana.post("/proyectos", json={"nombre": "P1"}))
        self.ok(self.ana.post("/proyectos", json={"nombre": "P2"}))
        self.assertEqual(self.ana.post("/proyectos", json={"nombre": "P3"}).status_code, 403)

    def test_sin_limite_si_el_valor_esta_vacio(self):
        self.acreditar(self.id_ana, "independiente", 1)
        self.ok(self.admin.put(f"/admin/planes/{self.plan['independiente']}", json={"nombre": "Indep", "precio_mensual": 30}))  # límites vacíos
        for i in range(5):
            self.ok(self.ana.post("/proyectos", json={"nombre": f"P{i}"}))

    def test_bajar_de_plan_conserva_lo_creado_y_solo_bloquea_crear_mas(self):
        s = self.acreditar(self.id_ana, "independiente", 1)
        for i in range(3):
            self.ok(self.ana.post("/proyectos", json={"nombre": f"P{i}"}))
        self.ok(self.admin.post(f"/admin/suscripciones/{s['id']}/cancelar"))  # vuelve a Gratis (límite 1) con 3 proyectos
        self.assertEqual(len(self.ana.get("/proyectos").json()), 3)
        pid = self.ana.get("/proyectos").json()[0]["id"]
        self.ok(self.ana.patch(f"/proyectos/{pid}", json={"nombre": "Renombrado"}), (200,))  # sigue pudiendo editar
        self.assertEqual(self.ana.post("/proyectos", json={"nombre": "Otro"}).status_code, 403)
        self.ok(self.ana.delete(f"/proyectos/{pid}"))  # y borrar

    def test_el_admin_no_tiene_tope_en_sus_propios_datos(self):
        for i in range(3):
            self.ok(self.admin.post("/proyectos", json={"nombre": f"A{i}"}))


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestPanel(Base_):
    def fila(self, correo):
        return next(u for u in self.ok(self.admin.get("/admin/usuarios")) if u["correo"] == correo)

    def test_solo_el_admin_ve_usuarios_y_estadisticas(self):
        for ruta in ("/admin/usuarios", "/admin/estadisticas"):
            self.assertEqual(self.ana.get(ruta).status_code, 403, ruta)
            self.assertEqual(TestClient(app).get(ruta).status_code, 401, ruta)
        self.assertEqual(self.ana.patch(f"/admin/usuarios/{self.id_ana}", json={"activo": False}).status_code, 403)

    def test_lista_con_plan_y_uso(self):
        self.ok(self.ana.post("/proyectos", json={"nombre": "P1"}))
        self.acreditar(self.id_ana, "profesional", 3)
        f = self.fila("ana@ejemplo.bo")
        self.assertEqual((f["plan_codigo"], f["estado_plan"], f["uso"]["proyectos"]), ("profesional", "vigente", 1))
        self.assertIsNotNone(f["plan_fin"])
        g = self.fila("beto@ejemplo.bo")
        self.assertEqual((g["plan_codigo"], g["estado_plan"], g["uso"]), ("gratis", "gratis", {"proyectos": 0, "plantillas": 0, "bibliotecas": 0}))
        self.assertEqual(self.fila("admin@ejemplo.bo")["rol"], "admin")

    def test_busqueda_y_filtros(self):
        self.assertEqual([u["correo"] for u in self.ok(self.admin.get("/admin/usuarios?q=BET"))], ["beto@ejemplo.bo"])
        self.assertEqual(len(self.ok(self.admin.get("/admin/usuarios?rol=admin"))), 1)
        self.assertEqual(len(self.ok(self.admin.get("/admin/usuarios?activo=false"))), 0)

    def test_el_admin_ve_la_lista_completa_aunque_sus_datos_sean_propios(self):
        self.assertEqual(len(self.ok(self.admin.get("/admin/usuarios"))), 3)  # admin, ana y beto: la lista no se filtra por dueño
        self.assertEqual(self.ok(self.admin.get("/proyectos")), [])  # y en la app solo ve lo suyo

    def test_suspender_cierra_sesiones_y_no_deja_entrar_y_reactivar_devuelve_el_acceso(self):
        self.ok(self.ana.post("/proyectos", json={"nombre": "P1"}))
        self.ok(self.admin.patch(f"/admin/usuarios/{self.id_ana}", json={"activo": False, "motivo": "pago pendiente"}))
        self.assertEqual(self.ana.get("/proyectos").status_code, 401)  # su sesión se cerró
        r = TestClient(app).post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.fila("ana@ejemplo.bo")["activo"], False)
        self.assertEqual(self.ok(self.admin.get("/admin/auditoria?accion=CUENTA_SUSPENDIDA"))[0]["detalle"]["motivo"], "pago pendiente")
        self.ok(self.admin.patch(f"/admin/usuarios/{self.id_ana}", json={"activo": True}))
        nueva = TestClient(app)
        self.ok(nueva.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}))
        self.assertEqual(len(nueva.get("/proyectos").json()), 1)  # sus datos se conservaron

    def test_no_se_suspende_a_si_mismo_ni_a_un_admin_ni_a_quien_no_existe(self):
        yo = self.ok(self.admin.get("/auth/yo"))["id"]
        self.assertEqual(self.admin.patch(f"/admin/usuarios/{yo}", json={"activo": False}).status_code, 422)
        with self.Sesion() as db:
            otro = cuentas.crear_usuario(db, "otro@ejemplo.bo", "Otro", CLAVE, rol="admin").id
        self.assertEqual(self.admin.patch(f"/admin/usuarios/{otro}", json={"activo": False}).status_code, 422)
        self.assertEqual(self.admin.patch("/admin/usuarios/9999", json={"activo": False}).status_code, 404)

    def test_el_rol_no_se_cambia_desde_la_web(self):
        r = self.admin.patch(f"/admin/usuarios/{self.id_ana}", json={"activo": True, "rol": "admin"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.fila("ana@ejemplo.bo")["rol"], "usuario")  # el campo «rol» se ignora
        self.assertEqual(self.ana.get("/admin/usuarios").status_code, 403)

    def test_estadisticas(self):
        self.acreditar(self.id_ana, "independiente", 1)  # 30 Bs
        self.acreditar(self.id_ana, "independiente", 12)  # 298,80 Bs (17 %)
        e = self.ok(self.admin.get("/admin/estadisticas"))
        self.assertEqual((e["usuarios"]["total"], e["usuarios"]["administradores"], e["usuarios"]["suspendidos"]), (3, 1, 0))
        self.assertEqual(e["suscripciones_vigentes"], 1)
        personas = {p["codigo"]: p["personas"] for p in e["planes"]}
        self.assertEqual((personas["independiente"], personas["gratis"]), (1, 2))
        self.assertEqual(e["ingresos"]["total"], 328.8)
        self.assertEqual(sum(m["monto"] for m in e["ingresos"]["por_mes"]), 328.8)
        self.assertEqual(len(e["ingresos"]["por_mes"]), 6)

    def test_ingresos_con_promocion_cuentan_lo_cobrado(self):
        self.ok(self.admin.post("/admin/promociones", json={"nombre": "Mitad", "tipo": "porcentaje", "valor": 50}))
        self.acreditar(self.id_ana, "independiente", 1)
        self.assertEqual(self.ok(self.admin.get("/admin/estadisticas"))["ingresos"]["total"], 15.0)


if __name__ == "__main__":
    unittest.main()
