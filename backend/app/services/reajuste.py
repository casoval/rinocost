"""Reajuste de precios, D.S. 5775. Solo calcula: nunca cambia el presupuesto contractual."""
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from openpyxl import Workbook
from . import apu as apu_srv

def D(v, que="valor"):
    try:
        d = Decimal(str(v).strip().replace(",", "."))
    except ArithmeticError:
        raise ValueError(f"{que}: «{v}» no es un número.") from None
    if not d.is_finite() or d < 0:
        raise ValueError(f"{que}: debe ser un número de 0 o más.")
    return d

def r2(v): return v.quantize(Decimal("0.01"), ROUND_HALF_UP)

def calcular(proyecto, datos: dict) -> dict:
    plazo = int(D(datos.get("plazo", ""), "Plazo inicial"))
    if plazo <= 0: raise ValueError("Indica el plazo inicial en días.")
    saldos, precios = datos.get("saldos") or {}, datos.get("precios") or {}
    litros, diesel = datos.get("litros") or {}, datos.get("diesel") or {}
    recursos, items, avisos, contrato = {}, [], [], Decimal(0)
    uso, saldo_monto, qdiesel = {}, Decimal(0), {}
    for it in (i for m in proyecto.modulos for i in m.items):
        if it.cantidad is None or it.precio_unitario is None or it.apu is None:
            avisos.append(f"Ítem {it.numero} excluido: sin cantidad, precio o APU."); continue
        cant = Decimal(str(it.cantidad)); pu = Decimal(str(it.precio_unitario))
        saldo = D(saldos.get(str(it.id), cant), f"Saldo del ítem {it.numero}")
        if saldo > cant: raise ValueError(f"Ítem {it.numero}: el saldo supera la cantidad contratada.")
        contrato += cant * pu; saldo_monto += saldo * pu
        items.append(dict(id=it.id, numero=it.numero, descripcion=it.descripcion, cantidad=str(cant), saldo=str(saldo), monto=cant * pu))
        for l in it.apu.lineas:
            if l.tipo == "mano_obra": continue  # el decreto no ajusta jornales
            if l.cantidad is None or l.precio_unitario is None:
                avisos.append(f"Ítem {it.numero}: «{l.descripcion}» incompleto."); continue
            k = apu_srv.clave_recurso(l.tipo, l.descripcion)
            q, p = Decimal(str(l.cantidad)), Decimal(str(l.precio_unitario))
            x = recursos.setdefault(k, dict(clave=k, nombre=l.descripcion, unidad=l.unidad, tipo=l.tipo, pv=p, ci=Decimal(0), inc=Decimal(0), items=set()))
            if x["pv"] != p: avisos.append(f"«{l.descripcion}» tiene precios distintos entre APU: revisa el precio base.")
            x["ci"] += saldo * q; x["inc"] += cant * q * p; x["items"].add(it.id)
            if l.tipo == "equipo": qdiesel[k] = qdiesel.get(k, 0) + saldo * q
    metodo = "diferencia" if plazo <= 540 else "polinomica"
    filas, total = [], Decimal(0)
    for k, x in recursos.items():
        e = precios.get(k) or {}
        pv = D(e["base"], "Precio base") if e.get("base") not in (None, "") else x["pv"]
        pa = D(e["actual"], "Precio actual") if e.get("actual") not in (None, "") else None
        if pa is not None:
            uso[k] = (x, pv, pa, str(e.get("fuente") or ""))
    res = dict(plazo=plazo, metodo=metodo)
    if datos.get("normativa_especifica"):
        avisos.insert(0, "Contrato con normativa específica (Disposición Adicional Quinta): la entidad puede ajustar según su normativa o aplicar los mecanismos del D.S. 5775.")
    if metodo == "diferencia":
        for k, (x, pv, pa, fuente) in uso.items():
            m = r2((pa - pv) * x["ci"]); total += m
            filas.append(dict(nombre=x["nombre"], pv=str(pv), pa=str(pa), cantidad=str(x["ci"]), monto=str(m), fuente=fuente))
        if diesel.get("base") and diesel.get("actual"):
            v = D(diesel["actual"], "Diésel actual") - D(diesel["base"], "Diésel base")
            lt = sum((q * D(litros[k], "Litros") for k, q in qdiesel.items() if litros.get(k)), Decimal(0))
            m = r2(v * lt); total += m
            filas.append(dict(nombre="Diésel oíl", pv=str(diesel["base"]), pa=str(diesel["actual"]), cantidad=str(lt), monto=str(m), fuente=str(diesel.get("fuente") or "")))
            if any((precios.get(k) or {}).get("actual") for k in litros if litros[k]):
                avisos.append("Posible doble cómputo: hay equipos con precio nuevo y además diésel.")
    else:
        # art. 7: ítems de mayor monto que en conjunto lleguen hasta el 70 %
        mayores, ac = set(), Decimal(0)
        for i in sorted(items, key=lambda i: -i["monto"]):
            if ac + i["monto"] <= contrato * Decimal("0.7"): mayores.add(i["id"]); ac += i["monto"]
        if diesel.get("base") or diesel.get("actual"):
            avisos.append("En la fórmula polinómica agrega el diésel como insumo manual.")
        entradas = [(x["nombre"], pv, pa, r2(x["inc"] / contrato * 10000) / 10000 if contrato else 0, f) for x, pv, pa, f in uso.values()]
        for k, (x, *_) in uso.items():
            if not x["items"] & mayores: avisos.append(f"«{x['nombre']}» no está en los ítems mayores (70 %).")
        for m_ in datos.get("manuales") or []:
            entradas.append((str(m_["nombre"]), D(m_["base"]), D(m_["actual"]), D(m_["w"]), ""))
        if len(entradas) > 7: raise ValueError("La fórmula admite como máximo 7 insumos (art. 6).")
        suma, p = Decimal(0), Decimal(0)
        for nombre, pv, pa, w, fuente in entradas:
            if pv == 0: raise ValueError(f"{nombre}: el precio base no puede ser 0.")
            suma += w; p += w * pa / pv
            filas.append(dict(nombre=nombre, pv=str(pv), pa=str(pa), cantidad=f"w={w}", monto="", fuente=fuente))
        if suma > 1: raise ValueError("La suma de ponderaciones supera 1.")
        coef = (1 - suma + p).quantize(Decimal("0.000001"), ROUND_HALF_UP)
        base = D(datos["monto_base"], "Monto base") if datos.get("monto_base") else saldo_monto
        total = r2(base * (coef - 1))
        res.update(a=str(1 - suma), coeficiente=str(coef), monto_base=str(r2(base)))
        avisos.append("El decreto no dice sobre qué monto se aplica P: confirma el monto base en el informe legal.")
    res.update(total=str(total), contrato=str(r2(contrato)), filas=filas, avisos=list(dict.fromkeys(avisos)),
               items=[{**i, "monto": str(r2(i["monto"]))} for i in items],
               recursos=[dict(clave=x["clave"], nombre=x["nombre"], unidad=x["unidad"], tipo=x["tipo"], pv=str(x["pv"])) for x in recursos.values()])
    return res

def excel(nombre: str, r: dict) -> bytes:
    wb = Workbook(); h = wb.active; h.title = "Reajuste DS 5775"
    def fila(v):
        h.append(v)
        for c in h[h.max_row]:
            if isinstance(c.value, str): c.data_type = "s"  # nunca como fórmula
    fila([nombre]); fila(["Método", r["metodo"], "Plazo (días)", r["plazo"]])
    if "coeficiente" in r: fila(["a", float(r["a"]), "P", float(r["coeficiente"]), "Monto base", float(r["monto_base"])])
    fila(["Insumo", "Precio base", "Precio actual", "Cantidad / w", "Monto Bs", "Fuente"])
    for f in r["filas"]:
        fila([f["nombre"], float(f["pv"]), float(f["pa"]), f["cantidad"], float(f["monto"]) if f["monto"] else None, f["fuente"]])
    fila(["Incremento", None, None, None, float(r["total"])])
    fila(["Ítem", "Descripción", "Contratado", "Saldo"])
    for i in r["items"]: fila([i["numero"], i["descripcion"], float(i["cantidad"]), float(i["saldo"])])
    for a in r["avisos"]: fila([a])
    h.column_dimensions["A"].width = h.column_dimensions["B"].width = 36
    b = BytesIO(); wb.save(b); return b.getvalue()
