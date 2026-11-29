"""Casos dorados: «lo que pide el pliego» frente a «lo que hay en la biblioteca».

CADA CASO NUEVO QUE ENCUENTRES EN UN PRESUPUESTO ES UNA FILA MÁS. Así el motor aprende del rubro sin romper lo anterior:
cualquier mejora se prueba contra todos los casos de golpe. Las filas con `esperado=None` son los «NO» (cosas que NO deben
emparejarse), tan importantes como los «SÍ».

Columnas: (tipo, lo que pide el pliego, nombres que hay en la biblioteca, el que debe salir o None, la confianza esperada)
"""
import unittest

from app.matching import RecursoRef, buscar_recurso, clave_nombre, indice_equivalencias

EQUIV_CONFIRMADAS = indice_equivalencias([("mano_obra", clave_nombre("Plomero"), clave_nombre("Plomero certificado"))])

CASOS = [
    # ---- oficios: lo que la biblioteca no trae se toma de su nivel; el oficio exacto gana
    ("mano_obra", "Pintor", ["ALBAÑIL", "PEÓN", "AYUDANTE", "ESPECIALISTA CALIFICADO", "ESPECIALISTA"], "ESPECIALISTA", "supuesta"),
    ("mano_obra", "Especialista electricista", ["ESPECIALISTA", "ELECTRICISTA"], "ELECTRICISTA", "supuesta"),
    ("mano_obra", "Plomero", ["PLOMERO CERTIFICADO", "ESPECIALISTA PLOMERO"], "PLOMERO CERTIFICADO", "equivalente"),  # confirmada por la persona
    ("mano_obra", "Plomero certificado", ["PLOMERO", "PEÓN"], "PLOMERO", "equivalente"),
    ("mano_obra", "Peón", ["ALBAÑIL", "PEÓN"], "PEÓN", "exacta"),
    # ---- equipos
    ("equipo", "Hormigonera", ["CAMION CISTERNA", "MEZCLADORA"], "MEZCLADORA", "equivalente"),
    ("equipo", "Vibradora de hormigón", ["VIBRADOR", "MEZCLADORA"], "VIBRADOR", "equivalente"),
    # ---- materiales: sinónimos, variantes y familias
    ("material", "Acero estructural", ["CEMENTO", "FIERRO CORRUGADO"], "FIERRO CORRUGADO", "equivalente"),
    ("material", "Pintura al óleo", ["PINTURA LATEX", "PINTURA SINTETICA BRILLO"], "PINTURA SINTETICA BRILLO", "supuesta"),
    ("material", "Cinta teflón de 12 mm", ["CINTA AISLANTE", "TEFLON"], "TEFLON", "equivalente"),
    ("material", "Masilla para madera", ["MASILLA", "ARENA COMUN"], "MASILLA", "supuesta"),
    ("material", "Barniz cristal con brillo", ["PINTURA LATEX", "BARNIZ PARA MADERA"], "BARNIZ PARA MADERA", "supuesta"),
    ("material", "Tubo corrugado d=3/4”", ['TUBO CONDUIT PVC 5/8"', 'TUBO CONDUIT PVC 3/4"'], 'TUBO CONDUIT PVC 3/4"', "supuesta"),
    ("material", "Cemento portland", ["CEMENTO PORTLAND IP-30", "CEMENTO BLANCO"], "CEMENTO PORTLAND IP-30", "supuesta"),
    # ---- NO: cosas parecidas que no son lo mismo
    ("material", "Cemento blanco", ["CEMENTO PORTLAND", "ARENA COMUN"], None, None),
    ("material", "Tubo corrugado d=1”", ['TUBO CONDUIT PVC 3/4"', 'TUBO CONDUIT PVC 5/8"'], None, None),  # medida distinta
    ("material", "Ladrillo 24 x 11 x 6 cm", ["LADRILLO 25 X 12 X 6.5 CM"], None, None),  # otra medida
    ("mano_obra", "Pintor", ["ALBAÑIL", "PEÓN", "AYUDANTE"], None, None),  # ningún nivel especializado: no se inventa
    ("mano_obra", "Ayudante de pintor", ["ESPECIALISTA"], None, None),  # un ayudante no es un especialista
    ("equipo", "Hormigonera", ["VIBRADORA", "CAMION CISTERNA"], None, None),
    ("material", "Yeso", ["ARENA COMUN", "CEMENTO PORTLAND"], None, None),
]


class TestCasosDelRubro(unittest.TestCase):
    def test_casos_dorados(self):
        for tipo, pedido, biblioteca, esperado, clase in CASOS:
            with self.subTest(pedido=pedido, esperado=esperado):
                refs = [RecursoRef(i, tipo, n) for i, n in enumerate(biblioteca)]
                m = buscar_recurso(pedido, tipo, refs, EQUIV_CONFIRMADAS)
                if esperado is None:
                    self.assertIsNone(m, f"«{pedido}» no debía emparejarse y salió «{m.ref.nombre if m else ''}»")
                else:
                    self.assertIsNotNone(m, f"«{pedido}» debía emparejarse con «{esperado}»")
                    self.assertEqual((m.ref.nombre, m.clase), (esperado, clase))


if __name__ == "__main__":
    unittest.main()
