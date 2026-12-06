"""Límites de armadura de la NB 1225001 (Hormigón estructural, texto de 2020), con el artículo de donde sale cada uno.

La norma fija CUANTÍAS (área de acero ÷ área bruta de hormigón), no kg de acero por m³ típicos: los mínimos son un piso y solo las
columnas tienen también un máximo. Por eso aquí se usan como AVISOS (nunca bloquean) y no como valor sugerido.

Equivalencia que usa la app: kg/m³ = cuantía × 7.850 kg/m³ (densidad del acero). Solo cuenta la armadura longitudinal; los estribos
se suman aparte.

Artículos usados:
  10.6.1.1  columnas: 0,006·Ag ≤ As ≤ 0,08·Ag; el mínimo es 0,01·Ag si no se demuestra que la fluencia lenta y la retracción no
            producen tensiones excesivas y en estructuras sometidas a sismo. El comentario R10.6.1.1 aconseja no pasar de 4 % con
            empalmes por traslape.
  7.6.1.1 / 8.6.1.1 / 24.4.3.2  losas: As,min = 0,0020·Ag si fy < 420 MPa; con fy ≥ 420 el mayor de 0,0018·420/fy y 0,0014.
  9.6.1.2   vigas: As,min = √f'c / (4·fy) · bw · d (MPa); 9.6.1.3: no se exige si el As colocado es al menos 4/3 del requerido.
  11.6.1    muros con Vu ≤ 0,5·φ·Vc: ρl y ρt mínimos según barra (≤ 16 mm o mayor) y fy.
  13.3.2.1 / 13.3.3.1  zapatas: remiten a los capítulos 7, 8 y 9 (se usan los mínimos de losas).
Antes de grabar estos valores en un contrato o un presupuesto, confirmarlos contra la página impresa de la norma.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Optional

DENSIDAD_ACERO = Decimal("7850")  # kg/m³
_D = Decimal


@dataclass(frozen=True)
class Aviso:
    nivel: str  # advertencia | informacion
    codigo: str
    mensaje: str
    articulo: str

    def a_dict(self) -> dict:
        return asdict(self)


def _f(v: Decimal, dec: int = 2) -> str:
    return f"{Decimal(v):.{dec}f}".replace(".", ",")


def kg_m3(cuantia: Decimal) -> Decimal:
    return Decimal(cuantia) * DENSIDAD_ACERO


# ---------------------------------------------------------------- cuantías mínimas y máximas por elemento

def cuantia_columna(sismica: bool = False, demuestra_fluencia_retraccion: bool = False) -> tuple[Decimal, Decimal]:
    """(mínima, máxima) de 10.6.1.1. Sin demostración de fluencia lenta y retracción (o con sismo) el mínimo es 0,01."""
    minima = _D("0.006") if (not sismica and demuestra_fluencia_retraccion) else _D("0.01")
    return minima, _D("0.08")


def cuantia_minima_losa(fy_mpa: Decimal) -> Decimal:
    fy = Decimal(fy_mpa)
    if fy <= 0:
        raise ValueError("fy debe ser mayor que cero.")
    if fy < 420:
        return _D("0.0020")
    return max(_D("0.0018") * 420 / fy, _D("0.0014"))


def cuantias_minimas_muro(db_mm: Decimal, fyt_mpa: Decimal) -> tuple[Decimal, Decimal]:
    """(ρl vertical, ρt horizontal) de la Tabla 11.6.1."""
    if Decimal(db_mm) <= 16 and Decimal(fyt_mpa) >= 420:
        return _D("0.0012"), _D("0.0020")
    return _D("0.0015"), _D("0.0025")


def area_minima_viga_mm2(fc_mpa: Decimal, fy_mpa: Decimal, bw_mm: Decimal, d_mm: Decimal) -> Decimal:
    """As,min = √f'c / (4·fy) · bw · d, en mm² (9.6.1.2)."""
    if Decimal(fc_mpa) <= 0 or Decimal(fy_mpa) <= 0:
        raise ValueError("f'c y fy deben ser mayores que cero.")
    return Decimal(fc_mpa).sqrt() / (4 * Decimal(fy_mpa)) * Decimal(bw_mm) * Decimal(d_mm)


def limites_de_la_norma(fy_mpa: Decimal = _D("420")) -> list[dict]:
    """Tabla para mostrar en pantalla: lo que fija la norma y su equivalente en kg/m³ (armadura longitudinal)."""
    fy = Decimal(fy_mpa)
    lo, hi = cuantia_columna(False, True)
    mn_c, _ = cuantia_columna(False, False)
    rl = cuantia_minima_losa(fy)
    ml, mt = cuantias_minimas_muro(_D("12"), fy)
    return [
        {"elemento": "columna", "articulo": "10.6.1.1", "texto": "0,006·Ag ≤ As ≤ 0,08·Ag (mínimo 0,01·Ag si no se demuestra fluencia/retracción o hay sismo)",
         "kg_m3_minimo": str(kg_m3(lo).quantize(_D("0.1"))), "kg_m3_maximo": str(kg_m3(hi).quantize(_D("0.1"))),
         "nota": f"Con mínimo 0,01: {_f(kg_m3(mn_c), 1)} kg/m³. El comentario aconseja no pasar de 4 % ({_f(kg_m3(_D('0.04')), 0)} kg/m³) con empalmes por traslape."},
        {"elemento": "losa", "articulo": "7.6.1.1 / 8.6.1.1 / 24.4.3.2", "texto": f"As,min = {_f(rl, 4)}·Ag por dirección (fy = {_f(fy, 0)} MPa)",
         "kg_m3_minimo": str((kg_m3(rl) * 2).quantize(_D("0.1"))), "kg_m3_maximo": None,
         "nota": "Equivale a dos direcciones. Es un piso: lo usual está muy por encima."},
        {"elemento": "zapata", "articulo": "13.3.2.1 / 13.3.3.1", "texto": "Remite a los mínimos de losas (cap. 7 y 8) y vigas (cap. 9)",
         "kg_m3_minimo": str((kg_m3(rl) * 2).quantize(_D("0.1"))), "kg_m3_maximo": None, "nota": "Se toma el mínimo de losas como piso."},
        {"elemento": "viga", "articulo": "9.6.1.2", "texto": "As,min = √f'c / (4·fy) · bw · d (MPa)",
         "kg_m3_minimo": None, "kg_m3_maximo": None, "nota": "Depende de la sección: usa «Verificar con la norma» con bw, d, f'c y fy."},
        {"elemento": "muro", "articulo": "11.6.1", "texto": f"ρl ≥ {_f(ml, 4)} y ρt ≥ {_f(mt, 4)} (barras ≤ 16 mm, fy ≥ 420) cuando Vu ≤ 0,5·φ·Vc",
         "kg_m3_minimo": str((kg_m3(ml + mt)).quantize(_D("0.1"))), "kg_m3_maximo": None,
         "nota": "Con barras > 16 mm o fy < 420 los mínimos suben a 0,0015 y 0,0025."},
    ]


# ---------------------------------------------------------------- verificación

def _cuantia(ag_cm2: Decimal, as_cm2: Decimal) -> Decimal:
    if Decimal(ag_cm2) <= 0:
        raise ValueError("El área de hormigón debe ser mayor que cero.")
    if Decimal(as_cm2) < 0:
        raise ValueError("El área de acero no puede ser negativa.")
    return Decimal(as_cm2) / Decimal(ag_cm2)


def verificar(elemento: str, *, ag_cm2: Optional[Decimal] = None, as_cm2: Optional[Decimal] = None, fy_mpa: Decimal = _D("420"),
              fc_mpa: Optional[Decimal] = None, bw_cm: Optional[Decimal] = None, d_cm: Optional[Decimal] = None,
              as_requerida_cm2: Optional[Decimal] = None, sismica: bool = False, demuestra_fluencia_retraccion: bool = False,
              empalme_traslape: bool = False, as_horizontal_cm2: Optional[Decimal] = None, db_mm: Optional[Decimal] = None) -> list[Aviso]:
    """Compara la armadura del usuario con los límites de la norma. Devuelve avisos; lista vacía = cumple lo comprobable.

    columna / losa / zapata: `ag_cm2` y `as_cm2` (en losas y zapatas, la franja de 100 cm de ancho y la armadura de esa franja, en la
    dirección que se revisa). viga: `bw_cm`, `d_cm`, `fc_mpa`, `as_cm2` (y `as_requerida_cm2` si se quiere aplicar 9.6.1.3).
    muro: `ag_cm2` (franja de 100 cm), `as_cm2` vertical, `as_horizontal_cm2` y `db_mm`.
    """
    el = (elemento or "").lower()
    avisos: list[Aviso] = []
    if el == "columna":
        if ag_cm2 is None or as_cm2 is None:
            raise ValueError("Para una columna indica el área de la sección y el área de acero longitudinal.")
        rho = _cuantia(ag_cm2, as_cm2)
        minima, maxima = cuantia_columna(sismica, demuestra_fluencia_retraccion)
        if rho < minima:
            avisos.append(Aviso("advertencia", "bajo_minimo", f"La cuantía de {_f(rho * 100)} % está bajo el mínimo de {_f(minima * 100)} % (= {_f(kg_m3(minima), 1)} kg/m³ de armadura longitudinal).", "10.6.1.1"))
        if rho > maxima:
            avisos.append(Aviso("advertencia", "sobre_maximo", f"La cuantía de {_f(rho * 100)} % supera el máximo de {_f(maxima * 100)} %.", "10.6.1.1"))
        if empalme_traslape and rho > _D("0.04"):
            avisos.append(Aviso("informacion", "traslape", "El comentario aconseja no pasar de 4 % cuando las barras se empalman por traslape: en la zona de empalmes hay el doble de acero.", "R10.6.1.1"))
        if not sismica and not demuestra_fluencia_retraccion and _D("0.006") <= rho < _D("0.01"):
            avisos.append(Aviso("informacion", "minimo_0_006", "Entre 0,6 % y 1 % solo es válido si se demuestra que la fluencia lenta y la retracción no producen tensiones excesivas en la armadura.", "10.6.1.1"))
    elif el in ("losa", "zapata"):
        if ag_cm2 is None or as_cm2 is None:
            raise ValueError("Indica el área de hormigón y el área de acero de la franja.")
        rho = _cuantia(ag_cm2, as_cm2)
        minima = cuantia_minima_losa(fy_mpa)
        if rho < minima:
            art = "7.6.1.1 / 8.6.1.1 / 24.4.3.2" if el == "losa" else "13.3.2.1 / 13.3.3.1 (cap. 7 y 8)"
            avisos.append(Aviso("advertencia", "bajo_minimo", f"La cuantía de {_f(rho * 100, 3)} % está bajo el mínimo de {_f(minima * 100, 3)} % para fy = {_f(Decimal(fy_mpa), 0)} MPa.", art))
    elif el == "viga":
        if bw_cm is None or d_cm is None or fc_mpa is None or as_cm2 is None:
            raise ValueError("Para una viga indica bw, d, f'c y el área de acero a tracción.")
        minima_mm2 = area_minima_viga_mm2(fc_mpa, fy_mpa, Decimal(bw_cm) * 10, Decimal(d_cm) * 10)
        minima_cm2 = minima_mm2 / 100
        if Decimal(as_cm2) < minima_cm2:
            if as_requerida_cm2 is not None and Decimal(as_cm2) >= Decimal(as_requerida_cm2) * 4 / 3:
                avisos.append(Aviso("informacion", "exento_9_6_1_3", "No se exige el mínimo porque el As colocado es al menos 4/3 del requerido por el análisis.", "9.6.1.3"))
            else:
                avisos.append(Aviso("advertencia", "bajo_minimo", f"El As de {_f(Decimal(as_cm2))} cm² está bajo el mínimo de {_f(minima_cm2)} cm² (√f'c/(4·fy)·bw·d).", "9.6.1.2"))
    elif el == "muro":
        if ag_cm2 is None or as_cm2 is None or as_horizontal_cm2 is None or db_mm is None:
            raise ValueError("Para un muro indica el área de la franja, el acero vertical, el horizontal y el diámetro de barra.")
        rl_min, rt_min = cuantias_minimas_muro(db_mm, fy_mpa)
        rl, rt = _cuantia(ag_cm2, as_cm2), _cuantia(ag_cm2, as_horizontal_cm2)
        if rl < rl_min:
            avisos.append(Aviso("advertencia", "bajo_minimo_vertical", f"La cuantía vertical de {_f(rl * 100, 3)} % está bajo el mínimo de {_f(rl_min * 100, 3)} %.", "11.6.1"))
        if rt < rt_min:
            avisos.append(Aviso("advertencia", "bajo_minimo_horizontal", f"La cuantía horizontal de {_f(rt * 100, 3)} % está bajo el mínimo de {_f(rt_min * 100, 3)} %.", "11.6.1"))
        avisos.append(Aviso("informacion", "alcance", "Estos mínimos valen cuando Vu ≤ 0,5·φ·Vc en el plano del muro; con más cortante se aplica 11.6.2.", "11.6.1"))
    else:
        raise ValueError("Elemento no soportado: usa columna, viga, losa, zapata o muro.")
    return avisos


def avisos_por_cuantia_total(elemento: str, kg_por_m3: Decimal, fy_mpa: Decimal = _D("420")) -> list[Aviso]:
    """Aviso solo cuando el TOTAL de acero por m³ (con estribos) ya está bajo el mínimo longitudinal de la norma: ahí no hay duda.
    No dice nada si está por encima: el total incluye estribos y no se puede comparar con un máximo."""
    el = (elemento or "").lower()
    k = Decimal(kg_por_m3)
    if el == "columna":
        piso, art = kg_m3(cuantia_columna(False, True)[0]), "10.6.1.1"
    elif el in ("losa", "zapata"):
        piso, art = kg_m3(cuantia_minima_losa(fy_mpa)) * 2, "7.6.1.1 / 8.6.1.1 / 24.4.3.2"
    elif el == "muro":
        piso, art = kg_m3(sum(cuantias_minimas_muro(_D("12"), fy_mpa))), "11.6.1"
    else:
        return []
    if k < piso:
        return [Aviso("advertencia", "bajo_minimo", f"{_f(k, 1)} kg/m³ está bajo el mínimo de la norma para {el} ({_f(piso, 1)} kg/m³ de armadura longitudinal, sin contar estribos).", art)]
    return []
