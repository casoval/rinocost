"""código, grupo y fechas en la biblioteca"""
from alembic import context, op
import sqlalchemy as sa

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    nuevas = {
        'recurso': [('codigo', sa.String(40)), ('grupo', sa.String(100)), ('fecha_cotizacion', sa.Date()), ('actualizado_en', sa.DateTime(timezone=True))],
        'apu': [('fecha', sa.Date()), ('actualizado_en', sa.DateTime(timezone=True))],
    }
    for tabla, columnas in nuevas.items():
        ya = set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns(tabla)}
        for nombre, tipo in columnas:
            if nombre not in ya:
                op.add_column(tabla, sa.Column(nombre, tipo, nullable=True))


def downgrade():
    raise NotImplementedError('Restaura el respaldo.')
