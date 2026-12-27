"""Apps que el administrador habilita a una cuenta."""
import sqlalchemy as sa
from alembic import op

revision = '0038'
down_revision = '0037'
branch_labels = depends_on = None


def upgrade():
    if "extras" not in [c["name"] for c in sa.inspect(op.get_bind()).get_columns("cuenta_app")]:
        op.add_column("cuenta_app", sa.Column("extras", sa.String(100), nullable=False, server_default=""))


def downgrade():
    op.drop_column("cuenta_app", "extras")
