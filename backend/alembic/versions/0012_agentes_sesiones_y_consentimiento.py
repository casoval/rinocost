"""Agentes: consentimiento y nivel de acceso, sesiones, mensajes y registro de acciones (etapa 1.2).

Revisión: 0012 · Anterior: 0011 · Creada: 2026-12-10
Idempotente como las anteriores: si la tabla ya existe (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    if context.is_offline_mode():
        return True
    return not sa.inspect(op.get_bind()).has_table(tabla)


def upgrade() -> None:
    if _nueva('consentimiento_ia'):
        op.create_table('consentimiento_ia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('aceptado_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('nivel_acceso', sa.Integer(), server_default='0', nullable=False),
        sa.Column('proyectos_excluidos', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_consentimiento_ia_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_consentimiento_ia')),
        sa.UniqueConstraint('usuario_id', name=op.f('uq_consentimiento_ia_usuario_id'))
        )
    if _nueva('agente_sesion'):
        op.create_table('agente_sesion',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), nullable=True),
        sa.Column('titulo', sa.String(length=120), nullable=True),
        sa.Column('canal', sa.String(length=10), server_default='texto', nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_agente_sesion_proyecto_id_proyecto'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_agente_sesion_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agente_sesion'))
        )
        with op.batch_alter_table('agente_sesion', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_agente_sesion_proyecto_id'), ['proyecto_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_agente_sesion_usuario_id'), ['usuario_id'], unique=False)
    if _nueva('agente_accion_log'):
        op.create_table('agente_accion_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('sesion_id', sa.Integer(), nullable=True),
        sa.Column('fecha', sa.DateTime(timezone=True), nullable=False),
        sa.Column('herramienta', sa.String(length=40), nullable=False),
        sa.Column('argumentos', sa.JSON(), nullable=True),
        sa.Column('ok', sa.Boolean(), nullable=False),
        sa.Column('resumen', sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(['sesion_id'], ['agente_sesion.id'], name=op.f('fk_agente_accion_log_sesion_id_agente_sesion'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_agente_accion_log_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agente_accion_log'))
        )
        with op.batch_alter_table('agente_accion_log', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_agente_accion_log_fecha'), ['fecha'], unique=False)
            batch_op.create_index(batch_op.f('ix_agente_accion_log_sesion_id'), ['sesion_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_agente_accion_log_usuario_id'), ['usuario_id'], unique=False)
    if _nueva('agente_mensaje'):
        op.create_table('agente_mensaje',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sesion_id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('rol', sa.String(length=10), nullable=False),
        sa.Column('texto', sa.Text(), nullable=False),
        sa.Column('canal', sa.String(length=10), server_default='texto', nullable=False),
        sa.Column('uso_id', sa.Integer(), nullable=True),
        sa.Column('meta', sa.JSON(), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['sesion_id'], ['agente_sesion.id'], name=op.f('fk_agente_mensaje_sesion_id_agente_sesion'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uso_id'], ['uso_ia.id'], name=op.f('fk_agente_mensaje_uso_id_uso_ia'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_agente_mensaje_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_agente_mensaje'))
        )
        with op.batch_alter_table('agente_mensaje', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_agente_mensaje_sesion_id'), ['sesion_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_agente_mensaje_usuario_id'), ['usuario_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('agente_mensaje', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agente_mensaje_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_agente_mensaje_sesion_id'))

    op.drop_table('agente_mensaje')
    with op.batch_alter_table('agente_accion_log', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agente_accion_log_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_agente_accion_log_sesion_id'))
        batch_op.drop_index(batch_op.f('ix_agente_accion_log_fecha'))

    op.drop_table('agente_accion_log')
    with op.batch_alter_table('agente_sesion', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agente_sesion_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_agente_sesion_proyecto_id'))

    op.drop_table('agente_sesion')
    op.drop_table('consentimiento_ia')
