"""Aislamiento entre cuentas: lo de una persona no existe para otra.

Ana crea datos reales por la API; Beto (otra cuenta, con sesión propia) intenta verlos, cambiarlos, borrarlos y enlazarlos con los suyos.
Se usan sesiones y cookies reales (aquí NO se usa usuario_de_prueba) sobre una base SQLite en memoria.
"""
import importlib.util
import re
import os
import unittest
os.environ.setdefault("REGISTRO_SIN_VERIFICAR", "1")  # estas pruebas crean cuentas por el registro antiguo (sin código al correo)

HAY_DEPS = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "pydantic", "fastapi", "httpx"))
if HAY_DEPS:
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.auth import adoptar, servicio
    from app.db import alcance
    from app.db.base import Base
    from app.db.models import Apu, Biblioteca, Equivalencia, Item, Modulo, Proyecto, Unidad
    from app.db.session import get_db
    from app.main import app
    from app.services import unidades

CLAVE = "clave-segura-123"
SECRETO = "SECRETO-DE-ANA"  # aparece en todo lo que crea Ana: si se filtra a Beto, se encuentra con una búsqueda de texto


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class Base_(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides.clear()  # otras pruebas pueden dejar un usuario de prueba «pegado»; aquí se entra de verdad por /auth
        self.eng = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.eng)
        self.Sesion = sessionmaker(bind=self.eng, expire_on_commit=False, autoflush=False)
        with self.Sesion() as db:
            unidades.sembrar(db)

        def get_db_():
            db = self.Sesion()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = get_db_
        self.ana, self.beto = TestClient(app), TestClient(app)
        for c, correo, nombre in ((self.ana, "ana@ejemplo.bo", "Ana"), (self.beto, "beto@ejemplo.bo", "Beto")):
            r = c.post("/auth/registro", json={"correo": correo, "nombre": nombre, "clave": CLAVE})
            self.assertEqual(r.status_code, 201, r.text)

    def tearDown(self):
        app.dependency_overrides.clear()

    def ok(self, r, codigo=(200, 201)):
        self.assertIn(r.status_code, codigo, f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    def uid(self, correo: str) -> int:
        with self.Sesion() as db:
            return db.scalar(text("SELECT id FROM usuario WHERE correo = :c"), {"c": correo})

    def datos_de_ana(self) -> dict:
        """Ana arma un proyecto con módulo, ítem y APU, una biblioteca con recurso y APU, y datos de empresa, unidad y plantilla."""
        a, d = self.ana, {}
        p = self.ok(a.post("/proyectos", json={"nombre": f"Proyecto {SECRETO}", "entidad": SECRETO}))
        d["proyecto"] = p["id"]
        self.ok(a.post(f"/proyectos/{p['id']}/modulos", json={"nombre": f"Módulo {SECRETO}"}))
        mod = self.ok(a.get(f"/proyectos/{p['id']}"))["modulos"][0]
        d["modulo"] = mod["id"]
        self.ok(a.post(f"/proyectos/modulos/{mod['id']}/items", json={"descripcion": f"Ítem {SECRETO}", "unidad": "m2", "cantidad": "10"}))
        proy = self.ok(a.get(f"/proyectos/{p['id']}"))
        d["item"] = proy["modulos"][0]["items"][0]["id"]
        b = self.ok(a.post("/bibliotecas", json={"nombre": f"Biblioteca {SECRETO}"}))
        d["biblioteca"] = b["id"]
        r = self.ok(a.post(f"/bibliotecas/{b['id']}/recursos", json={"tipo": "material", "nombre": f"Cemento {SECRETO}", "unidad": "Kg", "precio_referencia": "1.5"}))
        d["recurso"] = r["id"]
        apu = self.ok(a.post(f"/bibliotecas/{b['id']}/apus", json={"nombre": f"APU {SECRETO}", "unidad": "m2"}))
        d["apu"] = apu["id"]
        self.ok(a.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": r["id"], "cantidad": "2"}))
        self.ok(a.put("/configuracion/empresa", json={"nombre": f"Empresa {SECRETO}", "nit": "123"}))
        self.ok(a.post("/unidades", json={"tipo": "material", "simbolo": "UnidadAna", "nombre": SECRETO}))
        t = self.ok(a.post("/plantillas", json={"nombre": f"Plantilla {SECRETO}"}))
        d["plantilla"] = t["id"]
        return d


class TestLectura(Base_):
    def test_beto_no_ve_nada_de_ana_en_los_listados(self):
        self.datos_de_ana()
        for ruta in ("/proyectos", "/bibliotecas", "/plantillas", "/equivalencias-recursos", "/confirmaciones", "/disenos", "/unidades",
                     "/modelos-costos", "/configuracion/empresa"):
            self.assertNotIn(SECRETO, self.beto.get(ruta).text, f"{ruta} filtra datos de Ana")
        self.assertEqual(self.beto.get("/proyectos").json(), [])
        self.assertEqual(self.beto.get("/bibliotecas").json(), [])
        self.assertEqual(self.beto.get("/plantillas").json(), [])

    def test_ana_sigue_viendo_lo_suyo(self):
        self.datos_de_ana()
        self.assertEqual(len(self.ana.get("/proyectos").json()), 1)
        self.assertEqual(len(self.ana.get("/bibliotecas").json()), 1)
        self.assertIn(SECRETO, self.ana.get("/configuracion/empresa").text)

    def test_acceso_directo_por_id_da_404(self):
        d = self.datos_de_ana()
        b = self.beto
        for ruta in (f"/proyectos/{d['proyecto']}", f"/proyectos/items/{d['item']}/hoja-b2", f"/proyectos/{d['proyecto']}/preguntas",
                     f"/bibliotecas/{d['biblioteca']}/apus", f"/bibliotecas/{d['biblioteca']}/recursos", f"/bibliotecas/apus/{d['apu']}",
                     f"/bibliotecas/apus/{d['apu']}/calculo", f"/bibliotecas/{d['biblioteca']}/exportar.xlsx",
                     f"/bibliotecas/recursos/{d['recurso']}/items", f"/proyectos/{d['proyecto']}/pdf/b1"):
            r = b.get(ruta)
            self.assertEqual(r.status_code, 404, f"{ruta} -> {r.status_code}")

    def test_alternar_usuarios_no_mezcla_resultados(self):
        """Si el filtro quedara guardado en memoria de una petición a otra, aquí se vería."""
        self.datos_de_ana()
        self.ok(self.beto.post("/proyectos", json={"nombre": "Proyecto de Beto"}))
        for _ in range(3):
            self.assertEqual([p["nombre"] for p in self.beto.get("/proyectos").json()], ["Proyecto de Beto"])
            self.assertEqual([p["nombre"] for p in self.ana.get("/proyectos").json()], [f"Proyecto {SECRETO}"])

    def test_barrido_de_todas_las_rutas_get_con_ids(self):
        """Beto no tiene datos: cualquier 200 de una ruta con ids de Ana sería una filtración. Tampoco puede haber errores 500."""
        self.datos_de_ana()
        spec = app.openapi()
        probadas = 0
        for ruta, ops in spec["paths"].items():
            if "get" not in ops or "{" not in ruta:
                continue
            nombres = re.findall(r"{(\w+)}", ruta)
            if not all(n.endswith("_id") or n == "formulario" for n in nombres):
                continue
            for i in range(1, 5):
                url = ruta
                for n in nombres:
                    url = url.replace("{" + n + "}", "b1" if n == "formulario" else str(i))
                r = self.beto.get(url)
                self.assertLess(r.status_code, 500, f"GET {url} -> {r.status_code}: {r.text[:200]}")
                if not ruta.startswith("/comunidad/"):   # la comunidad es pública a propósito: lo que se ve lo cubre test_comunidad.py
                    self.assertNotEqual(r.status_code, 200, f"GET {url} entregó datos a otra cuenta")
                self.assertNotIn(SECRETO, r.text, f"GET {url} filtra datos de Ana")
            probadas += 1
        self.assertGreater(probadas, 15)


class TestLoPropioSigueFuncionando(Base_):
    """El filtro no debe romper lo legítimo: exportaciones, cálculos y PDF de los datos de la propia cuenta."""

    def test_ana_usa_sus_datos_en_todas_las_rutas_de_lectura(self):
        d = self.datos_de_ana()
        a = self.ana
        for ruta in (f"/proyectos/{d['proyecto']}", f"/proyectos/{d['proyecto']}/preguntas", f"/proyectos/items/{d['item']}/hoja-b2",
                     f"/bibliotecas/{d['biblioteca']}/apus", f"/bibliotecas/{d['biblioteca']}/recursos", f"/bibliotecas/apus/{d['apu']}",
                     f"/bibliotecas/apus/{d['apu']}/calculo", f"/bibliotecas/{d['biblioteca']}/exportar.xlsx",
                     f"/bibliotecas/recursos/{d['recurso']}/items", f"/bibliotecas/{d['biblioteca']}/buscar?q=cemento",
                     f"/proyectos/{d['proyecto']}/pdf/b1", f"/proyectos/items/{d['item']}/buscar-apus?q=apu"):
            r = a.get(ruta)
            self.assertEqual(r.status_code, 200, f"{ruta} -> {r.status_code}: {r.text[:200]}")

    def test_ana_vincula_y_exporta_lo_suyo(self):
        d = self.datos_de_ana()
        r = self.ana.post(f"/proyectos/items/{d['item']}/vincular", json={"apu_id": d["apu"], "modo": "biblioteca"})
        self.assertEqual(r.status_code, 200, r.text)
        for ruta, cuerpo in ((f"/proyectos/{d['proyecto']}/exportar", {}), (f"/proyectos/{d['proyecto']}/cronograma", {}),
                             (f"/proyectos/{d['proyecto']}/vincular-auto", {}), (f"/proyectos/{d['proyecto']}/duplicar", {})):
            r = self.ana.post(ruta, json=cuerpo)
            self.assertLess(r.status_code, 500, f"{ruta} -> {r.status_code}: {r.text[:300]}")
            self.assertIn(r.status_code, (200, 201, 422), f"{ruta} -> {r.status_code}: {r.text[:300]}")

    def test_ana_sube_su_logo_y_solo_ella_lo_ve(self):
        import io

        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (120, 60), (200, 30, 30)).save(buf, "PNG")
        png = buf.getvalue()
        self.ok(self.ana.put("/configuracion/empresa/logo", files={"archivo": ("logo.png", png, "image/png")}), (200, 201, 204))
        self.assertEqual(self.ana.get("/configuracion/empresa/logo").status_code, 200)
        self.assertEqual(self.beto.get("/configuracion/empresa/logo").status_code, 404)


class TestEscritura(Base_):
    def snapshot(self, cliente) -> str:
        return "|".join(cliente.get(r).text for r in ("/proyectos", "/bibliotecas", "/plantillas", "/configuracion/empresa"))

    def test_beto_no_puede_cambiar_ni_borrar_lo_de_ana(self):
        d = self.datos_de_ana()
        antes = self.snapshot(self.ana)
        b = self.beto
        intentos = [
            b.patch(f"/proyectos/{d['proyecto']}", json={"nombre": "Hackeado"}),
            b.post(f"/proyectos/{d['proyecto']}/modulos", json={"nombre": "Intruso"}),
            b.post(f"/proyectos/{d['proyecto']}/duplicar", json={}),
            b.post(f"/proyectos/modulos/{d['modulo']}/items", json={"descripcion": "Intruso", "unidad": "m2"}),
            b.patch(f"/proyectos/items/{d['item']}", json={"descripcion": "Hackeado"}),
            b.delete(f"/proyectos/items/{d['item']}"),
            b.delete(f"/proyectos/modulos/{d['modulo']}"),
            b.delete(f"/proyectos/{d['proyecto']}"),
            b.patch(f"/bibliotecas/{d['biblioteca']}", json={"nombre": "Hackeada"}),
            b.post(f"/bibliotecas/{d['biblioteca']}/recursos", json={"tipo": "material", "nombre": "Intruso", "unidad": "Kg"}),
            b.post(f"/bibliotecas/{d['biblioteca']}/apus", json={"nombre": "Intruso", "unidad": "m2"}),
            b.post(f"/bibliotecas/apus/{d['apu']}/lineas", json={"tipo": "material", "nombre": "Intruso", "unidad": "Kg", "cantidad": "1"}),
            b.delete(f"/bibliotecas/apus/{d['apu']}"),
            b.delete(f"/bibliotecas/recursos/{d['recurso']}"),
            b.delete(f"/bibliotecas/{d['biblioteca']}"),
            b.patch(f"/plantillas/{d['plantilla']}", json={"nombre": "Hackeada"}),
            b.delete(f"/plantillas/{d['plantilla']}"),
        ]
        for r in intentos:
            self.assertIn(r.status_code, (404, 422), f"{r.request.method} {r.request.url.path} -> {r.status_code}: {r.text[:200]}")
        self.assertEqual(self.snapshot(self.ana), antes, "los datos de Ana cambiaron")

    def test_no_se_puede_vincular_con_el_apu_de_otra_cuenta(self):
        d = self.datos_de_ana()
        self.ok(self.beto.post("/proyectos", json={"nombre": "De Beto"}))
        pid = self.beto.get("/proyectos").json()[0]["id"]
        self.ok(self.beto.post(f"/proyectos/{pid}/modulos", json={"nombre": "M"}))
        mid = self.beto.get(f"/proyectos/{pid}").json()["modulos"][0]["id"]
        self.ok(self.beto.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "Muro", "unidad": "m2"}))
        iid = self.beto.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]["id"]
        r = self.beto.post(f"/proyectos/items/{iid}/vincular", json={"apu_id": d["apu"], "modo": "biblioteca"})
        self.assertNotEqual(r.status_code, 200, r.text)
        self.assertLess(r.status_code, 500, r.text)
        self.assertNotIn(SECRETO, self.beto.get(f"/proyectos/{pid}").text)

    def test_no_se_puede_usar_el_recurso_de_otra_cuenta_en_una_linea(self):
        d = self.datos_de_ana()
        bib = self.ok(self.beto.post("/bibliotecas", json={"nombre": "De Beto"}))
        apu = self.ok(self.beto.post(f"/bibliotecas/{bib['id']}/apus", json={"nombre": "APU de Beto", "unidad": "m2"}))
        r = self.beto.post(f"/bibliotecas/apus/{apu['id']}/lineas", json={"recurso_id": d["recurso"], "cantidad": "1"})
        self.assertNotEqual(r.status_code, 200, r.text)
        self.assertLess(r.status_code, 500, r.text)
        self.assertNotIn(SECRETO, self.beto.get(f"/bibliotecas/apus/{apu['id']}").text)

    def test_no_se_pueden_copiar_apus_de_otra_cuenta(self):
        d = self.datos_de_ana()
        bib = self.ok(self.beto.post("/bibliotecas", json={"nombre": "De Beto"}))
        r = self.beto.post(f"/bibliotecas/{bib['id']}/apus/copiar", json={"apu_ids": [d["apu"]]})
        self.assertLess(r.status_code, 500, r.text)
        self.assertNotIn(SECRETO, self.beto.get(f"/bibliotecas/{bib['id']}/apus").text)
        self.assertNotIn(SECRETO, self.beto.get(f"/bibliotecas/{bib['id']}/apus-de-otras").text)


class TestAlcanceDirecto(Base_):
    """El control de la capa de datos, sin pasar por la API: aunque una ruta olvidara comprobar algo, esto lo frena."""

    def ids(self):
        with self.Sesion() as db:
            return servicio.crear_usuario(db, "x@ejemplo.bo", "X", CLAVE).id

    def test_una_fila_nueva_hereda_el_dueno_de_la_sesion(self):
        uid = self.ids()
        with self.Sesion() as db:
            alcance.fijar(db, uid)
            p = Proyecto(nombre="Mío")
            db.add(p)
            db.commit()
            self.assertEqual(p.usuario_id, uid)

    def test_no_se_puede_crear_a_nombre_de_otro(self):
        uid = self.ids()
        with self.Sesion() as db:
            alcance.fijar(db, uid)
            db.add(Proyecto(nombre="Ajeno", usuario_id=uid + 99))
            with self.assertRaises(alcance.ErrorAislamiento):
                db.commit()

    def test_no_se_puede_colgar_un_modulo_de_un_proyecto_ajeno(self):
        d = self.datos_de_ana()
        with self.Sesion() as db:
            alcance.fijar(db, self.ids())  # otra persona
            db.add(Modulo(proyecto_id=d["proyecto"], nombre="Intruso", orden=1))
            with self.assertRaises(alcance.ErrorAislamiento):
                db.commit()

    def test_no_se_puede_apuntar_un_item_a_un_apu_ajeno(self):
        d = self.datos_de_ana()
        pid = self.ok(self.beto.post("/proyectos", json={"nombre": "De Beto"}))["id"]
        self.ok(self.beto.post(f"/proyectos/{pid}/modulos", json={"nombre": "M"}))
        mid = self.beto.get(f"/proyectos/{pid}").json()["modulos"][0]["id"]
        self.ok(self.beto.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "Muro", "unidad": "m2"}))
        iid = self.beto.get(f"/proyectos/{pid}").json()["modulos"][0]["items"][0]["id"]
        with self.Sesion() as db:
            alcance.fijar(db, self.uid("beto@ejemplo.bo"))
            item = db.get(Item, iid)
            item.apu_id = d["apu"]  # el APU es de Ana
            with self.assertRaises(alcance.ErrorAislamiento):
                db.commit()

    def test_sin_dueno_en_la_sesion_no_se_filtra(self):
        """Las tareas de mantenimiento y el panel de administración usan sesiones sin dueño y ven todo."""
        self.datos_de_ana()
        with self.Sesion() as db:
            self.assertEqual(db.query(Proyecto).count(), 2)  # el proyecto y la plantilla de Ana
            alcance.fijar(db, self.uid("beto@ejemplo.bo"))
            self.assertEqual(db.query(Proyecto).count(), 0)

    def test_el_filtro_alcanza_las_consultas_con_joins_y_las_actualizaciones_masivas(self):
        d = self.datos_de_ana()
        from sqlalchemy import delete, select, update

        with self.Sesion() as db:
            alcance.fijar(db, self.ids())
            self.assertEqual(db.execute(select(Item.id).join(Modulo, Modulo.id == Item.modulo_id)).all(), [])
            db.execute(update(Item).values(descripcion="HACKEADO"))
            db.execute(delete(Apu))
            db.commit()
        with self.Sesion() as db:
            self.assertEqual(db.get(Item, d["item"]).descripcion, f"Ítem {SECRETO}")
            self.assertIsNotNone(db.get(Apu, d["apu"]))


class TestCuentasYDatosPorPersona(Base_):
    def test_unidades_predefinidas_son_de_todos_y_las_propias_no(self):
        self.datos_de_ana()
        ana = {u["simbolo"] for u in self.ana.get("/unidades").json()}
        beto = {u["simbolo"] for u in self.beto.get("/unidades").json()}
        self.assertIn("UnidadAna", ana)
        self.assertNotIn("UnidadAna", beto)
        self.assertIn("Kg", ana & beto)
        self.ok(self.beto.post("/unidades", json={"tipo": "material", "simbolo": "UnidadAna"}))  # Beto puede crear la misma sin choque

    def test_cada_cuenta_trae_sus_equivalencias_iniciales_y_son_independientes(self):
        ea = self.ana.get("/equivalencias-recursos").json()
        eb = self.beto.get("/equivalencias-recursos").json()
        self.assertEqual(len(ea), 1)
        self.assertEqual(len(eb), 1)
        self.assertNotEqual(ea[0]["id"], eb[0]["id"])
        self.ok(self.beto.delete(f"/equivalencias-recursos/{eb[0]['id']}"), (200, 204))
        self.assertEqual(len(self.ana.get("/equivalencias-recursos").json()), 1)
        self.assertEqual(self.beto.delete(f"/equivalencias-recursos/{ea[0]['id']}").status_code, 404)

    def test_la_empresa_es_una_por_persona(self):
        self.ok(self.ana.put("/configuracion/empresa", json={"nombre": "Empresa de Ana"}))
        self.ok(self.beto.put("/configuracion/empresa", json={"nombre": "Empresa de Beto"}))
        self.assertEqual(self.ana.get("/configuracion/empresa").json()["nombre"], "Empresa de Ana")
        self.assertEqual(self.beto.get("/configuracion/empresa").json()["nombre"], "Empresa de Beto")

    def test_mismo_nombre_de_perfil_o_diseno_en_dos_cuentas(self):
        modelo = self.ana.get("/modelos-costos").json()
        codigo = (modelo.get("predefinidos") or modelo.get("modelos") or [{}])[0].get("codigo") if isinstance(modelo, dict) else modelo[0].get("codigo")
        if not codigo:
            self.skipTest("No se pudo obtener un modelo predefinido para armar un perfil.")
        m = self.ok(self.ana.get(f"/modelos-costos/{codigo}"))
        cuerpo = {"nombre": "Mi perfil", "modelo": m.get("modelo", m)}
        self.ok(self.ana.post("/modelos-costos/perfiles", json=cuerpo))
        self.ok(self.beto.post("/modelos-costos/perfiles", json=cuerpo))  # mismo nombre: ya no choca entre cuentas
        self.assertEqual(self.ana.post("/modelos-costos/perfiles", json=cuerpo).status_code, 422)  # dentro de la misma cuenta, sí


class TestDatosDeAntes(Base_):
    def crear_huerfanos(self):
        with self.Sesion() as db:  # sesión sin dueño: así quedaron los datos de antes de las cuentas
            db.add_all([Proyecto(nombre="Antiguo"), Biblioteca(nombre="Antigua"),
                        Unidad(tipo="material", simbolo="Mía", clave="mia", predefinida=False, orden=1000)])
            db.commit()

    def test_los_datos_sin_dueno_no_los_ve_nadie_hasta_asignarlos(self):
        self.crear_huerfanos()
        self.assertEqual(self.ana.get("/proyectos").json(), [])
        self.assertEqual(self.beto.get("/bibliotecas").json(), [])
        self.assertNotIn("Mía", {u["simbolo"] for u in self.beto.get("/unidades").json()})

    def test_adoptar_los_asigna_a_una_cuenta_y_solo_a_esa(self):
        self.crear_huerfanos()
        with self.Sesion() as db:
            ana = self.uid("ana@ejemplo.bo")
            self.assertGreaterEqual(sum(adoptar.contar_huerfanos(db).values()), 3)
            hechas, omitidas = adoptar.adoptar(db, ana)
            self.assertEqual(omitidas, [])
            self.assertEqual(hechas["proyecto"], 1)
            self.assertNotIn("unidad_predefinida", hechas)
            self.assertEqual(adoptar.contar_huerfanos(db), {})  # nada queda sin dueño
            self.assertEqual(adoptar.adoptar(db, ana), ({}, []))  # repetirlo no hace nada
        self.assertEqual([p["nombre"] for p in self.ana.get("/proyectos").json()], ["Antiguo"])
        self.assertEqual(self.beto.get("/proyectos").json(), [])
        self.assertIn("Mía", {u["simbolo"] for u in self.ana.get("/unidades").json()})

    def test_las_unidades_predefinidas_no_se_adoptan(self):
        with self.Sesion() as db:
            ana = self.uid("ana@ejemplo.bo")
            adoptar.adoptar(db, ana)
            self.assertEqual(db.execute(text("SELECT COUNT(*) FROM unidad WHERE predefinida = 1 AND usuario_id IS NOT NULL")).scalar_one(), 0)


if __name__ == "__main__":
    unittest.main()
