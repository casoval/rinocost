from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Nombres fijos para índices y restricciones. Alembic los necesita para poder modificar o borrar restricciones después
# (sobre todo en SQLite, que reconstruye la tabla). Las restricciones que ya tienen nombre propio (uq_unidad_tipo_clave…)
# lo conservan.
CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)
