"""Modelos IFC de prueba con casos difíciles, y su resultado esperado («golden») según el lector de Python.

Se usan en las dos puntas: el lector de Python (tests/test_bim_golden.py) y el extractor del navegador
(frontend/src/bim/extraerIfc.test.ts) deben dar lo MISMO para cada archivo. Para regenerar (cambia GlobalId al azar):

    cd backend && python -m tests.bim_fixtures
"""
import json
import math
import os

import numpy as np

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.style
import ifcopenshell.api.material
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.type
import ifcopenshell.api.unit

from tests.test_bim_ifc import construir_ifc

DESTINO = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "bim", "__fixtures__")


def _base(version="IFC4", **unidades):
    f = ifcopenshell.api.project.create_file(version=version)
    if version == "IFC2X3":  # en 2X3 todo objeto exige historial de propietario (usuario + aplicación)
        import ifcopenshell.api.owner.settings as ajustes

        usuario = f.create_entity("IfcPersonAndOrganization", f.create_entity("IfcPerson", FamilyName="Prueba"), f.create_entity("IfcOrganization", Name="Org"))
        aplicacion = f.create_entity("IfcApplication", f.create_entity("IfcOrganization", Name="Org"), "1", "App", "app")
        ajustes.get_user = lambda _f: usuario
        ajustes.get_application = lambda _f: aplicacion
    proyecto = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name="Proyecto")
    ifcopenshell.api.unit.assign_unit(f, **unidades) if unidades else ifcopenshell.api.unit.assign_unit(f)
    sitio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Sitio")
    edificio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name="Edificio")
    ifcopenshell.api.aggregate.assign_object(f, products=[sitio], relating_object=proyecto)
    ifcopenshell.api.aggregate.assign_object(f, products=[edificio], relating_object=sitio)
    return f, proyecto, edificio


def _piso(f, edificio, nombre):
    p = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name=nombre)
    ifcopenshell.api.aggregate.assign_object(f, products=[p], relating_object=edificio)
    return p


def _qto(f, producto, props, nombre="Qto_BaseQuantities"):
    qto = ifcopenshell.api.pset.add_qto(f, product=producto, name=nombre)
    ifcopenshell.api.pset.edit_qto(f, qto=qto, properties=props)
    return qto


def peso(ruta, prefijo, valor):
    f, proyecto, edificio = _base()
    if prefijo is not None:
        proyecto.UnitsInContext.Units = list(proyecto.UnitsInContext.Units) + [f.createIfcSIUnit(UnitType="MASSUNIT", Prefix=prefijo or None, Name="GRAM")]
    viga = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBeam", name="Viga")
    ifcopenshell.api.spatial.assign_container(f, products=[viga], relating_structure=_piso(f, edificio, "Nivel 1"))
    _qto(f, viga, {"Weight": valor, "Length": 6.0}, "Qto_BeamBaseQuantities")
    f.write(ruta)


def pulgadas(ruta):
    f, proyecto, edificio = _base(length={"is_metric": False, "raw": "INCHES"})
    muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="Muro")
    ifcopenshell.api.spatial.assign_container(f, products=[muro], relating_structure=_piso(f, edificio, "Nivel 1"))
    _qto(f, muro, {"Length": 100.0, "Height": 96.0})
    f.write(ruta)


def ifc2x3(ruta):
    f, proyecto, edificio = _base("IFC2X3")
    piso = _piso(f, edificio, "Planta baja")
    for i in (1, 2):
        muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name=f"Muro {i}")
        ifcopenshell.api.spatial.assign_container(f, products=[muro], relating_structure=piso)
        _qto(f, muro, {"Length": 3.0 * i, "NetSideArea": 7.5 * i, "NetVolume": 0.9 * i}, "Qto_WallBaseQuantities")
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcOpeningElement", name="Hueco")
    f.write(ruta)


def complejo(ruta):
    """Solo longitud declarada (mm): área y volumen se derivan. Casos de nivel, tipo, material y unidad propia."""
    f, proyecto, edificio = _base(length={"is_metric": True, "raw": "MILLIMETRE"})
    proyecto.UnitsInContext.Units = [u for u in proyecto.UnitsInContext.Units if u.UnitType == "LENGTHUNIT"]
    n1, n2 = _piso(f, edificio, "Nivel 1"), _piso(f, edificio, "Nivel 2")

    tipo_a = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWallType", name="Tipo A")
    muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="Muro compuesto")
    ifcopenshell.api.spatial.assign_container(f, products=[muro], relating_structure=n1)
    ifcopenshell.api.type.assign_type(f, related_objects=[muro], relating_type=tipo_a)
    capas = ifcopenshell.api.material.add_material_set(f, name="Muro 2 capas", set_type="IfcMaterialLayerSet")
    for nombre, esp in (("Hormigón", 200.0), ("Aislante", 50.0)):
        capa = ifcopenshell.api.material.add_layer(f, layer_set=capas, material=ifcopenshell.api.material.add_material(f, name=nombre))
        capa.LayerThickness = esp
    ifcopenshell.api.material.assign_material(f, products=[muro], material=capas)
    _qto(f, muro, {"Length": 5000.0, "NetSideArea": 12500000.0, "NetVolume": 3125000000.0}, "Qto_WallBaseQuantities")

    # Parte agregada al muro: no está contenida directamente en un nivel, hereda el del padre.
    parte = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name="Parte del muro")
    ifcopenshell.api.aggregate.assign_object(f, products=[parte], relating_object=muro)
    _qto(f, parte, {"Length": 1000.0})

    # Material heredado del TIPO, no del elemento.
    tipo_b = ifcopenshell.api.root.create_entity(f, ifc_class="IfcColumnType", name="Tipo B")
    ifcopenshell.api.material.assign_material(f, products=[tipo_b], material=ifcopenshell.api.material.add_material(f, name="Acero"))
    col = ifcopenshell.api.root.create_entity(f, ifc_class="IfcColumn", name="Columna tipada")
    ifcopenshell.api.spatial.assign_container(f, products=[col], relating_structure=n2)
    ifcopenshell.api.type.assign_type(f, related_objects=[col], relating_type=tipo_b)

    # Sin tipo: solo ObjectType. Con una cantidad que trae SU PROPIA unidad (cm²).
    losa = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSlab", name="Losa", predefined_type="FLOOR")
    losa.ObjectType = "Losa genérica"
    ifcopenshell.api.spatial.assign_container(f, products=[losa], relating_structure=n2)
    qto = _qto(f, losa, {"NetArea": 250000.0}, "Qto_SlabBaseQuantities")
    qto.Quantities[0].Unit = f.createIfcSIUnit(UnitType="AREAUNIT", Prefix="CENTI", Name="SQUARE_METRE")

    # Contenido en el edificio (sin piso) y sin contenedor.
    en_edificio = ifcopenshell.api.root.create_entity(f, ifc_class="IfcRoof", name="Cubierta")
    ifcopenshell.api.spatial.assign_container(f, products=[en_edificio], relating_structure=edificio)
    _qto(f, en_edificio, {"NetArea": 80.0})
    ifcopenshell.api.root.create_entity(f, ifc_class="IfcBeam", name="Viga suelta")
    f.write(ruta)


def _matriz(x, y, z, grados=0.0):
    a = math.radians(grados)
    return np.array([[math.cos(a), -math.sin(a), 0, x], [math.sin(a), math.cos(a), 0, y], [0, 0, 1, z], [0, 0, 0, 1]])


def _estilo(f, nombre, rgb):
    e = ifcopenshell.api.style.add_style(f, name=nombre)
    ifcopenshell.api.style.add_surface_style(
        f, style=e, ifc_class="IfcSurfaceStyleShading",
        attributes={"SurfaceColour": {"Name": None, "Red": rgb[0], "Green": rgb[1], "Blue": rgb[2]}, "Transparency": 0.0})
    return e


def casa3d(ruta):
    """Casa de 2 plantas con GEOMETRÍA real (el proyecto está en MILÍMETROS: los largos de las cantidades van en mm; áreas y volúmenes en m² y m³) y cantidades que coinciden con lo dibujado:
    4 muros de 6×4 m (alto 3, espesor 0,2) en planta baja, losa 6×4×0,2 sobre ella, 2 columnas, y en planta alta una columna y
    una losa de cubierta. Para probar el visor 3D, el vínculo con ítems y los colores."""
    f, proyecto, edificio = _base()
    contexto = ifcopenshell.api.context.add_context(f, context_type="Model")
    cuerpo = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=contexto)
    pb, pa = _piso(f, edificio, "Planta baja"), _piso(f, edificio, "Planta alta")
    ladrillo, hormigon, columna_e = _estilo(f, "Ladrillo", (0.85, 0.55, 0.40)), _estilo(f, "Hormigón", (0.70, 0.70, 0.72)), _estilo(f, "Columna", (0.45, 0.60, 0.85))
    tipo_muro = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWallType", name="Muro ladrillo 12 cm")
    ifcopenshell.api.material.assign_material(f, products=[tipo_muro], material=ifcopenshell.api.material.add_material(f, name="Ladrillo"))

    def poner(producto, rep, estilo, piso, matriz):
        ifcopenshell.api.style.assign_representation_styles(f, shape_representation=rep, styles=[estilo])
        ifcopenshell.api.geometry.assign_representation(f, product=producto, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(f, product=producto, matrix=matriz)
        ifcopenshell.api.spatial.assign_container(f, products=[producto], relating_structure=piso)

    # 4 muros: los lados de 6 m y de 4 m
    for nombre, largo, x, y, ang in (("Muro sur", 6.0, 0, 0, 0), ("Muro este", 4.0, 6, 0, 90), ("Muro norte", 6.0, 6, 4, 180), ("Muro oeste", 4.0, 0, 4, 270)):
        m = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name=nombre)
        poner(m, ifcopenshell.api.geometry.add_wall_representation(f, context=cuerpo, length=largo, height=3.0, thickness=0.2), ladrillo, pb, _matriz(x, y, 0, ang))
        ifcopenshell.api.type.assign_type(f, related_objects=[m], relating_type=tipo_muro)
        _qto(f, m, {"Length": largo * 1000, "Height": 3000.0, "Width": 200.0, "NetSideArea": largo * 3.0, "GrossVolume": largo * 3.0 * 0.2, "NetVolume": largo * 3.0 * 0.2}, "Qto_WallBaseQuantities")

    def losa(nombre, piso, z):
        l = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSlab", name=nombre)
        poner(l, ifcopenshell.api.geometry.add_slab_representation(f, context=cuerpo, depth=0.2, polyline=[(0, 0), (6, 0), (6, 4), (0, 4)]), hormigon, piso, _matriz(0, 0, z))
        _qto(f, l, {"Depth": 200.0, "GrossArea": 24.0, "NetArea": 24.0, "GrossVolume": 4.8, "NetVolume": 4.8, "Perimeter": 20000.0}, "Qto_SlabBaseQuantities")

    losa("Losa entrepiso", pb, 3.0)
    losa("Losa cubierta", pa, 6.0)

    def columna(nombre, piso, x, y, z):
        c = ifcopenshell.api.root.create_entity(f, ifc_class="IfcColumn", name=nombre)
        perfil = f.createIfcRectangleProfileDef(ProfileType="AREA", Position=f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))), XDim=300.0, YDim=300.0)  # 30 × 30 cm (el proyecto está en mm)
        poner(c, ifcopenshell.api.geometry.add_profile_representation(f, context=cuerpo, profile=perfil, depth=3.0), columna_e, piso, _matriz(x, y, z))
        _qto(f, c, {"Length": 3000.0, "CrossSectionArea": 0.09, "GrossVolume": 0.27, "NetVolume": 0.27}, "Qto_ColumnBaseQuantities")

    columna("Columna C1", pb, 0.15, 0.15, 0.0)
    columna("Columna C2", pb, 5.85, 3.85, 0.0)
    columna("Columna C3", pa, 3.0, 2.0, 3.2)
    f.write(ruta)


def _esperado(ruta):
    from app.importers.ifc_parser import leer_ifc

    r = leer_ifc(ruta)
    return {
        "esquema": r.esquema, "unidad_longitud": r.unidad_longitud, "avisos": r.avisos,
        "elementos": sorted(
            ({"global_id": e.global_id, "clase": e.clase, "nombre": e.nombre, "tipo": e.tipo, "nivel": e.nivel, "materiales": e.materiales,
              "cantidades": [c.a_dict() for c in e.cantidades]} for e in r.elementos),
            key=lambda e: e["global_id"]),
    }


def generar():
    os.makedirs(DESTINO, exist_ok=True)
    nombres = {
        "casa": lambda r: construir_ifc(r),
        "peso_kg": lambda r: peso(r, "KILO", 5.0),
        "peso_g": lambda r: peso(r, "", 5000.0),
        "peso_sin_unidad": lambda r: peso(r, None, 5.0),
        "pulgadas": pulgadas,
        "ifc2x3": ifc2x3,
        "complejo": complejo,
        "casa3d": casa3d,
    }
    for nombre, crear in nombres.items():
        ruta = os.path.join(DESTINO, f"{nombre}.ifc")
        crear(ruta)
        with open(os.path.join(DESTINO, f"{nombre}.esperado.json"), "w", encoding="utf-8") as fh:
            json.dump(_esperado(ruta), fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        print("generado", nombre)


if __name__ == "__main__":
    generar()
