import json, re, sys
from playwright.sync_api import sync_playwright

fallos = []
def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fallos.append(msg)

def proyecto(pg):
    return json.loads(pg.request.get("http://127.0.0.1:5173/api/proyectos/1").text())
def lineas(pg, numero):
    for m in proyecto(pg)["modulos"]:
        for it in m["items"]:
            if it["numero"] == numero:
                return {l["descripcion"]: l for l in it["apu"]["lineas"]}

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 950})
    errores_consola = []
    pg.on("console", lambda m: errores_consola.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores_consola.append(str(e)))
    pg.goto("http://127.0.0.1:5173/"); pg.wait_for_timeout(1000)
    pg.get_by_text("Prueba calculadoras").first.click(); pg.wait_for_timeout(800)
    pg.get_by_text("Contrapiso de hormigón pobre").first.click(); pg.wait_for_timeout(500)
    pg.get_by_role("button", name="Ver detalle").first.click(); pg.wait_for_timeout(600)

    # ---------- 1. Mezclas con datos del pliego
    pg.get_by_role("button", name="Calculadoras", exact=True).click(); pg.wait_for_timeout(500)
    modal = pg.get_by_role("dialog")
    ok(modal.is_visible(), "se abre la ventana de calculadoras")
    ok(pg.get_by_role("tab", name="Mezclas").get_attribute("aria-selected") == "true", "para un contrapiso de hormigón sugiere la pestaña Mezclas")
    ok(pg.get_by_label("Dosificación (1:2:3 o 1:4)").input_value() == "1:2:3", "precarga la dosificación del pliego (1:2:3)")
    ok(pg.get_by_label("Espesor (m)").input_value() == "0.05", "precarga el espesor del pliego (5 cm = 0,05 m)")
    ok("Pliego p. 12" in modal.inner_text(), "muestra de qué página del pliego salió")
    ok("350 kg de cemento por m³" in modal.inner_text(), "avisa el cemento mínimo del pliego")
    modal.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(800)
    t = modal.inner_text()
    ok("Cemento portland" in t and "Arena" in t and "Grava" in t, "calcula cemento, arena y grava")
    ok("por defecto" in t, "marca los supuestos por defecto")
    ok("entre" in t, "muestra el rango de los supuestos por defecto")
    pg.screenshot(path="/tmp/ui_mezcla.png")
    modal.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    ok("Se aplicaron 3 línea(s)" in modal.inner_text(), "aplica 3 líneas al APU")
    l = lineas(pg, 1)
    ok(l["Cemento portland"]["origen_rendimiento"] == "referencial" and l["Cemento portland"]["semaforo"] == "naranja", "con supuestos por defecto la línea queda naranja (estimación)")
    ok(abs(float(l["Cemento portland"]["cantidad"]) - 0.381833) < 1e-4, f"cemento = 0,382 bolsas/m² (obtuvo {l['Cemento portland']['cantidad']})")
    ok(l["Arena"]["formula"] and "supuestos por defecto" in l["Arena"]["formula"], "guarda la fórmula en la línea")

    # confirmar supuestos → verde
    modal.get_by_role("button", name="Confirmar estos supuestos como míos").click(); pg.wait_for_timeout(800)
    ok("todos tuyos o del pliego" in modal.inner_text(), "al confirmar, los supuestos pasan a ser del usuario")
    modal.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    l = lineas(pg, 1)
    ok(l["Cemento portland"]["origen_rendimiento"] == "calculado" and l["Cemento portland"]["semaforo"] == "verde", "confirmados, la línea queda verde (calculado)")

    # ---------- 2. Cuadrilla con rendimiento del pliego
    pg.get_by_role("tab", name="Cuadrilla").click(); pg.wait_for_timeout(400)
    ok(pg.get_by_label("Producción (m2 por jornada)").input_value() == "12", "precarga la producción declarada en el pliego (12 m²/jornada)")
    pg.get_by_label("Oficio").first.fill("Peón"); pg.get_by_label("Personas").first.fill("2")
    modal.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    ok("1,3333" in modal.inner_text(), "2 personas × 8 h ÷ 12 m²/jornada = 1,3333 hr/m²")
    pg.screenshot(path="/tmp/ui_cuadrilla.png")
    modal.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    l = lineas(pg, 1)
    ok(abs(float(l["Peón"]["cantidad"]) - 1.333333) < 1e-4 and l["Peón"]["origen_rendimiento"] == "calculado", "aplica las horas-hombre a la línea Peón")

    # ---------- 3. Piezas: línea nueva
    pg.get_by_role("tab", name="Piezas y muros").click(); pg.wait_for_timeout(400)
    pg.get_by_label("Largo de la pieza (mm)").fill("300"); pg.get_by_label("Ancho (mm)", exact=True).fill("300"); pg.get_by_label("Junta (mm)").fill("3")
    modal.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(700)
    ok("11,981" in modal.inner_text(), "cerámica 30×30 con junta 3 mm y 10 % de desperdicio = 11,981 piezas/m²")
    modal.get_by_role("button", name="Aplicar al APU").click(); pg.wait_for_timeout(900)
    ok("Pieza" in lineas(pg, 1), "agrega la línea nueva «Pieza» al APU")
    pg.screenshot(path="/tmp/ui_piezas.png")

    # ---------- 4. Razón entre recursos
    pg.get_by_role("tab", name="Razón entre recursos").click(); pg.wait_for_timeout(400)
    modal.get_by_label("Tomar la base de la línea").select_option(label=re.compile(r"Arena")) if False else None
    pg.get_by_label("Cantidad base", exact=True).fill("100"); pg.get_by_label("Factor (cantidad por unidad de la base)").fill("0.02")
    pg.get_by_label("Recurso que resulta").fill("Alambre de amarre"); pg.get_by_label("Unidad", exact=True).fill("kg")
    modal.get_by_role("button", name="Calcular", exact=True).click(); pg.wait_for_timeout(600)
    ok("2,0000 kg" in modal.inner_text(), "razón: 100 × 0,02 = 2 kg")

    # ---------- 5. Pintura (otro ítem)
    pg.get_by_role("button", name="Cerrar ✕").click(); pg.wait_for_timeout(300)
    ok(not pg.get_by_role("dialog").is_visible(), "se cierra la ventana")
    ok(not errores_consola, f"sin errores en la consola del navegador: {errores_consola[:3]}")
    b.close()
print("\nFALLOS:", len(fallos)); sys.exit(1 if fallos else 0)
