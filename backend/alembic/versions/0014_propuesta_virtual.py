"""Propuesta virtual (SICOES/RUPE): modalidad y CUCE del proyecto y código SICOES del ítem.

Revisión: 0014 · Anterior: 0013 · Creada: 2026-12-11
Idempotente como las anteriores: agrega solo las columnas que falten. Los proyectos que ya existían quedan como «fisica».
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def _columnas(tabla: str) -> set[str]:
    return set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    ya = _columnas('proyecto')
    with op.batch_alter_table('proyecto', schema=None) as batch_op:
        if 'modalidad' not in ya:
            batch_op.add_column(sa.Column('modalidad', sa.String(length=10), server_default='fisica', nullable=False))
        if 'cuce' not in ya:
            batch_op.add_column(sa.Column('cuce', sa.String(length=40), nullable=True))
    if 'codigo' not in _columnas('item'):
        with op.batch_alter_table('item', schema=None) as batch_op:
            batch_op.add_column(sa.Column('codigo', sa.String(length=20), nullable=True))


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
