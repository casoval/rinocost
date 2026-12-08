# Prueba de pantalla de las calculadoras

Maneja la app en un Chromium sin ventana (Playwright) como lo haría una persona: abre un ítem, carga lo que dice el pliego, calcula,
aplica al APU y comprueba en la API que quedó guardado (cantidad, origen, fórmula y color del semáforo).

Requisitos: `pip install playwright uvicorn` (y un Chromium para Playwright), y `npm install` en `frontend/`.

```bash
cd backend
rm -f /tmp/rino_ui.db
DATABASE_URL=sqlite:////tmp/rino_ui.db PYTHONPATH=. python ../tools/ui_calculadoras/sembrar.py      # proyecto de prueba con 3 ítems
bash ../tools/ui_calculadoras/correr.sh ../tools/ui_calculadoras/prueba_1_mezclas_cuadrilla.py
rm -f /tmp/rino_ui.db && DATABASE_URL=sqlite:////tmp/rino_ui.db PYTHONPATH=. python ../tools/ui_calculadoras/sembrar.py
bash ../tools/ui_calculadoras/correr.sh ../tools/ui_calculadoras/prueba_2_pintura_acero_muros.py
rm -f /tmp/rino_ui.db && DATABASE_URL=sqlite:////tmp/rino_ui.db PYTHONPATH=. python ../tools/ui_calculadoras/sembrar.py
bash ../tools/ui_calculadoras/correr.sh ../tools/ui_calculadoras/prueba_3_ampliadas.py     # biblioteca, resistencia, ciclópeo, encofrado, tierras, perfiles, adhesivo
bash ../tools/ui_calculadoras/correr.sh ../tools/ui_calculadoras/prueba_0_recorrido.py     # recorre las pestañas del proyecto y la hoja B-2 (no cambia datos)
```

Cada prueba necesita la base recién sembrada (aplicar cantidades la modifica). `correr.sh` levanta la API (8000) y el frontend (5173), corre el
guion y los apaga. Los guiones guardan capturas en `/tmp/ui_*.png`. Son pruebas del flujo, no de todos los casos: los números se verifican
en `backend/tests/test_calculadoras.py` y `backend/tests/test_acero.py`.
