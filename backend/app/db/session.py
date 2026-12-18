"""Conexión a la base de datos.

Por defecto usa SQLite (cero instalación, ideal para probar).
Para PostgreSQL:  DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/presupuestos
"""
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./presupuestos.db")
_es_sqlite = DATABASE_URL.startswith("sqlite")

def _entero(nombre: str, defecto: int) -> int:
    try:
        return max(1, int(os.environ.get(nombre, defecto)))
    except ValueError:
        return defecto


if _es_sqlite:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # FastAPI ejecuta las rutas síncronas en hasta 40 hilos a la vez; con el pool por defecto (5 + 10) el hilo 16 esperaba 30 s y fallaba.
    # Cada conexión de PostgreSQL cuesta memoria: no subir estos números sin revisar `max_connections` (suma de todos los procesos).
    engine = create_engine(
        DATABASE_URL,
        pool_size=_entero("DB_POOL_SIZE", 10), max_overflow=_entero("DB_POOL_EXTRA", 10),
        pool_timeout=_entero("DB_POOL_ESPERA", 15),  # segundos esperando una conexión libre antes de fallar
        pool_pre_ping=True,   # descarta conexiones cortadas (reinicio de PostgreSQL, red) en vez de dar un error al usuario
        pool_recycle=1800,
    )

if _es_sqlite:

    @event.listens_for(engine, "connect")
    def _activar_claves_foraneas(dbapi_conn, _registro):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
