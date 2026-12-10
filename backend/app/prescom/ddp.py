"""Lector/escritor de presupuestos PRESCOM 2013 (.DDP).

Un .DDP es un ZIP con archivos binarios de registros fijos (cp1252, little-endian):
  PRE 460 b/ítem | IND 92 b/insumo | DAT 8 b (id, float32) | CFG 73 b/línea
  GRP 31 b/grupo | MOD 50 b/módulo | TIE 66 b/módulo | STT datos generales
Especificaciones técnicas: <nombre>_ET/00001.RTF (número = posición del ítem).
Al importar NO se leen empresa, logo, sello ni cliente: solo el presupuesto.
Probado con archivos de 1 y 7 módulos.

El CFG (73 bytes por línea) es la FÓRMULA de cálculo del precio unitario: cada línea trae su nombre [0:50], su porcentaje
f32 [50:54] (negativo = es un total, no un porcentaje), la expresión base [54:69] («B+E+F»; «*» = suma de los recursos del
APU) y un código [69:73]. Las letras de las bases son la posición de la línea (A = 1.ª línea, B = 2.ª…). Leer la fórmula del
archivo, en vez de suponerla, es lo que permite que cualquier configuración dé el mismo precio que en PRESCOM.
"""
import datetime, io, os, re, struct, zipfile

PLANTILLA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plantilla_limpia.DDP")
RUTA_ET = re.compile(r"_ET/(\d+)\.RTF$", re.I)

ENC = "cp1252"
SECCIONES = (("material", 0, 30), ("mano_obra", 30, 10), ("equipo", 40, 20))
LETRA = {"material": "M", "mano_obra": "O", "equipo": "E"}
TIPO = {v: k for k, v in LETRA.items()}
# Qué recurso suma cada línea «*»: se deduce del NOMBRE de la línea («MATERIAL», «OBRERO», «Mano de Obra:», «Equipo y Maquinaria:»…).
# El código numérico de la línea NO sirve: cambia de un archivo a otro (1/4/2 en uno, 0xFFFF0001/2/3 en otro).
_NOMBRE_RECURSO = (("material", "material"), ("obrero", "mano_obra"), ("obra", "mano_obra"), ("mano", "mano_obra"),
                   ("equip", "equipo"), ("maquin", "equipo"))


def _tipo_recurso(nombre: str):
    n = nombre.lower()
    return next((t for palabra, t in _NOMBRE_RECURSO if palabra in n), None)
PCT = {"mo_indirecta": 4, "beneficios": 5, "herramientas": 7, "imprevistos": 10,
       "gastos_generales": 11, "utilidad": 12, "iva": 14, "it": 15}


def _txt(b):
    return b.decode(ENC, "replace").rstrip(" \0")

def _fix(s, n):
    return str(s or "").encode(ENC, "replace")[:n].ljust(n, b" ")

def _f32(v):
    return float(f"{v:.7g}")

def _chunks(b, n):
    return [b[i:i + n] for i in range(0, len(b), n)]

def _abrir(src):
    z = zipfile.ZipFile(io.BytesIO(src) if isinstance(src, bytes) else src)
    files = {}
    for info in z.infolist():
        ext = info.filename.rsplit(".", 1)[-1].upper()
        if ext not in ("JPG", "RTF"):
            files[ext] = (info.filename, z.read(info))
    return z, files


def _decimales(stt: bytes):
    """Decimales que configura el proyecto: (rendimiento, precio, importe), tres enteros de 16 bits en STT[712:718] (4,3,4 de
    fábrica; 2,2,2 en un proyecto a centavos). Que el tercero sea el del importe de cada línea del APU es una DEDUCCIÓN con dos
    configuraciones distintas vistas: por eso la importación comprueba los precios. None si el dato no es creíble."""
    if len(stt) < 718:
        return None
    r, p, i = struct.unpack_from("<3H", stt, 712)
    return {"rendimiento": r, "precio": p, "importe": i} if max(r, p, i) <= 6 else None


def leer_formula(cfg: bytes) -> list[dict]:
    """La fórmula del CFG como lista de líneas {letra, nombre, pct, base, tipo}.
    pct = None: la línea es un total (suma de su base). base = None: la línea suma los recursos de un tipo.
    Lanza ValueError si el CFG no tiene el formato conocido (así nunca se calcula con una fórmula mal leída)."""
    registros = _chunks(cfg, 73)
    if not registros or len(cfg) % 73 or len(registros) > 26:
        raise ValueError("El CFG no tiene el tamaño esperado.")
    lineas = []
    for i, r in enumerate(registros):
        letra, nombre = chr(65 + i), _txt(r[0:50])
        base, pct = _txt(r[54:69]).strip(), _f32(struct.unpack_from("<f", r, 50)[0])
        if base == "*":
            tipo = _tipo_recurso(nombre)
            if tipo is None:
                raise ValueError(f"La línea {letra} («{nombre}») suma recursos de un tipo desconocido.")
            lineas.append({"letra": letra, "nombre": nombre, "pct": None, "base": None, "tipo": tipo})
            continue
        if base == "" and not nombre.strip() and pct < 0:   # una línea sin usar: vale 0 donde otra la cite
            lineas.append({"letra": letra, "nombre": "", "pct": None, "base": [], "tipo": None, "vacia": True})
            continue
        if not re.fullmatch(r"[A-Z](\+[A-Z])*", base):
            raise ValueError(f"La línea {letra} («{nombre}») tiene una base que no se entiende: «{base}».")
        if not set(base.split("+")) <= {chr(65 + k) for k in range(len(registros))}:
            raise ValueError(f"La línea {letra} («{nombre}») cita una línea que no existe: «{base}».")
        lineas.append({"letra": letra, "nombre": nombre, "pct": None if pct < 0 else pct, "base": base.split("+"), "tipo": None})
    tipos = sorted(l["tipo"] for l in lineas if l["tipo"])
    if tipos != ["equipo", "mano_obra", "material"]:
        raise ValueError("El CFG no tiene exactamente una línea de materiales, una de mano de obra y una de equipo.")
    # PRESCOM permite citar líneas que vienen después (p. ej. «TOTAL MANO DE OBRA = E+F+O»); solo prohíbe lo recursivo.
    por = {l["letra"]: l for l in lineas}
    estado: dict[str, int] = {}

    def visitar(letra: str) -> None:
        if estado.get(letra) == 2:
            return
        if estado.get(letra) == 1:
            raise ValueError(f"La línea {letra} («{por[letra]['nombre']}») se cita a sí misma (cálculo recursivo).")
        estado[letra] = 1
        for x in por[letra]["base"] or []:
            visitar(x)
        estado[letra] = 2

    for l in lineas:
        visitar(l["letra"])
    return lineas


def leer_ddp(src):
    """src: ruta o bytes. Devuelve un dict serializable a JSON."""
    z, f = _abrir(src)
    et = {int(m[1]): z.read(n).decode("latin-1").rstrip("\0")
          for n in z.namelist() if (m := RUTA_ET.search(n))}
    d = {k: v[1] for k, v in f.items()}
    cfg = _chunks(d["CFG"], 73)
    pct = {k: _f32(struct.unpack_from("<f", cfg[i], 50)[0]) for k, i in PCT.items()}
    dat = [struct.unpack("<If", r) for r in _chunks(d["DAT"], 8)]

    grupos = [_txt(r[1:31]) for r in _chunks(d.get("GRP", b""), 31)]
    grupo = lambda n: grupos[n - 1] if 0 < n <= len(grupos) else ""

    insumos = {}
    for i, r in enumerate(_chunks(d["IND"], 92), 1):
        ptr = struct.unpack_from("<I", r, 88)[0]
        insumos[i] = {"id": i, "tipo": TIPO[_txt(r[2:3])], "nombre": _txt(r[3:73]),
                      "unidad": _txt(r[75:80]), "precio": _f32(dat[ptr - 1][1]),
                      "grupo": grupo(struct.unpack_from("<H", r, 73)[0])}

    modulos = [_txt(r) for r in _chunks(d["MOD"], 50)]

    items = []
    for n, r in enumerate(_chunks(d["PRE"], 460), 1):
        mod, grp = struct.unpack_from("<H", r, 2)[0] - 1, struct.unpack_from("<H", r, 74)[0]
        ptr = struct.unpack_from("<I", r, 81)[0]
        apu = []
        for _, ini, cupo in SECCIONES:
            for rid, cant in dat[ptr - 1 + ini: ptr - 1 + ini + cupo]:
                if rid:
                    apu.append({"insumo_id": rid, "rendimiento": _f32(cant)})
        items.append({
            "modulo": modulos[mod] if 0 <= mod < len(modulos) else "",
            "grupo": grupo(grp), "especificacion_rtf": et.get(n, ""),
            "descripcion": _txt(r[4:74]), "unidad": _txt(r[76:81]),
            "cantidad": struct.unpack_from("<d", r, 85)[0],
            "precio_unitario": struct.unpack_from("<d", r, 108)[0],
            "apu": apu})

    try:
        formula, formula_error = leer_formula(d["CFG"]), None
    except ValueError as e:
        formula, formula_error = None, str(e)
    s = d["STT"]
    return {"proyecto": _txt(s[0:130]), "porcentajes": pct, "formula": formula, "formula_error": formula_error,
            "decimales": _decimales(s),
            "modulos": modulos, "insumos": list(insumos.values()), "items": items}


def precio_unitario(apu, insumos, p):
    """Devuelve (total, materiales, mano_obra, equipo) con la fórmula del .CFG."""
    s = {"material": 0.0, "mano_obra": 0.0, "equipo": 0.0}
    for a in apu:
        x = insumos[a["insumo_id"]]
        s[x["tipo"]] += a["rendimiento"] * x["precio"]
    a, b, c = s["material"], s["mano_obra"], s["equipo"]
    mo = b * (1 + (p["mo_indirecta"] + p["beneficios"]) / 100)
    eq = c + b * p["herramientas"] / 100          # herramientas: % sobre B
    sub = a + mo + eq
    parcial = sub * (1 + (p["imprevistos"] + p["gastos_generales"] + p["utilidad"]) / 100)
    total = parcial * (1 + (p["iva"] + p["it"]) / 100)
    return round(total, 2), a, b, c


def escribir_ddp(data, destino, nombre="PRESUPUESTO", plantilla=PLANTILLA):
    """data: mismo formato que leer_ddp(). destino: ruta o BytesIO."""
    z, f = _abrir(plantilla)
    d = {k: v[1] for k, v in f.items()}
    insumos = {x["id"]: x for x in data["insumos"]}
    orden = {old: new for new, old in enumerate(insumos, 1)}   # ids 1..N

    cfg = [bytearray(r) for r in _chunks(d["CFG"], 73)]
    for k, i in PCT.items():
        struct.pack_into("<f", cfg[i], 50, data["porcentajes"][k])

    fecha = (datetime.date.today() - datetime.date(1899, 12, 30)).days
    tc = struct.unpack_from("<f", d["STT"], 200)[0] or 1.0   # tipo de cambio

    modulos = list(dict.fromkeys(data.get("modulos") or [i["modulo"] for i in data["items"]]))
    claves = [("I", i["grupo"]) for i in data["items"] if i.get("grupo")]
    claves += [(LETRA[x["tipo"]], x["grupo"]) for x in insumos.values() if x.get("grupo")]
    grupos = list(dict.fromkeys(claves))
    ngrupo = lambda letra, g: grupos.index((letra, g)) + 1 if g else 0
    items = sorted(data["items"], key=lambda i: modulos.index(i["modulo"]))
    dat, pre, ptr_precio, posicion = [], [], {}, {}

    def poner_precio(old):
        if old not in ptr_precio:
            dat.append((orden[old], insumos[old]["precio"]))
            ptr_precio[old] = len(dat)

    for n, it in enumerate(items, 1):
        ptr = len(dat) + 1
        bloque = [(0, 0.0)] * 60
        for tipo, ini, cap in SECCIONES:
            filas = [a for a in it["apu"] if insumos[a["insumo_id"]]["tipo"] == tipo]
            if len(filas) > cap:
                raise ValueError(f"'{it['descripcion']}': PRESCOM admite {cap} de {tipo}")
            for j, a in enumerate(filas):
                bloque[ini + j] = (orden[a["insumo_id"]], a["rendimiento"])
        dat += bloque
        for a in it["apu"]:
            poner_precio(a["insumo_id"])

        total, a_, b_, c_ = precio_unitario(it["apu"], insumos, data["porcentajes"])
        horas = [a["rendimiento"] for a in it["apu"]
                 if insumos[a["insumo_id"]]["tipo"] != "material"]
        r = bytearray(460)
        mod = modulos.index(it["modulo"])
        struct.pack_into("<HH", r, 0, 0, mod + 1)
        posicion[mod] = posicion.get(mod, 0) + 1
        r[4:74] = _fix(it["descripcion"], 70)
        struct.pack_into("<H", r, 74, ngrupo("I", it.get("grupo")))
        r[76:81] = _fix(it["unidad"], 5)
        struct.pack_into("<I", r, 81, ptr)
        struct.pack_into("<d", r, 85, it["cantidad"])
        r[93:108] = b" " * 15
        struct.pack_into("<9d", r, 108, total, a_, b_, c_, total / tc, a_ / tc, b_ / tc,
                         c_ / tc, sum(horas) / len(horas) if horas else 0)
        struct.pack_into("<H", r, 180, 1)
        r[182:438] = b" " * 256
        struct.pack_into("<ddhHH", r, 438, fecha, fecha, posicion[mod] - 1 or -1, n, n)
        pre.append(bytes(r))

    ind = []
    for old, x in insumos.items():
        poner_precio(old)                                  # insumos sin usar
        ind.append(struct.pack("<H", 0) + LETRA[x["tipo"]].encode() + _fix(x["nombre"], 70)
                   + struct.pack("<H", ngrupo(LETRA[x["tipo"]], x.get("grupo"))) + _fix(x["unidad"], 5) + struct.pack("<dI", fecha, ptr_precio[old]))

    stt = bytearray(d["STT"])
    stt[0:130] = _fix(data["proyecto"], 130)
    stt[130:190] = _fix(data.get("cliente"), 60)

    nuevos = {
        "PRE": b"".join(pre), "IND": b"".join(ind), "CFG": b"".join(cfg), "STT": bytes(stt),
        "DAT": b"".join(struct.pack("<If", *x) for x in dat),
        "GRP": b"".join(t.encode() + _fix(g, 30) for t, g in grupos),
        "MOD": b"".join(_fix(m, 50) for m in modulos),
        "TIE": b"".join(_fix(m, 50) + struct.pack("<dd", fecha, fecha) for m in modulos),
    }
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as out:
        for info in z.infolist():
            ruta, ext = info.filename, info.filename.rsplit(".", 1)[-1].upper()
            if RUTA_ET.search(ruta):
                continue
            cont = nuevos.get(ext) if ext != "JPG" else None
            if cont is None:
                cont = z.read(info)
            if ext != "JPG":
                ruta = f"{ruta.rsplit('/', 1)[0]}/{nombre.upper()}.{ext}"
            out.writestr(ruta, cont)
        carpeta = z.infolist()[0].filename.rsplit("/", 1)[0]
        for n, it in enumerate(items, 1):
            if it.get("especificacion_rtf"):
                out.writestr(f"{carpeta}/{nombre}_ET/{n:05d}.RTF",
                             it["especificacion_rtf"].encode("latin-1", "replace") + b"\0")
