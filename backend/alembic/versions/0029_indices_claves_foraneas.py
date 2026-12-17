"""Índices en claves foráneas que se recorren al borrar ítems, recursos y grupos.

Revision ID: 0029
Revises: 0028
"""
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

_INDICES = (("apu", "origen_apu_id"), ("equivalencia", "apu_id"), ("requisito_recurso", "recurso_id"), ("grupo_apu", "padre_id"))


def upgrade() -> None:
    for tabla, columna in _INDICES:
        op.create_index(f"ix_{tabla}_{columna}", tabla, [columna], if_not_exists=True)


def downgrade() -> None:
    for tabla, columna in reversed(_INDICES):
        op.drop_index(f"ix_{tabla}_{columna}", table_name=tabla)
