"""Piezas modulares: cerámica, baldosas, placas, ladrillos y bloques, calamina o teja con traslape, y perfiles por separación.

    piezas por m² = 1 ÷ [(largo + junta − traslape) × (ancho + junta − traslape)]      (medidas en m)
    fragua (kg/m²) = (L + A) ÷ (L × A) × junta × espesor × densidad                    (L, A, junta y espesor en mm; densidad en kg/dm³)
    muro de ladrillo: mortero (m³/m²) = espesor del muro − ladrillos por m² × volumen de un ladrillo
Los ítems compuestos se arman sumando bloques: un piso de cerámica = piezas + fragua + mortero de asiento (mezclas).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from . import mezclas
from .comun import Calculo, Linea, Param, aviso, fmt, valor_positivo

D = Decimal
_SK = "https://servidos.ar/calculadora-ceramicos"
_HL = "https://hacecuentas.com/construccion/ladrillos"
_FR = "https://hacecuentas.com/calculadora-juntas-pastina-rejuntado-ceramicos-kg"
_SIKA = "https://per.sika.com/dam/dms/pe01/w/sikaceram-610-tilegrout.pdf"
_MURO = "https://es.scribd.com/document/662925758/c-u"

COLOCACION = {"recta": ("Colocación recta", D(10)), "diagonal": ("Colocación diagonal", D(15)), "espiga": ("Colocación en espiga", D(20))}
APAREJOS = {"soga": "Soga (el largo del ladrillo a la vista)", "canto": "Canto (largo × ancho a la vista)", "tizon": "Tizón (el ancho a la vista)"}


def definiciones_piezas(colocacion: str, con_fragua: bool, con_asiento: bool, tipo_asiento: str = "mortero") -> list[Param]:
    if colocacion not in COLOCACION:
        raise ValueError("Colocación no válida: usa recta, diagonal o espiga.")
    nombre, valor = COLOCACION[colocacion]
    defs = [Param("desperdicio_piezas", f"Desperdicio de piezas ({nombre.lower()})", valor, valor, valor, "%",
                  "Cortes y roturas. Las guías usan 10 % recta, 15 % diagonal y 20 % espiga.", (("Calculadora de cerámicos", _SK),))]
    if con_fragua:
        defs.append(Param("densidad_fragua", "Densidad de la fragua seca", D("1.70"), D("1.70"), D("1.70"), "kg/dm³",
                          "Valor de la fórmula publicada por fabricantes para fragua cementicia estándar.", (("Fórmula de consumo de fragua", _FR), ("Ficha Sika", _SIKA))))
    if con_asiento:
        defs += mezclas.definiciones(tipo_asiento)
    return defs


def definiciones_muro(con_mezcla: bool) -> list[Param]:
    defs = [Param("desperdicio_ladrillo", "Desperdicio de ladrillos o bloques", D(10), D(5), D(10), "%",
                  "10 % para ladrillo común (más rotos y cortes); 5 % para bloques de hormigón prolijos.", (("Cálculo de ladrillos", _HL),))]
    if con_mezcla:
        defs += mezclas.definiciones("mortero")
    return defs


def _paso_mm(medida: Decimal, junta: Decimal, traslape: Decimal, nombre: str) -> Decimal:
    paso = Decimal(medida) + Decimal(junta) - Decimal(traslape)
    if paso <= 0:
        raise ValueError(f"El traslape no puede ser igual o mayor que {nombre} de la pieza.")
    return paso


def piezas_por_m2(largo_mm, ancho_mm, junta_mm=D(0), traslape_largo_mm=D(0), traslape_ancho_mm=D(0)) -> Decimal:
    valor_positivo(largo_mm, "el largo de la pieza"); valor_positivo(ancho_mm, "el ancho de la pieza")
    if Decimal(junta_mm) < 0 or Decimal(traslape_largo_mm) < 0 or Decimal(traslape_ancho_mm) < 0:
        raise ValueError("La junta y los traslapes no pueden ser negativos.")
    return D(1_000_000) / (_paso_mm(largo_mm, junta_mm, traslape_largo_mm, "el largo") * _paso_mm(ancho_mm, junta_mm, traslape_ancho_mm, "el ancho"))


def fragua_kg_m2(largo_mm, ancho_mm, junta_mm, espesor_mm, densidad_kg_dm3) -> Decimal:
    valor_positivo(largo_mm, "el largo"); valor_positivo(ancho_mm, "el ancho"); valor_positivo(espesor_mm, "el espesor de la pieza")
    return (Decimal(largo_mm) + Decimal(ancho_mm)) / (Decimal(largo_mm) * Decimal(ancho_mm)) * Decimal(junta_mm) * Decimal(espesor_mm) * Decimal(densidad_kg_dm3)


def calcular_piezas(*, largo_mm, ancho_mm, junta_mm, p: dict, descripcion: str = "Pieza", traslape_largo_mm=D(0), traslape_ancho_mm=D(0),
                    espesor_pieza_mm: Optional[Decimal] = None, asiento: Optional[dict] = None) -> Calculo:
    """`asiento`: {partes, espesor_m, tipo, kg_bolsa, relacion_agua_cemento, desperdicio_pct} para el mortero de asiento (opcional)."""
    n = piezas_por_m2(largo_mm, ancho_mm, junta_mm, traslape_largo_mm, traslape_ancho_mm)
    d = Decimal(p["desperdicio_piezas"])
    if d < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    con_desp = n * (1 + d / 100)
    tl, ta = Decimal(traslape_largo_mm), Decimal(traslape_ancho_mm)
    paso = (f"(({fmt(largo_mm, 0)} + {fmt(junta_mm, 1)}{f' − {fmt(tl, 0)}' if tl else ''}) × "
            f"({fmt(ancho_mm, 0)} + {fmt(junta_mm, 1)}{f' − {fmt(ta, 0)}' if ta else ''}) mm)")
    lineas = [Linea("piezas", "material", descripcion.strip() or "Pieza", "pza", {"pza": con_desp},
                    f"1 m² ÷ {paso} = {fmt(n, 3)} piezas × (1 + {fmt(d, 1)} %) = {fmt(con_desp, 3)} piezas por m²")]
    resumen = [("Piezas por m² sin desperdicio", fmt(n, 3)), ("Superficie de cada pieza con su junta", f"{fmt(D(1) / n * 10000, 2)} cm²")]
    avisos = []
    if espesor_pieza_mm is not None:
        if Decimal(junta_mm) <= 0:
            avisos.append(aviso("informacion", "sin_junta", "Con junta 0 no hay fragua que calcular."))
        else:
            kg = fragua_kg_m2(largo_mm, ancho_mm, junta_mm, espesor_pieza_mm, p["densidad_fragua"])
            lineas.append(Linea("fragua", "material", "Fragua (pastina)", "kg", {"kg": kg},
                                f"({fmt(largo_mm, 0)} + {fmt(ancho_mm, 0)}) ÷ ({fmt(largo_mm, 0)} × {fmt(ancho_mm, 0)}) × {fmt(junta_mm, 1)} mm × "
                                f"{fmt(espesor_pieza_mm, 1)} mm × {fmt(p['densidad_fragua'])} kg/dm³ = {fmt(kg, 3)} kg por m²"))
    if asiento:
        l2, _, a2 = mezclas.calcular(tipo=asiento.get("tipo", "mortero"), partes=asiento["partes"], volumen=valor_positivo(asiento["espesor_m"], "el espesor del asiento (m)"),
                                     u_item="m²", p=p, kg_bolsa=asiento.get("kg_bolsa", D(50)), relacion_agua_cemento=asiento.get("relacion_agua_cemento"),
                                     desperdicio_pct=asiento.get("desperdicio_pct", D(0)), etiqueta="(asiento)", prefijo="asiento_")
        lineas += l2
        avisos += a2
    return lineas, resumen, avisos


def calcular_muro(*, largo_mm, ancho_mm, alto_mm, junta_mm, aparejo: str, p: dict, descripcion: str = "Ladrillo", desperdicio_mortero_pct=D(0),
                  mezcla: Optional[dict] = None) -> Calculo:
    """Muro de una hoja. `aparejo` dice qué cara del ladrillo queda a la vista. `mezcla`: {partes, kg_bolsa, relacion_agua_cemento, cemento_minimo_kg_m3}
    para convertir el mortero en cemento y arena (opcional)."""
    valor_positivo(largo_mm, "el largo del ladrillo"); valor_positivo(ancho_mm, "el ancho del ladrillo"); valor_positivo(alto_mm, "el alto del ladrillo")
    j = Decimal(junta_mm)
    if j < 0:
        raise ValueError("La junta no puede ser negativa.")
    L, A, H = Decimal(largo_mm), Decimal(ancho_mm), Decimal(alto_mm)
    if aparejo == "soga":
        c1, c2, espesor = L, H, A
    elif aparejo == "canto":
        c1, c2, espesor = L, A, H
    elif aparejo == "tizon":
        c1, c2, espesor = A, H, L
    else:
        raise ValueError("Aparejo no válido: usa soga, canto o tizon.")
    n = D(1_000_000) / ((c1 + j) * (c2 + j))
    d = Decimal(p["desperdicio_ladrillo"])
    if d < 0 or Decimal(desperdicio_mortero_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    vol_ladrillo = L * A * H / D(1_000_000_000)
    mortero = espesor / D(1000) - n * vol_ladrillo
    mortero_desp = mortero * (1 + Decimal(desperdicio_mortero_pct) / 100)
    lineas = [Linea("ladrillos", "material", descripcion.strip() or "Ladrillo", "pza", {"pza": n * (1 + d / 100)},
                    f"1 m² ÷ (({fmt(c1, 0)} + {fmt(j, 1)}) × ({fmt(c2, 0)} + {fmt(j, 1)}) mm) = {fmt(n, 3)} piezas × (1 + {fmt(d, 1)} %) "
                    f"= {fmt(n * (1 + d / 100), 3)} piezas por m²"),
              Linea("mortero", "material", "Mortero de junta", "m3", {"m3": mortero_desp},
                    f"{fmt(espesor / 1000, 3)} m de muro − {fmt(n, 3)} ladrillos × {fmt(vol_ladrillo, 6)} m³ = {fmt(mortero, 5)} m³ por m²")]
    resumen = [("Ladrillos por m² sin desperdicio", fmt(n, 3)), ("Mortero por m² de muro", f"{fmt(mortero_desp, 5)} m³"),
               ("Espesor del muro (sin revoque)", f"{fmt(espesor / 10, 1)} cm")]
    avisos = []
    if mezcla and mortero_desp > 0:
        l2, _, a2 = mezclas.calcular(tipo="mortero", partes=mezcla["partes"], volumen=mortero_desp, u_item="m²", p=p, kg_bolsa=mezcla.get("kg_bolsa", D(50)),
                                     relacion_agua_cemento=mezcla.get("relacion_agua_cemento"), cemento_minimo_kg_m3=mezcla.get("cemento_minimo_kg_m3"),
                                     etiqueta="(mortero de junta)", prefijo="mortero_")
        lineas += l2
        avisos += a2
    return lineas, resumen, avisos


def calcular_lineal(*, separacion_m, direcciones: int = 1, desperdicio_pct=D(0), largo_pieza_m: Optional[Decimal] = None, descripcion: str = "Perfil") -> Calculo:
    """Metros por m² de superficie para perfiles, listones o rieles a una separación dada: 1 ÷ separación por cada dirección."""
    sep = valor_positivo(separacion_m, "la separación (m)")
    if direcciones not in (1, 2):
        raise ValueError("Las direcciones son 1 o 2.")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    ml = D(direcciones) / sep * (1 + Decimal(desperdicio_pct) / 100)
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    valores = {"m": ml}
    formula = f"{direcciones} dirección(es) ÷ {fmt(sep, 3)} m{desp} = {fmt(ml, 3)} m por m²"
    if largo_pieza_m is not None:
        valor_positivo(largo_pieza_m, "el largo de la pieza (m)")
        valores["pza"] = ml / Decimal(largo_pieza_m)
        formula += f" ÷ {fmt(largo_pieza_m, 2)} m por pieza = {fmt(valores['pza'], 3)} piezas por m²"
    return [Linea("lineal", "material", descripcion.strip() or "Perfil", "m", valores, formula)], [("Metros por m²", fmt(ml, 3))], []
