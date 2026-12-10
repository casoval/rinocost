"""Capas por espesor o por llana: adhesivo cerámico, mortero premezclado, yeso y otros productos en polvo (kg por m²).

    adhesivo con llana dentada:  kg/m² = llana (mm) × 0,5   (llana de 6 mm → 3; 8 → 4; 10 → 5; 12 → 6);  doble encolado: + 2 kg/m² (hasta + 4)
    producto por espesor:        kg/m² = espesor (mm) × consumo del producto (kg/m²/mm)
El consumo verdadero es el de la ficha técnica del producto que se va a usar; aquí hay valores típicos de fichas públicas, con su rango.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .comun import Calculo, Linea, Param, aviso, fmt, valor_positivo
from ..matching.estimacion import normalizar_unidad

D = Decimal
_SIKA = ("Fichas de adhesivos SikaCeram (consumo por llana)", "https://arg.sika.com/dms/getdocument.get/b0837362-44da-39ec-b5b2-032d65aa2368/SikaCeram-Flexible_es_AR_(11-2016)_1_1.pdf")
_ADHEFIX = ("Ficha Adhefix (regla: llana ÷ 2)", "https://exploracionyproduccion.ancap.com.uy/innovaportal/file/6056/1/ficha-tecnica-adhefix-impermeable-rev-2023.pdf")
_BINDA = ("Ficha Sika Binda (doble encolado 6 a 8 kg/m²)", "https://ury.sika.com/content/dam/dms/uy01/3/sika_binda_flexible.pdf")
_S50 = ("Ficha SikaCeram-50 (1,3 kg/m²/mm)", "https://chl.sika.com/dam/dms/cl01/c/sikaceram_-50_normalceramicadhesive.pdf")
_PUMA = ("Guía de morteros de revestimiento (rendimiento por saco)", "https://www.grupopuma.com/uploads/adjuntos/0a7f2-grupo-puma-caribe-guia-de-productos-fabricados-en-costa-rica.pdf")

TIPOS = {
    "adhesivo_llana": "Adhesivo cerámico (por tamaño de llana)",
    "adhesivo_espesor": "Adhesivo cerámico (por espesor de capa)",
    "mortero_premezclado": "Mortero premezclado de revoque",
    "otro": "Otro producto en polvo (das tú el consumo)",
}


def definiciones(tipo: str, doble_encolado: bool = False) -> list[Param]:
    if tipo not in TIPOS:
        raise ValueError("Tipo de producto no válido.")
    if tipo == "adhesivo_llana":
        defs = [Param("kg_por_mm_llana", "Consumo por mm de llana", D("0.5"), D("0.5"), D("0.5"), "kg/m² por mm", "Llana de 6 mm → 3 kg/m²; 8 mm → 4; 10 mm → 5; 12 mm → 6.", (_SIKA, _ADHEFIX))]
        if doble_encolado:
            defs.append(Param("extra_doble_encolado", "Adicional por doble encolado", D(2), D(2), D(4), "kg/m²", "Una ficha suma 2 kg/m²; otra da 6 a 8 kg/m² en total para llana de 8 mm.", (_SIKA, _BINDA)))
        return defs
    if tipo == "adhesivo_espesor":
        return [Param("consumo_mm", "Consumo del adhesivo por mm de espesor", D("1.3"), D("1.3"), D("1.3"), "kg/m² por mm", "Dato de la ficha del adhesivo: confirma el de tu producto.", (_S50,))]
    if tipo == "mortero_premezclado":
        return [Param("consumo_mm", "Consumo del mortero por mm de espesor", D("2.2"), D("2.0"), D("2.4"), "kg/m² por mm",
                      "Sale del rendimiento por saco de 40 kg de morteros de revoque (3,4 a 4,2 m² con 5 mm y 1,7 a 2,1 m² con 10 mm): unos 2,0 a 2,4 kg/m² por mm.", (_PUMA,))]
    return [Param("consumo_mm", "Consumo del producto por mm de espesor", D(0), D(0), D(0), "kg/m² por mm", "Dato de la ficha técnica de tu producto (por ejemplo, yeso o microcemento).", ())]


def calcular(*, tipo: str, unidad_item: str, p: dict, llana_mm=None, espesor_mm=None, doble_encolado: bool = False, kg_saco=None, desperdicio_pct=D(0),
             descripcion: str = "", consumo_propio=None) -> Calculo:
    if normalizar_unidad(unidad_item) != "m2":
        raise ValueError("Este cálculo es para ítems medidos en m².")
    if Decimal(desperdicio_pct) < 0:
        raise ValueError("El desperdicio no puede ser negativo.")
    mult = 1 + Decimal(desperdicio_pct) / 100
    desp = f" × (1 + {fmt(desperdicio_pct, 1)} %)" if desperdicio_pct else ""
    if tipo == "adhesivo_llana":
        ll = valor_positivo(llana_mm, "el tamaño de la llana (mm)")
        base = ll * valor_positivo(p["kg_por_mm_llana"], "el consumo por mm de llana")
        txt = f"llana de {fmt(ll, 1)} mm × {fmt(p['kg_por_mm_llana'])} kg/m² por mm"
        if doble_encolado:
            base += valor_positivo(p["extra_doble_encolado"], "el adicional por doble encolado")
            txt += f" + {fmt(p['extra_doble_encolado'])} kg/m² por doble encolado"
        nombre = "Adhesivo cerámico"
    else:
        esp = valor_positivo(espesor_mm, "el espesor de la capa (mm)")
        consumo = valor_positivo(consumo_propio if tipo == "otro" else p["consumo_mm"], "el consumo por mm de espesor")
        base, txt = esp * consumo, f"{fmt(esp, 1)} mm × {fmt(consumo)} kg/m² por mm"
        nombre = {"adhesivo_espesor": "Adhesivo cerámico", "mortero_premezclado": "Mortero premezclado"}.get(tipo, "Producto en polvo")
    kg = base * mult
    valores = {"kg": kg}
    formula = f"{txt}{desp} = {fmt(kg, 3)} kg por m²"
    resumen = [("Consumo sin desperdicio", f"{fmt(base, 3)} kg/m²")]
    if kg_saco is not None:
        s = valor_positivo(kg_saco, "el peso del saco (kg)")
        valores["saco"] = kg / s
        formula += f" = {fmt(kg / s, 4)} sacos de {fmt(s, 0)} kg"
        resumen.append(("m² por saco", fmt(s / kg, 2)))
    return [Linea("producto", "material", descripcion.strip() or nombre, "kg", valores, formula)], resumen, []
