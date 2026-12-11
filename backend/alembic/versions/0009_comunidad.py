"""Comunidad: publicaciones, accesos, llevadas, calificaciones y comentarios.

Revisión: 0009 · Anterior: 0008 · Creada: 2026-12-10
Solo estructura. Idempotente como las anteriores: si las tablas ya existen (base armada con create_all) no se toca nada.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and sa.inspect(op.get_bind()).has_table('publicacion'):
        return
    op.create_table('publicacion',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.String(length=12), nullable=False),
    sa.Column('biblioteca_id', sa.Integer(), nullable=True),
    sa.Column('proyecto_id', sa.Integer(), nullable=True),
    sa.Column('titulo', sa.String(length=200), nullable=False),
    sa.Column('descripcion', sa.Text(), nullable=True),
    sa.Column('visibilidad', sa.String(length=10), nullable=False),
    sa.Column('comentarios_habilitados', sa.Boolean(), server_default='1', nullable=False),
    sa.Column('estado', sa.String(length=10), server_default='activa', nullable=False),
    sa.Column('motivo_retiro', sa.String(length=300), nullable=True),
    sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['biblioteca_id'], ['biblioteca.id'], name=op.f('fk_publicacion_biblioteca_id_biblioteca'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_publicacion_proyecto_id_proyecto'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_publicacion_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_publicacion')),
    sa.UniqueConstraint('biblioteca_id', name='uq_publicacion_biblioteca'),
    sa.UniqueConstraint('proyecto_id', name='uq_publicacion_proyecto')
    )
    with op.batch_alter_table('publicacion', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_publicacion_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('calificacion',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('publicacion_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('estrellas', sa.Integer(), nullable=False),
    sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['publicacion_id'], ['publicacion.id'], name=op.f('fk_calificacion_publicacion_id_publicacion'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_calificacion_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_calificacion')),
    sa.UniqueConstraint('publicacion_id', 'usuario_id', name='uq_calificacion_publicacion_usuario')
    )
    with op.batch_alter_table('calificacion', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_calificacion_publicacion_id'), ['publicacion_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_calificacion_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('comentario',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('publicacion_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('texto', sa.Text(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['publicacion_id'], ['publicacion.id'], name=op.f('fk_comentario_publicacion_id_publicacion'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_comentario_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_comentario'))
    )
    with op.batch_alter_table('comentario', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_comentario_publicacion_id'), ['publicacion_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_comentario_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('publicacion_acceso',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('publicacion_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['publicacion_id'], ['publicacion.id'], name=op.f('fk_publicacion_acceso_publicacion_id_publicacion'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_publicacion_acceso_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_publicacion_acceso')),
    sa.UniqueConstraint('publicacion_id', 'usuario_id', name='uq_publicacion_acceso')
    )
    with op.batch_alter_table('publicacion_acceso', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_publicacion_acceso_publicacion_id'), ['publicacion_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_publicacion_acceso_usuario_id'), ['usuario_id'], unique=False)

    op.create_table('publicacion_llevada',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('publicacion_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['publicacion_id'], ['publicacion.id'], name=op.f('fk_publicacion_llevada_publicacion_id_publicacion'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_publicacion_llevada_usuario_id_usuario'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_publicacion_llevada')),
    sa.UniqueConstraint('publicacion_id', 'usuario_id', name='uq_publicacion_llevada')
    )
    with op.batch_alter_table('publicacion_llevada', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_publicacion_llevada_publicacion_id'), ['publicacion_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_publicacion_llevada_usuario_id'), ['usuario_id'], unique=False)



def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('publicacion_llevada', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_publicacion_llevada_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_publicacion_llevada_publicacion_id'))

    op.drop_table('publicacion_llevada')
    with op.batch_alter_table('publicacion_acceso', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_publicacion_acceso_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_publicacion_acceso_publicacion_id'))

    op.drop_table('publicacion_acceso')
    with op.batch_alter_table('comentario', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_comentario_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_comentario_publicacion_id'))

    op.drop_table('comentario')
    with op.batch_alter_table('calificacion', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_calificacion_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_calificacion_publicacion_id'))

    op.drop_table('calificacion')
    with op.batch_alter_table('publicacion', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_publicacion_usuario_id'))

    op.drop_table('publicacion')
