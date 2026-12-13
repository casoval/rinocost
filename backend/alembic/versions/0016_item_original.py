"""valor original de los ítems corregidos"""
from alembic import context, op
import sqlalchemy as sa

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('item')}
    if 'original' not in ya:
        op.add_column('item', sa.Column('original', sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table('item') as t:
        t.drop_column('original')
