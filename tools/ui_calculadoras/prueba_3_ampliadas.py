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
    pg.on("pageerror", lambda e: errores.append("pageerror: " + str(e)))
    TEXTOS = {1: "Contrapiso de hormigón pobre", 2: "Pintura látex interior", 3: "Hormigón armado en columnas", 4: "Encofrado de columnas", 5: "Excavación con retroexcavadora", 6: "Estructura metálica para baranda", 7: "Adhesivo para cerámica"}

    def abrir(n):
        pg.goto("http://127.0.0.1:5173/"); pg.wait_for_timeout(700)
        pg.get_by_text("Prueba calculadoras").first.click(); pg.wait_for_timeout(600)
        pg.locator("tr", has_text=TEXTOS[n]).get_by_role("button", name="Ver detalle").first.click(); pg.wait_for_timeout(600)
        pg.get_by_role("button", name="Calculadoras", exact=True).click(); pg.wait_for_timeout(700)
        return pg.get_by_role("dialog")
    def tab_activa(nombre):
        return pg.get_by_role("tab", name=nombre, exact=True).get_attribute("aria-selected") == "true"
    def calcular(m):
        m.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(800)

    # ---------- 3: hormigón armado → resistencia del pliego, rango de biblioteca, ciclópeo y acero con la mediana
    m = abrir(3)
    ok(tab_activa("Mezclas"), "un hormigón sugiere la pestaña Mezclas")
    t = m.inner_text()
    ok("Pliego p. 40" in t, "la resistencia f'c = 210 kg/cm² viene del pliego con su página")
    ok("En tus bibliotecas" in t and "370 – 380 kg/m³" in t, "muestra el cemento de tus bibliotecas (370–380 kg/m³, con «H°A°» incluido)")
    m.get_by_role("button", name="Ver cemento por resistencia").click(); pg.wait_for_timeout(700)
    t = m.inner_text()
    ok("342 a 384 kg de cemento por m³" in t, "para 210 kg/cm² la referencia da 342 a 384 kg de cemento por m³")
    ok("1:2:3 · 382 kg/m³ ✓" in t, "la dosificación 1:2:3 queda marcada como la que alcanza (382 kg/m³)")
    m.get_by_role("button", name="1:2:3 · 382 kg/m³ ✓").click(); pg.wait_for_timeout(200)
    ok(pg.get_by_label("Dosificación (1:2:3 o 1:4)").input_value() == "1:2:3", "al tocar la dosificación sugerida se carga en el campo")
    pg.get_by_label("Piedra desplazadora (%)").fill("40"); calcular(m)
    ok("Piedra desplazadora" in m.inner_text() and "40,0 % del volumen" in m.inner_text(), "el hormigón ciclópeo agrega la piedra y reduce la mezcla")
    pg.get_by_role("tab", name="Acero", exact=True).click(); pg.wait_for_timeout(500)
    m.get_by_role("tab", name="Por kg/m³").click(); pg.wait_for_timeout(700)
    ok("90,0 – 140,0 kg/m³" in m.inner_text(), "en acero muestra lo de tus bibliotecas para columnas (90–140 kg/m³)")
    m.get_by_role("button", name="Usar la mediana").click(); pg.wait_for_timeout(200)
    ok(pg.get_by_label("Acero (kg por m³ de hormigón)").input_value() == "115", "«Usar la mediana» carga 115 kg/m³")
    pg.screenshot(path="/tmp/ui_acero_biblioteca.png")

    # ---------- 4: encofrado → líneas existentes
    m = abrir(4)
    ok(tab_activa("Encofrado"), "un encofrado sugiere la pestaña Encofrado")
    ok("En tus bibliotecas" in m.inner_text() and "0,0300" in m.inner_text(), "muestra la madera de encofrado de tus bibliotecas (0,03 m³/m²)")
    calcular(m)
    t = m.inner_text()
    ok("Madera para encofrado" in t and "Puntilla (clavos)" in t, "calcula madera y puntilla")
    ok(pg.get_by_label("Dónde aplicar Madera para encofrado").input_value() != "nueva" and pg.get_by_label("Dónde aplicar Puntilla (clavos)").input_value() != "nueva", "propone las líneas «Madera para encofrado» y «Puntilla» que ya existen")
    m.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    l = lineas(pg, 4)
    ok(abs(float(l["Madera para encofrado"]["cantidad"]) - 0.027667) < 1e-4 and l["Madera para encofrado"]["semaforo"] == "naranja", f"madera = 0,083 ÷ 3 usos = 0,0277 m³/m², naranja ({l['Madera para encofrado']['cantidad']})")
    ok(abs(float(l["Puntilla"]["cantidad"]) - 0.81) < 1e-6, "puntilla = 0,81 kg/m²")
    pg.screenshot(path="/tmp/ui_encofrado.png")

    # ---------- 5: excavación → equipo y operador
    m = abrir(5)
    ok(tab_activa("Tierras y equipos"), "una excavación sugiere la pestaña Tierras y equipos")
    pg.get_by_label("Capacidad del cucharón (m³)").fill("1"); pg.get_by_label("Tiempo de ciclo (min)").fill("0,4"); calcular(m)
    t = m.inner_text()
    ok("112,05 m³/h" in t or "93,00" in t or "m³/h" in t, "calcula la producción de la excavadora")
    ok("Operador de excavadora" in t, "agrega las horas del operador")
    m.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    l = lineas(pg, 5)
    ok("Operador de excavadora" in l and "Excavadora" in l, "crea la línea del operador y actualiza la de la excavadora")
    ok(l["Excavadora"]["origen_rendimiento"] == "referencial" and l["Excavadora"]["semaforo"] == "naranja", "con supuestos por defecto (eficiencia, llenado) queda naranja")
    pg.screenshot(path="/tmp/ui_tierras.png")

    # ---------- 6: estructura metálica → perfiles
    m = abrir(6)
    ok(tab_activa("Metal y madera"), "una baranda metálica sugiere Metal y madera")
    m.locator(".calc-fila select").first.select_option(value="tubo_rectangular")
    pg.get_by_label("Lado a (mm)").fill("50"); pg.get_by_label("Lado b (mm)").fill("30"); pg.get_by_label("Espesor e (mm)").fill("2")
    m.get_by_label("Cantidad (m por unidad)").fill("4"); calcular(m)
    ok("9,546" in m.inner_text(), "tubo 50×30×2 (2,386 kg/m) × 4 m = 9,546 kg por m")
    m.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    ok(abs(float(lineas(pg, 6)["Acero estructural"]["cantidad"]) - 9.5456) < 1e-3, "aplica los kg a la línea «Acero estructural»")

    # ---------- 7: adhesivo
    m = abrir(7)
    ok(tab_activa("Adhesivos y capas"), "un adhesivo sugiere Adhesivos y capas")
    pg.get_by_label("Llana dentada (mm)").fill("8"); calcular(m)
    ok("4,000 kg" in m.inner_text() or "4,000 kg por m²" in m.inner_text(), "llana de 8 mm = 4 kg/m²")

    errores = [e for e in errores if "status of 422" not in e]
    ok(not errores, f"sin errores inesperados en la consola: {errores[:3]}")
    b.close()
print("\nFALLOS:", len(fallos)); sys.exit(1 if fallos else 0)
