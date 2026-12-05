"""Entorno de Alembic: usa el MISMO motor y la MISMA dirección de base que la app (app.db.session).

Dos formas de ejecutarse:
  * Desde la consola (backend/):  alembic upgrade head · alembic revision --autogenerate -m "…" · alembic current
  * Desde el código (app.db.init_db.migrar): pasa su conexión en config.attributes["connection"].
"""
from logging.config import fileConfig

from alembic import context

from app.db import models  # noqa: F401  (registra todas las tablas en Base.metadata)
from app.db.base import Base
from app.db.session import DATABASE_URL, engine

config = context.config
connection_dada = config.attributes.get("connection")
if config.config_file_name is not None and connection_dada is None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _opciones(es_sqlite: bool) -> dict:
    return dict(
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=False,
        render_as_batch=es_sqlite,  # SQLite no sabe modificar columnas: Alembic reconstruye la tabla
    )


def _migrar_en(connection) -> None:
    es_sqlite = connection.dialect.name == "sqlite"
    context.configure(connection=connection, **_opciones(es_sqlite))
    if not es_sqlite:
        with context.begin_transaction():
            context.run_migrations()
        return
    # SQLite: con claves foráneas activas, reconstruir una tabla borraría en cascada los datos de sus hijas.
    # Se apagan mientras se migra (no se puede cambiar dentro de una transacción) y se comprueba la integridad al final.
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        with context.begin_transaction():
            context.run_migrations()
        rotas = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        if rotas:
            raise RuntimeError(f"La migración dejó referencias rotas (tabla, fila, tabla padre): {rotas[:5]}")
    finally:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def run_migrations_offline() -> None:
    """Genera el SQL sin conectarse (alembic upgrade head --sql)."""
    context.configure(url=DATABASE_URL, literal_binds=True, dialect_opts={"paramstyle": "named"},
                      **_opciones(DATABASE_URL.startswith("sqlite")))
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    if connection_dada is not None:
        _migrar_en(connection_dada)
        return
    with engine.connect() as connection:
        _migrar_en(connection)
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
