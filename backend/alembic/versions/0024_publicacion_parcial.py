"""compartir solo una parte en la comunidad"""
from alembic import context, op
import sqlalchemy as sa

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('publicacion')}
    if 'seleccion' not in ya:
        op.add_column('publicacion', sa.Column('seleccion', sa.JSON(), nullable=True))


def downgrade():
    # Sin la columna, lo compartido en parte pasaría a verse entero: no se baja sin restaurar el respaldo.
    raise NotImplementedError('Restaura el respaldo.')
