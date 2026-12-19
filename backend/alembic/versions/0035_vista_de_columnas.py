"""Vista de columnas de la tabla del presupuesto (orden y visibilidad), por proyecto.

Revisión: 0035 · Anterior: 0034 · Creada: 2026-12-18
Idempotente como las anteriores. Los proyectos que ya existían quedan sin vista guardada (NULL): se ven como siempre,
con las seis columnas de siempre y después las propias.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0035'
down_revision = '0034'
branch_labels = None
depends_on = None


def upgrade() -> None:
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('proyecto')}
    with op.batch_alter_table('proyecto', schema=None) as batch_op:
        if 'vista_columnas' not in ya:
            batch_op.add_column(sa.Column('vista_columnas', sa.JSON(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
