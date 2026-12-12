"""Foro de la comunidad: temas, respuestas, «me sirvió» y reportes que apuntan a un tema o a una respuesta.

Revisión: 0015 · Anterior: 0014 · Creada: 2026-12-11
Idempotente como las anteriores: lo que ya exista (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def _insp():
    return None if context.is_offline_mode() else sa.inspect(op.get_bind())


def upgrade() -> None:
    insp = _insp()
    tiene = (lambda t: insp.has_table(t)) if insp is not None else (lambda t: False)

    if not tiene('foro_tema'):
        op.create_table('foro_tema',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('categoria', sa.String(length=20), nullable=False),
        sa.Column('titulo', sa.String(length=160), nullable=False),
        sa.Column('texto', sa.Text(), nullable=False),
        sa.Column('estado', sa.String(length=10), server_default='abierto', nullable=False),
        sa.Column('motivo_oculto', sa.String(length=300), nullable=True),
        sa.Column('fijado', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('resuelto', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('respuesta_util_id', sa.Integer(), nullable=True),
        sa.Column('vistas', sa.Integer(), server_default='0', nullable=False),
        sa.Column('editado_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ultima_actividad', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_foro_tema_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_foro_tema'))
        )
        with op.batch_alter_table('foro_tema', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_foro_tema_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_foro_tema_categoria'), ['categoria'], unique=False)
            batch_op.create_index(batch_op.f('ix_foro_tema_ultima_actividad'), ['ultima_actividad'], unique=False)

    if not tiene('foro_respuesta'):
        op.create_table('foro_respuesta',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tema_id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('texto', sa.Text(), nullable=False),
        sa.Column('oculta', sa.Boolean(), server_default='0', nullable=False),
        sa.Column('editado_en', sa.DateTime(timezone=True), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tema_id'], ['foro_tema.id'], name=op.f('fk_foro_respuesta_tema_id_foro_tema'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_foro_respuesta_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_foro_respuesta'))
        )
        with op.batch_alter_table('foro_respuesta', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_foro_respuesta_tema_id'), ['tema_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_foro_respuesta_usuario_id'), ['usuario_id'], unique=False)

    if not tiene('foro_me_sirve'):
        op.create_table('foro_me_sirve',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('tema_id', sa.Integer(), nullable=True),
        sa.Column('respuesta_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['respuesta_id'], ['foro_respuesta.id'], name=op.f('fk_foro_me_sirve_respuesta_id_foro_respuesta'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tema_id'], ['foro_tema.id'], name=op.f('fk_foro_me_sirve_tema_id_foro_tema'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_foro_me_sirve_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_foro_me_sirve')),
        sa.UniqueConstraint('usuario_id', 'respuesta_id', name='uq_foro_me_sirve_respuesta'),
        sa.UniqueConstraint('usuario_id', 'tema_id', name='uq_foro_me_sirve_tema')
        )
        with op.batch_alter_table('foro_me_sirve', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_foro_me_sirve_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_foro_me_sirve_tema_id'), ['tema_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_foro_me_sirve_respuesta_id'), ['respuesta_id'], unique=False)

    if insp is None or tiene('reporte'):
        ya = {c['name'] for c in insp.get_columns('reporte')} if insp is not None else set()
        with op.batch_alter_table('reporte', schema=None) as batch_op:
            if 'tema_id' not in ya:
                batch_op.add_column(sa.Column('tema_id', sa.Integer(), nullable=True))
                batch_op.create_foreign_key(batch_op.f('fk_reporte_tema_id_foro_tema'), 'foro_tema', ['tema_id'], ['id'], ondelete='SET NULL')
            if 'foro_respuesta_id' not in ya:
                batch_op.add_column(sa.Column('foro_respuesta_id', sa.Integer(), nullable=True))
                batch_op.create_foreign_key(batch_op.f('fk_reporte_foro_respuesta_id_foro_respuesta'), 'foro_respuesta', ['foro_respuesta_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('reporte', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_reporte_foro_respuesta_id_foro_respuesta'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_reporte_tema_id_foro_tema'), type_='foreignkey')
        batch_op.drop_column('foro_respuesta_id')
        batch_op.drop_column('tema_id')
    op.drop_table('foro_me_sirve')
    op.drop_table('foro_respuesta')
    op.drop_table('foro_tema')
