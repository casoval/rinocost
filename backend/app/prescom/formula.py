"""De la fórmula de PRESCOM (el CFG de un .DDP) a un modelo de cálculo de RinoCost.

Un .DDP lleva su propia fórmula (ver `ddp.leer_formula`). Para que un presupuesto importado dé el MISMO precio que en
PRESCOM, RinoCost la lee y la convierte en un `ModeloCostos` en vez de suponer una estructura fija:

    · línea «*»                 → suma de los recursos del APU de ese tipo      → «<sección>.directo»
    · línea con porcentaje      → un paso: base × porcentaje / 100              → «p_<letra>»
    · línea sin porcentaje      → un total (suma de su base): no es un paso, se expande en las líneas que suma

Un total que sirve de base de un paso se reemplaza por lo que suma, así cada paso cita solo recursos y otros pasos
anteriores (lo único que el modelo de RinoCost permite). El precio de RinoCost es la suma de todas las secciones, por eso
la última línea de PRESCOM (TOTAL ITEM) tiene que sumar exactamente todas las líneas: si no, la fórmula no se puede
expresar sin cambiar el resultado y se lanza ValueError (quien llama decide qué hacer; nunca se calcula distinto).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from ..costos import ModeloCostos, pct_decimal, validar_modelo
from ..costos.modelo import Paso, Seccion

CODIGO_ESTANDAR = "prescom"
CODIGO_ARCHIVO = "prescom_archivo"

# La fórmula que trae PRESCOM 2013 de fábrica: (base, ¿es total?) de cada línea, por letra.
_ESTANDAR = {
    "A": (None, True), "B": (None, True), "C": (None, True), "D": (["A"], True), "E": (["B"], False),
    "F": (["B"], False), "G": (["B", "E", "F"], True), "H": (["B"], False), "I": (["C", "H"], True),
    "J": (["D", "G", "I"], True), "K": (["J"], False), "L": (["J"], False), "M": (["J"], False),
    "N": (["J", "K", "L", "M"], True), "O": (["N"], False), "P": (["N"], False), "Q": (["N", "O", "P"], True),
}
_TIPOS_ESTANDAR = {"A": "material", "B": "mano_obra", "C": "equipo"}
_SECCION = {"material": ("materiales", "MATERIALES"), "mano_obra": ("mano_obra", "MANO DE OBRA"),
            "equipo": ("equipo", "EQUIPO Y HERRAMIENTAS")}


def es_estandar(formula: list[dict]) -> bool:
    """¿Es la fórmula de fábrica de PRESCOM? (los porcentajes pueden ser cualquiera; lo que cuenta es la estructura)."""
    if len(formula) != len(_ESTANDAR):
        return False
    for l in formula:
        base, es_total = _ESTANDAR.get(l["letra"], (0, 0))
        if base == 0 or l["base"] != base or (l["pct"] is None) != es_total or l["tipo"] != _TIPOS_ESTANDAR.get(l["letra"]):
            return False
    return True


def resolver_vacias(formula: list[dict]) -> list[dict]:
    """Una línea sin definir que otra línea cita repite el valor de la línea anterior (así lo calcula PRESCOM; ver ddp.py).
    Se vuelve una línea real para que el modelo de RinoCost la cuente donde PRESCOM la cuenta: una copia del paso anterior
    (mismo porcentaje y base) o, si lo anterior es un total, un paso del 100 % sobre él. Las vacías que nadie cita se dejan."""
    citadas = {x for l in formula for x in (l["base"] or [])}
    salida: list[dict] = []
    for i, l in enumerate(formula):
        if l.get("vacia") and l["letra"] in citadas and i > 0:
            a = salida[i - 1]
            repite = f"{a['nombre'] or 'la línea anterior'} (repetida por una línea vacía)"
            if a["base"] is not None and a["pct"] is not None:
                l = {**l, "nombre": repite, "pct": a["pct"], "base": list(a["base"]), "vacia": False, "repite": a["letra"]}
            else:
                l = {**l, "nombre": repite, "pct": 100.0, "base": [a["letra"]], "vacia": False, "repite": a["letra"]}
        salida.append(l)
    return salida


def a_modelo(formula: list[dict]) -> ModeloCostos:
    """Traduce la fórmula del archivo a un modelo de RinoCost. ValueError si no se puede sin cambiar el resultado."""
    formula = resolver_vacias(formula)
    por = {l["letra"]: l for l in formula}
    es_recurso = lambda l: l["base"] is None
    es_paso = lambda l: l["base"] is not None and l["pct"] is not None
    codigo = lambda l: f"{_SECCION[l['tipo']][0]}.directo" if es_recurso(l) else f"p_{l['letra']}"

    memo: dict[str, list[str]] = {}

    en_curso: set[str] = set()

    def atomos(letra: str) -> list[str]:
        """Lo que realmente suma una línea: recursos y pasos (los totales se expanden)."""
        if letra not in memo:
            if letra in en_curso:
                raise ValueError(f"la línea {letra} se cita a sí misma (cálculo recursivo)")
            en_curso.add(letra)
            l = por[letra]
            memo[letra] = [codigo(l)] if (es_recurso(l) or es_paso(l)) else [a for x in l["base"] for a in atomos(x)]
            en_curso.discard(letra)
        return memo[letra]

    tipos = [l["tipo"] for l in formula if es_recurso(l)]
    if len(tipos) != len(set(tipos)):
        raise ValueError("Dos líneas suman recursos del mismo tipo.")

    # Cada paso va en la sección del recurso al que acompaña: un total que suma un solo recurso y pasos sueltos
    # («TOTAL MANO DE OBRA = B+E+F» o «E+F+O») deja esos pasos en la sección de ese recurso. Los demás, en su propia sección.
    codigos_recurso = {codigo(l): l["tipo"] for l in formula if es_recurso(l)}
    de_recurso: dict[str, str] = {}
    for l in formula:
        if l["base"] is not None and l["pct"] is None:
            ats = atomos(l["letra"])
            recursos = [a for a in dict.fromkeys(ats) if a in codigos_recurso]
            if len(recursos) == 1:
                for a in ats:
                    if a not in codigos_recurso:
                        de_recurso.setdefault(a, codigos_recurso[recursos[0]])

    # PRESCOM deja citar líneas que vienen después (solo prohíbe lo recursivo): los pasos se ordenan para que cada uno
    # solo cite recursos y pasos anteriores, que es lo que permite el modelo de RinoCost.
    pendientes = [l for l in formula if es_paso(l)]
    orden_pasos: list[dict] = []
    hechos = set(codigos_recurso)
    while pendientes:
        listo = next((l for l in pendientes if all(a in hechos for x in l["base"] for a in atomos(x))), None)
        if listo is None:
            raise ValueError("el cálculo es recursivo: unas líneas se citan entre sí")
        orden_pasos.append(listo)
        hechos.add(codigo(listo))
        pendientes.remove(listo)

    secciones: list[Seccion] = []
    por_tipo: dict[str, Seccion] = {}
    for l in formula:
        if es_recurso(l):
            cod, titulo = _SECCION[l["tipo"]]
            por_tipo[l["tipo"]] = s = Seccion(cod, titulo, l["tipo"], etiqueta_total="TOTAL " + titulo)
            secciones.append(s)
    for l in orden_pasos:
        nombres = " + ".join(por[x]["nombre"] for x in l["base"] if por[x]["nombre"])
        ayuda = f"En PRESCOM se calcula sobre: {nombres}."
        if l.get("repite"):
            ayuda = (f"En el archivo de PRESCOM esta línea está vacía y PRESCOM repite aquí el valor de «{por[l['repite']]['nombre']}»; "
                     "se reprodujo igual para que el precio coincida. " + ayuda)
        paso = Paso(f"p_{l['letra']}", f"{l['nombre'].upper()} = {{pct}}%", pct_decimal(l["pct"]),
                    [a for x in l["base"] for a in atomos(x)], ayuda=ayuda)
        if codigo(l) in de_recurso:
            por_tipo[de_recurso[codigo(l)]].pasos.append(paso)
        else:
            nombre = l["nombre"].upper()
            secciones.append(Seccion(f"s_{l['letra']}", nombre, None, [paso], etiqueta_total="TOTAL " + nombre))

    # El precio de RinoCost = suma de todas las secciones. TOTAL ITEM tiene que sumar exactamente todo eso.
    todo = sorted(codigo(l) for l in formula if es_recurso(l) or es_paso(l))
    if sorted(atomos(formula[-1]["letra"])) != todo:
        raise ValueError(f"el total final («{formula[-1]['nombre']}») no suma todas las líneas del cálculo")

    m = ModeloCostos(CODIGO_ARCHIVO, "PRESCOM (del archivo)",
                     "Fórmula y porcentajes leídos del archivo de PRESCOM; da el mismo precio que allá.", secciones, 2,
                     "Fórmula leída del archivo de PRESCOM (no es la estándar): cada concepto indica sobre qué se calcula.")
    problemas = validar_modelo(m)
    if problemas:
        raise ValueError(" | ".join(problemas))
    return m


def _pasos_expandidos(m: ModeloCostos) -> list[tuple[str, frozenset]]:
    """Cada paso del modelo con lo que realmente suma su base (una sección citada se expande en su recurso y sus pasos)."""
    secciones = {s.codigo: {*([f"{s.codigo}.directo"] if s.tipo_recurso else []), *(p.codigo for p in s.pasos)}
                 for s in m.secciones}      # una sección sin recurso (gastos generales, utilidad...) solo suma sus pasos
    return [(p.codigo, frozenset(a for r in p.base for a in secciones.get(r, {r})))
            for s in m.secciones for p in s.pasos]


def emparejar(modelo: ModeloCostos, ref: ModeloCostos) -> Optional[dict[str, str]]:
    """¿Calcula `modelo` con la misma estructura que `ref`? Mismos recursos y mismos pasos, cada uno sobre las mismas bases
    (aunque cambien los códigos, las letras, el orden o los nombres). Devuelve {código del paso en ref: código en modelo} o None.
    Solo se compara la estructura: con la misma estructura y los mismos porcentajes el precio es el mismo."""
    tipos = lambda m: sorted(x.tipo_recurso for x in m.secciones if x.tipo_recurso)
    if tipos(modelo) != tipos(ref):
        return None
    mios, suyos = _pasos_expandidos(modelo), _pasos_expandidos(ref)
    if len(mios) != len(suyos):
        return None
    directo = lambda m: {x.tipo_recurso: f"{x.codigo}.directo" for x in m.secciones if x.tipo_recurso}
    d_mio, d_ref = directo(modelo), directo(ref)
    traduccion = {d_ref[t]: d_mio[t] for t in d_ref}    # lo de ref → lo de modelo (primero los recursos, luego cada paso)
    mapa: dict[str, str] = {}
    usados: set[str] = set()
    for cod_ref, atomos_ref in suyos:
        if any(a not in traduccion for a in atomos_ref):
            return None
        esperado = frozenset(traduccion[a] for a in atomos_ref)
        hallado = next((c for c, a in mios if c not in usados and a == esperado), None)
        if hallado is None:
            return None
        mapa[cod_ref] = traduccion[cod_ref] = hallado
        usados.add(hallado)
    return mapa


def adaptar(modelo: ModeloCostos, ref: ModeloCostos) -> Optional[ModeloCostos]:
    """Una copia de `ref` con los porcentajes de `modelo`, si tienen la misma estructura; si no, None."""
    mapa = emparejar(modelo, ref)
    if mapa is None:
        return None
    de_modelo = {p.codigo: p for x in modelo.secciones for p in x.pasos}
    m = ModeloCostos.desde_dict(ref.a_dict())
    for x in m.secciones:
        for p in x.pasos:
            q = de_modelo[mapa[p.codigo]]
            p.porcentaje = q.porcentaje
            p.activo = p.activo or q.porcentaje > 0
            x.activo = x.activo or p.activo
    m.decimales = modelo.decimales
    return m
