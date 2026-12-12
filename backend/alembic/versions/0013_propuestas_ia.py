"""IA: propuestas de cambio con aprobación (etapa 2.1) y permiso de proponer en el consentimiento.

Revisión: 0013 · Anterior: 0012 · Creada: 2026-12-11
Idempotente como las anteriores.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def _bind_inspect():
    return None if context.is_offline_mode() else sa.inspect(op.get_bind())


def upgrade() -> None:
    insp = _bind_inspect()
    if insp is None or not any(c['name'] == 'permite_propuestas' for c in insp.get_columns('consentimiento_ia')):
        with op.batch_alter_table('consentimiento_ia', schema=None) as batch_op:
            batch_op.add_column(sa.Column('permite_propuestas', sa.Boolean(), server_default='0', nullable=False))
    if insp is None or not insp.has_table('propuesta_ia'):
        op.create_table('propuesta_ia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('sesion_id', sa.Integer(), nullable=True),
        sa.Column('proyecto_id', sa.Integer(), nullable=False),
        sa.Column('agente', sa.String(length=30), nullable=False),
        sa.Column('titulo', sa.String(length=160), nullable=False),
        sa.Column('estado', sa.String(length=12), server_default='pendiente', nullable=False),
        sa.Column('cambios', sa.JSON(), nullable=False),
        sa.Column('vista_previa', sa.JSON(), nullable=True),
        sa.Column('efectos', sa.JSON(), nullable=True),
        sa.Column('resultado', sa.JSON(), nullable=True),
        sa.Column('creada_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('resuelta_en', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_propuesta_ia_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['sesion_id'], ['agente_sesion.id'], name=op.f('fk_propuesta_ia_sesion_id_agente_sesion'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_propuesta_ia_usuario_id_usuario'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_propuesta_ia'))
        )
        with op.batch_alter_table('propuesta_ia', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_propuesta_ia_estado'), ['estado'], unique=False)
            batch_op.create_index(batch_op.f('ix_propuesta_ia_proyecto_id'), ['proyecto_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_propuesta_ia_sesion_id'), ['sesion_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_propuesta_ia_usuario_id'), ['usuario_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('propuesta_ia', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_propuesta_ia_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_propuesta_ia_sesion_id'))
        batch_op.drop_index(batch_op.f('ix_propuesta_ia_proyecto_id'))
        batch_op.drop_index(batch_op.f('ix_propuesta_ia_estado'))
    op.drop_table('propuesta_ia')
    with op.batch_alter_table('consentimiento_ia', schema=None) as batch_op:
        batch_op.drop_column('permite_propuestas')
