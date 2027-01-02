"""Cada forma de escribir una unidad es distinta: la clave pasa a ser el símbolo tal cual.

Revision ID: 0040
Revises: 0039
"""
from alembic import op

revision = '0040'
down_revision = '0039'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE unidad SET clave = simbolo")


def downgrade() -> None:
    pass  # volver a juntar «h» y «Hr» podría chocar con la restricción única
