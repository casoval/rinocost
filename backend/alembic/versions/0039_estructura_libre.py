"""Edición libre de proyectos importados: foto de la configuración inicial para poder volver.

Revision ID: 0039
Revises: 0038
"""
from alembic import context, op
import sqlalchemy as sa

revision = '0039'
down_revision = '0038'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and any(c['name'] == 'estructura' for c in sa.inspect(op.get_bind()).get_columns('proyecto')):
        return
    op.add_column('proyecto', sa.Column('estructura', sa.JSON(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
