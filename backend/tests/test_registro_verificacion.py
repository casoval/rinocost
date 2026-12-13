"""Registro con verificación de correo, perfil personal y envío de correo.

Cuentas, códigos, límites de envío, dominios, el perfil (celular por país, mayoría de edad, términos) y la migración que deja
verificadas a las cuentas que ya existían. Usan SQLite en memoria; el correo va al modo «memoria» (`correo.BUZON`) y el DNS no se consulta.
"""
import importlib.util
import os
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx", "phonenumbers"))
if HAY_DEPS:
    from alembic import command
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app import correo
    from app.auth import dominios, opciones, perfil, registro, servicio, telefonos
    from app.db.base import Base
    from app.db.init_db import _config_alembic
    from app.db.models import PerfilUsuario, RegistroPendiente, Usuario
    from app.db.session import get_db
    from app.main import app

CLAVE = "clave-segura-123"
CORREO = "ana@ejemplo.bo"
NACIMIENTO = (date.today() - timedelta(days=365 * 30 + 10)).isoformat()


def _perfil_valido(**cambios) -> dict:
    d = {"nombres": "Ana María", "apellidos": "Quispe Rojas", "pais": "BO", "ciudad": "La Paz", "telefono": "+59171234567",
         "telefono_pais": "BO", "fecha_nacimiento": NACIMIENTO, "profesion": "ingeniero_civil", "como_supo": "facebook",
         "acepta_novedades": False, "acepto_terminos": True}
    d.update(cambios)
    return d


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
    def solicitar(self, correo_=CORREO, nombres="Ana", apellidos="Quispe", clave=CLAVE, cliente=None):
        return (cliente or self.c).post("/auth/registro/solicitar", json={"correo": correo_, "nombres": nombres, "apellidos": apellidos, "clave": clave})

    def ultimo_codigo(self) -> str:
        return re.search(r"\n\s+(\d{6})\n", correo.BUZON[-1]["texto"]).group(1)

    def verificar(self, codigo=None, correo_=CORREO, cliente=None):
        return (cliente or self.c).post("/auth/registro/verificar", json={"correo": correo_, "codigo": self.ultimo_codigo() if codigo is None else codigo})

    def registrar_completo(self, correo_=CORREO):
        self.assertEqual(self.solicitar(correo_).status_code, 202)
        r = self.verificar(correo_=correo_)
        self.assertEqual(r.status_code, 201, r.text)
        return r

    def fila(self, correo_=CORREO):
        with self.Sesion() as db:
            return db.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == correo_))

    def usuario(self, correo_=CORREO):
        with self.Sesion() as db:
            return db.scalar(select(Usuario).where(Usuario.correo == correo_))

    def envejecer_envio(self, segundos=120, correo_=CORREO):
        """Hace que el último envío se vea de hace `segundos` (para saltar la espera entre envíos sin dormir la prueba)."""
        with self.Sesion() as db:
            f = db.scalar(select(RegistroPendiente).where(RegistroPendiente.correo == correo_))
            f.ultimo_envio_en = servicio._ahora() - timedelta(seconds=segundos)
            db.commit()


class TestFlujoCompleto(_Base):
    def test_solicitar_manda_un_codigo_y_no_crea_la_cuenta(self):
        r = self.solicitar("Ana@Ejemplo.BO ")
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(r.json(), {"correo": CORREO, "vence_en_seg": 600, "reenviar_en_seg": 60})
        self.assertEqual(len(correo.BUZON), 1)
        self.assertEqual(correo.BUZON[0]["para"], CORREO)
        self.assertRegex(correo.BUZON[0]["texto"], r"\n\s+\d{6}\n")
        self.assertIn("Hola Ana", correo.BUZON[0]["texto"])
        self.assertIsNone(self.usuario())  # todavía no hay cuenta
        self.assertEqual(self.c.get("/auth/yo").status_code, 401)  # ni sesión

    def test_la_base_no_guarda_ni_el_codigo_ni_la_clave_en_claro(self):
        self.solicitar()
        codigo = self.ultimo_codigo()
        f = self.fila()
        self.assertNotIn(codigo, (f.codigo_hash, f.sal))
        self.assertEqual(len(f.codigo_hash), 64)
        self.assertTrue(f.clave_hash.startswith("scrypt$"))
        self.assertNotIn(CLAVE, f.clave_hash)

    def test_verificar_crea_la_cuenta_verificada_con_sesion_y_perfil_iniciado(self):
        self.solicitar(nombres="Ana María", apellidos="Quispe Rojas")
        r = self.verificar()
        self.assertEqual(r.status_code, 201, r.text)
        j = r.json()
        self.assertEqual((j["correo"], j["nombre"], j["rol"]), (CORREO, "Ana María Quispe Rojas", "usuario"))
        self.assertTrue(j["correo_verificado"])
        self.assertFalse(j["perfil_completo"])  # faltan celular, país, profesión…
        self.assertIn("httponly", r.headers["set-cookie"].lower())
        self.assertEqual(self.c.get("/auth/yo").status_code, 200)
        f = self.fila()  # el pendiente queda marcado como usado y sin secretos
        self.assertIsNotNone(f.verificado_en)
        self.assertEqual((f.clave_hash, f.codigo_hash, f.sal), ("", "", ""))
        with self.Sesion() as db:
            u = db.scalar(select(Usuario))
            self.assertIsNotNone(u.correo_verificado_en)
            p = db.get(PerfilUsuario, u.id)
            self.assertEqual((p.nombres, p.apellidos), ("Ana María", "Quispe Rojas"))
        # la contraseña que eligió es la que sirve para entrar
        self.assertEqual(TestClient(app).post("/auth/login", json={"correo": CORREO, "clave": CLAVE}).status_code, 200)

    def test_el_codigo_se_acepta_con_espacios(self):
        self.solicitar()
        c = self.ultimo_codigo()
        self.assertEqual(self.verificar(f" {c[:3]} {c[3:]} ").status_code, 201)

    def test_correo_ya_registrado(self):
        self.registrar_completo()
        r = self.solicitar(cliente=TestClient(app))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(len(correo.BUZON), 1)  # no se mandó otro correo

    def test_datos_invalidos(self):
        self.assertEqual(self.solicitar("no-es-correo").status_code, 422)
        self.assertEqual(self.solicitar(clave="corta").status_code, 422)
        self.assertEqual(self.solicitar(nombres="  ").status_code, 422)
        self.assertEqual(self.solicitar(apellidos="R2D2").status_code, 422)
        self.assertEqual(correo.BUZON, [])

    def test_el_registro_antiguo_esta_cerrado_por_defecto(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("REGISTRO_SIN_VERIFICAR", None)
            r = self.c.post("/auth/registro", json={"correo": CORREO, "nombre": "Ana", "clave": CLAVE})
        self.assertEqual(r.status_code, 403)
        self.assertIsNone(self.usuario())

    def test_registro_cerrado_cierra_tambien_el_nuevo(self):
        with mock.patch.dict(os.environ, {"REGISTRO_ABIERTO": "0"}):
            self.assertEqual(self.solicitar().status_code, 403)
            self.assertEqual(self.c.post("/auth/registro/verificar", json={"correo": CORREO, "codigo": "123456"}).status_code, 403)

    def test_opciones_publicas(self):
        j = self.c.get("/auth/opciones-registro").json()
        self.assertIn("ingeniero_civil", [p["codigo"] for p in j["profesiones"]])
        self.assertIn("facebook", [p["codigo"] for p in j["como_supo"]])
        self.assertEqual((j["edad_minima"], j["version_terminos"]), (opciones.EDAD_MINIMA, opciones.VERSION_TERMINOS))


class TestCodigo(_Base):
    def test_codigo_incorrecto_descuenta_intentos_y_al_agotarlos_hay_que_pedir_otro(self):
        self.solicitar()
        buena = self.ultimo_codigo()
        mala = "000000" if buena != "000000" else "111111"
        r = self.verificar(mala)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Te quedan 4 intentos", r.json()["detail"])
        for _ in range(registro.MAX_INTENTOS_CODIGO - 1):
            r = self.verificar(mala)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(self.verificar(buena).status_code, 429)  # aun con el código bueno
        self.assertIsNone(self.usuario())
        self.envejecer_envio()
        self.assertEqual(self.c.post("/auth/registro/reenviar", json={"correo": CORREO}).status_code, 202)
        self.assertEqual(self.verificar().status_code, 201)  # con el código nuevo, los intentos se reiniciaron

    def test_codigo_vencido(self):
        self.solicitar()
        with self.Sesion() as db:
            f = db.scalar(select(RegistroPendiente))
            f.expira_en = servicio._ahora() - timedelta(seconds=1)
            db.commit()
        r = self.verificar()
        self.assertEqual(r.status_code, 410)
        self.assertIsNone(self.usuario())

    def test_formato_del_codigo(self):
        self.solicitar()
        for malo in ("12345", "1234567", "abcdef", "١٢٣٤٥٦", ""):
            self.assertEqual(self.verificar(malo).status_code, 422, malo)

    def test_sin_solicitud_previa(self):
        self.assertEqual(self.verificar("123456").status_code, 404)
        self.assertEqual(self.c.post("/auth/registro/reenviar", json={"correo": CORREO}).status_code, 404)

    def test_un_codigo_de_otro_correo_no_sirve(self):
        self.solicitar("ana@ejemplo.bo")
        codigo_ana = self.ultimo_codigo()
        self.solicitar("beto@ejemplo.bo")
        self.assertEqual(self.verificar(codigo_ana, "beto@ejemplo.bo").status_code, 422)

    def test_el_codigo_no_se_puede_usar_dos_veces(self):
        self.solicitar()
        codigo = self.ultimo_codigo()
        self.assertEqual(self.verificar(codigo).status_code, 201)
        self.assertEqual(self.verificar(codigo, cliente=TestClient(app)).status_code, 404)

    def test_codigos_de_seis_digitos_con_ceros_a_la_izquierda(self):
        with mock.patch("app.auth.registro.secrets.randbelow", return_value=42):
            self.solicitar()
        self.assertEqual(self.ultimo_codigo(), "000042")
        self.assertEqual(self.verificar().status_code, 201)


class TestReenvioYLimites(_Base):
    def test_hay_que_esperar_entre_envios(self):
        self.solicitar()
        r = self.c.post("/auth/registro/reenviar", json={"correo": CORREO})
        self.assertEqual(r.status_code, 429)
        self.assertIn("Espera", r.json()["detail"])
        self.assertEqual(len(correo.BUZON), 1)
        self.assertEqual(self.solicitar().status_code, 429)  # volver a solicitar tampoco se salta la espera

    def test_reenviar_invalida_el_codigo_anterior(self):
        self.solicitar()
        viejo = self.ultimo_codigo()
        self.envejecer_envio()
        self.assertEqual(self.c.post("/auth/registro/reenviar", json={"correo": CORREO}).status_code, 202)
        nuevo = self.ultimo_codigo()
        self.assertEqual(len(correo.BUZON), 2)
        if nuevo != viejo:  # (1 en un millón: salen iguales)
            self.assertEqual(self.verificar(viejo).status_code, 422)
        self.assertEqual(self.verificar(nuevo).status_code, 201)

    def test_tope_de_envios_por_hora_para_un_correo(self):
        self.solicitar()
        for _ in range(registro.MAX_ENVIOS_HORA - 1):
            self.envejecer_envio()
            self.assertEqual(self.c.post("/auth/registro/reenviar", json={"correo": CORREO}).status_code, 202)
        self.envejecer_envio()
        r = self.c.post("/auth/registro/reenviar", json={"correo": CORREO})
        self.assertEqual(r.status_code, 429)
        self.assertEqual(len(correo.BUZON), registro.MAX_ENVIOS_HORA)

    def test_tope_por_ip(self):
        with mock.patch("app.api.auth._ip", return_value="203.0.113.7"):
            for i in range(registro.MAX_POR_IP_HORA):
                self.assertEqual(self.solicitar(f"persona{i}@ejemplo.bo").status_code, 202)
            self.assertEqual(self.solicitar("otra@ejemplo.bo").status_code, 429)
        # otra conexión no se ve afectada
        with mock.patch("app.api.auth._ip", return_value="203.0.113.99"):
            self.assertEqual(self.solicitar("otra@ejemplo.bo").status_code, 202)

    def test_la_ip_local_no_limita_a_todos(self):
        """Detrás de un proxy sin cabecera de confianza todas las conexiones parecen 127.0.0.1: no se usa para limitar."""
        with mock.patch("app.api.auth._ip", return_value="127.0.0.1"):
            for i in range(registro.MAX_POR_IP_HORA + 3):
                self.assertEqual(self.solicitar(f"persona{i}@ejemplo.bo").status_code, 202)

    def test_tope_total_por_hora(self):
        with mock.patch.dict(os.environ, {"REGISTRO_MAX_HORA": "2"}):
            self.assertEqual(self.solicitar("a@ejemplo.bo").status_code, 202)
            self.assertEqual(self.solicitar("b@ejemplo.bo").status_code, 202)
            self.assertEqual(self.solicitar("c@ejemplo.bo").status_code, 429)

    def test_verificar_no_libera_los_limites(self):
        """Las filas ya verificadas siguen contando por IP: si no, bastaría verificar cada una para fabricar cuentas sin tope."""
        with mock.patch("app.api.auth._ip", return_value="203.0.113.7"):
            for i in range(registro.MAX_POR_IP_HORA):
                correo_ = f"persona{i}@ejemplo.bo"
                self.assertEqual(self.solicitar(correo_).status_code, 202)
                self.assertEqual(self.verificar(correo_=correo_).status_code, 201)
            self.assertEqual(self.solicitar("otra@ejemplo.bo").status_code, 429)

    def test_tope_diario_total(self):
        with mock.patch.dict(os.environ, {"REGISTRO_MAX_DIA": "2"}):
            self.assertEqual(self.solicitar("a@ejemplo.bo").status_code, 202)
            self.assertEqual(self.solicitar("b@ejemplo.bo").status_code, 202)
            self.assertEqual(self.solicitar("c@ejemplo.bo").status_code, 429)

    def test_un_pendiente_ya_verificado_no_se_puede_reenviar_ni_verificar_otra_vez(self):
        self.registrar_completo()
        self.envejecer_envio()
        self.assertEqual(self.c.post("/auth/registro/reenviar", json={"correo": CORREO}).status_code, 404)
        self.assertEqual(self.verificar("123456", cliente=TestClient(app)).status_code, 404)

    def test_si_la_cuenta_se_borro_puede_registrarse_de_nuevo(self):
        self.registrar_completo()
        with self.Sesion() as db:  # (en la app, borrar la cuenta arrastra su perfil por ON DELETE CASCADE; esta base de prueba no activa las claves foráneas)
            db.delete(db.scalar(select(PerfilUsuario)))
            db.delete(db.scalar(select(Usuario)))
            db.commit()
        self.envejecer_envio()
        self.assertEqual(self.solicitar(cliente=TestClient(app)).status_code, 202)
        self.assertEqual(self.verificar(cliente=TestClient(app)).status_code, 201)

    def test_los_pendientes_viejos_se_borran(self):
        self.solicitar("vieja@ejemplo.bo")
        self.envejecer_envio(int(registro.VIDA_PENDIENTE.total_seconds()) + 60, "vieja@ejemplo.bo")
        self.solicitar("nueva@ejemplo.bo")
        self.assertIsNone(self.fila("vieja@ejemplo.bo"))
        self.assertIsNotNone(self.fila("nueva@ejemplo.bo"))


class TestEnvioDeCorreo(_Base):
    def test_si_el_servidor_de_correo_falla_no_queda_nada(self):
        with mock.patch("app.correo.enviar", side_effect=correo.ErrorEnvio("SMTP caído")), self.assertLogs("rinocost.registro", "ERROR"):
            r = self.solicitar()
        self.assertEqual(r.status_code, 503)
        self.assertIsNone(self.fila())
        self.assertEqual(self.solicitar().status_code, 202)  # puede reintentar de inmediato: no se gastó la espera

    def test_en_produccion_sin_correo_configurado_se_detiene_en_vez_de_fingir(self):
        with mock.patch.dict(os.environ, {"CORREO_MODO": "consola", "COOKIE_SECURE": "1"}), self.assertLogs("rinocost.registro", "ERROR"):
            r = self.solicitar()
        self.assertEqual(r.status_code, 503)
        self.assertIn("configurar", r.json()["detail"])
        self.assertIsNone(self.fila())

    def test_en_desarrollo_el_modo_consola_deja_el_codigo_en_el_registro(self):
        with mock.patch.dict(os.environ, {"CORREO_MODO": "consola"}), self.assertLogs("rinocost.correo", "WARNING") as logs:
            self.assertEqual(self.solicitar().status_code, 202)
        self.assertRegex("\n".join(logs.output), r"\n\s+\d{6}\n")

    def test_el_modo_se_elige_solo_segun_smtp_host(self):
        with mock.patch.dict(os.environ, {"CORREO_MODO": ""}):
            os.environ.pop("SMTP_HOST", None)
            self.assertEqual(correo.modo(), "consola")
            os.environ["SMTP_HOST"] = "smtp.hostinger.com"
            self.assertEqual(correo.modo(), "smtp")

    def test_smtp_con_ssl_arma_el_mensaje_e_inicia_sesion(self):
        env = {"CORREO_MODO": "smtp", "SMTP_HOST": "smtp.ejemplo.com", "SMTP_PORT": "465", "SMTP_USER": "no-responder@rinocost.test",
               "SMTP_PASSWORD": "secreto", "CORREO_NOMBRE": "RinoCost"}
        with mock.patch.dict(os.environ, env), mock.patch("app.correo.smtplib.SMTP_SSL") as ssl_cls:
            srv = ssl_cls.return_value
            correo.enviar("ana@ejemplo.bo", "Asunto", "Texto plano", "<p>Hola</p>")
        self.assertEqual(ssl_cls.call_args.args[:2], ("smtp.ejemplo.com", 465))
        srv.login.assert_called_once_with("no-responder@rinocost.test", "secreto")
        msg = srv.send_message.call_args.args[0]
        self.assertEqual((msg["To"], msg["Subject"]), ("ana@ejemplo.bo", "Asunto"))
        self.assertIn("no-responder@rinocost.test", msg["From"])
        self.assertTrue(msg["Message-ID"].endswith("@rinocost.test>"))
        self.assertIsNotNone(msg.get_body(("html",)))

    def test_smtp_con_starttls_en_otro_puerto(self):
        env = {"CORREO_MODO": "smtp", "SMTP_HOST": "smtp.ejemplo.com", "SMTP_PORT": "587", "SMTP_USER": "a@rinocost.test", "SMTP_PASSWORD": "x"}
        with mock.patch.dict(os.environ, env), mock.patch("app.correo.smtplib.SMTP") as smtp_cls:
            srv = smtp_cls.return_value
            correo.enviar("ana@ejemplo.bo", "Asunto", "Texto")
        srv.starttls.assert_called_once()
        srv.login.assert_called_once()

    def test_error_de_smtp_se_convierte_en_errorenvio_sin_filtrar_la_clave(self):
        import smtplib
        env = {"CORREO_MODO": "smtp", "SMTP_HOST": "smtp.ejemplo.com", "SMTP_USER": "a@rinocost.test", "SMTP_PASSWORD": "clave-secreta-xyz"}
        with mock.patch.dict(os.environ, env), mock.patch("app.correo.smtplib.SMTP_SSL", side_effect=smtplib.SMTPAuthenticationError(535, b"mal")):
            with self.assertRaises(correo.ErrorEnvio) as cm:
                correo.enviar("ana@ejemplo.bo", "Asunto", "Texto")
        self.assertNotIn("clave-secreta-xyz", str(cm.exception))

    def test_smtp_sin_remitente(self):
        with mock.patch.dict(os.environ, {"CORREO_MODO": "smtp", "SMTP_HOST": "smtp.ejemplo.com"}):
            os.environ.pop("SMTP_USER", None)
            os.environ.pop("CORREO_REMITENTE", None)
            with self.assertRaises(correo.ErrorEnvio):
                correo.enviar("ana@ejemplo.bo", "Asunto", "Texto")

    def test_el_nombre_en_el_correo_html_se_escapa(self):
        _, _, cuerpo = registro._mensaje("<b>Ana</b>", "123456")
        self.assertNotIn("<b>Ana</b>", cuerpo)
        self.assertIn("&lt;b&gt;Ana&lt;/b&gt;", cuerpo)


class TestDominios(_Base):
    def test_correos_desechables_se_rechazan(self):
        for malo in ("x@mailinator.com", "x@sub.yopmail.com", "x@MAILINATOR.com"):
            r = self.solicitar(malo)
            self.assertEqual(r.status_code, 422, malo)
        self.assertEqual(correo.BUZON, [])

    def test_dominios_bloqueados_por_el_entorno(self):
        with mock.patch.dict(os.environ, {"CORREOS_BLOQUEADOS": "spam.bo, otro.com"}):
            self.assertEqual(self.solicitar("x@spam.bo").status_code, 422)
            self.assertEqual(self.solicitar("x@gmail.com").status_code, 202)

    def test_dominio_que_no_recibe_correo_se_rechaza(self):
        with mock.patch("app.auth.dominios.recibe_correo", return_value=False):
            r = self.solicitar()
        self.assertEqual(r.status_code, 422)
        self.assertIn("no existe", r.json()["detail"])
        self.assertEqual(correo.BUZON, [])


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestConsultaDns(unittest.TestCase):
    def setUp(self):
        e = mock.patch.dict(os.environ, {"VERIFICAR_MX": "1"})
        e.start()
        self.addCleanup(e.stop)

    @staticmethod
    def _mx(*exchanges):
        return [mock.Mock(exchange=x) for x in exchanges]

    def test_con_mx(self):
        with mock.patch("dns.resolver.resolve", return_value=self._mx("mx1.ejemplo.bo.")):
            self.assertTrue(dominios.recibe_correo("ejemplo.bo"))

    def test_dominio_inexistente(self):
        import dns.resolver
        with mock.patch("dns.resolver.resolve", side_effect=dns.resolver.NXDOMAIN):
            self.assertFalse(dominios.recibe_correo("no-existe.bo"))

    def test_mx_nulo_significa_que_no_recibe(self):
        with mock.patch("dns.resolver.resolve", return_value=self._mx(".")):
            self.assertFalse(dominios.recibe_correo("sin-correo.bo"))

    def test_sin_mx_pero_con_direccion_a_si_recibe(self):
        import dns.resolver

        def resolver(dominio, tipo, **_):
            if tipo == "MX":
                raise dns.resolver.NoAnswer
            return [mock.Mock()]

        with mock.patch("dns.resolver.resolve", side_effect=resolver):
            self.assertTrue(dominios.recibe_correo("solo-a.bo"))

    def test_sin_mx_ni_direccion_no_recibe(self):
        import dns.resolver
        with mock.patch("dns.resolver.resolve", side_effect=dns.resolver.NoAnswer):
            self.assertFalse(dominios.recibe_correo("vacio.bo"))

    def test_si_el_dns_falla_se_deja_pasar(self):
        import dns.resolver
        with self.assertLogs("rinocost.dominios", "WARNING"):
            with mock.patch("dns.resolver.resolve", side_effect=dns.resolver.Timeout):
                self.assertTrue(dominios.recibe_correo("lento.bo"))
            with mock.patch("dns.resolver.resolve", side_effect=OSError("sin red")):
                self.assertTrue(dominios.recibe_correo("lento.bo"))

    def test_se_puede_apagar(self):
        with mock.patch.dict(os.environ, {"VERIFICAR_MX": "0"}), mock.patch("dns.resolver.resolve", side_effect=AssertionError("no debe consultar")):
            self.assertTrue(dominios.recibe_correo("lo-que-sea.bo"))


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestTelefonos(unittest.TestCase):
    def test_celulares_de_varios_paises(self):
        casos = [("71234567", "BO", "+59171234567"), ("+59171234567", "BO", "+59171234567"), ("+34 612 34 56 78", "ES", "+34612345678"),
                 ("(415) 555-2671", "US", "+14155552671"), ("999 888 777", "PE", "+51999888777"), ("11 91234-5678", "BR", "+5511912345678")]
        for numero, pais, esperado in casos:
            self.assertEqual(telefonos.normalizar(numero, pais), esperado, (numero, pais))

    def test_invalidos(self):
        for numero, pais in [("123", "BO"), ("", "BO"), ("abc", "BO"), ("71234567", "ZZ"), ("71234567", ""), ("+34612345678", "BO"), ("71234567", "bolivia")]:
            self.assertIsNone(telefonos.normalizar(numero, pais), (numero, pais))


class TestPerfil(_Base):
    def sesion(self):
        self.registrar_completo()

    def test_perfil_nuevo_viene_con_los_nombres(self):
        self.sesion()
        j = self.c.get("/auth/perfil").json()
        self.assertEqual((j["nombres"], j["apellidos"], j["completo"]), ("Ana", "Quispe", False))
        self.assertIn("telefono", j["faltan"])
        self.assertIn("terminos", j["faltan"])

    def test_guardar_perfil_completo(self):
        self.sesion()
        r = self.c.put("/auth/perfil", json=_perfil_valido())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["perfil_completo"])
        self.assertEqual(r.json()["nombre"], "Ana María Quispe Rojas")  # `nombre` se mantiene al día con nombres + apellidos
        self.assertTrue(self.c.get("/auth/yo").json()["perfil_completo"])
        j = self.c.get("/auth/perfil").json()
        self.assertEqual((j["telefono"], j["pais"], j["profesion"], j["completo"], j["acepto_terminos"]), ("+59171234567", "BO", "ingeniero_civil", True, True))
        self.assertEqual(self.usuario().nombre, "Ana María Quispe Rojas")

    def test_celular_de_otro_pais_y_mismo_pais_de_residencia_distinto(self):
        self.sesion()
        r = self.c.put("/auth/perfil", json=_perfil_valido(pais="BO", telefono="612 34 56 78", telefono_pais="ES"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.get("/auth/perfil").json()["telefono"], "+34612345678")

    def test_validaciones(self):
        self.sesion()
        casos = {
            "celular que no es de ese país": {"telefono": "+34612345678", "telefono_pais": "BO"},
            "celular demasiado corto": {"telefono": "7123"},
            "país desconocido": {"pais": "ZZ"},
            "sin fecha": {"fecha_nacimiento": None},
            "fecha en el futuro": {"fecha_nacimiento": (date.today() + timedelta(days=1)).isoformat()},
            "menor de edad": {"fecha_nacimiento": (date.today() - timedelta(days=365 * 17)).isoformat()},
            "profesión inventada": {"profesion": "mago"},
            "otra profesión sin detalle": {"profesion": "otro", "profesion_otro": " "},
            "cómo supo inventado": {"como_supo": "magia"},
            "otro medio sin detalle": {"como_supo": "otro"},
            "sin aceptar términos": {"acepto_terminos": False},
            "nombres con números": {"nombres": "Ana 2"},
        }
        for nombre, cambio in casos.items():
            r = self.c.put("/auth/perfil", json=_perfil_valido(**cambio))
            self.assertEqual(r.status_code, 422, f"{nombre}: {r.text}")
        self.assertFalse(self.c.get("/auth/yo").json()["perfil_completo"])  # ninguno dejó guardado nada a medias

    def test_justo_18_anios_pasa(self):
        self.sesion()
        hoy = date.today()
        dieciocho = hoy.replace(year=hoy.year - 18) if not (hoy.month == 2 and hoy.day == 29) else date(hoy.year - 18, 2, 28)
        self.assertEqual(self.c.put("/auth/perfil", json=_perfil_valido(fecha_nacimiento=dieciocho.isoformat())).status_code, 200)
        self.assertEqual(perfil.edad(date(2008, 6, 15), date(2026, 6, 14)), 17)
        self.assertEqual(perfil.edad(date(2008, 6, 15), date(2026, 6, 15)), 18)

    def test_otra_profesion_y_otro_medio_con_detalle(self):
        self.sesion()
        r = self.c.put("/auth/perfil", json=_perfil_valido(profesion="otro", profesion_otro="Topógrafo", como_supo="otro", como_supo_detalle="Un cartel"))
        self.assertEqual(r.status_code, 200, r.text)
        j = self.c.get("/auth/perfil").json()
        self.assertEqual((j["profesion_otro"], j["como_supo_detalle"]), ("Topógrafo", "Un cartel"))

    def test_el_detalle_de_profesion_se_descarta_si_no_es_otra(self):
        self.sesion()
        self.c.put("/auth/perfil", json=_perfil_valido(profesion="arquitecto", profesion_otro="algo suelto"))
        self.assertIsNone(self.c.get("/auth/perfil").json()["profesion_otro"])

    def test_volver_a_guardar_no_cambia_la_fecha_de_aceptacion_de_los_terminos(self):
        self.sesion()
        self.c.put("/auth/perfil", json=_perfil_valido())
        with self.Sesion() as db:
            antes = db.scalar(select(PerfilUsuario)).acepto_terminos_en
        self.c.put("/auth/perfil", json=_perfil_valido(ciudad="Cochabamba"))
        with self.Sesion() as db:
            p = db.scalar(select(PerfilUsuario))
            self.assertEqual(p.acepto_terminos_en, antes)
            self.assertEqual(p.ciudad, "Cochabamba")

    def test_si_cambia_la_version_de_los_terminos_se_vuelven_a_pedir(self):
        self.sesion()
        self.c.put("/auth/perfil", json=_perfil_valido())
        self.assertTrue(self.c.get("/auth/yo").json()["perfil_completo"])
        with mock.patch.object(opciones, "VERSION_TERMINOS", "2099-01"):
            self.assertFalse(self.c.get("/auth/yo").json()["perfil_completo"])
            self.assertIn("terminos", self.c.get("/auth/perfil").json()["faltan"])
            self.assertEqual(self.c.put("/auth/perfil", json=_perfil_valido()).json()["perfil_completo"], True)

    def test_el_perfil_exige_sesion(self):
        self.assertEqual(TestClient(app).get("/auth/perfil").status_code, 401)
        self.assertEqual(TestClient(app).put("/auth/perfil", json=_perfil_valido()).status_code, 401)

    def test_cada_persona_ve_solo_su_perfil(self):
        self.sesion()
        self.c.put("/auth/perfil", json=_perfil_valido())
        otro = TestClient(app)
        self.assertEqual(self.solicitar("beto@ejemplo.bo", "Beto", "Rojas", cliente=otro).status_code, 202)
        self.assertEqual(self.verificar(correo_="beto@ejemplo.bo", cliente=otro).status_code, 201)
        j = otro.get("/auth/perfil").json()
        self.assertEqual((j["nombres"], j["telefono"]), ("Beto", None))

    def test_cuenta_antigua_sin_perfil_ni_verificacion(self):
        """Una cuenta creada por el registro antiguo no tiene perfil: la app le pide completarlo en su próximo ingreso."""
        with mock.patch.dict(os.environ, {"REGISTRO_SIN_VERIFICAR": "1"}):
            self.assertEqual(self.c.post("/auth/registro", json={"correo": "vieja@ejemplo.bo", "nombre": "Vieja Cuenta", "clave": CLAVE}).status_code, 201)
        j = self.c.get("/auth/yo").json()
        self.assertFalse(j["perfil_completo"])
        self.assertFalse(j["correo_verificado"])
        self.assertEqual(self.c.get("/auth/perfil").json()["nombres"], "Vieja Cuenta")

    def test_el_panel_del_admin_ve_la_verificacion_y_los_datos_pero_no_la_fecha_de_nacimiento(self):
        from app.planes import panel
        self.sesion()
        self.c.put("/auth/perfil", json=_perfil_valido(profesion="otro", profesion_otro="Topógrafo", como_supo="otro", como_supo_detalle="Un cartel"))
        with self.Sesion() as db:
            fila = panel.listar_usuarios(db)[0]
        self.assertTrue(fila["correo_verificado"])
        self.assertEqual(fila["perfil"], {"pais": "BO", "ciudad": "La Paz", "telefono": "+59171234567", "profesion": "Topógrafo",
                                          "como_supo": "Otro medio: Un cartel", "empresa": None, "edad": 30, "completo": True})

    def test_el_panel_marca_las_cuentas_sin_perfil_ni_verificacion(self):
        from app.planes import panel
        with self.Sesion() as db:
            servicio.crear_usuario(db, "vieja@ejemplo.bo", "Vieja", CLAVE)
            fila = panel.listar_usuarios(db)[0]
        self.assertFalse(fila["correo_verificado"])
        self.assertIsNone(fila["perfil"])

    def test_el_admin_creado_por_servicio_puede_quedar_verificado(self):
        with self.Sesion() as db:
            u = servicio.crear_usuario(db, "adm@ejemplo.bo", "Admin", "clave-admin-1234", rol="admin", verificado=True)
            self.assertIsNotNone(u.correo_verificado_en)


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestMigracion0025(unittest.TestCase):
    def test_las_cuentas_que_ya_existian_quedan_verificadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            eng = create_engine(f"sqlite:///{Path(tmp) / 'm.db'}", connect_args={"check_same_thread": False})
            cfg = _config_alembic()
            with eng.connect() as con:
                cfg.attributes["connection"] = con
                command.upgrade(cfg, "0024")
                con.execute(text("INSERT INTO usuario (id, correo, nombre, clave_hash, rol, activo, creado_en, intentos_fallidos) "
                                 "VALUES (1, 'vieja@ejemplo.bo', 'Vieja', 'x', 'usuario', 1, '2026-03-04 10:00:00', 0)"))
                con.commit()
                command.upgrade(cfg, "0025")
                fila = con.execute(text("SELECT creado_en, correo_verificado_en FROM usuario WHERE id = 1")).one()
                self.assertEqual(fila.correo_verificado_en, fila.creado_en)
                tablas = set(con.dialect.get_table_names(con))
                self.assertTrue({"perfil_usuario", "registro_pendiente"} <= tablas)
            eng.dispose()


if __name__ == "__main__":
    unittest.main()
