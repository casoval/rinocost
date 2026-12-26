import unittest

from tests.test_auth import HAY_DEPS, _Base


@unittest.skipUnless(HAY_DEPS, "Faltan dependencias.")
class TestApps(_Base):
    def test_un_solo_cambio(self):
        self.assertEqual(self.c.get("/auth/apps").status_code, 401)
        self.registrar()
        self.assertIsNone(self.c.get("/auth/apps").json()["gratuita"])
        elegir = lambda a: self.c.put("/auth/apps/gratuita", json={"app": a})
        self.assertEqual(elegir("rinocost").json()["cambios_restantes"], 1)
        self.assertEqual(elegir("rinocost").json()["cambios_restantes"], 1)  # repetir no gasta
        self.assertEqual(elegir("rinogest").json()["cambios_restantes"], 0)
        self.assertEqual(elegir("rinocost").status_code, 409)
