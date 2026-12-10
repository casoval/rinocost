"""Modelos IFC: lector (unidades, cantidades, avisos) y API (subir, resumen, elementos, repetido, borrar).

Se construye un IFC pequeño en memoria con IfcOpenShell, en MILÍMETROS a propósito: así se comprueba la conversión a SI.
"""
import importlib.util
import os
import tempfile
import unittest

HAY = all(importlib.util.find_spec(m) for m in ("sqlalchemy", "fastapi", "httpx", "ifcopenshell"))
if HAY:
    import ifcopenshell
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.root
    import ifcopenshell.api.pset
    import ifcopenshell.api.spatial
    import ifcopenshell.api.unit
    import ifcopenshell.api.project
    import ifcopenshell.api.material
    import ifcopenshell.api.type
    from fastapi.testclient import TestClient

    from app.auth.pruebas import usuario_de_prueba
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.base import Base
    from app.db.session import get_db
    from app.importers.ifc_parser import IfcError, leer_ifc
    from app.main import app


def construir_ifc(ruta: str, mm: bool = True) -> dict:
    """Muro (con cantidades), losa (con cantidades), columna SIN cantidades y un hueco. Devuelve los GlobalId."""
    f = ifcopenshell.api.project.create_file(version="IFC4")
    proyecto = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="Casa de prueba")
    if mm:
        ifcopenshell.api.unit.assign_unit(
            f, length={"is_metric": True, "raw": "MILLIMETRE"}, area={"is_metric": True, "raw": "SQUARE_METRE"},
            volume={"is_metric": True, "raw": "CUBIC_METRE"},
        )
    else:
        ifcopenshell.api.unit.assign_unit(f)  # metros
    sitio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Sitio")
    edificio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name="Edificio")
    piso = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="Planta baja")
    ifcopenshell.api.aggregate.assign_object(f, products=[sitio], relating_object=proyecto)
    ifcopenshell.api.aggregate.assign_object(f, products=[edificio], relating_object=sitio)
    ifcopenshell.api.aggregate.assign_object(f, products=[piso], relating_object=edificio)

    ids = {}
    tipo_muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWallType", name="Muro ladrillo 12 cm")
    material = ifcopenshell.api.material.add_material(f, name="Ladrillo")
    for i in (1, 2):
        muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name=f"Muro {i}")
        ifcopenshell.api.spatial.assign_container(f, products=[muro], relating_structure=piso)
        ifcopenshell.api.type.assign_type(f, related_objects=[muro], relating_type=tipo_muro)
        ifcopenshell.api.material.assign_material(f, products=[muro], material=material)
        qto = ifcopenshell.api.pset.add_qto(f, product=muro, name="Qto_WallBaseQuantities")
        # En mm de longitud: 4000 mm = 4 m. El área y el volumen se declararon en m² y m³.
        ifcopenshell.api.pset.edit_qto(f, qto=qto, properties={"Length": 4000.0, "NetSideArea": 10.0 * i, "NetVolume": 1.2 * i})
        ids[f"muro{i}"] = muro.GlobalId
    losa = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSlab", name="Losa 1")
    ifcopenshell.api.spatial.assign_container(f, products=[losa], relating_structure=piso)
    qto = ifcopenshell.api.pset.add_qto(f, product=losa, name="Qto_SlabBaseQuantities")
    ifcopenshell.api.pset.edit_qto(f, qto=qto, properties={"NetArea": 25.5, "NetVolume": 3.825})
    ids["losa"] = losa.GlobalId
    columna = ifcopenshell.api.root.create_entity(f, ifc_class="IfcColumn", name="Columna 1")
    ifcopenshell.api.spatial.assign_container(f, products=[columna], relating_structure=piso)
    ids["columna"] = columna.GlobalId
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcOpeningElement", name="Hueco")  # no es obra a cuantificar
    f.write(ruta)
    return ids


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class LectorIfc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = os.path.join(self.tmp.name, "m.ifc")
        self.ids = construir_ifc(self.ruta)
        self.res = leer_ifc(self.ruta)

    def tearDown(self):
        self.tmp.cleanup()

    def por_nombre(self, nombre):
        return next(e for e in self.res.elementos if e.nombre == nombre)

    def test_esquema_y_elementos(self):
        self.assertEqual(self.res.esquema, "IFC4")
        self.assertEqual(sorted(e.clase for e in self.res.elementos), ["IfcColumn", "IfcSlab", "IfcWall", "IfcWall"])  # sin el hueco

    def test_longitud_en_mm_se_convierte_a_metros(self):
        m = self.por_nombre("Muro 1")
        largo = next(c for c in m.cantidades if c.nombre == "Length")
        self.assertEqual((largo.valor, largo.unidad, largo.tipo), (4.0, "m", "longitud"))

    def test_area_y_volumen_conservan_su_valor_y_su_conjunto(self):
        m = self.por_nombre("Muro 2")
        q = {c.nombre: c for c in m.cantidades}
        self.assertEqual((q["NetSideArea"].valor, q["NetSideArea"].unidad), (20.0, "m2"))
        self.assertEqual((q["NetVolume"].valor, q["NetVolume"].unidad), (2.4, "m3"))
        self.assertEqual(q["NetVolume"].conjunto, "Qto_WallBaseQuantities")

    def test_tipo_nivel_material_y_global_id(self):
        m = self.por_nombre("Muro 1")
        self.assertEqual((m.tipo, m.nivel, m.materiales), ("Muro ladrillo 12 cm", "Planta baja", ["Ladrillo"]))
        self.assertEqual(m.global_id, self.ids["muro1"])

    def test_elemento_sin_cantidades_se_avisa_y_no_se_inventa(self):
        col = self.por_nombre("Columna 1")
        self.assertEqual(col.cantidades, [])
        aviso = next(a for a in self.res.avisos if "cantidades (" in a["mensaje"])
        self.assertEqual((aviso["nivel"], aviso["cantidad"]), ("advertencia", 1))
        self.assertIn("IfcColumn: 1", aviso["mensaje"])

    def test_sin_unidad_de_area_ni_volumen_se_derivan_de_la_longitud(self):
        """IFC en mm que no declara unidad de área/volumen: mm² y mm³ (así los interpreta cualquier programa)."""
        f = ifcopenshell.api.project.create_file(version="IFC4")
        proyecto = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="x")
        ifcopenshell.api.unit.assign_unit(f, length={"is_metric": True, "raw": "MILLIMETRE"})
        proyecto.UnitsInContext.Units = [u for u in proyecto.UnitsInContext.Units if u.UnitType == "LENGTHUNIT"]
        muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="M")
        qto = ifcopenshell.api.pset.add_qto(f, product=muro, name="Qto_WallBaseQuantities")
        ifcopenshell.api.pset.edit_qto(f, qto=qto, properties={"Length": 4000.0, "NetSideArea": 10_000_000.0, "NetVolume": 1_200_000_000.0})
        ruta = os.path.join(self.tmp.name, "mm.ifc")
        f.write(ruta)
        q = {c.nombre: c.valor for c in leer_ifc(ruta).elementos[0].cantidades}
        self.assertEqual(q, {"Length": 4.0, "NetSideArea": 10.0, "NetVolume": 1.2})

    def test_nombre_de_la_unidad_de_longitud(self):
        self.assertEqual(self.res.unidad_longitud, "MILLIMETRE")  # el modelo de prueba está en mm

    def _con_masa(self, prefijo, peso, nombre="mas.ifc"):
        f = ifcopenshell.api.project.create_file(version="IFC4")
        proyecto = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="x")
        ifcopenshell.api.unit.assign_unit(f)
        if prefijo is not None:  # None = sin unidad de masa declarada
            proyecto.UnitsInContext.Units = list(proyecto.UnitsInContext.Units) + [f.createIfcSIUnit(UnitType="MASSUNIT", Prefix=prefijo or None, Name="GRAM")]
        viga = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBeam", name="V")
        qto = ifcopenshell.api.pset.add_qto(f, product=viga, name="Qto_BeamBaseQuantities")
        ifcopenshell.api.pset.edit_qto(f, qto=qto, properties={"Weight": peso})
        ruta = os.path.join(self.tmp.name, nombre)
        f.write(ruta)
        return next(c for c in leer_ifc(ruta).elementos[0].cantidades if c.nombre == "Weight")

    def test_peso_se_guarda_en_kilogramos_sea_cual_sea_la_unidad_del_archivo(self):
        """IfcOpenShell da la escala de masa respecto al gramo: sin corregirlo, 5 kg salían como 5000 «kg»."""
        kg = self._con_masa("KILO", 5.0, "kg.ifc")
        g = self._con_masa("", 5000.0, "g.ifc")
        sin = self._con_masa(None, 5.0, "sin.ifc")
        self.assertEqual([(c.valor, c.unidad) for c in (kg, g, sin)], [(5.0, "kg")] * 3)

    def test_archivo_que_no_es_ifc(self):
        malo = os.path.join(self.tmp.name, "malo.ifc")
        with open(malo, "w") as fh:
            fh.write("esto no es un IFC")
        with self.assertRaises(IfcError):
            leer_ifc(malo)


@unittest.skipUnless(HAY, "Faltan dependencias (ifcopenshell).")
class ApiBim(unittest.TestCase):
    def setUp(self):
        e = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(e)
        self.S = sessionmaker(bind=e, expire_on_commit=False)

        def get_db_():
            db = self.S()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = get_db_
        usuario_de_prueba(app)  # entra como una persona de prueba: el inicio de sesión se prueba en test_auth
        self.c = TestClient(app)
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = os.path.join(self.tmp.name, "casa.ifc")
        construir_ifc(self.ruta)
        self.pid = self.c.post("/proyectos", json={"nombre": "Casa"}).json()["id"]

    def tearDown(self):
        app.dependency_overrides.clear()
        self.tmp.cleanup()

    def subir(self, pid=None, nombre="casa.ifc", ruta=None):
        with open(ruta or self.ruta, "rb") as fh:
            return self.c.post(f"/proyectos/{pid or self.pid}/bim", files={"archivo": (nombre, fh, "application/octet-stream")})

    def test_subir_y_listar(self):
        r = self.subir()
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual((r.json()["archivo"], r.json()["esquema"], r.json()["elementos"]), ("casa.ifc", "IFC4", 4))
        self.assertTrue(any("no trae cantidades" in a["mensaje"] for a in r.json()["avisos"]))
        self.assertEqual(len(self.c.get(f"/proyectos/{self.pid}/bim").json()), 1)

    def test_el_mismo_archivo_dos_veces_es_409(self):
        self.assertEqual(self.subir().status_code, 201)
        r = self.subir(nombre="copia.ifc")
        self.assertEqual(r.status_code, 409)
        self.assertIn("ya está cargado", r.json()["detail"])

    def test_no_ifc_y_extension_incorrecta(self):
        malo = os.path.join(self.tmp.name, "malo.ifc")
        with open(malo, "w") as fh:
            fh.write("basura")
        self.assertEqual(self.subir(ruta=malo, nombre="malo.ifc").status_code, 422)
        self.assertEqual(self.subir(nombre="plano.pdf").status_code, 422)
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/bim").json(), [])  # nada quedó a medias

    def test_proyecto_inexistente(self):
        self.assertEqual(self.subir(pid=9999).status_code, 404)

    def test_resumen_suma_por_clase_tipo_y_nivel(self):
        mid = self.subir().json()["id"]
        grupos = self.c.get(f"/proyectos/{self.pid}/bim/{mid}/resumen").json()
        muros = next(g for g in grupos if g["clase"] == "IfcWall")
        self.assertEqual((muros["tipo"], muros["nivel"], muros["elementos"], muros["sin_cantidades"]), ("Muro ladrillo 12 cm", "Planta baja", 2, 0))
        q = {c["nombre"]: c for c in muros["cantidades"]}
        self.assertEqual(q["NetSideArea"]["total"], 30.0)  # 10 + 20
        self.assertEqual(q["NetVolume"]["total"], 3.6)  # 1,2 + 2,4
        self.assertEqual(q["Length"]["total"], 8.0)
        col = next(g for g in grupos if g["clase"] == "IfcColumn")
        self.assertEqual((col["elementos"], col["sin_cantidades"], col["cantidades"]), (1, 1, []))

    def test_elementos_con_filtros_y_paginacion(self):
        mid = self.subir().json()["id"]
        base = f"/proyectos/{self.pid}/bim/{mid}/elementos"
        self.assertEqual(self.c.get(base).json()["total"], 4)
        muros = self.c.get(base, params={"clase": "IfcWall"}).json()
        self.assertEqual(muros["total"], 2)
        self.assertEqual(self.c.get(base, params={"limite": 1, "desde": 3}).json()["total"], 4)
        self.assertEqual(len(self.c.get(base, params={"limite": 1, "desde": 3}).json()["elementos"]), 1)
        self.assertEqual(self.c.get(base, params={"buscar": "Losa"}).json()["total"], 1)
        self.assertEqual(self.c.get(base, params={"nivel": "Otro"}).json()["total"], 0)

    def test_borrar_modelo_y_borrar_proyecto_en_cascada(self):
        mid = self.subir().json()["id"]
        self.assertEqual(self.c.delete(f"/proyectos/{self.pid}/bim/{mid}").status_code, 204)
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/bim").json(), [])
        self.assertEqual(self.c.get(f"/proyectos/{self.pid}/bim/{mid}/resumen").status_code, 404)

    def test_un_modelo_no_se_ve_desde_otro_proyecto(self):
        mid = self.subir().json()["id"]
        otro = self.c.post("/proyectos", json={"nombre": "Otra"}).json()["id"]
        self.assertEqual(self.c.get(f"/proyectos/{otro}/bim/{mid}/resumen").status_code, 404)


if __name__ == "__main__":
    unittest.main()
