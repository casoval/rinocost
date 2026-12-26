"""App gratuita elegida por cada cuenta."""
import sqlalchemy as sa
from alembic import op

revision = '0037'
down_revision = '0036'
branch_labels = depends_on = None


def upgrade():
    # las bases anteriores a Alembic ya la traen creada desde los modelos
    if sa.inspect(op.get_bind()).has_table("cuenta_app"):
        return
    op.create_table(
        "cuenta_app",
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("gratuita", sa.String(20), nullable=False),
        sa.Column("cambios", sa.Integer, nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_table("cuenta_app")
