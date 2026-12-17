"""Recuperar la contraseña con un código enviado al correo.

El flujo, los códigos, los topes y, sobre todo, que el formulario NO delate qué correos están registrados: la respuesta, los mensajes de error y los
topes son iguales para una cuenta que existe y para una que no. SQLite en memoria; el correo va al modo «memoria» (`correo.BUZON`).
"""
import importlib.util
import os
import re
import unittest
from datetime import timedelta
from unittest import mock

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx", "phonenumbers"))
if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import correo
    from app.auth import limites, recuperacion, registro, servicio
    from app.db.base import Base
    from app.db.models import RecuperacionClave, Usuario
    from app.db.session import get_db
    from app.main import app

CORREO = "ana@ejemplo.bo"
VIEJA = "clave-vieja-123"
NUEVA = "clave-nueva-456"
RESPUESTA = {"correo": CORREO, "vence_en_seg": 600, "reenviar_en_seg": 60}


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class _Base(unittest.TestCase):
    def setUp(self):
        entorno = mock.patch.dict(os.environ, {"CORREO_MODO": "memoria", "VERIFICAR_MX": "0"})
        entorno.start()
        self.addCleanup(entorno.stop)
        correo.BUZON.clear()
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

    # --- ayudas ---
    def crear(self, correo_=CORREO, nombre="Ana María Quispe", clave=VIEJA, verificado=True):
        with self.Sesion() as db:
            return servicio.crear_usuario(db, correo_, nombre, clave, verificado=verificado).id

    def pedir(self, correo_=CORREO, cliente=None):
        return (cliente or self.c).post("/auth/recuperar/solicitar", json={"correo": correo_})

    def codigo(self) -> str:
        return re.search(r"\n\s+(\d{6})\n", correo.BUZON[-1]["texto"]).group(1)

    def restablecer(self, codigo=None, clave=NUEVA, correo_=CORREO, cliente=None):
        return (cliente or self.c).post("/auth/recuperar/restablecer",
                                        json={"correo": correo_, "codigo": self.codigo() if codigo is None else codigo, "clave": clave})

    def fila(self, correo_=CORREO):
        with self.Sesion() as db:
            return db.scalar(select(RecuperacionClave).where(RecuperacionClave.correo == correo_))

    def usuario(self, correo_=CORREO):
        with self.Sesion() as db:
            return db.scalar(select(Usuario).where(Usuario.correo == correo_))

    def envejecer(self, segundos=120, correo_=CORREO):
        """Hace que el último envío se vea de hace `segundos` (para saltar la espera entre envíos sin dormir la prueba)."""
        with self.Sesion() as db:
            f = db.scalar(select(RecuperacionClave).where(RecuperacionClave.correo == correo_))
            f.ultimo_envio_en = servicio._ahora() - timedelta(seconds=segundos)
            db.commit()

    def entrar(self, correo_=CORREO, clave=VIEJA):
        c = TestClient(app)
        return c, c.post("/auth/login", json={"correo": correo_, "clave": clave})


class TestFlujo(_Base):
    def test_pedir_manda_un_codigo_al_correo(self):
        self.crear()
        r = self.pedir("Ana@Ejemplo.BO ")
        self.assertEqual((r.status_code, r.json()), (202, RESPUESTA))
        self.assertEqual(len(correo.BUZON), 1)
        m = correo.BUZON[0]
        self.assertEqual(m["para"], CORREO)
        self.assertRegex(m["texto"], r"\n\s+\d{6}\n")
        self.assertIn(self.codigo(), m["asunto"])
        self.assertIn("Hola Ana,", m["texto"])
        self.assertIn("contraseña no cambia", m["texto"])

    def test_la_base_no_guarda_el_codigo_en_claro(self):
        self.crear()
        self.pedir()
        f = self.fila()
        self.assertNotIn(self.codigo(), (f.codigo_hash, f.sal))
        self.assertEqual(len(f.codigo_hash), 64)
        self.assertIsNotNone(f.usuario_id)

    def test_con_el_codigo_se_cambia_la_clave_y_se_abre_la_sesion(self):
        self.crear()
        self.pedir()
        r = self.restablecer()
        self.assertEqual(r.status_code, 200, r.text)
        j = r.json()
        self.assertEqual((j["correo"], j["nombre"]), (CORREO, "Ana María Quispe"))
        self.assertIn("httponly", r.headers["set-cookie"].lower())
        self.assertEqual(self.c.get("/auth/yo").status_code, 200)
        self.assertEqual(self.entrar(clave=NUEVA)[1].status_code, 200)
        self.assertEqual(self.entrar(clave=VIEJA)[1].status_code, 401)   # la contraseña vieja ya no sirve

    def test_el_codigo_se_usa_una_sola_vez(self):
        self.crear()
        self.pedir()
        codigo = self.codigo()
        self.assertEqual(self.restablecer(codigo).status_code, 200)
        r = self.restablecer(codigo, "otra-clave-789", cliente=TestClient(app))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.entrar(clave=NUEVA)[1].status_code, 200)   # la segunda vez no cambió nada
        f = self.fila()
        self.assertIsNotNone(f.usado_en)
        self.assertEqual((f.codigo_hash, f.sal), ("", ""))

    def test_se_cierran_todas_las_demas_sesiones(self):
        self.crear()
        otro, r = self.entrar()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(otro.get("/auth/yo").status_code, 200)
        self.pedir()
        self.assertEqual(self.restablecer().status_code, 200)
        self.assertEqual(otro.get("/auth/yo").status_code, 401)   # quien tuviera la clave vieja pierde el acceso
        self.assertEqual(self.c.get("/auth/yo").status_code, 200)

    def test_levanta_el_bloqueo_por_intentos(self):
        self.crear()
        with self.Sesion() as db:
            u = db.scalar(select(Usuario))
            u.bloqueado_hasta, u.intentos_fallidos = servicio._ahora() + timedelta(minutes=10), 3
            db.commit()
        self.assertEqual(self.entrar()[1].status_code, 429)
        self.pedir()
        self.assertEqual(self.restablecer().status_code, 200)
        u = self.usuario()
        self.assertEqual((u.bloqueado_hasta, u.intentos_fallidos), (None, 0))
        self.assertEqual(self.entrar(clave=NUEVA)[1].status_code, 200)

    def test_una_cuenta_sin_verificar_queda_verificada(self):
        self.crear(verificado=False)
        self.assertIsNone(self.usuario().correo_verificado_en)
        self.pedir()
        self.restablecer()
        self.assertIsNotNone(self.usuario().correo_verificado_en)

    def test_el_codigo_se_acepta_con_espacios_y_el_correo_en_mayusculas(self):
        self.crear()
        self.pedir()
        c = self.codigo()
        self.assertEqual(self.restablecer(f" {c[:3]} {c[3:]} ", correo_=" ANA@ejemplo.BO ").status_code, 200)

    def test_se_puede_pedir_de_nuevo_despues_de_usarlo(self):
        self.crear()
        self.pedir()
        self.restablecer()
        self.envejecer()
        self.assertEqual(self.pedir(cliente=TestClient(app)).status_code, 202)
        self.assertEqual(len(correo.BUZON), 2)
        self.assertEqual(self.restablecer(None, "tercera-clave-1", cliente=TestClient(app)).status_code, 200)

    def test_datos_invalidos(self):
        self.assertEqual(self.pedir("no-es-correo").status_code, 422)   # solo la forma: no dice nada de si existe
        self.crear()
        self.pedir()
        for malo in ("12345", "1234567", "abcdef", "١٢٣٤٥٦", ""):
            self.assertEqual(self.restablecer(malo).status_code, 422, malo)

    def test_el_registro_cerrado_no_impide_recuperar_la_clave(self):
        self.crear()
        with mock.patch.dict(os.environ, {"REGISTRO_ABIERTO": "0"}):
            self.assertEqual(self.pedir().status_code, 202)
            self.assertEqual(self.restablecer().status_code, 200)


class TestNoDelataCuentas(_Base):
    """Lo más importante: la respuesta no puede servir para saber qué correos están registrados."""

    def test_la_respuesta_es_identica_exista_o_no_la_cuenta(self):
        self.crear()
        existe = self.pedir(CORREO)
        no_existe = self.pedir("fantasma@ejemplo.bo", cliente=TestClient(app))
        self.assertEqual((existe.status_code, no_existe.status_code), (202, 202))
        self.assertEqual({**existe.json(), "correo": ""}, {**no_existe.json(), "correo": ""})   # mismo cuerpo (salvo el correo que uno mismo escribió)
        self.assertEqual([m["para"] for m in correo.BUZON], [CORREO])   # y solo a la cuenta que existe le llegó algo

    def test_una_cuenta_que_no_existe_no_recibe_correo_pero_deja_su_fila_para_los_topes(self):
        self.pedir("fantasma@ejemplo.bo")
        self.assertEqual(correo.BUZON, [])
        f = self.fila("fantasma@ejemplo.bo")
        self.assertIsNotNone(f)
        self.assertEqual((f.usuario_id, f.codigo_hash), (None, ""))

    def test_el_error_de_un_codigo_malo_es_el_mismo_exista_o_no_la_cuenta(self):
        self.crear()
        self.pedir(CORREO)
        self.pedir("fantasma@ejemplo.bo")
        mala = "000000" if self.codigo() != "000000" else "111111"
        a = self.restablecer(mala, correo_=CORREO)
        b = self.restablecer(mala, correo_="fantasma@ejemplo.bo")
        self.assertEqual((a.status_code, b.status_code), (422, 422))
        self.assertEqual(a.json(), b.json())
        self.assertIn("Te quedan 4 intentos", a.json()["detail"])

    def test_los_intentos_se_agotan_igual_en_una_cuenta_que_no_existe(self):
        self.pedir("fantasma@ejemplo.bo")
        for _ in range(registro.MAX_INTENTOS_CODIGO - 1):
            self.assertEqual(self.restablecer("000000", correo_="fantasma@ejemplo.bo").status_code, 422)
        self.assertEqual(self.restablecer("000000", correo_="fantasma@ejemplo.bo").status_code, 429)

    def test_sin_haber_pedido_nada_el_error_tambien_es_generico(self):
        r = self.restablecer("123456", correo_="nadie@ejemplo.bo")
        self.assertEqual(r.status_code, 422)
        self.assertIn("no es correcto o ya venció", r.json()["detail"])

    def test_la_espera_entre_pedidos_no_se_avisa_con_un_error(self):
        """Decir «espera 60 s» solo cuando la cuenta existe delataría que existe: en los dos casos se responde 202 y simplemente no se manda otro."""
        self.crear()
        for correo_ in (CORREO, "fantasma@ejemplo.bo"):
            self.assertEqual(self.pedir(correo_).status_code, 202)
            self.assertEqual(self.pedir(correo_).status_code, 202)
        self.assertEqual(len(correo.BUZON), 1)   # solo el primer pedido de la cuenta real mandó correo

    def test_el_tope_por_hora_de_un_correo_tampoco_se_avisa(self):
        self.crear()
        self.pedir()
        for _ in range(registro.MAX_ENVIOS_HORA + 2):
            self.envejecer()
            self.assertEqual(self.pedir().status_code, 202)
        self.assertEqual(len(correo.BUZON), registro.MAX_ENVIOS_HORA)

    def test_una_cuenta_suspendida_responde_igual_y_no_recibe_nada(self):
        self.crear()
        with self.Sesion() as db:
            db.scalar(select(Usuario)).activo = False
            db.commit()
        r = self.pedir()
        self.assertEqual((r.status_code, r.json()), (202, RESPUESTA))
        self.assertEqual(correo.BUZON, [])

    def test_si_la_cuenta_se_suspende_despues_de_pedir_el_codigo_ya_no_sirve(self):
        self.crear()
        self.pedir()
        codigo = self.codigo()
        with self.Sesion() as db:
            db.scalar(select(Usuario)).activo = False
            db.commit()
        r = self.restablecer(codigo)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.entrar(clave=VIEJA)[1].status_code, 403)   # y la clave no cambió


class TestCodigo(_Base):
    def test_codigo_incorrecto_descuenta_intentos_y_al_agotarlos_hay_que_pedir_otro(self):
        self.crear()
        self.pedir()
        buena = self.codigo()
        mala = "000000" if buena != "000000" else "111111"
        r = self.restablecer(mala)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Te quedan 4 intentos", r.json()["detail"])
        for _ in range(registro.MAX_INTENTOS_CODIGO - 1):
            r = self.restablecer(mala)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(self.restablecer(buena).status_code, 429)   # aun con el código bueno
        self.assertEqual(self.entrar(clave=VIEJA)[1].status_code, 200)   # la clave no cambió
        self.envejecer()
        self.pedir()
        self.assertEqual(self.restablecer().status_code, 200)   # con el código nuevo los intentos se reiniciaron

    def test_codigo_vencido(self):
        self.crear()
        self.pedir()
        with self.Sesion() as db:
            f = db.scalar(select(RecuperacionClave))
            f.expira_en = servicio._ahora() - timedelta(seconds=1)
            db.commit()
        r = self.restablecer()
        self.assertEqual(r.status_code, 422)
        self.assertIn("ya venció", r.json()["detail"])
        self.assertEqual(self.entrar(clave=VIEJA)[1].status_code, 200)

    def test_pedir_otro_codigo_invalida_el_anterior(self):
        self.crear()
        self.pedir()
        viejo = self.codigo()
        self.envejecer()
        self.pedir()
        nuevo = self.codigo()
        self.assertEqual(len(correo.BUZON), 2)
        if nuevo != viejo:   # (1 en un millón: salen iguales)
            self.assertEqual(self.restablecer(viejo).status_code, 422)
        self.assertEqual(self.restablecer(nuevo).status_code, 200)

    def test_un_codigo_de_otra_cuenta_no_sirve(self):
        self.crear("ana@ejemplo.bo")
        self.crear("beto@ejemplo.bo", nombre="Beto Rojas")
        self.pedir("ana@ejemplo.bo")
        codigo_ana = self.codigo()
        self.pedir("beto@ejemplo.bo")
        self.assertEqual(self.restablecer(codigo_ana, correo_="beto@ejemplo.bo").status_code, 422)

    def test_codigos_con_ceros_a_la_izquierda(self):
        self.crear()
        with mock.patch("app.auth.registro.secrets.randbelow", return_value=7):
            self.pedir()
        self.assertEqual(self.codigo(), "000007")
        self.assertEqual(self.restablecer().status_code, 200)


class TestClaveNueva(_Base):
    def test_una_clave_debil_se_rechaza_sin_gastar_el_codigo_ni_un_intento(self):
        self.crear()
        self.pedir()
        for debil in ("corta", "aaaaaaaaaa", "        "):
            r = self.restablecer(clave=debil)
            self.assertEqual(r.status_code, 422, debil)
        self.assertEqual(self.fila().intentos, 0)
        self.assertEqual(self.restablecer().status_code, 200)   # el mismo código sigue valiendo

    def test_la_fuerza_se_revisa_antes_que_el_codigo(self):
        """Con un código malo y una clave débil se avisa de la clave: así el aviso no revela si el código era bueno."""
        self.crear()
        self.pedir()
        r = self.restablecer("000000", clave="corta")
        self.assertEqual(r.status_code, 422)
        self.assertIn("al menos", r.json()["detail"])
        self.assertEqual(self.fila().intentos, 0)

    def test_la_clave_nueva_puede_ser_igual_a_la_vieja(self):
        self.crear()
        self.pedir()
        self.assertEqual(self.restablecer(clave=VIEJA).status_code, 200)


class TestTopes(_Base):
    def test_un_codigo_nuevo_pide_esperar_en_silencio_y_el_anterior_sigue_valiendo(self):
        self.crear()
        self.pedir()
        primero = self.codigo()
        self.assertEqual(self.pedir().status_code, 202)   # inmediatamente: no se manda otro
        self.assertEqual(len(correo.BUZON), 1)
        self.assertEqual(self.restablecer(primero).status_code, 200)

    def test_tope_por_ip_igual_para_cuentas_que_existen_y_que_no(self):
        self.crear()
        with mock.patch("app.api.auth._ip", return_value="203.0.113.7"):
            for i in range(limites.MAX_POR_IP_HORA):
                correo_ = CORREO if i == 0 else f"fantasma{i}@ejemplo.bo"
                self.assertEqual(self.pedir(correo_).status_code, 202)
            self.assertEqual(self.pedir("otra@ejemplo.bo").status_code, 429)
            self.assertEqual(self.pedir(CORREO).status_code, 429)   # ni la cuenta real ni la inventada se distinguen
        with mock.patch("app.api.auth._ip", return_value="203.0.113.99"):
            self.assertEqual(self.pedir("otra@ejemplo.bo").status_code, 202)   # otra conexión no se ve afectada

    def test_la_ip_local_no_limita_a_todos(self):
        with mock.patch("app.api.auth._ip", return_value="127.0.0.1"):
            for i in range(limites.MAX_POR_IP_HORA + 3):
                self.assertEqual(self.pedir(f"persona{i}@ejemplo.bo").status_code, 202)

    def test_el_tope_por_ip_cuenta_juntos_registro_y_recuperacion(self):
        with mock.patch("app.api.auth._ip", return_value="203.0.113.7"):
            for i in range(5):
                r = self.c.post("/auth/registro/solicitar", json={"correo": f"nuevo{i}@ejemplo.bo", "nombres": "Ana", "apellidos": "Quispe", "clave": VIEJA})
                self.assertEqual(r.status_code, 202)
            for i in range(5):
                self.assertEqual(self.pedir(f"olvido{i}@ejemplo.bo").status_code, 202)
            self.assertEqual(self.pedir("olvido-mas@ejemplo.bo").status_code, 429)
            r = self.c.post("/auth/registro/solicitar", json={"correo": "nuevo-mas@ejemplo.bo", "nombres": "Ana", "apellidos": "Quispe", "clave": VIEJA})
            self.assertEqual(r.status_code, 429)

    def test_los_topes_totales_cuentan_juntos_los_dos_flujos(self):
        with mock.patch.dict(os.environ, {"REGISTRO_MAX_HORA": "2"}):
            r = self.c.post("/auth/registro/solicitar", json={"correo": "nuevo@ejemplo.bo", "nombres": "Ana", "apellidos": "Quispe", "clave": VIEJA})
            self.assertEqual(r.status_code, 202)
            self.assertEqual(self.pedir("a@ejemplo.bo").status_code, 202)
            self.assertEqual(self.pedir("b@ejemplo.bo").status_code, 429)
        with mock.patch.dict(os.environ, {"REGISTRO_MAX_DIA": "1"}):
            self.assertEqual(self.pedir("c@ejemplo.bo").status_code, 429)

    def test_las_solicitudes_viejas_se_borran(self):
        self.pedir("vieja@ejemplo.bo")
        self.envejecer(int(limites.VIDA_FILAS.total_seconds()) + 60, "vieja@ejemplo.bo")
        self.pedir("nueva@ejemplo.bo")
        self.assertIsNone(self.fila("vieja@ejemplo.bo"))
        self.assertIsNotNone(self.fila("nueva@ejemplo.bo"))


class TestEnvioDeCorreo(_Base):
    def test_el_correo_se_manda_en_segundo_plano(self):
        self.crear()
        with mock.patch("app.auth.recuperacion.correo_saliente.enviar") as enviar:
            r = self.pedir()
        self.assertEqual(r.status_code, 202)
        enviar.assert_called_once()
        self.assertNotRegex(r.text, r"\d{6}")   # el código jamás va en la respuesta

    def test_si_el_servidor_de_correo_falla_se_responde_igual_y_queda_en_el_registro(self):
        self.crear()
        with mock.patch("app.correo.enviar", side_effect=correo.ErrorEnvio("SMTP caído")), self.assertLogs("rinocost.recuperacion", "ERROR"):
            r = self.pedir()
        self.assertEqual((r.status_code, r.json()), (202, RESPUESTA))   # no se delata nada ni siquiera con un fallo

    def test_en_produccion_sin_correo_configurado_se_detiene_con_un_aviso(self):
        self.crear()
        with mock.patch.dict(os.environ, {"CORREO_MODO": "consola", "COOKIE_SECURE": "1"}), self.assertLogs("rinocost.registro", "ERROR"):
            r = self.pedir()
        self.assertEqual(r.status_code, 503)
        self.assertIsNone(self.fila())

    def test_el_nombre_en_el_correo_se_escapa(self):
        m = recuperacion._mensaje(CORREO, "<b>Ana</b> Quispe", "123456")
        self.assertNotIn("<b>Ana</b>", m.html)
        self.assertIn("&lt;b&gt;Ana&lt;/b&gt;", m.html)
        self.assertEqual(m.para, CORREO)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestMigracion0032(unittest.TestCase):
    def test_la_migracion_crea_la_tabla_y_es_idempotente(self):
        import tempfile
        from pathlib import Path

        from alembic import command
        from sqlalchemy import inspect

        from app.db.init_db import _config_alembic
        with tempfile.TemporaryDirectory() as tmp:
            eng = create_engine(f"sqlite:///{Path(tmp) / 'm.db'}", connect_args={"check_same_thread": False})
            cfg = _config_alembic()
            with eng.connect() as con:
                cfg.attributes["connection"] = con
                command.upgrade(cfg, "0031")
                self.assertFalse(inspect(con).has_table("recuperacion_clave"))
                command.upgrade(cfg, "0032")
                self.assertTrue(inspect(con).has_table("recuperacion_clave"))
                columnas = {c["name"] for c in inspect(con).get_columns("recuperacion_clave")}
                self.assertTrue({"correo", "usuario_id", "codigo_hash", "usado_en", "ip"} <= columnas)
            eng.dispose()


if __name__ == "__main__":
    unittest.main()
