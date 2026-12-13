"""Moneda de origen de los precios de recursos de las bibliotecas (lo que la persona escribió en otra moneda).

Revisión: 0017 · Anterior: 0016 · Creada: 2026-12-13
Idempotente como las anteriores. Los recursos que ya existían quedan sin origen (escritos en bolivianos).
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('recurso')}
    with op.batch_alter_table('recurso', schema=None) as batch_op:
        if 'moneda_origen' not in ya:
            batch_op.add_column(sa.Column('moneda_origen', sa.String(length=3), nullable=True))
        if 'monto_origen' not in ya:
            batch_op.add_column(sa.Column('monto_origen', sa.Numeric(precision=18, scale=4), nullable=True))


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
