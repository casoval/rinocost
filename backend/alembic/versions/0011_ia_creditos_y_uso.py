"""IA: ajustes, modelos por nivel, créditos (cuenta y libro) y uso (etapa 1.1).

Revisión: 0011 · Anterior: 0010 · Creada: 2026-12-10
Solo estructura. Los ajustes y modelos de ejemplo se siembran al arrancar (`ia.semillas.sembrar`) y nunca pisan lo que edite el administrador.
Idempotente como las anteriores: si la tabla ya existe (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    if context.is_offline_mode():
        return True
    return not sa.inspect(op.get_bind()).has_table(tabla)


def upgrade() -> None:
    if _nueva('configuracion_ia'):
        op.create_table('configuracion_ia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ia_activa', sa.Boolean(), server_default='1', nullable=False),
        sa.Column('tipo_cambio_bob_usd', sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column('margen', sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column('bs_por_credito', sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column('tope_solicitud_creditos', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('tope_dia_creditos', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('bono_bienvenida_creditos', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_configuracion_ia'))
        )
    if _nueva('modelo_ia_config'):
        op.create_table('modelo_ia_config',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nivel', sa.String(length=12), nullable=False),
        sa.Column('proveedor', sa.String(length=20), nullable=False),
        sa.Column('modelo_id', sa.String(length=80), nullable=False),
        sa.Column('precio_entrada_usd', sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column('precio_salida_usd', sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column('activo', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('nota', sa.String(length=300), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_modelo_ia_config')),
        sa.UniqueConstraint('nivel', name=op.f('uq_modelo_ia_config_nivel'))
        )
    if _nueva('credito_cuenta'):
        op.create_table('credito_cuenta',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('saldo', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_credito_cuenta_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_credito_cuenta')),
        sa.UniqueConstraint('usuario_id', name=op.f('uq_credito_cuenta_usuario_id'))
        )
    if _nueva('uso_ia'):
        op.create_table('uso_ia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('fecha', sa.DateTime(timezone=True), nullable=False),
        sa.Column('agente', sa.String(length=30), nullable=False),
        sa.Column('tarea', sa.String(length=60), nullable=True),
        sa.Column('canal', sa.String(length=10), server_default='texto', nullable=False),
        sa.Column('nivel', sa.String(length=12), nullable=False),
        sa.Column('proveedor', sa.String(length=20), nullable=False),
        sa.Column('modelo_id', sa.String(length=80), nullable=False),
        sa.Column('tokens_entrada', sa.Integer(), nullable=False),
        sa.Column('tokens_salida', sa.Integer(), nullable=False),
        sa.Column('costo_usd', sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column('creditos', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column('creditos_reservados', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column('estado', sa.String(length=10), server_default='en_curso', nullable=False),
        sa.Column('error', sa.String(length=300), nullable=True),
        sa.Column('duracion_ms', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_uso_ia_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_uso_ia'))
        )
        with op.batch_alter_table('uso_ia', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_uso_ia_fecha'), ['fecha'], unique=False)
            batch_op.create_index(batch_op.f('ix_uso_ia_usuario_id'), ['usuario_id'], unique=False)
    if _nueva('credito_movimiento'):
        op.create_table('credito_movimiento',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('fecha', sa.DateTime(timezone=True), nullable=False),
        sa.Column('tipo', sa.String(length=12), nullable=False),
        sa.Column('creditos', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column('saldo_despues', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column('uso_id', sa.Integer(), nullable=True),
        sa.Column('referencia', sa.String(length=160), nullable=True),
        sa.Column('clave', sa.String(length=80), nullable=True),
        sa.Column('creado_por', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['creado_por'], ['usuario.id'], name=op.f('fk_credito_movimiento_creado_por_usuario')),
        sa.ForeignKeyConstraint(['uso_id'], ['uso_ia.id'], name=op.f('fk_credito_movimiento_uso_id_uso_ia'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_credito_movimiento_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_credito_movimiento')),
        sa.UniqueConstraint('clave', name=op.f('uq_credito_movimiento_clave'))
        )
        with op.batch_alter_table('credito_movimiento', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_credito_movimiento_fecha'), ['fecha'], unique=False)
            batch_op.create_index(batch_op.f('ix_credito_movimiento_usuario_id'), ['usuario_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('credito_movimiento', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_credito_movimiento_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_credito_movimiento_fecha'))

    op.drop_table('credito_movimiento')
    with op.batch_alter_table('uso_ia', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_uso_ia_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_uso_ia_fecha'))

    op.drop_table('uso_ia')
    op.drop_table('credito_cuenta')
    op.drop_table('modelo_ia_config')
    op.drop_table('configuracion_ia')
