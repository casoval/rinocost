"""Registro con verificación de correo: columna de verificación en usuario, perfil personal y registros pendientes.

Revisión: 0025 · Anterior: 0024
Idempotente como las anteriores: lo que ya exista (base armada con create_all) no se toca.
Las cuentas que ya existían quedan como verificadas (se tomó su fecha de creación), para que nadie pierda el acceso.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def _insp():
    return None if context.is_offline_mode() else sa.inspect(op.get_bind())


def upgrade() -> None:
    insp = _insp()
    tiene = (lambda t: insp.has_table(t)) if insp is not None else (lambda t: False)

    columnas = set() if insp is None else {c['name'] for c in insp.get_columns('usuario')}
    if 'correo_verificado_en' not in columnas:
        op.add_column('usuario', sa.Column('correo_verificado_en', sa.DateTime(timezone=True), nullable=True))
        # Solo aquí (la columna acaba de nacer): las cuentas de antes del cambio no se vuelven a verificar.
        op.execute('UPDATE usuario SET correo_verificado_en = creado_en WHERE correo_verificado_en IS NULL')

    if not tiene('perfil_usuario'):
        op.create_table('perfil_usuario',
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('nombres', sa.String(length=80), nullable=True),
        sa.Column('apellidos', sa.String(length=80), nullable=True),
        sa.Column('pais', sa.String(length=2), nullable=True),
        sa.Column('ciudad', sa.String(length=120), nullable=True),
        sa.Column('telefono', sa.String(length=20), nullable=True),
        sa.Column('telefono_pais', sa.String(length=2), nullable=True),
        sa.Column('fecha_nacimiento', sa.Date(), nullable=True),
        sa.Column('profesion', sa.String(length=30), nullable=True),
        sa.Column('profesion_otro', sa.String(length=80), nullable=True),
        sa.Column('como_supo', sa.String(length=30), nullable=True),
        sa.Column('como_supo_detalle', sa.String(length=120), nullable=True),
        sa.Column('empresa', sa.String(length=120), nullable=True),
        sa.Column('acepta_novedades', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('acepto_terminos_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('version_terminos', sa.String(length=20), nullable=True),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_perfil_usuario_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('usuario_id', name=op.f('pk_perfil_usuario'))
        )

    if not tiene('registro_pendiente'):
        op.create_table('registro_pendiente',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('correo', sa.String(length=254), nullable=False),
        sa.Column('nombres', sa.String(length=80), nullable=False),
        sa.Column('apellidos', sa.String(length=80), nullable=False),
        sa.Column('clave_hash', sa.String(length=255), nullable=False),
        sa.Column('sal', sa.String(length=32), nullable=False),
        sa.Column('codigo_hash', sa.String(length=64), nullable=False),
        sa.Column('expira_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('intentos', sa.Integer(), server_default='0', nullable=False),
        sa.Column('envios_hora', sa.Integer(), server_default='1', nullable=False),
        sa.Column('ventana_desde', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ultimo_envio_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ip', sa.String(length=64), nullable=True),
        sa.Column('verificado_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_registro_pendiente')),
        sa.UniqueConstraint('correo', name=op.f('uq_registro_pendiente_correo'))
        )
        with op.batch_alter_table('registro_pendiente', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_registro_pendiente_ultimo_envio_en'), ['ultimo_envio_en'], unique=False)
            batch_op.create_index(batch_op.f('ix_registro_pendiente_ip'), ['ip'], unique=False)


def downgrade() -> None:
    raise NotImplementedError('Restaura el respaldo.')
