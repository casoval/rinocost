import sys
from playwright.sync_api import sync_playwright
fallos = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: fallos.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 950})
    errores = []
    pg.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errores.append("pageerror: " + str(e)))
    pg.goto("http://127.0.0.1:5173/"); pg.wait_for_timeout(900)
    ok("Prueba calculadoras" in pg.inner_text("body"), "carga la lista de proyectos")
    pg.get_by_text("Prueba calculadoras").first.click(); pg.wait_for_timeout(800)
    for tab in ("Presupuesto", "Armar APU", "Recursos y precios", "Cálculo", "Cronograma", "Avisos"):
        t = pg.get_by_role("tab", name=tab)
        if t.count():
            t.first.click(); pg.wait_for_timeout(500)
            ok(len(pg.inner_text("body")) > 200, f"pestaña «{tab}» se muestra")
        else:
            print(f"(sin pestaña «{tab}» con ese nombre)")
    pg.get_by_role("tab", name="Presupuesto").first.click(); pg.wait_for_timeout(400)
    fila = pg.locator("tr", has_text="Contrapiso de hormigón pobre")
    # hoja B-2 del ítem (la corrección de rendimiento): abre y carga rápido
    fila.get_by_role("button", name="Hoja B-2").first.click(); pg.wait_for_timeout(1200)
    ok(pg.get_by_role("dialog").count() > 0 and "B-2" in pg.get_by_role("dialog").inner_text(), "la hoja B-2 abre y muestra el ítem")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    # detalle del ítem: sigue mostrando sus botones de antes y el nuevo
    fila.get_by_role("button", name="Ver detalle").first.click(); pg.wait_for_timeout(600)
    ok(pg.get_by_role("button", name="Ver hoja B-2").count() > 0, "el detalle conserva el botón «Ver hoja B-2»")
    ok(pg.get_by_role("button", name="Calculadoras", exact=True).count() > 0, "el detalle tiene el botón «Calculadoras»")
    errores = [e for e in errores if "status of 422" not in e]
    ok(not errores, f"sin errores en la consola: {errores[:3]}")
    b.close()
print("FALLOS:", len(fallos)); sys.exit(1 if fallos else 0)
