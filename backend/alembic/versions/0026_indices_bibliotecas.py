"""Índices para bibliotecas y proyectos grandes.

Revision ID: 0026
Revises: 0025
"""
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_INDICES = (("apu", "biblioteca_id"), ("apu", "proyecto_id"), ("apu", "grupo_id"), ("apu_linea", "recurso_id"), ("item", "apu_id"))


def upgrade() -> None:
    for tabla, columna in _INDICES:
        op.create_index(f"ix_{tabla}_{columna}", tabla, [columna], if_not_exists=True)  # una base anterior a Alembic ya puede tenerlo


def downgrade() -> None:
    for tabla, columna in reversed(_INDICES):
        op.drop_index(f"ix_{tabla}_{columna}", table_name=tabla)
