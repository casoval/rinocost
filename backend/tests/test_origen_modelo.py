"""De dónde viene el modelo de cálculo de un proyecto: se anota al copiarlo, sobrevive al guardar y abrir, y al abrir un .rino
se reconoce contra los modelos de esta instalación (exacto / parecido con cambios / nuevo)."""
import os
import unittest
from decimal import Decimal as D

from tests.test_proyecto_en_blanco import HAY, Base_

if HAY:
    from app.costos import ModeloCostos, calcular, obtener_predefinido, prescom_con_porcentajes
    from app.db.models import Proyecto
    from app.prescom.ddp import leer_ddp, precio_unitario
    from app.services import archivos as arch
    from app.services import costos as srv

AQUI = os.path.join(os.path.dirname(__file__), "fixtures")


def _ddp(nombre):
    with open(os.path.join(AQUI, nombre), "rb") as f:
        return f.read()


@unittest.skipUnless(HAY, "Faltan dependencias.")
class TestOrigenModelo(Base_):
    # ---- el modelo anota de dónde viene ----
    def test_el_origen_guarda_los_valores_de_partida_y_sobrevive_a_json(self):
        m = obtener_predefinido("bolivia_b2").con_origen("predefinido:bolivia_b2")
        self.assertEqual(m.origen["valores"]["util"], {"porcentaje": "10", "activo": True})
        m.paso("util").porcentaje = D("7")                      # editar el modelo NO cambia lo que anota el origen
        otra = ModeloCostos.desde_dict(m.a_dict())
        self.assertEqual((otra.origen["clave"], otra.origen["valores"]["util"]["porcentaje"]), ("predefinido:bolivia_b2", "10"))
        self.assertEqual(otra.paso("util").porcentaje, D("7"))

    def test_un_origen_con_forma_rara_se_descarta(self):
        d = obtener_predefinido("bolivia_b2").a_dict()
        for raro in ("basura", {"clave": 3}, {"clave": "x"}, {"clave": "x", "valores": [1]}):
            self.assertIsNone(ModeloCostos.desde_dict({**d, "origen": raro}).origen)

    def test_resolver_y_listar_anotan_el_origen_y_un_perfil_no_arrastra_el_del_proyecto(self):
        with self.S() as db:
            m = obtener_predefinido("bolivia_b2").con_origen("predefinido:bolivia_b2")
            m.paso("util").porcentaje = D("7")
            perfil = srv.guardar_perfil(db, "Licitación Potosí", m.a_dict())
            self.assertNotIn("origen", perfil.definicion)             # el perfil es un punto de partida limpio
            r = srv.resolver_modelo(db, f"perfil:{perfil.id}")
            self.assertEqual((r.origen["clave"], r.origen["nombre"], r.origen["valores"]["util"]["porcentaje"]),
                             (f"perfil:{perfil.id}", "Licitación Potosí", "7"))
            self.assertEqual(srv.resolver_modelo(db, None).origen["clave"], "predefinido:bolivia_b2")
            claves = {x["clave"]: x for x in srv.listar_modelos(db)}
            self.assertEqual(claves["predefinido:bolivia_b2"]["origen"]["clave"], "predefinido:bolivia_b2")
            self.assertNotIn("predefinido:prescom", claves)       # la fórmula de PRESCOM no es un modelo base: solo se crea si un archivo la trae
            self.assertEqual(claves[f"perfil:{perfil.id}"]["origen"]["valores"]["util"]["porcentaje"], "7")

    def test_el_proyecto_nace_con_el_origen_y_lo_conserva_al_guardar_y_duplicar(self):
        pid = self.nuevo(modelo="predefinido:bolivia_b2")["id"]
        modelo = self.c.get(f"/proyectos/{pid}").json()["modelo_costos"]
        self.assertEqual(modelo["origen"]["clave"], "predefinido:bolivia_b2")
        for s in modelo["secciones"]:
            for p in s["pasos"]:
                if p["codigo"] == "util":
                    p["porcentaje"] = "8"
        r = self.c.put(f"/proyectos/{pid}/modelo-costos", json=modelo)
        self.assertEqual(r.status_code, 200, r.text)
        guardado = r.json()["modelo_costos"]
        self.assertEqual(guardado["origen"]["valores"]["util"]["porcentaje"], "10")   # lo de partida sigue siendo 10
        copia = self.c.post(f"/proyectos/{pid}/duplicar").json()
        self.assertEqual(copia["modelo_costos"]["origen"], guardado["origen"])

    # ---- reconocer un modelo de afuera ----
    def test_reconocer_exacto_parecido_y_nuevo(self):
        with self.S() as db:
            base = obtener_predefinido("bolivia_b2")
            info, cand = srv.reconocer_modelo(db, base.a_dict())
            self.assertEqual((info["tipo"], info["clave"], info["cambios"]), ("exacto", "predefinido:bolivia_b2", []))

            cambiado = obtener_predefinido("bolivia_b2")
            cambiado.paso("util").porcentaje = D("7")
            info, cand = srv.reconocer_modelo(db, cambiado.a_dict())
            self.assertEqual((info["tipo"], info["clave"]), ("parecido", "predefinido:bolivia_b2"))
            self.assertEqual(info["cambios"], [{"codigo": "util", "etiqueta": "UTILIDAD", "de": "10", "a": "7"}])
            self.assertEqual(cand.origen["valores"]["util"]["porcentaje"], "10")

            inventado = obtener_predefinido("bolivia_b2")
            inventado.secciones[3].pasos[0].base = ["materiales"]       # otra base: otra estructura
            info, cand = srv.reconocer_modelo(db, inventado.a_dict())
            self.assertEqual((info["tipo"], cand), ("nuevo", None))

    def test_reconocer_prefiere_el_perfil_que_menos_cambios_tiene(self):
        with self.S() as db:
            mio = obtener_predefinido("bolivia_b2")
            mio.paso("util").porcentaje = D("7")
            perfil = srv.guardar_perfil(db, "Mío", mio.a_dict())
            info, _ = srv.reconocer_modelo(db, mio.a_dict())
            self.assertEqual((info["tipo"], info["clave"]), ("exacto", f"perfil:{perfil.id}"))

    # ---- abrir un .rino ----
    def _rino_de(self, db, modelo: dict) -> bytes:
        p = Proyecto(nombre="De afuera", modelo_costos=modelo)
        db.add(p)
        db.commit()
        return arch.guardar_rino(p)

    def test_rino_antiguo_sin_origen_se_reconoce_y_dice_los_cambios(self):
        with self.S() as db:
            m = obtener_predefinido("bolivia_b2")
            m.paso("util").porcentaje = D("7")
            contenido = self._rino_de(db, m.a_dict())
            p, info = arch.abrir_rino_con_informe(db, contenido)
            self.assertEqual((info["tipo"], info["nombre"]), ("parecido", "Bolivia – Formulario B-2 (obra pública)"))
            self.assertIn("1 cambio", info["mensaje"])
            self.assertEqual(p.modelo_costos["origen"]["valores"]["util"]["porcentaje"], "10")

    def test_rino_con_modelo_desconocido_avisa_que_se_guarde_como_perfil(self):
        with self.S() as db:
            m = obtener_predefinido("bolivia_b2")
            m.secciones[3].pasos[0].base = ["materiales"]
            p, info = arch.abrir_rino_con_informe(db, self._rino_de(db, m.a_dict()))
            self.assertEqual(info["tipo"], "nuevo")
            self.assertIn("guárdalo como perfil", info["mensaje"])
            self.assertNotIn("origen", p.modelo_costos)

    def test_rino_que_parte_de_un_modelo_pero_cambio_de_estructura_lo_dice(self):
        with self.S() as db:
            m = obtener_predefinido("bolivia_b2").con_origen("predefinido:bolivia_b2")
            m.secciones[3].pasos[0].base = ["materiales"]
            p, info = arch.abrir_rino_con_informe(db, self._rino_de(db, m.a_dict()))
            self.assertEqual(info["tipo"], "nuevo")
            self.assertIn("parte de «Bolivia – Formulario B-2 (obra pública)», pero se le cambió la estructura", info["mensaje"])
            self.assertEqual(p.modelo_costos["origen"]["clave"], "predefinido:bolivia_b2")   # y conserva sus valores de partida

    def test_rino_con_perfil_de_otra_instalacion_no_apunta_a_un_perfil_de_esta(self):
        with self.S() as db:
            otro = obtener_predefinido("bolivia_b2").con_origen("perfil:1", "Perfil de otro equipo")
            otro.paso("util").porcentaje = D("6")
            propio = srv.guardar_perfil(db, "Mi perfil local", obtener_predefinido("privado_simple").a_dict())
            self.assertEqual(propio.id, 1)                              # el perfil:1 de aquí es OTRO
            p, info = arch.abrir_rino_con_informe(db, self._rino_de(db, otro.a_dict()))
            self.assertEqual(p.modelo_costos["origen"]["clave"], "externo")
            self.assertEqual(p.modelo_costos["origen"]["nombre"], "Perfil de otro equipo")
            self.assertEqual(p.modelo_costos["origen"]["valores"]["util"]["porcentaje"], "10")   # restablecer sigue valiendo

    def test_rino_con_predefinido_conserva_su_origen(self):
        with self.S() as db:
            m = obtener_predefinido("bolivia_b2").con_origen("predefinido:bolivia_b2")
            m.paso("gg").porcentaje = D("12")
            p, _ = arch.abrir_rino_con_informe(db, self._rino_de(db, m.a_dict()))
            self.assertEqual(p.modelo_costos["origen"]["clave"], "predefinido:bolivia_b2")

    def test_abrir_rino_por_la_api_devuelve_el_informe(self):
        pid = self.nuevo(modelo="predefinido:bolivia_b2")["id"]
        datos = self.c.get(f"/archivos/{pid}/rino").content
        r = self.c.post("/archivos/abrir", files={"archivo": ("a.rino", datos)})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["informe"]["modelo"]["tipo"], "exacto")

    # ---- redondeo de cada línea del APU (decimales del proyecto de PRESCOM) ----
    def test_decimales_lineas_es_opcional_y_se_guarda_y_valida(self):
        from app.costos import validar_modelo
        m = obtener_predefinido("bolivia_b2")
        self.assertNotIn("decimales_lineas", m.a_dict())                      # un modelo normal no cambia de forma
        m.decimales_lineas = 2
        self.assertEqual(ModeloCostos.desde_dict(m.a_dict()).decimales_lineas, 2)
        m.decimales_lineas = 9
        self.assertTrue(any("línea del APU" in e for e in validar_modelo(m)))

    def test_el_ajuste_redondea_las_lineas_igual_que_el_calculo_normal(self):
        from app.services.ajuste import _Factores, _Item, _Linea, _directos
        it = _Item(1, 1, "x", "m", 1, D("1"), D("0"), "apu", [_Linea(1, "equipo", "e", "Equipo", D("0.03"), D("15.4"))])
        self.assertEqual(_directos(it, _Factores())["equipo"], D("0.462"))
        self.assertEqual(_directos(it, _Factores(), 2)["equipo"], D("0.46"))

    # ---- PRESCOM ----
    def test_la_formula_estandar_con_los_porcentajes_de_cada_archivo_da_el_precio_de_prescom(self):
        for nombre in ("embovedado.DDP", "alcantarillado.DDP"):
            d = leer_ddp(_ddp(nombre))
            modelo = prescom_con_porcentajes(d["porcentajes"])
            ins = {x["id"]: x for x in d["insumos"]}
            for it in d["items"]:
                _, a, b, c = precio_unitario(it["apu"], ins, d["porcentajes"])
                self.assertEqual(calcular(modelo, D(str(a)), D(str(b)), D(str(c))).precio,
                                 D(str(round(it["precio_unitario"], 2))))

    def test_lo_importado_de_prescom_sabe_que_parte_de_los_valores_del_archivo(self):
        with self.S() as db:
            p, _ = arch.importar_ddp_con_informe(db, _ddp("embovedado.DDP"))
            o = p.modelo_costos["origen"]
            self.assertEqual((o["clave"], o["valores"]["iva"]["porcentaje"], o["valores"]["cargas_sociales"]["porcentaje"]),
                             ("archivo:prescom", "14.94", "55"))


if __name__ == "__main__":
    unittest.main()
