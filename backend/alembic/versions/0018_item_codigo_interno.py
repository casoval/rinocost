"""código interno del ítem de proyecto"""
from alembic import context, op
import sqlalchemy as sa

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('item')}
    if 'codigo_interno' not in ya:
        op.add_column('item', sa.Column('codigo_interno', sa.String(40), nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
