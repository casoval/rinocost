"""Comunidad: publicar, ver sin cuenta, llevar a la cuenta (todo o una parte), calificar, comentar y moderar.

Sesiones y cookies reales (no `usuario_de_prueba`) sobre una base SQLite en memoria SIN claves foráneas activas: así se comprueba también que
nada depende del borrado en cascada de la base.
"""
import importlib.util
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas por el registro antiguo (sin código al correo)

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx"))
if HAY:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import servicio as cuentas
    from app.db.base import Base
    from app.db.session import get_db
    from app.main import app
    from app.planes import servicio as planes
    from app.services import unidades

CLAVE = "clave-segura-123"


@unittest.skipUnless(HAY, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides.clear()   # sin restos de otras pruebas (p. ej. un usuario de prueba)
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

    # ---- ayudas
    def biblioteca_de_ana(self, nombre="Obras de Ana"):
        """Biblioteca con dos grupos (uno dentro del otro) y tres ítems."""
        a = self.ana
        b = self.ok(a.post("/bibliotecas", json={"nombre": nombre}))
        g1 = self.ok(a.post(f"/bibliotecas/{b['id']}/grupos", json={"nombre": "OBRA GRUESA"}))
        g2 = self.ok(a.post(f"/bibliotecas/{b['id']}/grupos", json={"nombre": "Muros", "padre_id": g1["id"]}))
        ids = []
        for nom, unidad, grupo in (("MURO DE LADRILLO", "m2", g2["id"]), ("EXCAVACION", "m3", g1["id"]), ("PINTURA LATEX", "m2", None)):
            ap = self.ok(a.post(f"/bibliotecas/{b['id']}/apus", json={"nombre": nom, "unidad": unidad, "grupo_id": grupo}))
            self.ok(a.post(f"/bibliotecas/apus/{ap['id']}/lineas", json={"tipo": "mano_obra", "nombre": "Albañil", "unidad": "Hr", "cantidad": 2, "precio_unitario": 20}))
            self.ok(a.post(f"/bibliotecas/apus/{ap['id']}/lineas", json={"tipo": "material", "nombre": f"Material de {nom}", "unidad": "Kg", "cantidad": 3, "precio_unitario": 5}))
            ids.append(ap["id"])
        return b["id"], ids, (g1["id"], g2["id"])

    def publicar(self, cliente, tipo, objeto_id, **kw):
        return self.ok(cliente.post("/comunidad/publicaciones", json={"tipo": tipo, "objeto_id": objeto_id, "titulo": kw.pop("titulo", "Mi aporte"), **kw}))

    def pub_publica(self, **kw):
        bid, ids, grupos = self.biblioteca_de_ana()
        return self.publicar(self.ana, "biblioteca", bid, descripcion="Bien completa", **kw), bid, ids, grupos

    def biblioteca_de(self, cliente, bid):
        return self.ok(cliente.get(f"/bibliotecas/{bid}/apus"))

    def catalogo(self, cliente, **q):
        return self.ok(cliente.get("/comunidad/publicaciones", params=q))["publicaciones"]


class TestVerSinCuenta(Base_):
    def test_una_visita_ve_el_catalogo_el_detalle_y_el_perfil_de_lo_publico(self):
        p, _b, ids, _g = self.pub_publica(titulo="Biblioteca de obra gruesa")
        c = self.catalogo(self.visita)
        self.assertEqual([x["titulo"] for x in c], ["Biblioteca de obra gruesa"])
        self.assertEqual((c[0]["autor"]["nombre"], c[0]["cifras"]["items"], c[0]["tipo"]), ("Ana", 3, "biblioteca"))
        d = self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual(sorted(i["nombre"] for i in d["contenido"]["items"]), ["EXCAVACION", "MURO DE LADRILLO", "PINTURA LATEX"])
        self.assertEqual(d["contenido"]["items"][0]["costo_directo"], "55.00")   # costo directo: 2 h × 20 + 3 kg × 5
        pf = self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))
        self.assertEqual((pf["nombre"], pf["estadisticas"]["publicaciones"]), ("Ana", 1))
        self.assertNotIn("correo", str(pf).lower().replace("correo_", ""))   # el perfil no muestra correos

    def test_resumen_publico_para_la_portada(self):
        self.assertEqual(self.ok(self.visita.get("/comunidad/resumen")), {"publicaciones": 0, "autores": 0, "llevadas": 0, "ciudades": []})
        self.pub_publica()
        self.assertEqual(self.ok(self.visita.get("/comunidad/resumen"))["publicaciones"], 1)

    def test_buscar_ordenar_y_filtrar_por_tipo(self):
        self.pub_publica(titulo="Casas de adobe")
        bid2 = self.ok(self.beto.post("/bibliotecas", json={"nombre": "B"}))["id"]
        self.publicar(self.beto, "biblioteca", bid2, titulo="Electricidad domiciliaria")
        self.assertEqual([x["titulo"] for x in self.catalogo(self.visita, q="adobe")], ["Casas de adobe"])
        self.assertEqual([x["titulo"] for x in self.catalogo(self.visita, q="beto")], ["Electricidad domiciliaria"])   # también por autor
        self.assertEqual(self.catalogo(self.visita, tipo="plantilla"), [])
        self.assertEqual(self.visita.get("/comunidad/publicaciones", params={"orden": "raro"}).status_code, 422)
        self.assertEqual(self.visita.get("/comunidad/publicaciones", params={"tipo": "raro"}).status_code, 422)


class TestPermisos(Base_):
    def test_sin_sesion_no_se_puede_publicar_llevar_calificar_ni_comentar(self):
        p, bid, *_ = self.pub_publica()
        v = self.visita
        for r in (v.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": bid, "titulo": "x"}),
                  v.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}),
                  v.put(f"/comunidad/publicaciones/{p['id']}/calificacion", json={"estrellas": 5}),
                  v.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "hola"}),
                  v.get("/comunidad/mias")):
            self.assertEqual(r.status_code, 401)

    def test_nadie_publica_ni_edita_ni_borra_lo_ajeno(self):
        p, bid, *_ = self.pub_publica()
        self.assertEqual(self.beto.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": bid, "titulo": "robada"}).status_code, 404)
        self.assertEqual(self.beto.patch(f"/comunidad/publicaciones/{p['id']}", json={"titulo": "hackeada"}).status_code, 404)
        self.assertEqual(self.beto.delete(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.beto.put(f"/comunidad/publicaciones/{p['id']}/acceso", json={"correos": ["beto@ejemplo.bo"]}).status_code, 404)
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))["titulo"], "Mi aporte")

    def test_lo_publico_no_aparece_en_las_bibliotecas_de_otra_persona_hasta_llevarlo(self):
        p, bid, *_ = self.pub_publica()
        self.assertEqual(self.ok(self.beto.get("/bibliotecas")), [])
        self.assertEqual(self.beto.get(f"/bibliotecas/{bid}/apus").status_code, 404)
        self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        self.assertEqual(len(self.ok(self.beto.get("/bibliotecas"))), 1)

    def test_solo_el_tipo_correcto_y_una_sola_publicacion_por_objeto(self):
        p, bid, *_ = self.pub_publica()
        self.assertEqual(self.ana.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": bid, "titulo": "otra vez"}).status_code, 409)
        proy = self.ok(self.ana.post("/proyectos", json={"nombre": "Casa"}))
        self.assertEqual(self.ana.post("/comunidad/publicaciones", json={"tipo": "plantilla", "objeto_id": proy["id"], "titulo": "x"}).status_code, 404)  # no es plantilla
        self.assertEqual(self.ana.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": proy["id"] + 99, "titulo": "x"}).status_code, 404)
        self.assertEqual(self.ana.post("/comunidad/publicaciones", json={"tipo": "proyecto", "objeto_id": proy["id"], "titulo": "  "}).status_code, 422)


class TestVisibilidad(Base_):
    def test_privada_solo_la_ve_su_autora(self):
        p, *_ = self.pub_publica(visibilidad="privada")
        self.assertEqual(self.catalogo(self.visita), [])
        self.assertEqual(self.catalogo(self.beto), [])
        for c in (self.visita, self.beto):
            self.assertEqual(c.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.ok(self.ana.get(f"/comunidad/publicaciones/{p['id']}"))["id"], p["id"])
        self.assertEqual([x["id"] for x in self.ok(self.ana.get("/comunidad/mias"))], [p["id"]])
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))["estadisticas"]["publicaciones"], 0)

    def test_compartida_con_usuarios_la_ven_solo_ellos(self):
        p, *_ = self.pub_publica(visibilidad="usuarios", correos=["BETO@ejemplo.bo", "nadie@ejemplo.bo", "ana@ejemplo.bo"])
        self.assertEqual([x["correo"] for x in p["con_acceso"]], ["beto@ejemplo.bo"])   # la autora no se agrega a sí misma
        self.assertEqual([x["id"] for x in self.catalogo(self.beto)], [p["id"]])        # a Beto le sale en el catálogo
        self.assertEqual(self.catalogo(self.carla), [])
        self.assertEqual(self.catalogo(self.visita), [])
        self.assertEqual(self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))["con_acceso"], None)   # Beto no ve a quién más se compartió
        for c in (self.carla, self.visita):
            self.assertEqual(c.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.carla.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}).status_code, 404)
        self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))

    def test_cambiar_el_acceso_informa_quien_no_tiene_cuenta_y_quita_a_los_que_ya_no(self):
        p, *_ = self.pub_publica(visibilidad="usuarios", correos=["beto@ejemplo.bo"])
        r = self.ok(self.ana.put(f"/comunidad/publicaciones/{p['id']}/acceso", json={"correos": ["carla@ejemplo.bo", "fantasma@ejemplo.bo"]}))
        self.assertEqual(([x["nombre"] for x in r["con_acceso"]], r["sin_cuenta"]), (["Carla"], ["fantasma@ejemplo.bo"]))
        self.assertEqual(self.beto.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.ok(self.carla.get(f"/comunidad/publicaciones/{p['id']}"))["id"], p["id"])
        self.assertEqual(self.ana.put(f"/comunidad/publicaciones/{p['id']}/acceso", json={"correos": ["esto no es un correo"]}).status_code, 422)

    def test_pasar_de_publica_a_privada_la_esconde_al_instante(self):
        p, *_ = self.pub_publica()
        self.assertEqual(len(self.catalogo(self.visita)), 1)
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"visibilidad": "privada"}))
        self.assertEqual(self.catalogo(self.visita), [])

    def test_si_la_autora_borra_su_biblioteca_la_publicacion_desaparece(self):
        p, bid, *_ = self.pub_publica()
        self.ok(self.ana.delete(f"/bibliotecas/{bid}"))
        self.assertEqual(self.catalogo(self.visita), [])
        self.assertEqual(self.visita.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.ok(self.ana.get("/comunidad/mias")), [])


class TestLlevarBiblioteca(Base_):
    def test_llevar_todo_crea_una_copia_independiente_con_sus_grupos_y_recursos(self):
        p, bid, ids, _g = self.pub_publica(titulo="Obras de Ana")
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        self.assertEqual((r["tipo"], r["agregados"], r["omitidos"]), ("biblioteca", 3, []))
        mias = self.ok(self.beto.get("/bibliotecas"))
        self.assertEqual((len(mias), mias[0]["total_apus"], mias[0]["nombre"]), (1, 3, "Obras de Ana"))
        with self.S() as db:   # queda escrito de dónde viene
            self.assertIn("Traída de la comunidad: «Obras de Ana», de Ana", db.scalar(text("SELECT descripcion FROM biblioteca WHERE id = :b"), {"b": r["id"]}))
        apus = self.ok(self.beto.get(f"/bibliotecas/{r['id']}/apus"))
        det = self.ok(self.beto.get(f"/bibliotecas/apus/{apus[0]['id']}"))
        self.assertEqual({l["origen_rendimiento"] for l in det["lineas"]}, {"comunitario"})   # trazable: viene de la comunidad
        grupos = self.ok(self.beto.get(f"/bibliotecas/{r['id']}/grupos"))
        self.assertEqual(sorted(g["nombre"] for g in grupos), ["Muros", "OBRA GRUESA"])
        self.assertTrue(next(g for g in grupos if g["nombre"] == "Muros")["padre_id"])
        # independiente: lo que Ana cambie después no toca la copia de Beto, ni al revés
        self.ok(self.ana.delete(f"/bibliotecas/apus/{ids[0]}"))
        self.assertEqual(len(self.ok(self.beto.get(f"/bibliotecas/{r['id']}/apus"))), 3)
        self.assertEqual(len(self.ok(self.ana.get(f"/bibliotecas/{bid}/apus"))), 2)
        self.ok(self.beto.delete(f"/bibliotecas/{r['id']}"))
        self.assertEqual(len(self.ok(self.ana.get(f"/bibliotecas/{bid}/apus"))), 2)

    def test_la_copia_no_apunta_a_nada_de_la_autora(self):
        p, *_ = self.pub_publica()
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        with self.S() as db:
            self.assertEqual(db.scalar(text("SELECT COUNT(*) FROM apu WHERE biblioteca_id = :b AND origen_apu_id IS NOT NULL"), {"b": r["id"]}), 0)
            self.assertEqual(db.scalar(text("SELECT COUNT(*) FROM biblioteca WHERE id = :b AND usuario_id = :u"), {"b": r["id"], "u": self.id["Beto"]}), 1)
            self.assertEqual(db.scalar(text("SELECT COUNT(*) FROM recurso WHERE biblioteca_id = :b"), {"b": r["id"]}), 4)   # Albañil + 3 materiales

    def test_llevar_una_parte_por_items_o_por_grupo(self):
        p, _b, ids, (g1, g2) = self.pub_publica()
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"item_ids": [ids[2]], "nombre": "Solo pintura"}))
        self.assertEqual((r["agregados"], r["nombre"]), (1, "Solo pintura"))
        self.assertEqual([a["nombre"] for a in self.biblioteca_de(self.beto, r["id"])], ["PINTURA LATEX"])
        # un grupo trae también sus subgrupos: OBRA GRUESA = EXCAVACION + (Muros → MURO DE LADRILLO)
        r2 = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"grupo_ids": [g1]}))
        self.assertEqual(sorted(a["nombre"] for a in self.biblioteca_de(self.beto, r2["id"])), ["EXCAVACION", "MURO DE LADRILLO"])
        # los ids que no son de esa publicación se ignoran: no sirven para sacar datos de otra parte
        otra = self.ok(self.ana.post("/bibliotecas", json={"nombre": "Privada de Ana"}))
        secreto = self.ok(self.ana.post(f"/bibliotecas/{otra['id']}/apus", json={"nombre": "SECRETO", "unidad": "m"}))
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"item_ids": [secreto["id"]]}).status_code, 422)
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"item_ids": []}).status_code, 422)

    def test_llevar_a_una_biblioteca_existente_omite_los_repetidos_y_avisa(self):
        p, _b, ids, _g = self.pub_publica()
        mia = self.ok(self.beto.post("/bibliotecas", json={"nombre": "La mía"}))
        self.ok(self.beto.post(f"/bibliotecas/{mia['id']}/apus", json={"nombre": "EXCAVACION", "unidad": "m3"}))
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"destino": "existente", "biblioteca_id": mia["id"]}))
        self.assertEqual((r["agregados"], len(r["omitidos"])), (2, 1))
        self.assertIn("EXCAVACION", r["omitidos"][0])
        self.assertEqual(len(self.biblioteca_de(self.beto, mia["id"])), 3)
        # la biblioteca de destino tiene que ser suya
        ajena = self.ok(self.carla.post("/bibliotecas", json={"nombre": "De Carla"}))
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"destino": "existente", "biblioteca_id": ajena["id"]}).status_code, 404)

    def test_las_llevadas_cuentan_una_vez_por_persona_y_la_autora_no_cuenta(self):
        p, *_ = self.pub_publica()
        for c in (self.beto, self.beto, self.ana):
            self.ok(c.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        d = self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual(d["llevadas"], 1)
        self.assertTrue(self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))["ya_llevada"])
        self.assertEqual(self.catalogo(self.visita, orden="mas_llevadas")[0]["llevadas"], 1)

    def test_el_limite_del_plan_tambien_vale_al_llevar(self):
        with self.S() as db:
            planes.sembrar(db)
            db.commit()
        p, *_ = self.pub_publica()
        self.ok(self.beto.post("/bibliotecas", json={"nombre": "La única que cabe"}))   # el plan Gratis permite una
        r = self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={})
        self.assertEqual((r.status_code, r.json()["codigo"]), (403, "LIMITE_PLAN"))
        self.assertEqual(len(self.ok(self.beto.get("/bibliotecas"))), 1)   # no quedó nada a medias
        parcial = self.ok(self.beto.get("/bibliotecas"))[0]
        self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={"destino": "existente", "biblioteca_id": parcial["id"]}))   # a una existente sí


class TestLlevarPlantilla(Base_):
    def plantilla_de_ana(self):
        a = self.ana
        bid, ids, _g = self.biblioteca_de_ana()
        p = self.ok(a.post("/proyectos", json={"nombre": "Casa de Juan", "entidad": "Juan Pérez", "ubicacion": "La Paz", "modelo": "predefinido:costo_directo"}))
        for nombre, apu in (("OBRA GRUESA", ids[0]), ("ACABADOS", ids[2])):
            m = self.ok(a.post(f"/proyectos/{p['id']}/modulos", json={"nombre": nombre}))["modulos"][-1]
            self.ok(a.post(f"/proyectos/modulos/{m['id']}/items/desde-biblioteca", json={"items": [{"apu_id": apu, "cantidad": "50"}]}))
        t = self.ok(a.post("/plantillas/desde-proyecto", json={"proyecto_id": p["id"], "nombre": "Casa genérica", "descripcion": "2 plantas"}))
        return p, t

    def test_llevar_una_plantilla_crea_una_plantilla_propia_sin_datos_del_cliente(self):
        proyecto, t = self.plantilla_de_ana()
        pub = self.publicar(self.ana, "plantilla", t["id"], titulo="Casa genérica de 2 plantas")
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{pub['id']}/llevar", json={}))
        self.assertEqual((r["tipo"], r["agregados"]), ("plantilla", 2))
        mias = self.ok(self.beto.get("/plantillas"))
        self.assertEqual([(x["nombre"], x["total_modulos"], x["total_items"]) for x in mias], [("Casa genérica de 2 plantas", 2, 2)])
        d = self.ok(self.beto.get(f"/proyectos/{r['id']}"))
        self.assertTrue(d["es_plantilla"])
        self.assertEqual((d["entidad"], d["ubicacion"]), (None, None))
        items = [i for m in d["modulos"] for i in m["items"]]
        self.assertEqual({i["origen"] for i in items}, {"plantilla"})
        self.assertTrue(all(i["apu"] for i in items))   # el análisis de precio viajó con cada ítem
        self.assertEqual(self.ok(self.beto.get("/proyectos")), [])   # no es un proyecto más

    def test_llevar_un_modulo_y_nombres_repetidos_no_chocan(self):
        proyecto, t = self.plantilla_de_ana()
        pub = self.publicar(self.ana, "plantilla", t["id"], titulo="Casa")
        mods = {m["nombre"]: m["id"] for m in self.ok(self.visita.get(f"/comunidad/publicaciones/{pub['id']}"))["contenido"]["modulos"]}
        r1 = self.ok(self.beto.post(f"/comunidad/publicaciones/{pub['id']}/llevar", json={"modulo_ids": [mods["ACABADOS"]]}))
        r2 = self.ok(self.beto.post(f"/comunidad/publicaciones/{pub['id']}/llevar", json={"modulo_ids": [mods["ACABADOS"]]}))
        self.assertEqual((r1["agregados"], r1["nombre"], r2["nombre"]), (1, "Casa", "Casa (2)"))
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{pub['id']}/llevar", json={"destino": "existente", "biblioteca_id": 1}).status_code, 422)

    def test_un_proyecto_publicado_se_lleva_como_plantilla(self):
        proyecto, _t = self.plantilla_de_ana()
        pub = self.publicar(self.ana, "proyecto", proyecto["id"], titulo="Casa de Juan")
        r = self.ok(self.carla.post(f"/comunidad/publicaciones/{pub['id']}/llevar", json={}))
        self.assertEqual(r["tipo"], "plantilla")
        d = self.ok(self.carla.get(f"/proyectos/{r['id']}"))
        self.assertEqual((d["es_plantilla"], d["entidad"]), (True, None))   # el nombre del cliente de Ana no viaja


class TestCalificar(Base_):
    def test_una_calificacion_por_persona_reemplaza_y_se_promedia(self):
        p, *_ = self.pub_publica()
        u = f"/comunidad/publicaciones/{p['id']}/calificacion"
        self.ok(self.beto.put(u, json={"estrellas": 5}))
        self.ok(self.beto.put(u, json={"estrellas": 3}))     # reemplaza, no suma
        self.ok(self.carla.put(u, json={"estrellas": 4}))
        d = self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual((d["calificacion"], d["mi_calificacion"]), ({"promedio": 3.5, "total": 2}, 3))
        self.assertEqual(d["distribucion"], {"1": 0, "2": 0, "3": 1, "4": 1, "5": 0})
        self.assertIsNone(self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))["mi_calificacion"])
        self.ok(self.beto.delete(u))
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))["calificacion"]["total"], 1)

    def test_no_se_califica_la_propia_ni_fuera_de_rango_ni_lo_que_no_se_ve(self):
        p, *_ = self.pub_publica()
        u = f"/comunidad/publicaciones/{p['id']}/calificacion"
        self.assertEqual(self.ana.put(u, json={"estrellas": 5}).status_code, 403)
        for malo in (0, 6, -1, "cinco"):
            self.assertEqual(self.beto.put(u, json={"estrellas": malo}).status_code, 422)
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"visibilidad": "privada"}))
        r = self.beto.put(u, json={"estrellas": 5})
        self.assertEqual(r.status_code, 404, r.text)

    def test_ordenar_por_mejor_calificadas_no_deja_que_un_solo_voto_gane(self):
        a = self.pub_publica(titulo="Una sola estrella perfecta")[0]
        bid = self.ok(self.ana.post("/bibliotecas", json={"nombre": "Otra"}))["id"]
        b = self.publicar(self.ana, "biblioteca", bid, titulo="Muy querida")
        self.ok(self.beto.put(f"/comunidad/publicaciones/{a['id']}/calificacion", json={"estrellas": 5}))
        for c, e in ((self.beto, 5), (self.carla, 4)):
            self.ok(c.put(f"/comunidad/publicaciones/{b['id']}/calificacion", json={"estrellas": e}))
        self.assertEqual([x["titulo"] for x in self.catalogo(self.visita, orden="mejor_calificadas")], ["Muy querida", "Una sola estrella perfecta"])


class TestComentarios(Base_):
    def test_comentar_y_borrar_segun_quien_sea(self):
        p, *_ = self.pub_publica()
        u = f"/comunidad/publicaciones/{p['id']}/comentarios"
        d = self.ok(self.beto.post(u, json={"texto": "  Muy útil <b>gracias</b>  "}))
        self.assertEqual([(c["texto"], c["autor"]["nombre"], c["puede_borrar"]) for c in d["comentarios"]], [("Muy útil <b>gracias</b>", "Beto", True)])   # texto plano, tal cual
        cid = d["comentarios"][0]["id"]
        self.ok(self.carla.post(u, json={"texto": "Estoy de acuerdo"}))
        vista = self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual((len(vista["comentarios"]), any(c["puede_borrar"] for c in vista["comentarios"]), vista["puede_comentar"]), (2, False, False))
        self.assertEqual(self.carla.delete(f"/comunidad/comentarios/{cid}").status_code, 403)   # no es suyo
        self.ok(self.beto.delete(f"/comunidad/comentarios/{cid}"))                               # el suyo sí
        cid2 = self.ok(self.ana.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"][0]["id"]
        self.ok(self.ana.delete(f"/comunidad/comentarios/{cid2}"))                               # la autora borra los de su publicación
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"], [])

    def test_comentarios_vacios_o_enormes_se_rechazan(self):
        p, *_ = self.pub_publica()
        u = f"/comunidad/publicaciones/{p['id']}/comentarios"
        self.assertEqual(self.beto.post(u, json={"texto": "   "}).status_code, 422)
        self.assertEqual(self.beto.post(u, json={"texto": "x" * 1001}).status_code, 422)

    def test_la_autora_puede_deshabilitar_los_comentarios_y_los_ya_escritos_se_conservan(self):
        p, *_ = self.pub_publica()
        u = f"/comunidad/publicaciones/{p['id']}/comentarios"
        self.ok(self.beto.post(u, json={"texto": "Primero"}))
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"comentarios_habilitados": False}))
        d = self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual((d["comentarios"], d["puede_comentar"], d["comentarios_habilitados"]), ([], False, False))   # ni se muestran ni se puede escribir
        self.assertEqual(self.beto.post(u, json={"texto": "Otro"}).status_code, 403)
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"comentarios_habilitados": True}))
        self.assertEqual([c["texto"] for c in self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"]], ["Primero"])

    def test_se_puede_publicar_con_los_comentarios_deshabilitados(self):
        p, *_ = self.pub_publica(comentarios_habilitados=False)
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "hola"}).status_code, 403)
        self.assertFalse(self.catalogo(self.visita)[0]["comentarios_habilitados"])


class TestModeracionYBaja(Base_):
    def test_el_administrador_retira_y_restaura(self):
        p, *_ = self.pub_publica()
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/retirar", json={"motivo": "x"}).status_code, 403)
        self.ok(self.admin.post(f"/comunidad/publicaciones/{p['id']}/retirar", json={"motivo": "Sin autorización de la fuente"}))
        self.assertEqual(self.catalogo(self.visita), [])
        self.assertEqual(self.visita.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)
        self.assertEqual(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}).status_code, 404)
        d = self.ok(self.ana.get(f"/comunidad/publicaciones/{p['id']}"))   # la autora ve que fue retirada y por qué
        self.assertEqual((d["estado"], d["motivo_retiro"]), ("retirada", "Sin autorización de la fuente"))
        self.ok(self.admin.post(f"/comunidad/publicaciones/{p['id']}/restaurar"))
        self.assertEqual(len(self.catalogo(self.visita)), 1)

    def test_despublicar_borra_la_ficha_pero_no_lo_ya_llevado_ni_el_original(self):
        p, bid, *_ = self.pub_publica()
        r = self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/llevar", json={}))
        self.ok(self.beto.put(f"/comunidad/publicaciones/{p['id']}/calificacion", json={"estrellas": 4}))
        self.ok(self.ana.delete(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual(self.catalogo(self.visita), [])
        self.assertEqual(len(self.biblioteca_de(self.beto, r["id"])), 3)
        self.assertEqual(len(self.biblioteca_de(self.ana, bid)), 3)
        with self.S() as db:
            for tabla in ("calificacion", "publicacion_llevada", "comentario", "publicacion_acceso"):
                self.assertEqual(db.scalar(text(f"SELECT COUNT(*) FROM {tabla}")), 0, tabla)
        self.publicar(self.ana, "biblioteca", bid)   # y se puede volver a publicar

    def test_perfil_de_una_persona_inexistente_o_suspendida(self):
        self.assertEqual(self.visita.get("/comunidad/usuarios/9999").status_code, 404)


# ================================================================================ perfil, precios y reportes
def _imagen(formato="PNG", ancho=400, alto=200, modo="RGBA"):
    import io

    from PIL import Image
    b = io.BytesIO()
    Image.new(modo, (ancho, alto), (200, 30, 30, 128) if modo == "RGBA" else (200, 30, 30)).save(b, formato)
    return b.getvalue()


def _foto(cliente, datos, nombre="foto.png", tipo="image/png"):
    return cliente.put("/comunidad/perfil/foto", files={"archivo": (nombre, datos, tipo)})


class TestPerfilComunidad(Base_):
    def test_el_alias_reemplaza_al_nombre_en_todo_lo_publico_y_no_se_filtra_el_nombre_real(self):
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Maestra Ana", "bio": "Obras en altura", "ciudad": "La Paz"}))
        p, *_ = self.pub_publica()
        c = self.catalogo(self.visita)[0]
        self.assertEqual((c["autor"]["nombre"], c["autor"]["ciudad"]), ("Maestra Ana", "La Paz"))
        self.ok(self.beto.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "ok"}))
        self.ok(self.ana.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "gracias"}))
        d = self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))
        self.assertEqual(sorted(x["autor"]["nombre"] for x in d["comentarios"]), ["Beto", "Maestra Ana"])
        pf = self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))
        self.assertEqual((pf["nombre"], pf["bio"], pf["ciudad"]), ("Maestra Ana", "Obras en altura", "La Paz"))
        self.assertNotIn("ana@ejemplo.bo", str(pf))
        # se busca por el alias; el nombre real de quien puso alias no sirve para encontrarla
        self.assertEqual(len(self.catalogo(self.visita, q="maestra")), 1)
        self.assertEqual(len(self.catalogo(self.visita, q="Ana")), 1)   # «Ana» está dentro del alias: la encuentra
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Constructora Sur"}))
        self.assertEqual(self.catalogo(self.visita, q="Ana"), [])   # ya no hay forma de llegar a su nombre real

    def test_quitar_el_alias_vuelve_al_nombre(self):
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Maestra Ana"}))
        r = self.ok(self.ana.put("/comunidad/perfil", json={"alias": ""}))
        self.assertEqual((r["alias"], r["nombre_publico"], r["nombre_real"]), (None, "Ana", "Ana"))

    def test_el_alias_es_unico_aunque_cambien_tildes_mayusculas_o_separadores(self):
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Ana_García"}))
        for repetido in ("ana garcia", "ANA.GARCÍA", "Ana-Garcia"):
            self.assertEqual(self.beto.put("/comunidad/perfil", json={"alias": repetido}).status_code, 409, repetido)
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "ana garcia"}))   # ella sí puede reescribir el suyo

    def test_alias_invalido_o_reservado(self):
        for malo in ("ab", "<script>", "x" * 31, "  _  ", "-ana", "ana!"):
            self.assertEqual(self.beto.put("/comunidad/perfil", json={"alias": malo}).status_code, 422, malo)
        for suplanta in ("RinoCost", "Soporte RinoCost", "admin_luis", "Equipo", "S.T.A.F.F"):
            self.assertEqual(self.beto.put("/comunidad/perfil", json={"alias": suplanta}).status_code, 409, suplanta)
        self.ok(self.beto.put("/comunidad/perfil", json={"alias": "Equipo Rojas Construcciones"}))   # un nombre normal que contiene «equipo» sí vale
        self.ok(self.admin.put("/comunidad/perfil", json={"alias": "RinoCost"}))   # el equipo sí puede usarlos

    def test_los_cambios_parciales_no_borran_lo_que_no_se_envio(self):
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Maestra Ana", "ciudad": "Sucre"}))
        r = self.ok(self.ana.put("/comunidad/perfil", json={"bio": "Hola"}))
        self.assertEqual((r["alias"], r["ciudad"], r["bio"]), ("Maestra Ana", "Sucre", "Hola"))
        self.assertEqual(self.ana.put("/comunidad/perfil", json={"bio": "x" * 301}).status_code, 422)

    def test_sin_sesion_no_se_toca_el_perfil(self):
        self.assertEqual(self.visita.put("/comunidad/perfil", json={"alias": "Intruso"}).status_code, 401)
        self.assertEqual(self.visita.get("/comunidad/perfil").status_code, 401)
        self.assertEqual(_foto(self.visita, _imagen()).status_code, 401)


class TestFotoDePerfil(Base_):
    def test_subir_la_foto_la_reduce_a_un_cuadrado_webp_publico(self):
        import io

        from PIL import Image
        r = self.ok(_foto(self.ana, _imagen(ancho=900, alto=300)))
        self.assertTrue(r["foto"].startswith(f"/comunidad/usuarios/{self.id['Ana']}/foto?v="))
        g = self.visita.get(r["foto"])   # pública: una visita la ve
        self.assertEqual((g.status_code, g.headers["content-type"], g.headers["x-content-type-options"]), (200, "image/webp", "nosniff"))
        img = Image.open(io.BytesIO(g.content))
        self.assertEqual((img.format, img.size), ("WEBP", (256, 256)))
        self.assertLess(len(g.content), 40_000)
        # y aparece en las tarjetas y en el perfil
        self.pub_publica()
        self.assertEqual(self.catalogo(self.visita)[0]["autor"]["foto"], r["foto"])
        self.assertEqual(self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))["foto"], r["foto"])

    def test_cada_cambio_de_foto_cambia_la_version_para_que_no_se_vea_la_vieja(self):
        v1 = self.ok(_foto(self.ana, _imagen()))["foto"]
        v2 = self.ok(_foto(self.ana, _imagen("JPEG", modo="RGB")))["foto"]
        self.assertNotEqual(v1, v2)

    def test_formatos_no_permitidos_archivos_falsos_y_demasiado_grandes(self):
        self.assertEqual(_foto(self.ana, _imagen("GIF", modo="RGB"), "a.gif", "image/gif").status_code, 422)
        self.assertEqual(_foto(self.ana, b"<svg onload=alert(1)></svg>", "a.svg", "image/svg+xml").status_code, 422)
        self.assertEqual(_foto(self.ana, b"esto no es una imagen", "a.png").status_code, 422)
        self.assertEqual(_foto(self.ana, b"").status_code, 422)
        self.assertEqual(_foto(self.ana, b"x" * (3 * 1024 * 1024 + 10)).status_code, 413)
        self.assertEqual(self.ok(self.ana.get("/comunidad/perfil"))["foto"], None)   # nada de eso dejó una foto a medias

    def test_quitar_la_foto(self):
        url = self.ok(_foto(self.ana, _imagen()))["foto"]
        self.assertIsNone(self.ok(self.ana.delete("/comunidad/perfil/foto"))["foto"])
        self.assertEqual(self.visita.get(url).status_code, 404)

    def test_persona_sin_foto_o_inexistente_o_suspendida_da_404(self):
        self.assertEqual(self.visita.get(f"/comunidad/usuarios/{self.id['Beto']}/foto").status_code, 404)
        self.assertEqual(self.visita.get("/comunidad/usuarios/99999/foto").status_code, 404)
        url = self.ok(_foto(self.beto, _imagen()))["foto"]
        self.ok(self.admin.patch(f"/admin/usuarios/{self.id['Beto']}", json={"activo": False, "motivo": "prueba"}))
        self.assertEqual(self.visita.get(url).status_code, 404)

    def test_cada_quien_solo_cambia_su_propia_foto(self):
        self.ok(_foto(self.ana, _imagen()))
        self.assertIsNone(self.ok(self.beto.get("/comunidad/perfil"))["foto"])


class TestPreciosDeLaPublicacion(Base_):
    def test_ciudad_moneda_y_fecha_se_publican_y_se_ven_sin_cuenta(self):
        p, *_ = self.pub_publica(precios_ciudad="Cochabamba", precios_moneda="bob", precios_fecha="2026-11-20")
        self.assertEqual(p["precios"], {"ciudad": "Cochabamba", "moneda": "BOB", "fecha": "2026-11-20"})
        self.assertEqual(self.catalogo(self.visita)[0]["precios"]["ciudad"], "Cochabamba")

    def test_sin_datos_la_fecha_es_hoy_y_la_ciudad_sale_del_perfil_o_de_la_region(self):
        from datetime import date

        from app.db.models import Biblioteca, Region
        self.ok(self.ana.put("/comunidad/perfil", json={"ciudad": "Tarija"}))
        p, bid, *_ = self.pub_publica()
        self.assertEqual((p["precios"]["ciudad"], p["precios"]["fecha"]), ("Tarija", date.today().isoformat()))
        with self.S() as db:
            r = Region(nombre="Santa Cruz", tipo="ciudad")
            db.add(r)
            db.flush()
            bid2 = self.ok(self.beto.post("/bibliotecas", json={"nombre": "B"}))["id"]
            db.get(Biblioteca, bid2).region_id = r.id
            db.commit()
        p2 = self.publicar(self.beto, "biblioteca", bid2)
        self.assertEqual(p2["precios"]["ciudad"], "Santa Cruz")   # la región gana sobre el perfil

    def test_moneda_y_fecha_invalidas(self):
        bid, *_ = self.biblioteca_de_ana()
        for extra in ({"precios_moneda": "BOLIVIANOS"}, {"precios_moneda": "B0B"}, {"precios_fecha": "2099-01-01"}, {"precios_fecha": "ayer"}):
            r = self.ana.post("/comunidad/publicaciones", json={"tipo": "biblioteca", "objeto_id": bid, "titulo": "x", **extra})
            self.assertEqual(r.status_code, 422, extra)

    def test_editar_y_marcar_los_precios_como_actualizados(self):
        p, *_ = self.pub_publica(precios_ciudad="Oruro", precios_fecha="2026-01-05")
        d = self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"precios_fecha": "2026-12-01", "precios_moneda": "usd"}))
        self.assertEqual(d["precios"], {"ciudad": "Oruro", "moneda": "USD", "fecha": "2026-12-01"})   # lo que no se envió se conserva
        d = self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"precios_ciudad": ""}))
        self.assertIsNone(d["precios"]["ciudad"])
        self.assertEqual(self.beto.patch(f"/comunidad/publicaciones/{p['id']}", json={"precios_ciudad": "Hackeada"}).status_code, 404)

    def test_filtrar_por_ciudad_y_la_lista_de_ciudades_de_la_portada(self):
        self.pub_publica(titulo="Una", precios_ciudad="La Paz")
        bid2 = self.ok(self.beto.post("/bibliotecas", json={"nombre": "B"}))["id"]
        self.publicar(self.beto, "biblioteca", bid2, titulo="Dos", precios_ciudad="Sucre")
        self.assertEqual([x["titulo"] for x in self.catalogo(self.visita, ciudad="sucre")], ["Dos"])
        self.assertEqual([x["titulo"] for x in self.catalogo(self.visita, q="paz")], ["Una"])   # la ciudad también se encuentra al buscar
        self.assertEqual(sorted(self.ok(self.visita.get("/comunidad/resumen"))["ciudades"]), ["La Paz", "Sucre"])

    def test_una_publicacion_privada_no_suma_su_ciudad_al_resumen(self):
        self.pub_publica(precios_ciudad="Potosí", visibilidad="privada")
        self.assertEqual(self.ok(self.visita.get("/comunidad/resumen"))["ciudades"], [])


class TestReportes(Base_):
    def reporte(self, cliente, quien, motivo="spam", **kw):
        return cliente.post("/comunidad/reportes", json={"usuario_id": self.id[quien], "motivo": motivo, **kw})

    def test_una_persona_reporta_a_otra_y_solo_el_administrador_lo_ve(self):
        r = self.ok(self.reporte(self.beto, "Ana", "ofensivo", detalle="Me insultó en un comentario"))
        self.assertIn("no sabrá", r["mensaje"])
        self.assertEqual(self.ok(self.admin.get("/comunidad/reportes"))["pendientes"], 1)
        for c in (self.visita, self.ana, self.beto):   # ni la reportada, ni quien reportó, ni una visita
            self.assertIn(c.get("/comunidad/reportes").status_code, (401, 403))
        self.assertIn(self.ana.post(f"/comunidad/reportes/{r['id']}/resolver", json={"decision": "descartado"}).status_code, (401, 403))

    def test_el_administrador_ve_quien_reporto_a_quien_con_nombres_reales_y_cuantos_acumula(self):
        self.ok(self.ana.put("/comunidad/perfil", json={"alias": "Maestra Ana"}))
        self.ok(self.beto.post("/comunidad/reportes", json={"usuario_id": self.id["Ana"], "motivo": "spam"}))
        self.ok(self.carla.post("/comunidad/reportes", json={"usuario_id": self.id["Ana"], "motivo": "suplantacion"}))
        lista = self.ok(self.admin.get("/comunidad/reportes"))
        self.assertEqual(lista["total"], 2)
        primero = lista["reportes"][0]
        self.assertEqual((primero["reportante"]["nombre"], primero["reportante"]["correo"]), ("Beto", "beto@ejemplo.bo"))
        self.assertEqual((primero["reportado"]["nombre"], primero["reportado"]["alias"], primero["reportado"]["pendientes"]), ("Ana", "Maestra Ana", 2))
        self.assertEqual(primero["motivo_texto"], "Publicidad o spam")

    def test_validaciones(self):
        self.assertEqual(self.visita.post("/comunidad/reportes", json={"usuario_id": 1, "motivo": "spam"}).status_code, 401)
        self.assertEqual(self.reporte(self.ana, "Ana").status_code, 422)                       # a sí misma
        self.assertEqual(self.reporte(self.ana, "Beto", "inventado").status_code, 422)         # motivo desconocido
        self.assertEqual(self.reporte(self.ana, "Beto", "otro").status_code, 422)              # «otro» exige contar qué pasó
        self.assertEqual(self.reporte(self.ana, "Beto", "otro", detalle="corto").status_code, 422)
        self.assertEqual(self.ana.post("/comunidad/reportes", json={"usuario_id": 99999, "motivo": "spam"}).status_code, 404)
        self.assertEqual(self.reporte(self.ana, "Beto", "spam", detalle="x" * 1001).status_code, 422)
        self.ok(self.reporte(self.ana, "Beto", "otro", detalle="Publica enlaces raros en sus descripciones"))

    def test_no_se_repite_un_reporte_pendiente_pero_si_se_puede_sobre_otra_cosa(self):
        self.ok(self.reporte(self.beto, "Ana"))
        self.assertEqual(self.reporte(self.beto, "Ana").status_code, 409)
        p, *_ = self.pub_publica()
        self.ok(self.reporte(self.beto, "Ana", publicacion_id=p["id"]))          # otra cosa: la publicación
        self.assertEqual(self.reporte(self.beto, "Ana", publicacion_id=p["id"]).status_code, 409)

    def test_reportar_una_publicacion_o_un_comentario_exige_poder_verlos_y_que_sean_de_esa_persona(self):
        p, *_ = self.pub_publica()
        self.assertEqual(self.reporte(self.beto, "Carla", publicacion_id=p["id"]).status_code, 404)   # no es de Carla
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"visibilidad": "privada"}))
        self.assertEqual(self.reporte(self.beto, "Ana", publicacion_id=p["id"]).status_code, 404)     # Beto ya no la ve: no se revela
        self.ok(self.ana.patch(f"/comunidad/publicaciones/{p['id']}", json={"visibilidad": "publica"}))
        c = self.ok(self.carla.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "Compren en mi tienda"}))["comentarios"][0]
        self.assertEqual(self.reporte(self.beto, "Ana", comentario_id=c["id"]).status_code, 404)      # el comentario es de Carla, no de Ana
        self.ok(self.reporte(self.beto, "Carla", comentario_id=c["id"]))
        self.assertEqual(self.reporte(self.beto, "Carla", comentario_id=99999).status_code, 404)

    def test_queda_copia_de_la_prueba_aunque_borren_el_comentario(self):
        p, *_ = self.pub_publica()
        d = self.ok(self.carla.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "Compren en mi tienda"}))
        self.ok(self.reporte(self.beto, "Carla", comentario_id=d["comentarios"][0]["id"]))
        self.ok(self.carla.delete(f"/comunidad/comentarios/{d['comentarios'][0]['id']}"))
        r = self.ok(self.admin.get("/comunidad/reportes"))["reportes"][0]
        self.assertEqual(r["evidencia"], "Comentario: «Compren en mi tienda»")

    def test_las_pistas_del_comentario_dicen_quien_puede_reportar(self):
        p, *_ = self.pub_publica()
        self.ok(self.carla.post(f"/comunidad/publicaciones/{p['id']}/comentarios", json={"texto": "hola"}))
        self.assertTrue(self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"][0]["puede_reportar"])
        self.assertFalse(self.ok(self.carla.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"][0]["puede_reportar"])
        self.assertFalse(self.ok(self.visita.get(f"/comunidad/publicaciones/{p['id']}"))["comentarios"][0]["puede_reportar"])
        self.assertFalse(self.ok(self.ana.get(f"/comunidad/publicaciones/{p['id']}"))["puede_reportar"])      # la autora no se reporta a sí misma
        self.assertTrue(self.ok(self.beto.get(f"/comunidad/publicaciones/{p['id']}"))["puede_reportar"])
        self.assertFalse(self.ok(self.visita.get(f"/comunidad/usuarios/{self.id['Ana']}"))["puede_reportar"])
        self.assertTrue(self.ok(self.beto.get(f"/comunidad/usuarios/{self.id['Ana']}"))["puede_reportar"])

    def test_limite_de_reportes_por_dia(self):
        from app.db.models import Reporte
        with self.S() as db:
            for _ in range(10):
                db.add(Reporte(reportante_id=self.id["Ana"], reportado_id=self.id["Beto"], motivo="spam"))
            db.commit()
        self.assertEqual(self.reporte(self.ana, "Carla").status_code, 429)
        self.ok(self.reporte(self.beto, "Carla"))   # el límite es por persona

    def test_atender_con_acciones_retira_la_publicacion_y_suspende_la_cuenta(self):
        p, *_ = self.pub_publica()
        r = self.ok(self.reporte(self.beto, "Ana", "datos_falsos", publicacion_id=p["id"]))
        self.ok(self.admin.post(f"/comunidad/reportes/{r['id']}/resolver", json={"decision": "atendido", "nota": "Precios inventados", "retirar_publicacion": True, "suspender_cuenta": True}))
        self.assertEqual(self.visita.get(f"/comunidad/publicaciones/{p['id']}").status_code, 404)   # ya no se ve
        self.assertIn(self.ana.get("/auth/yo").status_code, (401, 403))                              # sesiones cerradas
        self.assertNotEqual(self.ana.post("/auth/login", json={"correo": "ana@ejemplo.bo", "clave": CLAVE}).status_code, 200)
        hecho = self.ok(self.admin.get("/comunidad/reportes", params={"estado": "atendido"}))["reportes"][0]
        self.assertEqual((hecho["nota_admin"], hecho["resuelto_por"]), ("Precios inventados", "Admin"))
        self.assertEqual(self.ok(self.admin.get("/comunidad/reportes"))["pendientes"], 0)

    def test_descartar_no_lleva_acciones_y_no_se_resuelve_dos_veces(self):
        p, *_ = self.pub_publica()
        r = self.ok(self.reporte(self.beto, "Ana", publicacion_id=p["id"]))
        url = f"/comunidad/reportes/{r['id']}/resolver"
        self.assertEqual(self.admin.post(url, json={"decision": "descartado", "retirar_publicacion": True}).status_code, 422)
        self.assertEqual(self.admin.post(url, json={"decision": "quizás"}).status_code, 422)
        self.ok(self.admin.post(url, json={"decision": "descartado", "nota": "No hay nada"}))
        self.assertEqual(self.admin.post(url, json={"decision": "atendido"}).status_code, 409)
        self.assertEqual(self.visita.get(f"/comunidad/publicaciones/{p['id']}").status_code, 200)   # no se tocó
        self.assertEqual(self.admin.post("/comunidad/reportes/99999/resolver", json={"decision": "descartado"}).status_code, 404)

    def test_no_se_suspende_a_un_administrador_ni_se_retira_lo_que_no_hay(self):
        r = self.ok(self.beto.post("/comunidad/reportes", json={"usuario_id": 1, "motivo": "spam"}))   # el id 1 es el administrador
        url = f"/comunidad/reportes/{r['id']}/resolver"
        self.assertEqual(self.admin.post(url, json={"decision": "atendido", "suspender_cuenta": True}).status_code, 422)
        self.assertEqual(self.admin.post(url, json={"decision": "atendido", "retirar_publicacion": True}).status_code, 422)   # el reporte no tiene publicación
        self.ok(self.admin.post(url, json={"decision": "atendido", "nota": "Ya hablamos"}))

    def test_el_perfil_publico_de_quien_reporta_no_cambia_nada_para_la_reportada(self):
        self.ok(self.reporte(self.beto, "Ana"))
        self.assertEqual(self.ok(self.ana.get("/comunidad/mias")), [])
        self.assertNotIn("reporte", str(self.ok(self.ana.get(f"/comunidad/usuarios/{self.id['Ana']}"))).lower())
