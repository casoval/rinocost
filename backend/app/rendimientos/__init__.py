"""Calculadoras de rendimientos: herramientas OPCIONALES que proponen una cantidad y dicen de dónde sale.

Principios (README, sección 2): nada se aplica solo; el usuario decide si usa el resultado; cada cálculo muestra su fórmula y sus
supuestos; lo que sale de datos reales del proyecto (planilla de fierros, cómputo) es dato verde, y lo que sale de una tabla de
referencia es una estimación (naranja).
"""
from .acero import (  # noqa: F401
    DENSIDAD_ACERO, DIAMETROS_COMERCIALES, FilaPlanilla, cantidad_por_unidad_item, kg_m3_de_cuantia, peso_por_metro, planilla_de_fierros,
)
from .norma_nb1225001 import Aviso, avisos_por_cuantia_total, limites_de_la_norma, verificar  # noqa: F401
from .referencia_acero import ELEMENTOS, referencia_por_elemento  # noqa: F401
from . import biblioteca, capa, cobertura, comun, cuadrilla, encofrado, madera, mezclas, perfiles, piezas, pliego, razon, resistencia, tierras  # noqa: E402,F401
