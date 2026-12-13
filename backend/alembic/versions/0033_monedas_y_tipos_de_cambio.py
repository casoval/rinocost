"""Monedas: cotizaciones de los bancos centrales, preferencias por persona, moneda y cambio congelado por proyecto, y moneda de origen
de los precios escritos a mano.

Revisión: 0033 · Anterior: 0032 · Creada: 2026-12-12
Idempotente como las anteriores: crea solo lo que falte. Todo lo que ya existía queda en bolivianos (moneda «BOB», sin cambio).
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0033'
down_revision = '0032'
branch_labels = None
depends_on = None


def _insp():
    return None if context.is_offline_mode() else sa.inspect(op.get_bind())


def _columnas(tabla: str) -> set[str]:
    insp = _insp()
    return set() if insp is None else {c['name'] for c in insp.get_columns(tabla)}


def upgrade() -> None:
    insp = _insp()
    tiene = (lambda t: insp.has_table(t)) if insp is not None else (lambda t: False)

    if not tiene('tipo_cambio'):
        op.create_table('tipo_cambio',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('moneda', sa.String(length=3), nullable=False),
        sa.Column('bob_por_unidad', sa.Numeric(precision=24, scale=10), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('fuente', sa.String(length=40), nullable=False),
        sa.Column('tipo', sa.String(length=10), nullable=False),
        sa.Column('detalle', sa.String(length=400), nullable=True),
        sa.Column('obtenido_en', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_tipo_cambio')),
        sa.UniqueConstraint('moneda', 'fecha', 'fuente', name='uq_tipo_cambio_moneda_fecha_fuente')
        )
        with op.batch_alter_table('tipo_cambio', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_tipo_cambio_moneda'), ['moneda'], unique=False)

    if not tiene('preferencia_moneda'):
        op.create_table('preferencia_moneda',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('moneda', sa.String(length=3), server_default='BOB', nullable=False),
        sa.Column('secundaria', sa.String(length=3), nullable=True),
        sa.Column('ver_ambas', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('cambios_manuales', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_preferencia_moneda_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_preferencia_moneda')),
        sa.UniqueConstraint('usuario_id', name='uq_preferencia_moneda_usuario')
        )
        with op.batch_alter_table('preferencia_moneda', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_preferencia_moneda_usuario_id'), ['usuario_id'], unique=False)

    ya = _columnas('proyecto')
    with op.batch_alter_table('proyecto', schema=None) as batch_op:
        if 'moneda' not in ya:
            batch_op.add_column(sa.Column('moneda', sa.String(length=3), server_default='BOB', nullable=False))
        if 'tc_valor' not in ya:
            batch_op.add_column(sa.Column('tc_valor', sa.Numeric(precision=24, scale=10), nullable=True))
        if 'tc_fecha' not in ya:
            batch_op.add_column(sa.Column('tc_fecha', sa.Date(), nullable=True))
        if 'tc_fuente' not in ya:
            batch_op.add_column(sa.Column('tc_fuente', sa.String(length=60), nullable=True))

    for tabla in ('item', 'apu_linea'):
        ya = _columnas(tabla)
        with op.batch_alter_table(tabla, schema=None) as batch_op:
            if 'moneda_origen' not in ya:
                batch_op.add_column(sa.Column('moneda_origen', sa.String(length=3), nullable=True))
            if 'monto_origen' not in ya:
                batch_op.add_column(sa.Column('monto_origen', sa.Numeric(precision=18, scale=4), nullable=True))


def downgrade() -> None:
    raise NotImplementedError('Las migraciones de RinoCost no se deshacen: restaura el respaldo.')
