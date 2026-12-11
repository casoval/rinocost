"""Comunidad: perfil público (alias, foto, ciudad), datos de precios en cada publicación y reportes de usuarios.

Revisión: 0010 · Anterior: 0009 · Creada: 2026-12-10
Idempotente como las anteriores: lo que ya exista (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def _tablas() -> set[str]:
    return set() if context.is_offline_mode() else set(sa.inspect(op.get_bind()).get_table_names())


def _columnas(tabla: str) -> set[str]:
    return set() if context.is_offline_mode() else {c['name'] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    existentes = _tablas()

    if 'publicacion' in existentes or context.is_offline_mode():
        nuevas = {'precios_ciudad': sa.String(length=120), 'precios_moneda': sa.String(length=3), 'precios_fecha': sa.Date()}
        ya = _columnas('publicacion')
        with op.batch_alter_table('publicacion', schema=None) as batch_op:
            for nombre, tipo in nuevas.items():
                if nombre not in ya:
                    batch_op.add_column(sa.Column(nombre, tipo, nullable=True))

    if 'perfil_comunidad' not in existentes:
        op.create_table('perfil_comunidad',
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('alias', sa.String(length=30), nullable=True),
        sa.Column('alias_norm', sa.String(length=30), nullable=True),
        sa.Column('bio', sa.String(length=300), nullable=True),
        sa.Column('ciudad', sa.String(length=120), nullable=True),
        sa.Column('foto', sa.LargeBinary(), nullable=True),
        sa.Column('foto_version', sa.Integer(), server_default='0', nullable=False),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_perfil_comunidad_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('usuario_id', name=op.f('pk_perfil_comunidad')),
        sa.UniqueConstraint('alias_norm', name=op.f('uq_perfil_comunidad_alias_norm'))
        )

    if 'reporte' not in existentes:
        op.create_table('reporte',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('reportante_id', sa.Integer(), nullable=False),
        sa.Column('reportado_id', sa.Integer(), nullable=False),
        sa.Column('publicacion_id', sa.Integer(), nullable=True),
        sa.Column('comentario_id', sa.Integer(), nullable=True),
        sa.Column('motivo', sa.String(length=20), nullable=False),
        sa.Column('detalle', sa.Text(), nullable=True),
        sa.Column('evidencia', sa.Text(), nullable=True),
        sa.Column('estado', sa.String(length=12), server_default='pendiente', nullable=False),
        sa.Column('nota_admin', sa.String(length=500), nullable=True),
        sa.Column('resuelto_por', sa.Integer(), nullable=True),
        sa.Column('resuelto_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['comentario_id'], ['comentario.id'], name=op.f('fk_reporte_comentario_id_comentario'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['publicacion_id'], ['publicacion.id'], name=op.f('fk_reporte_publicacion_id_publicacion'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['reportado_id'], ['usuario.id'], name=op.f('fk_reporte_reportado_id_usuario'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reportante_id'], ['usuario.id'], name=op.f('fk_reporte_reportante_id_usuario'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['resuelto_por'], ['usuario.id'], name=op.f('fk_reporte_resuelto_por_usuario'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_reporte'))
        )
        with op.batch_alter_table('reporte', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_reporte_reportante_id'), ['reportante_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_reporte_reportado_id'), ['reportado_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_reporte_estado'), ['estado'], unique=False)


def downgrade() -> None:
    op.drop_table('reporte')
    op.drop_table('perfil_comunidad')
    with op.batch_alter_table('publicacion', schema=None) as batch_op:
        batch_op.drop_column('precios_fecha')
        batch_op.drop_column('precios_moneda')
        batch_op.drop_column('precios_ciudad')
