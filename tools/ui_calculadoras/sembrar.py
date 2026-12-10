from decimal import Decimal as D
from app.db.session import engine, SessionLocal
from app.db.base import Base
from app.db.models import Proyecto, Modulo, Item, Apu, ApuLinea, DatoTecnicoItem, Biblioteca
from app.costos import obtener_predefinido
Base.metadata.create_all(engine)
db = SessionLocal()
p = Proyecto(nombre="Prueba calculadoras", modelo_costos=obtener_predefinido("bolivia_b2").a_dict())
db.add(p); db.flush()
m = Modulo(proyecto_id=p.id, codigo="M1", nombre="Obra gruesa", orden=0); db.add(m); db.flush()
def item(n, desc, unidad, cant, lineas, datos=()):
    a = Apu(proyecto_id=p.id, nombre=desc, unidad=unidad, unidad_normalizada=unidad)
    db.add(a); db.flush()
    for t, d, u, c, pr in lineas:
        db.add(ApuLinea(apu_id=a.id, tipo=t, descripcion=d, unidad=u, cantidad=D(c) if c else None, precio_unitario=D(pr), origen_dato="manual", origen_rendimiento="biblioteca" if c else "pendiente"))
    it = Item(modulo_id=m.id, numero=n, orden=n, descripcion=desc, descripcion_original=desc, unidad=unidad, unidad_normalizada=unidad, cantidad=D(cant), cantidad_texto=cant, apu_id=a.id, precio_unitario=D("100"), modo_precio="apu")
    db.add(it); db.flush()
    for tipo, valor, pag in datos:
        db.add(DatoTecnicoItem(item_id=it.id, tipo=tipo, valor=valor, fragmento="…" + valor + "…", pagina=pag))
item(1, "Contrapiso de hormigón pobre", "m2", "120", [("material", "Cemento portland", "bolsa", "0.9", "60"), ("material", "Arena", "m3", "0.03", "120"), ("material", "Grava", "m3", "0.04", "130"), ("mano_obra", "Peón", "hr", "0.8", "15")],
     [("dosificacion", "1:2:3", 12), ("espesor", "5 cm", 12), ("cemento_minimo", "350 kg/m3", 15), ("rendimiento_declarado", "12 m2 por día", 20)])
item(2, "Pintura látex interior", "m2", "300", [("material", "Pintura látex", "gal", "0.05", "90"), ("mano_obra", "Pintor", "hr", "0.2", "18")], [("rendimiento_declarado", "40 m2 por galón", 31)])
item(3, "Hormigón armado en columnas", "m3", "15.17", [("material", "Cemento portland", "kg", "380", "1.2"), ("material", "Fierro corrugado", "kg", "90", "8")],
     [("resistencia", "210 kg/cm2", 40)])
item(4, "Encofrado de columnas", "m2", "80", [("material", "Madera para encofrado", "m3", "0.03", "2500"), ("material", "Puntilla", "kg", "0.5", "12")])
item(5, "Excavación con retroexcavadora", "m3", "200", [("equipo", "Excavadora", "hr", "0.02", "300")])
item(6, "Estructura metálica para baranda", "m", "40", [("material", "Acero estructural", "kg", "8", "9")])
item(7, "Adhesivo para cerámica", "m2", "60", [("material", "Adhesivo cerámico", "kg", "4", "3")])

# --- una biblioteca con APU para que las calculadoras muestren «En tus bibliotecas»
bib = Biblioteca(nombre="Mi biblioteca"); db.add(bib); db.flush()
def apu_bib(nombre, unidad, lineas):
    a = Apu(biblioteca_id=bib.id, nombre=nombre, unidad=unidad, unidad_normalizada=unidad); db.add(a); db.flush()
    for t, d, u, c in lineas:
        db.add(ApuLinea(apu_id=a.id, tipo=t, descripcion=d, unidad=u, cantidad=D(c), precio_unitario=D(1), origen_dato="manual", origen_rendimiento="biblioteca"))
apu_bib("Hormigón armado en columnas", "m3", [("material", "Fierro corrugado", "kg", "90"), ("material", "Cemento portland", "bolsa", "7.4")])
apu_bib("H°A° columnas f'c=210", "m3", [("material", "Acero de refuerzo", "kg", "140"), ("material", "Cemento portland", "kg", "380")])
apu_bib("Contrapiso de hormigón pobre", "m2", [("mano_obra", "Peón", "hr", "0.8"), ("mano_obra", "Albañil", "hr", "0.4")])
apu_bib("Pintura látex interior", "m2", [("material", "Pintura látex", "gal", "0.05")])
apu_bib("Muro de ladrillo de 6 huecos", "m2", [("material", "Ladrillo 6 huecos", "pza", "60")])
apu_bib("Encofrado de columnas", "m2", [("material", "Madera de construcción", "m3", "0.03")])
db.commit()
