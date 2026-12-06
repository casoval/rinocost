import json, sys
from playwright.sync_api import sync_playwright

fallos = []
def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fallos.append(msg)
def lineas(pg, numero):
    for m in json.loads(pg.request.get("http://127.0.0.1:5173/api/proyectos/1").text())["modulos"]:
        for it in m["items"]:
            if it["numero"] == numero:
                return {l["descripcion"]: l for l in it["apu"]["lineas"]}

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 950})
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.goto("http://127.0.0.1:5173/"); pg.wait_for_timeout(1000)

    def abrir(n):
        pg.goto("http://127.0.0.1:5173/"); pg.wait_for_timeout(700)
        pg.get_by_text("Prueba calculadoras").first.click(); pg.wait_for_timeout(600)
        fila = pg.locator("tr", has_text={1: "Contrapiso de hormigón pobre", 2: "Pintura látex interior", 3: "Hormigón armado en columnas"}[n])
        fila.get_by_role("button", name="Ver detalle").first.click(); pg.wait_for_timeout(600)
        pg.get_by_role("button", name="Calculadoras", exact=True).click(); pg.wait_for_timeout(500)
        return pg.get_by_role("dialog")

    # ---------- Pintura: rendimiento del pliego en galones
    m = abrir(2)
    ok(pg.get_by_role("tab", name="Pintura y cobertura").get_attribute("aria-selected") == "true", "para una pintura sugiere la pestaña Pintura y cobertura")
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    t = m.inner_text()
    ok("Pliego p. 31" in t, "el rendimiento (40 m²/galón = 10,567 m²/l) viene del pliego, con su página")
    ok("0,0550 gal" in t.replace("0,055 gal", "0,0550 gal") or "0,055" in t, "2 manos ÷ 10,567 m²/l × 1,10 = 0,055 gal/m²")
    ok("manos" in t and "por defecto" in t, "manos y desperdicio quedan como supuestos por defecto")
    m.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(800)
    l = lineas(pg, 2)["Pintura látex"]
    ok(abs(float(l["cantidad"]) - 0.054999) < 2e-4 and l["origen_rendimiento"] == "referencial" and l["semaforo"] == "naranja", f"aplica a la línea en galones y queda naranja (cantidad {l['cantidad']})")
    pg.get_by_role("button", name="Cerrar ✕").click(); pg.wait_for_timeout(300)

    # ---------- Hormigón armado en m³: error sin dosificación, unidad incompatible, acero
    m = abrir(3)
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(600)
    ok("La dosificación debe escribirse como" in m.inner_text(), "sin dosificación muestra el mensaje de error del servidor")
    pg.get_by_label("Dosificación (1:2:3 o 1:4)").fill("1:2:3")
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    ok(pg.get_by_label("Dónde aplicar Cemento portland").input_value() != "nueva", "el cemento propone la línea «Cemento portland» que ya existe")
    sel = pg.get_by_label("Dónde aplicar Arena")
    sel.select_option(label="Línea: Fierro corrugado (kg)"); pg.wait_for_timeout(300)
    ok("elige otra línea o cambia su unidad" in m.inner_text(), "si la unidad no coincide (arena en m³ → línea en kg) lo avisa y no aplica")
    sel.select_option(label="No aplicar"); pg.get_by_label("Dónde aplicar Grava").select_option(label="No aplicar")
    m.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(800)
    l = lineas(pg, 3)["Cemento portland"]
    ok(abs(float(l["cantidad"]) - 381.833333) < 1e-3, f"cemento en kg/m³ = 381,8 (obtuvo {l['cantidad']})")
    ok(float(lineas(pg, 3)["Fierro corrugado"]["cantidad"]) == 90.0, "no tocó la línea de fierro")
    pg.get_by_role("tab", name="Acero").click(); pg.wait_for_timeout(400)
    pg.get_by_label("Elemento", exact=True).first.fill("C1"); pg.get_by_label("Barras").fill("8"); pg.get_by_label("Largo").fill("3,2"); pg.get_by_label("Piezas").fill("4")
    ok(pg.get_by_label("Cantidad del ítem (m3)").input_value() == "15.17", "la cantidad del ítem se muestra limpia (15.17)")
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    ok("90,91 kg" in m.inner_text(), "planilla: 8 barras Ø12 de 3,2 m × 4 piezas = 90,91 kg")
    m.get_by_role("button", name="Aplicar 5,993").click(); pg.wait_for_timeout(800)
    l = lineas(pg, 3)["Fierro corrugado"]
    ok(abs(float(l["cantidad"]) - 5.993) < 1e-3 and l["origen_rendimiento"] == "calculado" and l["semaforo"] == "verde", f"el acero se aplica verde con su fórmula ({l['cantidad']})")
    pg.get_by_role("button", name="Cerrar ✕").click(); pg.wait_for_timeout(300)

    # ---------- Piezas: muro compuesto y perfiles
    m = abrir(1)
    pg.get_by_role("tab", name="Piezas y muros").click(); pg.wait_for_timeout(300)
    pg.get_by_role("tab", name="Muro de ladrillo o bloque").click(); pg.wait_for_timeout(300)
    pg.get_by_label("Largo (mm)").fill("250"); pg.get_by_label("Ancho (mm)", exact=True).fill("120"); pg.get_by_label("Alto (mm)").fill("60")
    m.get_by_label("Calcular también el cemento y la arena del mortero de junta").check()
    ok(pg.get_by_label("Dosificación del mortero").input_value() == "1:2:3", "el mortero del muro toma la dosificación del pliego")
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    t = m.inner_text()
    ok("Mortero de junta" in t and "(mortero de junta)" in t, "muro: ladrillos, mortero de junta, y su cemento y arena")
    ok("54,945" in t, "ladrillos por m² = 54,945 (250×60 con junta 10)")
    pg.get_by_role("tab", name="Perfiles por separación").click(); pg.wait_for_timeout(300)
    pg.get_by_label("Separación (m)").fill("0,6")
    m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(600)
    ok("1,667" in m.inner_text(), "perfiles a 0,6 m = 1,667 m/m²")

    # ---------- tema oscuro
    pg.get_by_role("button", name="Cerrar ✕").click(); pg.wait_for_timeout(300)
    pg.get_by_text("Oscuro", exact=True).first.click(); pg.wait_for_timeout(300)
    pg.get_by_role("button", name="Calculadoras", exact=True).click(); pg.wait_for_timeout(500)
    pg.get_by_role("tab", name="Mezclas").click(); pg.wait_for_timeout(300)
    pg.get_by_role("dialog").get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    pg.screenshot(path="/tmp/ui_oscuro.png")
    errores = [e for e in errores if "status of 422" not in e]  # el 422 es el error de validación que provoqué a propósito
    ok(not errores, f"sin errores inesperados en la consola: {errores[:3]}")
    b.close()
print("\nFALLOS:", len(fallos)); sys.exit(1 if fallos else 0)
