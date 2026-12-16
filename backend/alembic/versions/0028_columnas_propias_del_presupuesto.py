"""Columnas propias del presupuesto (observaciones, proveedor, cálculos auxiliares…).

Tabla `columna_proyecto` (definición de cada columna) y `item.extras` (los valores, {clave: valor}). Solo agrega: no toca datos existentes.
Deshacer BORRA las columnas propias y sus valores.
"""
from alembic import context, op
import sqlalchemy as sa


revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = None if context.is_offline_mode() else sa.inspect(op.get_bind())
    if insp is None or 'columna_proyecto' not in insp.get_table_names():
        op.create_table('columna_proyecto',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=20), nullable=False),
        sa.Column('titulo', sa.String(length=80), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_columna_proyecto_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_columna_proyecto')),
        sa.UniqueConstraint('proyecto_id', 'clave', name='uq_columna_proyecto_clave')
        )
        with op.batch_alter_table('columna_proyecto', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_columna_proyecto_proyecto_id'), ['proyecto_id'], unique=False)
    if insp is None or 'extras' not in {c['name'] for c in insp.get_columns('item')}:
        with op.batch_alter_table('item', schema=None) as batch_op:
            batch_op.add_column(sa.Column('extras', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('item', schema=None) as batch_op:
        batch_op.drop_column('extras')

    with op.batch_alter_table('columna_proyecto', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_columna_proyecto_proyecto_id'))

    op.drop_table('columna_proyecto')
