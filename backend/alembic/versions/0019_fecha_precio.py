"""fecha del precio en las líneas de APU"""
from alembic import context, op
import sqlalchemy as sa

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('apu_linea')}
    if 'fecha_precio' not in ya:
        op.add_column('apu_linea', sa.Column('fecha_precio', sa.Date(), nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
