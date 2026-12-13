"""Foro de la comunidad: temas, respuestas, «me sirvió», solución, cierre, borrado, reportes y moderación.

Sesiones y cookies reales sobre una base SQLite en memoria SIN claves foráneas activas: así se comprueba que al borrar nada depende del
borrado en cascada de la base (se limpian a mano las marcas y los reportes).
"""
import importlib.util
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas por el registro antiguo (sin código al correo)

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db.base import Base
    from app.db.models import ForoMeSirve, ForoTema, Reporte
    from app.db.session import get_db
    from app.main import app
    from app.services import foro as srv_foro
    from app.services import unidades

CLAVE = "clave-segura-123"


@unittest.skipUnless(HAY, "Faltan dependencias.")
class BaseForo(unittest.TestCase):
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
        self.admin, self.ana, self.beto, self.carla, self.visita = (TestClient(app) for _ in range(5))
        self.ok(self.admin.post("/auth/login", json={"correo": "admin@ejemplo.bo", "clave": CLAVE}))
        self.id = {}
        for c, nombre in ((self.ana, "Ana"), (self.beto, "Beto"), (self.carla, "Carla")):
            self.id[nombre] = self.ok(c.post("/auth/registro", json={"correo": f"{nombre.lower()}@ejemplo.bo", "nombre": nombre, "clave": CLAVE}))["id"]

    def tearDown(self):
        app.dependency_overrides.clear()

    def ok(self, r, codigo=(200, 201, 204)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def err(self, r, codigo):
        self.assertEqual(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json().get("detail", "") if r.content else ""

    def tema(self, cliente=None, titulo="¿Cómo calculo el rendimiento del hormigón?", texto="Necesito el rendimiento de la cuadrilla para un contrapiso de 8 cm.", cat="rendimientos"):
        return self.ok((cliente or self.ana).post("/foro/temas", json={"categoria": cat, "titulo": titulo, "texto": texto}))

    def responder(self, cliente, tema_id, texto="Yo uso 12 m2 por jornada con cuadrilla de cinco."):
        return self.ok(cliente.post(f"/foro/temas/{tema_id}/respuestas", json={"texto": texto}))


class TestLectura(BaseForo):
    def test_visita_ve_categorias_y_lista_vacia(self):
        r = self.ok(self.visita.get("/foro/resumen"))
        self.assertEqual(len(r["categorias"]), len(srv_foro.CATEGORIAS))
        self.assertEqual((r["temas"], r["respuestas"], r["participantes"]), (0, 0, 0))
        self.assertEqual(self.ok(self.visita.get("/foro/temas"))["temas"], [])

    def test_visita_lee_un_tema_pero_no_escribe(self):
        t = self.tema()
        d = self.ok(self.visita.get(f"/foro/temas/{t['id']}"))
        self.assertEqual(d["titulo"], t["titulo"])
        self.assertFalse(d["puede_responder"])
        self.assertFalse(d["puede_reportar"])
        self.err(self.visita.post("/foro/temas", json={"categoria": "app", "titulo": "Titulo largo ok", "texto": "Texto suficientemente largo"}), 401)
        self.err(self.visita.post(f"/foro/temas/{t['id']}/respuestas", json={"texto": "hola"}), 401)
        self.err(self.visita.put(f"/foro/temas/{t['id']}/me-sirve"), 401)
        self.err(self.visita.post("/foro/reportes", json={"motivo": "spam", "tema_id": t["id"]}), 401)

    def test_nunca_se_filtra_el_correo(self):
        t = self.tema()
        self.responder(self.beto, t["id"])
        txt = self.visita.get(f"/foro/temas/{t['id']}").text + self.visita.get("/foro/temas").text
        self.assertNotIn("@ejemplo.bo", txt)

    def test_la_vista_cuenta_una_visita_por_lectura(self):
        t = self.tema()
        self.assertEqual(t["vistas"], 0)    # abrir el propio tema no cuenta como visita
        self.ok(self.visita.get(f"/foro/temas/{t['id']}"))
        self.assertEqual(self.ok(self.visita.get(f"/foro/temas/{t['id']}"))["vistas"], 2)

    def test_filtros_busqueda_y_orden(self):
        a = self.tema(titulo="Rendimiento de contrapiso", cat="rendimientos")
        b = self.tema(self.beto, titulo="Formulario B-2 en licitación", texto="Dudas con el formato del B-2 y el pliego.", cat="licitaciones")
        c = self.tema(self.carla, titulo="Importar un modelo IFC", texto="Mi modelo tiene 100% de elementos sin material.", cat="bim")
        ids = lambda **q: [x["id"] for x in self.ok(self.visita.get("/foro/temas", params=q))["temas"]]   # noqa: E731
        self.assertEqual(set(ids()), {a["id"], b["id"], c["id"]})
        self.assertEqual(ids(categoria="licitaciones"), [b["id"]])
        self.assertEqual(ids(q="contrapiso"), [a["id"]])
        self.assertEqual(ids(q="formulario pliego"), [b["id"]])       # todas las palabras, en título o en el texto
        self.assertEqual(ids(q="100%"), [c["id"]])                    # el % se busca como letra, no como comodín
        self.assertEqual(ids(q="%"), [c["id"]])
        self.assertEqual(ids(q="_"), [])
        self.assertEqual(ids(orden="recientes")[0], c["id"])
        self.responder(self.beto, a["id"])
        self.assertEqual(set(ids(orden="sin_respuesta")), {b["id"], c["id"]})
        self.assertEqual(ids(orden="populares")[0], a["id"])
        self.err(self.visita.get("/foro/temas", params={"categoria": "inventada"}), 422)
        self.err(self.visita.get("/foro/temas", params={"orden": "raro"}), 422)

    def test_la_actividad_reciente_sube_el_tema(self):
        a = self.tema(titulo="Primer tema del foro")
        b = self.tema(self.beto, titulo="Segundo tema del foro", texto="Otro mensaje distinto del anterior.")
        orden = lambda: [x["id"] for x in self.ok(self.visita.get("/foro/temas"))["temas"]]   # noqa: E731
        self.assertEqual(orden(), [b["id"], a["id"]])
        self.responder(self.carla, a["id"])
        self.assertEqual(orden(), [a["id"], b["id"]])

    def test_paginacion(self):
        for i in range(5):
            self.tema(titulo=f"Tema número {i} del foro", texto=f"Mensaje distinto número {i} del tema.")
        p1 = self.ok(self.visita.get("/foro/temas", params={"por_pagina": 2, "pagina": 1}))
        p3 = self.ok(self.visita.get("/foro/temas", params={"por_pagina": 2, "pagina": 3}))
        self.assertEqual((p1["total"], len(p1["temas"]), len(p3["temas"])), (5, 2, 1))

    def test_mis_temas_incluye_donde_respondi(self):
        a = self.tema()
        b = self.tema(self.beto, titulo="Tema de Beto sobre cronogramas", texto="Cómo programo una obra con cuadrillas.", cat="cronogramas")
        self.responder(self.ana, b["id"])
        mios = [x["id"] for x in self.ok(self.ana.get("/foro/temas", params={"mios": "true"}))["temas"]]
        self.assertEqual(set(mios), {a["id"], b["id"]})
        self.assertEqual(self.ok(self.carla.get("/foro/temas", params={"mios": "true"}))["temas"], [])
        self.err(self.visita.get("/foro/temas", params={"mios": "true"}), 401)


class TestEscribir(BaseForo):
    def test_validaciones_del_tema(self):
        malo = lambda **kw: self.err(self.ana.post("/foro/temas", json={"categoria": "app", "titulo": "Un título válido", "texto": "Un mensaje válido y largo", **kw}), 422)   # noqa: E731
        malo(categoria="inventada")
        malo(titulo="corto")
        malo(titulo="x" * 161)
        malo(titulo="Mira https://spam.example ahora")
        malo(texto="corto")
        malo(texto="y" * 5001)
        malo(texto=" ".join(f"https://enlace{i}.example" for i in range(6)))
        self.assertEqual(self.ok(self.visita.get("/foro/temas"))["total"], 0)

    def test_el_texto_se_limpia_y_conserva_los_parrafos(self):
        t = self.tema(titulo="  Título   con    espacios  ", texto="Primera   línea\n\n\n\nSegunda\x00 línea\r\n  tercera ")
        self.assertEqual(t["titulo"], "Título con espacios")
        self.assertEqual(t["texto"], "Primera línea\n\nSegunda línea\ntercera")

    def test_responder_y_contadores(self):
        t = self.tema()
        d = self.responder(self.beto, t["id"])
        self.assertEqual(d["respuestas"], 1)
        self.assertEqual(d["respuestas_lista"][0]["autor"]["nombre"], "Beto")
        self.assertEqual(d["ultima_respuesta_de"]["nombre"], "Beto")
        self.assertTrue(d["puede_responder"])
        lista = self.ok(self.visita.get("/foro/temas"))["temas"][0]
        self.assertEqual(lista["respuestas"], 1)
        r = self.ok(self.visita.get("/foro/resumen"))
        self.assertEqual((r["temas"], r["respuestas"], r["participantes"]), (1, 1, 2))
        self.err(self.beto.post(f"/foro/temas/{t['id']}/respuestas", json={"texto": " "}), 422)
        self.err(self.beto.post("/foro/temas/999/respuestas", json={"texto": "hola a todos"}), 404)

    def test_no_se_repite_lo_mismo_ni_se_abusa(self):
        t = self.tema()
        self.err(self.ana.post("/foro/temas", json={"categoria": "rendimientos", "titulo": "Otro título distinto", "texto": t["texto"]}), 409)
        self.responder(self.beto, t["id"], "Una respuesta cualquiera")
        self.err(self.beto.post(f"/foro/temas/{t['id']}/respuestas", json={"texto": "Una respuesta cualquiera"}), 409)
        for i in range(srv_foro.MAX_TEMAS_POR_DIA - 1):    # ya abrió uno
            self.tema(titulo=f"Tema extra número {i}", texto=f"Mensaje extra distinto {i}")
        self.err(self.ana.post("/foro/temas", json={"categoria": "app", "titulo": "Uno más que sobra", "texto": "Mensaje que ya no entra"}), 429)

    def test_tema_cerrado_no_admite_respuestas_pero_se_lee(self):
        t = self.tema()
        self.err(self.beto.put(f"/foro/temas/{t['id']}/cerrado", json={"cerrado": True}), 403)    # solo su autor o el admin
        self.assertEqual(self.ok(self.ana.put(f"/foro/temas/{t['id']}/cerrado", json={"cerrado": True}))["estado"], "cerrado")
        self.err(self.beto.post(f"/foro/temas/{t['id']}/respuestas", json={"texto": "¿Todavía sirve?"}), 403)
        d = self.ok(self.beto.get(f"/foro/temas/{t['id']}"))
        self.assertFalse(d["puede_responder"])
        self.ok(self.ana.put(f"/foro/temas/{t['id']}/cerrado", json={"cerrado": False}))
        self.responder(self.beto, t["id"], "Ahora sí puedo responder")

    def test_editar_solo_lo_propio(self):
        t = self.tema()
        r = self.responder(self.beto, t["id"])["respuestas_lista"][0]
        self.err(self.beto.patch(f"/foro/temas/{t['id']}", json={"titulo": "Cambiado por otra persona"}), 403)
        d = self.ok(self.ana.patch(f"/foro/temas/{t['id']}", json={"titulo": "Título corregido del tema", "categoria": "presupuestos"}))
        self.assertEqual((d["titulo"], d["categoria"]), ("Título corregido del tema", "presupuestos"))
        self.assertIsNotNone(d["editado_en"])
        self.assertEqual(d["texto"], t["texto"])                                                  # lo que no se tocó, se conserva
        self.err(self.ana.patch(f"/foro/temas/{t['id']}", json={"categoria": "inventada"}), 422)
        self.err(self.ana.patch(f"/foro/respuestas/{r['id']}", json={"texto": "Ana edita lo de Beto"}), 404)
        d = self.ok(self.beto.patch(f"/foro/respuestas/{r['id']}", json={"texto": "Mejor dicho: son 10 m2 por jornada"}))
        self.assertEqual(d["respuestas_lista"][0]["texto"], "Mejor dicho: son 10 m2 por jornada")
        self.assertIsNotNone(d["respuestas_lista"][0]["editado_en"])

    def test_me_sirve_se_marca_y_se_quita_pero_no_en_lo_propio(self):
        t = self.tema()
        r = self.responder(self.beto, t["id"])["respuestas_lista"][0]
        self.err(self.ana.put(f"/foro/temas/{t['id']}/me-sirve"), 422)
        self.err(self.beto.put(f"/foro/respuestas/{r['id']}/me-sirve"), 422)
        self.assertEqual(self.ok(self.carla.put(f"/foro/temas/{t['id']}/me-sirve")), {"activo": True, "total": 1})
        self.assertEqual(self.ok(self.beto.put(f"/foro/temas/{t['id']}/me-sirve")), {"activo": True, "total": 2})
        self.assertEqual(self.ok(self.ana.put(f"/foro/respuestas/{r['id']}/me-sirve")), {"activo": True, "total": 1})
        d = self.ok(self.carla.get(f"/foro/temas/{t['id']}"))
        self.assertEqual((d["me_sirve"], d["yo_me_sirve"], d["respuestas_lista"][0]["me_sirve"], d["respuestas_lista"][0]["yo_me_sirve"]), (2, True, 1, False))
        self.assertEqual(self.ok(self.carla.put(f"/foro/temas/{t['id']}/me-sirve")), {"activo": False, "total": 1})

    def test_solucion(self):
        t = self.tema()
        otro = self.tema(self.beto, titulo="Otro tema de Beto distinto", texto="Un mensaje diferente del primero.")
        r1 = self.responder(self.carla, t["id"])["respuestas_lista"][0]
        r_otro = self.responder(self.carla, otro["id"], "Respuesta en otro tema")["respuestas_lista"][0]
        self.err(self.beto.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": r1["id"]}), 403)
        self.err(self.ana.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": r_otro["id"]}), 404)    # de otro tema
        self.assertEqual(self.ok(self.ana.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": r1["id"]})), {"resuelto": True, "respuesta_util_id": r1["id"]})
        d = self.ok(self.visita.get(f"/foro/temas/{t['id']}"))
        self.assertTrue(d["resuelto"])
        self.assertTrue(d["respuestas_lista"][0]["es_util"])
        self.assertEqual([x["id"] for x in self.ok(self.visita.get("/foro/temas", params={"orden": "resueltos"}))["temas"]], [t["id"]])
        self.ok(self.ana.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": None}))
        self.assertFalse(self.ok(self.visita.get(f"/foro/temas/{t['id']}"))["resuelto"])
        self.ok(self.admin.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": r1["id"]}))     # el administrador también
        self.ok(self.carla.delete(f"/foro/respuestas/{r1['id']}"))                                         # si se borra la solución, el tema vuelve a «sin resolver»
        d = self.ok(self.visita.get(f"/foro/temas/{t['id']}"))
        self.assertEqual((d["resuelto"], d["respuesta_util_id"], d["respuestas"]), (False, None, 0))

    def test_borrar(self):
        t = self.tema()
        self.ok(self.beto.put(f"/foro/temas/{t['id']}/me-sirve"))
        self.err(self.beto.delete(f"/foro/temas/{t['id']}"), 403)
        r = self.responder(self.beto, t["id"])["respuestas_lista"][0]
        self.err(self.ana.delete(f"/foro/respuestas/{r['id']}"), 403)
        self.err(self.ana.delete(f"/foro/temas/{t['id']}"), 409)                                           # ya hay una respuesta ajena
        self.ok(self.beto.delete(f"/foro/respuestas/{r['id']}"))
        self.ok(self.ana.delete(f"/foro/temas/{t['id']}"))                                                 # sin respuestas ajenas, lo puede borrar
        self.err(self.visita.get(f"/foro/temas/{t['id']}"), 404)
        with self.S() as db:
            self.assertEqual(db.scalars(select(ForoMeSirve)).all(), [])                                    # no quedan marcas huérfanas

    def test_el_administrador_borra_todo_y_los_reportes_quedan(self):
        t = self.tema()
        r = self.responder(self.beto, t["id"])["respuestas_lista"][0]
        rep = self.ok(self.carla.post("/foro/reportes", json={"motivo": "spam", "respuesta_id": r["id"]}))
        self.ok(self.admin.delete(f"/foro/temas/{t['id']}"))
        with self.S() as db:
            fila = db.get(Reporte, rep["id"])
            self.assertIsNone(fila.foro_respuesta_id)
            self.assertIn("Respuesta en", fila.evidencia)                                                  # queda la prueba aunque se borre
        lista = self.ok(self.admin.get("/comunidad/reportes"))
        self.assertEqual(lista["reportes"][0]["respuesta_foro"], None)


class TestModeracion(BaseForo):
    def test_reportar_y_resolver_retirando_el_tema(self):
        t = self.tema(self.beto, titulo="Tema con publicidad molesta", texto="Compren mi producto milagroso aquí.")
        self.err(self.beto.post("/foro/reportes", json={"motivo": "spam", "tema_id": t["id"]}), 422)      # lo propio
        self.err(self.ana.post("/foro/reportes", json={"motivo": "otro", "tema_id": t["id"], "detalle": "corto"}), 422)
        self.err(self.ana.post("/foro/reportes", json={"motivo": "spam"}), 422)                           # sin tema ni respuesta
        self.err(self.ana.post("/foro/reportes", json={"motivo": "spam", "tema_id": 1, "respuesta_id": 1}), 422)
        rep = self.ok(self.ana.post("/foro/reportes", json={"motivo": "spam", "tema_id": t["id"]}))
        self.err(self.ana.post("/foro/reportes", json={"motivo": "spam", "tema_id": t["id"]}), 409)       # duplicado
        pend = self.ok(self.admin.get("/comunidad/reportes"))["reportes"]
        self.assertEqual(len(pend), 1)
        self.assertEqual(pend[0]["tema_foro"]["titulo"], "Tema con publicidad molesta")
        self.assertEqual(pend[0]["reportado"]["nombre"], "Beto")
        self.assertEqual(pend[0]["reportante"]["nombre"], "Ana")
        self.err(self.ana.get("/comunidad/reportes"), 403)                                                # solo el administrador
        self.ok(self.admin.post(f"/comunidad/reportes/{rep['id']}/resolver", json={"decision": "atendido", "nota": "Era publicidad", "retirar_publicacion": True}))
        self.err(self.visita.get(f"/foro/temas/{t['id']}"), 404)                                          # oculto para todos…
        self.err(self.carla.get(f"/foro/temas/{t['id']}"), 404)
        d = self.ok(self.beto.get(f"/foro/temas/{t['id']}"))                                              # …menos su autor (con el motivo) y el administrador
        self.assertEqual(d["estado"], "oculto")
        self.assertEqual(d["motivo_oculto"], "Era publicidad")
        self.assertFalse(d["puede_responder"])
        self.assertFalse(d["puede_editar"])
        self.ok(self.admin.get(f"/foro/temas/{t['id']}"))
        self.assertEqual(self.ok(self.visita.get("/foro/temas"))["total"], 0)
        self.assertEqual(self.ok(self.visita.get("/foro/resumen"))["temas"], 0)
        self.assertEqual(self.ok(self.admin.get("/foro/temas"))["total"], 1)
        self.err(self.carla.post(f"/foro/temas/{t['id']}/respuestas", json={"texto": "¿Dónde está el tema?"}), 404)
        self.err(self.carla.put(f"/foro/temas/{t['id']}/me-sirve"), 404)
        self.ok(self.admin.post(f"/foro/temas/{t['id']}/restaurar"))
        self.ok(self.visita.get(f"/foro/temas/{t['id']}"))

    def test_respuesta_retirada_se_ve_sin_texto(self):
        t = self.tema()
        r = self.responder(self.beto, t["id"], "Visita mi página de apuestas")["respuestas_lista"][0]
        self.ok(self.ana.put(f"/foro/temas/{t['id']}/solucion", json={"respuesta_id": r["id"]}))
        rep = self.ok(self.carla.post("/foro/reportes", json={"motivo": "spam", "respuesta_id": r["id"]}))
        self.ok(self.admin.post(f"/comunidad/reportes/{rep['id']}/resolver", json={"decision": "atendido", "retirar_publicacion": True}))
        para_otros = self.ok(self.visita.get(f"/foro/temas/{t['id']}"))
        fila = para_otros["respuestas_lista"][0]
        self.assertTrue(fila["oculta"])
        self.assertIsNone(fila["texto"])
        self.assertIsNone(fila["autor"])
        self.assertNotIn("apuestas", self.visita.get(f"/foro/temas/{t['id']}").text)
        self.assertEqual((para_otros["resuelto"], para_otros["respuestas"]), (False, 0))                   # ya no cuenta ni vale como solución
        self.assertEqual(self.ok(self.beto.get(f"/foro/temas/{t['id']}"))["respuestas_lista"][0]["texto"], "Visita mi página de apuestas")   # su autor sí la lee
        self.err(self.beto.patch(f"/foro/respuestas/{r['id']}", json={"texto": "Ya no es spam, de verdad"}), 403)
        self.err(self.carla.put(f"/foro/respuestas/{r['id']}/me-sirve"), 404)
        self.ok(self.admin.post(f"/foro/respuestas/{r['id']}/restaurar"))
        self.assertFalse(self.ok(self.visita.get(f"/foro/temas/{t['id']}"))["respuestas_lista"][0]["oculta"])

    def test_resolver_sin_nada_que_retirar_o_descartando(self):
        t = self.tema(self.beto)
        rep = self.ok(self.ana.post("/foro/reportes", json={"motivo": "ofensivo", "tema_id": t["id"]}))
        self.err(self.admin.post(f"/comunidad/reportes/{rep['id']}/resolver", json={"decision": "descartado", "retirar_publicacion": True}), 422)
        self.ok(self.admin.post(f"/comunidad/reportes/{rep['id']}/resolver", json={"decision": "descartado"}))
        self.ok(self.visita.get(f"/foro/temas/{t['id']}"))

    def test_fijar_y_ocultar_son_del_administrador(self):
        a = self.tema(titulo="Tema viejo que queda abajo")
        b = self.tema(self.beto, titulo="Tema nuevo que queda arriba", texto="Mensaje distinto del primero.")
        self.err(self.ana.put(f"/foro/temas/{a['id']}/fijado", json={"fijado": True}), 403)
        self.err(self.ana.post(f"/foro/temas/{b['id']}/ocultar", json={"motivo": "x"}), 403)
        self.err(self.visita.put(f"/foro/temas/{a['id']}/fijado", json={"fijado": True}), 401)
        orden = lambda: [x["id"] for x in self.ok(self.visita.get("/foro/temas"))["temas"]]   # noqa: E731
        self.assertEqual(orden(), [b["id"], a["id"]])
        self.ok(self.admin.put(f"/foro/temas/{a['id']}/fijado", json={"fijado": True}))
        self.assertEqual(orden(), [a["id"], b["id"]])
        self.assertTrue(self.ok(self.visita.get("/foro/temas"))["temas"][0]["fijado"])
        self.ok(self.admin.post(f"/foro/temas/{b['id']}/ocultar", json={"motivo": "Fuera de lugar"}))
        self.assertEqual(orden(), [a["id"]])


class TestPerfil(BaseForo):
    def test_el_perfil_cuenta_la_participacion_sin_lo_oculto(self):
        t = self.tema()
        self.responder(self.beto, t["id"])
        self.responder(self.beto, t["id"], "Y otra respuesta más de Beto")
        p = self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Beto']}"))
        self.assertEqual(p["foro"], {"temas": 0, "respuestas": 2})
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))["foro"], {"temas": 1, "respuestas": 0})
        self.ok(self.admin.post(f"/foro/temas/{t['id']}/ocultar", json={"motivo": "x"}))
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Beto']}"))["foro"], {"temas": 0, "respuestas": 0})


if __name__ == "__main__":
    unittest.main()
