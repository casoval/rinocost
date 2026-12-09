"""Cada dato pasa a tener dueño (etapa 0.2): columna usuario_id en las tablas raíz y restricciones únicas POR dueño.

Revisión: 0004 · Anterior: 0003 · Creada: 2026-12-08
Las filas que ya existen quedan SIN dueño (usuario_id vacío): nadie las ve hasta asignarlas con `python -m app.auth.adoptar`.
Es idempotente como las anteriores: si la tabla ya tiene la columna (base armada con create_all) no se toca.
En `unidad`, usuario_id vacío significa «predefinida» (la ven todos).
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None




def _falta_dueno(tabla: str) -> bool:
    """True si la tabla todavía no tiene usuario_id. (Con --sql no hay base que mirar: se asume que falta.)"""
    if context.is_offline_mode():
        return True
    return 'usuario_id' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(tabla)}


def upgrade() -> None:
    if _falta_dueno('biblioteca'):
        with op.batch_alter_table('biblioteca', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.create_index(batch_op.f('ix_biblioteca_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_foreign_key(batch_op.f('fk_biblioteca_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('confirmacion'):
        with op.batch_alter_table('confirmacion', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_constraint(batch_op.f('uq_confirmacion'), type_='unique')
            batch_op.create_index(batch_op.f('ix_confirmacion_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_confirmacion_usuario', ['usuario_id', 'dato', 'clave', 'contexto'])
            batch_op.create_foreign_key(batch_op.f('fk_confirmacion_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('diseno_guardado'):
        with op.batch_alter_table('diseno_guardado', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_constraint(batch_op.f('uq_diseno_guardado_nombre'), type_='unique')
            batch_op.create_index(batch_op.f('ix_diseno_guardado_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_diseno_guardado_usuario_nombre', ['usuario_id', 'nombre'])
            batch_op.create_foreign_key(batch_op.f('fk_diseno_guardado_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('equivalencia'):
        with op.batch_alter_table('equivalencia', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_index(batch_op.f('ix_equivalencia_clave'))
            batch_op.create_index(batch_op.f('ix_equivalencia_clave'), ['clave'], unique=False)
            batch_op.create_index(batch_op.f('ix_equivalencia_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_equivalencia_usuario_clave', ['usuario_id', 'clave'])
            batch_op.create_foreign_key(batch_op.f('fk_equivalencia_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('equivalencia_recurso'):
        with op.batch_alter_table('equivalencia_recurso', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_constraint(batch_op.f('uq_equivalencia_recurso'), type_='unique')
            batch_op.create_index(batch_op.f('ix_equivalencia_recurso_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_equivalencia_recurso_usuario', ['usuario_id', 'tipo', 'clave_a', 'clave_b'])
            batch_op.create_foreign_key(batch_op.f('fk_equivalencia_recurso_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('perfil_costos'):
        with op.batch_alter_table('perfil_costos', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_constraint(batch_op.f('uq_perfil_costos_nombre'), type_='unique')
            batch_op.create_index(batch_op.f('ix_perfil_costos_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_perfil_costos_usuario_nombre', ['usuario_id', 'nombre'])
            batch_op.create_foreign_key(batch_op.f('fk_perfil_costos_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('perfil_empresa'):
        with op.batch_alter_table('perfil_empresa', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.create_index(batch_op.f('ix_perfil_empresa_usuario_id'), ['usuario_id'], unique=True)
            batch_op.create_foreign_key(batch_op.f('fk_perfil_empresa_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('proyecto'):
        with op.batch_alter_table('proyecto', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.create_index(batch_op.f('ix_proyecto_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_foreign_key(batch_op.f('fk_proyecto_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


    if _falta_dueno('unidad'):
        with op.batch_alter_table('unidad', schema=None) as batch_op:
            batch_op.add_column(sa.Column('usuario_id', sa.Integer(), nullable=True))
            batch_op.drop_constraint(batch_op.f('uq_unidad_tipo_clave'), type_='unique')
            batch_op.create_index(batch_op.f('ix_unidad_usuario_id'), ['usuario_id'], unique=False)
            batch_op.create_unique_constraint('uq_unidad_usuario_tipo_clave', ['usuario_id', 'tipo', 'clave'])
            batch_op.create_foreign_key(batch_op.f('fk_unidad_usuario_id_usuario'), 'usuario', ['usuario_id'], ['id'])


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('unidad', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_unidad_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_unidad_usuario_tipo_clave', type_='unique')
        batch_op.drop_index(batch_op.f('ix_unidad_usuario_id'))
        batch_op.create_unique_constraint(batch_op.f('uq_unidad_tipo_clave'), ['tipo', 'clave'])
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('proyecto', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_proyecto_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_proyecto_usuario_id'))
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('perfil_empresa', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_perfil_empresa_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_perfil_empresa_usuario_id'))
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('perfil_costos', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_perfil_costos_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_perfil_costos_usuario_nombre', type_='unique')
        batch_op.drop_index(batch_op.f('ix_perfil_costos_usuario_id'))
        batch_op.create_unique_constraint(batch_op.f('uq_perfil_costos_nombre'), ['nombre'])
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('equivalencia_recurso', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_equivalencia_recurso_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_equivalencia_recurso_usuario', type_='unique')
        batch_op.drop_index(batch_op.f('ix_equivalencia_recurso_usuario_id'))
        batch_op.create_unique_constraint(batch_op.f('uq_equivalencia_recurso'), ['tipo', 'clave_a', 'clave_b'])
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('equivalencia', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_equivalencia_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_equivalencia_usuario_clave', type_='unique')
        batch_op.drop_index(batch_op.f('ix_equivalencia_usuario_id'))
        batch_op.drop_index(batch_op.f('ix_equivalencia_clave'))
        batch_op.create_index(batch_op.f('ix_equivalencia_clave'), ['clave'], unique=1)
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('diseno_guardado', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_diseno_guardado_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_diseno_guardado_usuario_nombre', type_='unique')
        batch_op.drop_index(batch_op.f('ix_diseno_guardado_usuario_id'))
        batch_op.create_unique_constraint(batch_op.f('uq_diseno_guardado_nombre'), ['nombre'])
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('confirmacion', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_confirmacion_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_constraint('uq_confirmacion_usuario', type_='unique')
        batch_op.drop_index(batch_op.f('ix_confirmacion_usuario_id'))
        batch_op.create_unique_constraint(batch_op.f('uq_confirmacion'), ['dato', 'clave', 'contexto'])
        batch_op.drop_column('usuario_id')

    with op.batch_alter_table('biblioteca', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_biblioteca_usuario_id_usuario'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_biblioteca_usuario_id'))
        batch_op.drop_column('usuario_id')

    # ### end Alembic commands ###
