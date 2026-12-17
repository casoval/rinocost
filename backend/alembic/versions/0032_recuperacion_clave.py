"""Recuperar la contraseña con un código enviado al correo: tabla de solicitudes.

Revisión: 0032 · Anterior: 0031
Idempotente como las anteriores: si la tabla ya existe (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0032'
down_revision = '0031'
branch_labels = None
depends_on = None


def upgrade() -> None:
    existe = False if context.is_offline_mode() else sa.inspect(op.get_bind()).has_table('recuperacion_clave')
    if existe:
        return
    op.create_table('recuperacion_clave',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('correo', sa.String(length=254), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=True),
    sa.Column('sal', sa.String(length=32), nullable=False),
    sa.Column('codigo_hash', sa.String(length=64), nullable=False),
    sa.Column('expira_en', sa.DateTime(timezone=True), nullable=False),
    sa.Column('intentos', sa.Integer(), server_default='0', nullable=False),
    sa.Column('envios_hora', sa.Integer(), server_default='1', nullable=False),
    sa.Column('ventana_desde', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ultimo_envio_en', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('usado_en', sa.DateTime(timezone=True), nullable=True),
    sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_recuperacion_clave_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recuperacion_clave')),
    sa.UniqueConstraint('correo', name=op.f('uq_recuperacion_clave_correo'))
    )
    with op.batch_alter_table('recuperacion_clave', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recuperacion_clave_usuario_id'), ['usuario_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recuperacion_clave_ultimo_envio_en'), ['ultimo_envio_en'], unique=False)
        batch_op.create_index(batch_op.f('ix_recuperacion_clave_ip'), ['ip'], unique=False)


def downgrade() -> None:
    raise NotImplementedError('Restaura el respaldo.')
