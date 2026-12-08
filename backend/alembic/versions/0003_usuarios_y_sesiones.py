"""Cuentas de usuario y sesiones (etapa 0.1).

Revisión: 0003 · Anterior: 0002 · Creada: 2026-12-08
Es idempotente como la 0001 y la 0002: si una tabla ya existe (base armada con create_all) no la vuelve a crear.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    """True si la tabla todavía no existe. (Con --sql no hay base que mirar: se asume que no existe.)"""
    if context.is_offline_mode():
        return True
    return tabla not in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if _nueva('usuario'):
        op.create_table('usuario',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('correo', sa.String(length=254), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('clave_hash', sa.String(length=255), nullable=False),
        sa.Column('rol', sa.String(length=20), server_default='usuario', nullable=False),
        sa.Column('activo', sa.Boolean(), server_default='1', nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ultimo_acceso', sa.DateTime(timezone=True), nullable=True),
        sa.Column('intentos_fallidos', sa.Integer(), server_default='0', nullable=False),
        sa.Column('bloqueado_hasta', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_usuario')),
        sa.UniqueConstraint('correo', name=op.f('uq_usuario_correo'))
        )
    if _nueva('sesion'):
        op.create_table('sesion',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expira_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revocada', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('ip', sa.String(length=45), nullable=True),
        sa.Column('agente', sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_sesion_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_sesion')),
        sa.UniqueConstraint('token_hash', name=op.f('uq_sesion_token_hash'))
        )
        op.create_index(op.f('ix_sesion_usuario_id'), 'sesion', ['usuario_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_sesion_usuario_id'), table_name='sesion')
    op.drop_table('sesion')
    op.drop_table('usuario')
