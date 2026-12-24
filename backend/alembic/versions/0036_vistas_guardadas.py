"""Vistas de columnas guardadas por persona, para reutilizarlas en cualquier proyecto.

Revisión: 0036 · Anterior: 0035 · Creada: 2026-12-23
Idempotente como las anteriores: si la tabla ya existe no hace nada.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0036'
down_revision = '0035'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and sa.inspect(op.get_bind()).has_table('vista_guardada'):
        return
    op.create_table(
        'vista_guardada',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('usuario.id'), nullable=True),
        sa.Column('nombre', sa.String(length=80), nullable=False),
        sa.Column('columnas', sa.JSON(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('usuario_id', 'nombre', name='uq_vista_guardada_usuario_nombre'),
    )
    op.create_index('ix_vista_guardada_usuario_id', 'vista_guardada', ['usuario_id'])


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
