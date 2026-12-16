"""Columnas propias junto a lo que ya tenía la app: aislamiento por usuario, archivo .rino y respuesta corta al editar un ítem."""
import gzip
import json
import unittest

from test_columnas import HAY, Base_

if HAY:
    from app.auth.pruebas import usuario_de_prueba
    from app.db import alcance
    from app.db.session import get_db
    from app.main import app


class Aislamiento(Base_):
    """El dueño se marca en la sesión igual que lo hace `usuario_actual` en la aplicación real."""
    def _como(self, uid):
        def db_de():
            db = self.S()
            alcance.fijar(db, uid)
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = db_de
        usuario_de_prueba(app, id=uid)

    def test_otra_persona_no_ve_ni_toca_las_columnas(self):
        self._como(1)
        pid = self.c.post("/proyectos", json={"nombre": "Mía"}).json()["id"]
        mid = self.c.post(f"/proyectos/{pid}/modulos", json={"nombre": "A"}).json()["modulos"][-1]["id"]
        p = self.c.post(f"/proyectos/modulos/{mid}/items", json={"descripcion": "X", "unidad": "m2", "cantidad": "1"}).json()
        iid = p["modulos"][-1]["items"][0]["id"]
        col = self.c.post(f"/proyectos/{pid}/columnas", json={"titulo": "Nota", "tipo": "texto"}).json()["columnas"][0]
        self.assertEqual(self.c.patch(f"/proyectos/items/{iid}/extras", json={"valores": {col["clave"]: "secreto"}}).status_code, 200)

        self._como(2)
        intentos = [
            self.c.patch(f"/proyectos/columnas/{col['id']}", json={"titulo": "Robada"}),
            self.c.post(f"/proyectos/columnas/{col['id']}/mover", json={"direccion": "derecha"}),
            self.c.delete(f"/proyectos/columnas/{col['id']}"),
            self.c.patch(f"/proyectos/items/{iid}/extras", json={"valores": {col["clave"]: "pisado"}}),
            self.c.post(f"/proyectos/{pid}/columnas", json={"titulo": "Intrusa", "tipo": "texto"}),
        ]
        self.assertEqual([r.status_code for r in intentos], [404] * 5)

        self._como(1)
        p = self.c.get(f"/proyectos/{pid}").json()
        self.assertEqual([c["titulo"] for c in p["columnas"]], ["Nota"])
        self.assertEqual(p["modulos"][-1]["items"][0]["extras"], {col["clave"]: "secreto"})


class ArchivoRino(Base_):
    def test_guardar_y_abrir_conserva_columnas_valores_y_formulas(self):
        nota = self.columna("Nota", "texto")
        self.columna("Doble", "formula", formula="[Total]*2")
        self.c.patch(f"/proyectos/items/{self.items[0]}/extras", json={"valores": {nota["clave"]: "ojo"}})
        crudo = self.c.get(f"/archivos/{self.pid}/rino").content
        r = self.c.post("/archivos/abrir", files={"archivo": ("obra.rino", crudo)})
        self.assertEqual(r.status_code, 201, r.text)
        datos = r.json()
        nuevo = self.c.get(f"/proyectos/{datos.get('proyecto_id') or datos.get('id') or datos['proyecto']['id']}").json()
        self.assertEqual([c["titulo"] for c in nuevo["columnas"]], ["Nota", "Doble"])
        primero = nuevo["modulos"][0]["items"][0]
        self.assertEqual(primero["extras"], {nota["clave"]: "ojo"})
        self.assertEqual(list(primero["calculados"].values()), ["40"])


class RespuestaCorta(Base_):
    def _editar(self):
        return self.c.patch(f"/proyectos/items/{self.items[0]}/precio?parcial=true", json={"precio_unitario": "30"}).json()

    def test_sin_formulas_sigue_siendo_corta(self):
        self.columna("Nota", "texto")
        self.assertTrue(self._editar().get("parcial"))

    def test_con_formulas_devuelve_todo_el_proyecto(self):
        self.columna("Incidencia", "formula", formula="[Total]/SUMA.PROYECTO([Total])*100")
        antes = self.get()["modulos"][0]["items"][1]["calculados"]
        r = self._editar()
        self.assertNotIn("parcial", r)
        self.assertNotEqual(r["modulos"][0]["items"][1]["calculados"], antes)  # cambió OTRA fila


del Base_

if __name__ == "__main__":
    unittest.main()
