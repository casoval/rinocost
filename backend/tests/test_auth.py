"""Cuentas: contraseñas, registro, inicio y cierre de sesión, bloqueo por intentos, roles y rutas protegidas.

Usan una base SQLite en memoria y el TestClient (con cookies reales: aquí NO se usa usuario_de_prueba).
"""
import importlib.util
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas por el registro antiguo (sin código al correo)
from datetime import timedelta

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))
if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import claves, servicio
    from app.auth.dependencias import admin_actual
    from app.db.base import Base
    from app.db.models import Sesion, Usuario
    from app.db.session import get_db
    from app.main import app

CLAVE = "clave-segura-123"


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestClaves(unittest.TestCase):
    def test_hash_y_verificacion(self):
        h = claves.hashear(CLAVE)
        self.assertTrue(h.startswith("scrypt$"))
        self.assertNotIn(CLAVE, h)
        self.assertTrue(claves.verificar(CLAVE, h))
        self.assertFalse(claves.verificar(CLAVE + "x", h))

    def test_mismo_texto_da_hashes_distintos(self):
        self.assertNotEqual(claves.hashear(CLAVE), claves.hashear(CLAVE))

    def test_hash_danado_no_lanza_error(self):
        for malo in ("", "basura", "scrypt$1$2$3$x$y", "otro$1$2$3$AAAA$AAAA"):
            self.assertFalse(claves.verificar(CLAVE, malo))

    def test_fuerza(self):
        self.assertIsNotNone(claves.validar_fuerza("corta"))
        self.assertIsNotNone(claves.validar_fuerza("aaaaaaaaaa"))
        self.assertIsNotNone(claves.validar_fuerza("x" * 200))
        self.assertIsNone(claves.validar_fuerza(CLAVE))


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class _Base(unittest.TestCase):
    def setUp(self):
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False)

        def get_db_():
            db = self.Sesion()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = get_db_
        self.c = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def registrar(self, correo="ana@ejemplo.bo", nombre="Ana", clave=CLAVE, cliente=None):
        return (cliente or self.c).post("/auth/registro", json={"correo": correo, "nombre": nombre, "clave": clave})

    def usuario(self, correo):
        with self.Sesion() as db:
            return db.scalar(select(Usuario).where(Usuario.correo == correo))


class TestRegistroYLogin(_Base):
    def test_registro_crea_cuenta_y_deja_la_sesion_abierta(self):
        r = self.registrar("Ana@Ejemplo.BO ")
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["correo"], "ana@ejemplo.bo")  # normalizado
        self.assertEqual(r.json()["rol"], "usuario")
        self.assertNotIn("clave", r.text)
        self.assertEqual(self.c.get("/auth/yo").json()["nombre"], "Ana")

    def test_la_cookie_es_httponly_y_samesite(self):
        cab = self.registrar().headers["set-cookie"].lower()
        self.assertIn("httponly", cab)
        self.assertIn("samesite=lax", cab)

    def test_correo_repetido_o_invalido(self):
        self.registrar()
        self.assertEqual(self.registrar("ANA@ejemplo.bo", cliente=TestClient(app)).status_code, 409)
        self.assertEqual(self.registrar("no-es-correo").status_code, 422)
        self.assertEqual(self.registrar("b@ejemplo.bo", clave="corta").status_code, 422)

    def test_el_registro_se_puede_cerrar(self):
        os.environ["REGISTRO_ABIERTO"] = "0"
        try:
            self.assertEqual(self.registrar().status_code, 403)
        finally:
            del os.environ["REGISTRO_ABIERTO"]

    def test_login_correcto_e_incorrecto(self):
        self.registrar()
        otro = TestClient(app)
        self.assertEqual(otro.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": "mala-mala-1"}).status_code, 401)
        self.assertEqual(otro.get("/auth/yo").status_code, 401)
        self.assertEqual(otro.post("/auth/login", json={"correo": "ANA@ejemplo.bo", "clave": CLAVE}).status_code, 200)
        self.assertEqual(otro.get("/auth/yo").status_code, 200)

    def test_mismo_mensaje_si_el_correo_no_existe(self):
        self.registrar()
        a = self.c.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": "mala-mala-1"})
        b = self.c.post("/auth/login", json={"correo": "nadie@ejemplo.bo", "clave": "mala-mala-1"})
        self.assertEqual((a.status_code, a.json()), (b.status_code, b.json()))

    def test_bloqueo_tras_varios_intentos_fallidos(self):
        self.registrar()
        otro = TestClient(app)
        for _ in range(servicio.MAX_INTENTOS):
            otro.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": "mala-mala-1"})
        r = otro.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE})  # aun con la clave buena
        self.assertEqual(r.status_code, 429)
        with self.Sesion() as db:  # al pasar el bloqueo vuelve a entrar y el contador se reinicia
            u = db.scalar(select(Usuario))
            u.bloqueado_hasta = servicio._ahora() - timedelta(minutes=1)
            db.commit()
        self.assertEqual(otro.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}).status_code, 200)
        self.assertEqual(self.usuario("ana@ejemplo.bo").intentos_fallidos, 0)

    def test_cuenta_suspendida_no_entra_ni_con_sesion_abierta(self):
        self.registrar()
        with self.Sesion() as db:
            u = db.scalar(select(Usuario))
            u.activo = False
            db.commit()
        self.assertEqual(self.c.get("/auth/yo").status_code, 403)  # la sesión que ya tenía deja de servir
        self.assertEqual(TestClient(app).post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}).status_code, 403)


class TestSesiones(_Base):
    def test_sesion_unica_el_segundo_dispositivo_cierra_el_primero(self):
        self.registrar()
        segundo = TestClient(app)
        self.assertEqual(segundo.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}).status_code, 200)
        self.assertEqual(segundo.get("/auth/yo").status_code, 200)
        self.assertEqual(self.c.get("/auth/yo").status_code, 401)  # el primer dispositivo quedó fuera

    def test_sesion_unica_no_toca_a_otras_personas(self):
        self.registrar()
        otra = TestClient(app)
        self.registrar("beto@ejemplo.bo", "Beto", cliente=otra)
        self.assertEqual(self.c.get("/auth/yo").status_code, 200)
        self.assertEqual(otra.get("/auth/yo").status_code, 200)

    def test_sesion_unica_se_puede_apagar(self):
        os.environ["SESION_UNICA"] = "0"
        try:
            self.registrar()
            segundo = TestClient(app)
            self.assertEqual(segundo.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}).status_code, 200)
            self.assertEqual(self.c.get("/auth/yo").status_code, 200)
            self.assertEqual(segundo.get("/auth/yo").status_code, 200)
        finally:
            del os.environ["SESION_UNICA"]

    def test_logout_revoca_el_token(self):
        self.registrar()
        token = self.c.cookies.get("rc_sesion")
        self.assertEqual(self.c.post("/auth/logout").status_code, 204)
        self.assertEqual(self.c.get("/auth/yo").status_code, 401)
        self.assertEqual(TestClient(app).get("/auth/yo", headers={"Authorization": f"Bearer {token}"}).status_code, 401)

    def test_bearer_funciona_y_token_inventado_no(self):
        self.registrar()
        token = self.c.cookies.get("rc_sesion")
        limpio = TestClient(app)
        self.assertEqual(limpio.get("/auth/yo", headers={"Authorization": f"Bearer {token}"}).status_code, 200)
        self.assertEqual(limpio.get("/auth/yo", headers={"Authorization": "Bearer inventado"}).status_code, 401)

    def test_sesion_expirada(self):
        self.registrar()
        with self.Sesion() as db:
            s = db.scalar(select(Sesion))
            s.expira_en = servicio._ahora() - timedelta(seconds=1)
            db.commit()
        self.assertEqual(self.c.get("/auth/yo").status_code, 401)

    def test_en_la_base_solo_queda_el_hash_del_token(self):
        self.registrar()
        token = self.c.cookies.get("rc_sesion")
        with self.Sesion() as db:
            s = db.scalar(select(Sesion))
            self.assertNotEqual(s.token_hash, token)
            self.assertEqual(len(s.token_hash), 64)

    def test_cambiar_clave_cierra_las_otras_sesiones(self):
        os.environ["SESION_UNICA"] = "0"  # esta prueba necesita dos sesiones abiertas a la vez
        self.addCleanup(os.environ.pop, "SESION_UNICA", None)
        self.registrar()
        otro = TestClient(app)
        otro.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE})
        self.assertEqual(self.c.post("/auth/cambiar-clave", json={"actual": "incorrecta-1", "nueva": "nueva-clave-456"}).status_code, 403)
        self.assertEqual(self.c.post("/auth/cambiar-clave", json={"actual": CLAVE, "nueva": "nueva-clave-456"}).status_code, 204)
        self.assertEqual(self.c.get("/auth/yo").status_code, 200)  # la actual sigue
        self.assertEqual(otro.get("/auth/yo").status_code, 401)  # la otra se cerró
        self.assertEqual(TestClient(app).post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": "nueva-clave-456"}).status_code, 200)


class TestProteccion(_Base):
    RUTAS = ["/proyectos", "/bibliotecas", "/plantillas", "/modelos-costos", "/unidades", "/configuracion/empresa"]

    def test_sin_sesion_nada_responde_datos(self):
        for ruta in self.RUTAS:
            self.assertEqual(self.c.get(ruta).status_code, 401, ruta)
        self.assertEqual(self.c.post("/importar/b1", files={"archivo": ("x.pdf", b"%PDF", "application/pdf")}).status_code, 401)

    def test_con_sesion_pasa(self):
        self.registrar()
        self.assertEqual(self.c.get("/proyectos").status_code, 200)

    def test_salud_es_publica(self):
        self.assertEqual(self.c.get("/salud").status_code, 200)

    def test_admin_actual_exige_el_rol_en_el_servidor(self):
        from fastapi import Depends

        @app.get("/_solo_admin")
        def _ruta(_=Depends(admin_actual)):
            return {"ok": True}

        self.addCleanup(lambda: app.router.routes.remove(app.router.routes[-1]))  # no dejar la ruta de prueba en la app global

        self.registrar()
        self.assertEqual(self.c.get("/_solo_admin").status_code, 403)
        with self.Sesion() as db:
            u = db.scalar(select(Usuario))
            u.rol = "admin"
            db.commit()
        self.assertEqual(self.c.get("/_solo_admin").status_code, 200)

    def test_crear_admin_por_servicio(self):
        with self.Sesion() as db:
            u = servicio.crear_usuario(db, "adm@ejemplo.bo", "Admin", "clave-admin-1234", rol="admin")
            self.assertEqual(u.rol, "admin")
            with self.assertRaises(servicio.ErrorCuenta):
                servicio.crear_usuario(db, "x@ejemplo.bo", "X", CLAVE, rol="superdios")


if __name__ == "__main__":
    unittest.main()
