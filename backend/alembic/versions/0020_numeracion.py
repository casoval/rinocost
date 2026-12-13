"""numeración configurable de módulos e ítems"""
from alembic import context, op
import sqlalchemy as sa

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('proyecto')}
    if 'numeracion' not in ya:
        op.add_column('proyecto', sa.Column('numeracion', sa.JSON(), nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
