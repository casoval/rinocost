"""nombre original de módulos corregidos"""
from alembic import context, op
import sqlalchemy as sa

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns('modulo')}
    if 'nombre_original' not in ya:
        op.add_column('modulo', sa.Column('nombre_original', sa.String(200), nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
