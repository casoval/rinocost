"""opciones del cronograma por proyecto"""
from alembic import context, op
import sqlalchemy as sa

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('proyecto')}
    if 'cronograma_form' not in ya:
        op.add_column('proyecto', sa.Column('cronograma_form', sa.JSON(), nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
