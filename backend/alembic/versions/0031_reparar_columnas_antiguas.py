"""Repara dos columnas de bases creadas antes de Alembic.

En esas bases `proyecto.es_plantilla` y `biblioteca.prioridad` se agregaron con un ALTER TABLE simple: admiten vacíos y
falta el índice de es_plantilla. La 0001 las dio por buenas porque ya existían. En una base que ya está bien no hace nada.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

_COLUMNAS = (("proyecto", "es_plantilla", sa.Boolean(), sa.false()), ("biblioteca", "prioridad", sa.Integer(), 100))


def upgrade() -> None:
    if context.is_offline_mode():  # el SQL generado parte de una base nueva, que no necesita reparación
        return
    for tabla, columna, tipo, por_defecto in _COLUMNAS:
        actual = next(c for c in sa.inspect(op.get_bind()).get_columns(tabla) if c["name"] == columna)
        if not actual["nullable"]:
            continue
        t = sa.table(tabla, sa.column(columna, tipo))
        op.execute(t.update().where(t.c[columna].is_(None)).values({columna: por_defecto}))
        with op.batch_alter_table(tabla) as b:
            b.alter_column(columna, existing_type=tipo, nullable=False)
    op.create_index("ix_proyecto_es_plantilla", "proyecto", ["es_plantilla"], if_not_exists=True)


def downgrade() -> None:
    pass  # no se vuelve a dejar la base mal formada
