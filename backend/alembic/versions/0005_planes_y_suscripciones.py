"""Planes, duraciones, promociones, suscripciones, ajustes de plataforma y auditoría (etapa 0.3).

Revisión: 0005 · Anterior: 0004 · Creada: 2026-12-09
Solo estructura. Los planes de ejemplo se siembran al arrancar (`planes.servicio.sembrar`) y nunca pisan lo que edite el administrador.
Idempotente como las anteriores: si la tabla ya existe (base armada con create_all) no se toca.
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    if context.is_offline_mode():
        return True
    return not sa.inspect(op.get_bind()).has_table(tabla)


def upgrade() -> None:
    if _nueva('plan'):
        op.create_table('plan',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('codigo', sa.String(length=30), nullable=False),
            sa.Column('nombre', sa.String(length=60), nullable=False),
            sa.Column('descripcion', sa.String(length=300), nullable=True),
            sa.Column('precio_mensual', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('moneda', sa.String(length=3), server_default='BOB', nullable=False),
            sa.Column('max_proyectos', sa.Integer(), nullable=True),
            sa.Column('max_bibliotecas', sa.Integer(), nullable=True),
            sa.Column('max_plantillas', sa.Integer(), nullable=True),
            sa.Column('max_usuarios', sa.Integer(), nullable=True),
            sa.Column('funciones', sa.JSON(), nullable=False),
            sa.Column('activo', sa.Boolean(), server_default='1', nullable=False),
            sa.Column('orden', sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_plan')),
            sa.UniqueConstraint('codigo', name=op.f('uq_plan_codigo')))
    if _nueva('plan_duracion'):
        op.create_table('plan_duracion',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('meses', sa.Integer(), nullable=False),
            sa.Column('descuento_pct', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('activo', sa.Boolean(), server_default='1', nullable=False),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_plan_duracion')),
            sa.UniqueConstraint('meses', name=op.f('uq_plan_duracion_meses')))
    if _nueva('promocion'):
        op.create_table('promocion',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('nombre', sa.String(length=120), nullable=False),
            sa.Column('tipo', sa.String(length=12), nullable=False),
            sa.Column('valor', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('plan_id', sa.Integer(), nullable=True),
            sa.Column('usuario_id', sa.Integer(), nullable=True),
            sa.Column('inicio', sa.DateTime(timezone=True), nullable=True),
            sa.Column('fin', sa.DateTime(timezone=True), nullable=True),
            sa.Column('activa', sa.Boolean(), server_default='1', nullable=False),
            sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['plan_id'], ['plan.id'], name=op.f('fk_promocion_plan_id_plan')),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_promocion_usuario_id_usuario')),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_promocion')))
        op.create_index(op.f('ix_promocion_plan_id'), 'promocion', ['plan_id'], unique=False)
        op.create_index(op.f('ix_promocion_usuario_id'), 'promocion', ['usuario_id'], unique=False)
    if _nueva('suscripcion'):
        op.create_table('suscripcion',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('usuario_id', sa.Integer(), nullable=False),
            sa.Column('plan_id', sa.Integer(), nullable=False),
            sa.Column('meses', sa.Integer(), nullable=False),
            sa.Column('inicio', sa.DateTime(timezone=True), nullable=False),
            sa.Column('fin', sa.DateTime(timezone=True), nullable=False),
            sa.Column('estado', sa.String(length=15), server_default='activa', nullable=False),
            sa.Column('origen', sa.String(length=10), server_default='manual', nullable=False),
            sa.Column('referencia', sa.String(length=120), nullable=True),
            sa.Column('moneda', sa.String(length=3), server_default='BOB', nullable=False),
            sa.Column('precio_lista', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('descuento_duracion', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('promocion_id', sa.Integer(), nullable=True),
            sa.Column('descuento_promocion', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('precio_final', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('creado_por', sa.Integer(), nullable=True),
            sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id'], name=op.f('fk_suscripcion_usuario_id_usuario')),
            sa.ForeignKeyConstraint(['plan_id'], ['plan.id'], name=op.f('fk_suscripcion_plan_id_plan')),
            sa.ForeignKeyConstraint(['promocion_id'], ['promocion.id'], name=op.f('fk_suscripcion_promocion_id_promocion')),
            sa.ForeignKeyConstraint(['creado_por'], ['usuario.id'], name=op.f('fk_suscripcion_creado_por_usuario')),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_suscripcion')))
        op.create_index(op.f('ix_suscripcion_usuario_id'), 'suscripcion', ['usuario_id'], unique=False)
    if _nueva('configuracion_plataforma'):
        op.create_table('configuracion_plataforma',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('combinar_descuentos', sa.String(length=10), server_default='acumular', nullable=False),
            sa.Column('dias_gracia', sa.Integer(), server_default='7', nullable=False),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_configuracion_plataforma')))
    if _nueva('auditoria'):
        op.create_table('auditoria',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('fecha', sa.DateTime(timezone=True), nullable=False),
            sa.Column('actor_id', sa.Integer(), nullable=True),
            sa.Column('accion', sa.String(length=60), nullable=False),
            sa.Column('objeto', sa.String(length=60), nullable=True),
            sa.Column('detalle', sa.JSON(), nullable=True),
            sa.Column('ip', sa.String(length=45), nullable=True),
            sa.ForeignKeyConstraint(['actor_id'], ['usuario.id'], name=op.f('fk_auditoria_actor_id_usuario')),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_auditoria')))
        op.create_index(op.f('ix_auditoria_fecha'), 'auditoria', ['fecha'], unique=False)
        op.create_index(op.f('ix_auditoria_actor_id'), 'auditoria', ['actor_id'], unique=False)
        op.create_index(op.f('ix_auditoria_accion'), 'auditoria', ['accion'], unique=False)


def downgrade() -> None:
    for t in ('auditoria', 'configuracion_plataforma', 'suscripcion', 'promocion', 'plan_duracion', 'plan'):
        op.drop_table(t)
