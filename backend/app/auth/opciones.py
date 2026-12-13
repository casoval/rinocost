"""Listas y reglas del formulario de registro. La app las pide a `GET /auth/opciones-registro`, así que cambiar una lista se hace solo aquí.

Los códigos (primer valor de cada par) son lo que se guarda; el texto es lo que ve la persona. Si quitas un código, las cuentas que ya lo
tienen siguen guardadas con él: solo deja de ofrecerse.
"""

PROFESIONES = [
    ("ingeniero_civil", "Ingeniero/a civil"),
    ("arquitecto", "Arquitecto/a"),
    ("constructor", "Constructor/a o contratista"),
    ("maestro_obra", "Maestro/a de obra"),
    ("presupuestista", "Presupuestista o ingeniero/a de costos"),
    ("supervisor", "Supervisor/a o fiscal de obra"),
    ("docente", "Docente"),
    ("estudiante", "Estudiante"),
    ("otro", "Otra"),
]

COMO_SUPO = [
    ("facebook", "Facebook"),
    ("instagram", "Instagram"),
    ("tiktok", "TikTok"),
    ("youtube", "YouTube"),
    ("whatsapp", "WhatsApp"),
    ("recomendacion", "Me lo recomendó alguien"),
    ("google", "Búsqueda en Google"),
    ("linkedin", "LinkedIn"),
    ("universidad", "Universidad o curso"),
    ("evento", "Evento o feria"),
    ("otro", "Otro medio"),
]

EDAD_MINIMA = 18

# Cambia esta versión cuando cambien los términos o la política de privacidad: a quien aceptó una anterior se le vuelve a pedir.
VERSION_TERMINOS = "2026-12"


def como_json() -> dict:
    return {
        "profesiones": [{"codigo": c, "texto": t} for c, t in PROFESIONES],
        "como_supo": [{"codigo": c, "texto": t} for c, t in COMO_SUPO],
        "edad_minima": EDAD_MINIMA,
        "version_terminos": VERSION_TERMINOS,
    }
