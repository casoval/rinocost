"""Ajustes de la llamada de voz en configuracion_ia.

Revision ID: 0022
Revises: 0021
"""
import sqlalchemy as sa
from alembic import context, op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None

_COLUMNAS = (
    ('llamada_activa', sa.Boolean(), '0'),
    ('llamada_modelo', sa.String(80), 'gemini-3.8-live'),
    ('llamada_voz', sa.String(40), 'Charon'),
    ('llamada_usd_minuto', sa.Numeric(10, 4), '0.03'),
    ('llamada_max_minutos', sa.Integer(), '5'),
)


def _existentes() -> set:
    if context.is_offline_mode():
        return set()
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns('configuracion_ia')}


def upgrade() -> None:
    ya = _existentes()
    for nombre, tipo, defecto in _COLUMNAS:
        if nombre not in ya:
            valor = sa.false() if isinstance(tipo, sa.Boolean) else defecto
            op.add_column('configuracion_ia', sa.Column(nombre, tipo, nullable=False, server_default=valor))


def downgrade() -> None:
    with op.batch_alter_table('configuracion_ia') as t:
        for nombre, _, _ in reversed(_COLUMNAS):
            t.drop_column(nombre)
