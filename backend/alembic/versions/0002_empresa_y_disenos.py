"""Datos de la empresa (con logo) y diseños de los formularios B-1 y B-2.

Revisión: 0002 · Anterior: 0001 · Creada: 2026-12-05
Es idempotente como la 0001: si una tabla ya existe (base armada con create_all) no la vuelve a crear.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    """True si la tabla todavía no existe. (Con --sql no hay base que mirar: se asume que no existe.)"""
    if context.is_offline_mode():
        return True
    return tabla not in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if _nueva('diseno_guardado'):
        _crear_diseno_guardado()
    if _nueva('perfil_empresa'):
        _crear_perfil_empresa()


def _crear_diseno_guardado() -> None:
    op.create_table('diseno_guardado',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=120), nullable=False),
    sa.Column('definicion', sa.JSON(), nullable=False),
    sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_diseno_guardado')),
    sa.UniqueConstraint('nombre', name=op.f('uq_diseno_guardado_nombre'))
    )


def _crear_perfil_empresa() -> None:
    op.create_table('perfil_empresa',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=200), nullable=False),
    sa.Column('nit', sa.String(length=40), nullable=False),
    sa.Column('direccion', sa.String(length=300), nullable=False),
    sa.Column('ciudad', sa.String(length=120), nullable=False),
    sa.Column('telefonos', sa.JSON(), nullable=False),
    sa.Column('correo', sa.String(length=200), nullable=False),
    sa.Column('sitio_web', sa.String(length=200), nullable=False),
    sa.Column('eslogan', sa.String(length=200), nullable=False),
    sa.Column('representante', sa.String(length=200), nullable=False),
    sa.Column('cargo', sa.String(length=120), nullable=False),
    sa.Column('registro_profesional', sa.String(length=80), nullable=False),
    sa.Column('logo', sa.LargeBinary(), nullable=True),
    sa.Column('logo_tipo', sa.String(length=30), nullable=True),
    sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_perfil_empresa'))
    )


def downgrade() -> None:
    op.drop_table('perfil_empresa')
    op.drop_table('diseno_guardado')
