"""Valores de REFERENCIA de acero por m³ de hormigón (kg/m³) que se citan en la práctica. NO son la norma y NO son una recomendación.

Salen de blogs, calculadoras y un pliego de otros países (ninguno de Bolivia), consultadas el 4-dic-2026; entre fuentes, el mismo
elemento llega a diferir al doble. Sirven como orden de magnitud cuando no hay planos ni cómputo. La decisión es del usuario y lo que
elija de aquí queda como ESTIMACIÓN (naranja) en el APU. El rango real de las bibliotecas del usuario se muestra aparte.
"""
from __future__ import annotations

from decimal import Decimal

ELEMENTOS = {"zapata": "Zapatas y cimentación", "columna": "Columnas", "viga": "Vigas", "losa": "Losas", "muro": "Muros"}

# (elemento, mínimo, máximo, fuente, url, tipo)  tipo: «rango» = lo que dice la fuente; «medido» = un caso real de un pliego
_FUENTES = [
    ("zapata", 50, 70, "sonproject.net (2025), cimentaciones", "https://www.sonproject.net/2025/09/como-calcular-acero-de-refuerzo-para-losas-vigas-columnas.html", "rango"),
    ("zapata", 50, 100, "lideresdemirandabbc.com, zapatas y losas de cimentación", "https://www.lideresdemirandabbc.com/cuantos-kg-de-acero-se-necesitan-por-m3-de-concreto/", "rango"),
    ("zapata", 80, 120, "sonproject.net (2020), zapata de columna", "https://www.sonproject.net/2020/04/calculo-de-cuantia-analisis-costo-y-presupuesto.html", "rango"),
    ("zapata", 41, 41, "Pliego GDEBA 2026 (Argentina), bases de un tanque elevado", "https://adquisiciones.opisu.gba.gob.ar/files/PLIEG-2026-03238455-GDEBA-DPTYLLOPISU.pdf", "medido"),
    ("columna", 100, 150, "oneestimate.ai, columnas", "https://oneestimate.ai/es/blog/ejemplo-apu-concreto-muros-losas", "rango"),
    ("columna", 150, 200, "sonproject.net (2025), columnas", "https://www.sonproject.net/2025/09/como-calcular-acero-de-refuerzo-para-losas-vigas-columnas.html", "rango"),
    ("columna", 200, 250, "gobetech.com, columnas", "https://www.gobetech.com/78384/como-calcular-la-cantidad-de-acero-en-losa-columna-viga-rcc.html", "rango"),
    ("columna", 116, 116, "Pliego GDEBA 2026 (Argentina), columnas de un tanque elevado", "https://adquisiciones.opisu.gba.gob.ar/files/PLIEG-2026-03238455-GDEBA-DPTYLLOPISU.pdf", "medido"),
    ("viga", 100, 150, "sonproject.net (2025), vigas", "https://www.sonproject.net/2025/09/como-calcular-acero-de-refuerzo-para-losas-vigas-columnas.html", "rango"),
    ("viga", 100, 250, "lideresdemirandabbc.com, vigas", "https://www.lideresdemirandabbc.com/cuantos-kg-de-acero-se-necesitan-por-m3-de-concreto/", "rango"),
    ("viga", 200, 220, "gobetech.com, vigas", "https://www.gobetech.com/78384/como-calcular-la-cantidad-de-acero-en-losa-columna-viga-rcc.html", "rango"),
    ("losa", 50, 70, "oneestimate.ai, losas", "https://oneestimate.ai/es/blog/ejemplo-apu-concreto-muros-losas", "rango"),
    ("losa", 60, 85, "sonproject.net (2025), losas", "https://www.sonproject.net/2025/09/como-calcular-acero-de-refuerzo-para-losas-vigas-columnas.html", "rango"),
    ("losa", 70, 110, "edici.com.ar, losas (práctica argentina; típico 90)", "https://edici.com.ar/herramientas/hierro-por-m2", "rango"),
    ("losa", 80, 150, "lideresdemirandabbc.com, losas o forjados", "https://www.lideresdemirandabbc.com/cuantos-kg-de-acero-se-necesitan-por-m3-de-concreto/", "rango"),
    ("muro", 60, 80, "oneestimate.ai, muros de contención", "https://oneestimate.ai/es/blog/ejemplo-apu-concreto-muros-losas", "rango"),
]


def referencia_por_elemento() -> list[dict]:
    """Por elemento: el rango que cubren las fuentes (mínimo de mínimos, máximo de máximos) y la lista de fuentes."""
    salida = []
    for clave, nombre in ELEMENTOS.items():
        filas = [f for f in _FUENTES if f[0] == clave]
        salida.append({
            "elemento": clave, "nombre": nombre,
            "minimo": str(min(Decimal(f[1]) for f in filas)), "maximo": str(max(Decimal(f[2]) for f in filas)),
            "fuentes": [{"fuente": f[3], "minimo": str(f[1]), "maximo": str(f[2]), "url": f[4], "tipo": f[5]} for f in filas],
        })
    return salida
