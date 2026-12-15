"""Complemento de IA: tipo de plan y créditos mensuales (en el plan y, como copia, en cada suscripción).

Revision ID: 0027
Revises: 0026
"""
import sqlalchemy as sa
from alembic import context, op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def _columnas(tabla: str) -> set[str]:
    return set() if context.is_offline_mode() else {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    plan, sus = _columnas("plan"), _columnas("suscripcion")
    if "tipo" not in plan:
        op.add_column("plan", sa.Column("tipo", sa.String(10), nullable=False, server_default="base"))
    if "creditos_mensuales" not in plan:
        op.add_column("plan", sa.Column("creditos_mensuales", sa.Numeric(12, 2), nullable=False, server_default="0"))
    if "creditos_mensuales" not in sus:
        op.add_column("suscripcion", sa.Column("creditos_mensuales", sa.Numeric(12, 2), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("suscripcion", "creditos_mensuales")
    op.drop_column("plan", "creditos_mensuales")
    op.drop_column("plan", "tipo")
