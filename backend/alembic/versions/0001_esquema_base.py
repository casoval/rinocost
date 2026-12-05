"""Esquema base de RinoCost (todo lo que existía al adoptar Alembic).

Es IDEMPOTENTE a propósito, porque tiene que servir para dos casos:
  * Base nueva (vacía): crea todas las tablas.
  * Base anterior a Alembic (la que ya tenía proyectos): crea solo las tablas que le falten y agrega las columnas que
    antes se agregaban a mano (init_db._agregar_columnas_faltantes). No toca ni borra datos.
Desde esta revisión, TODO cambio de esquema va en una revisión nueva:  alembic revision --autogenerate -m "…"
"""
from alembic import context, op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _nueva(tabla: str) -> bool:
    """True si la tabla todavía no existe en la base. (Con --sql no hay base que mirar: se asume vacía.)"""
    if context.is_offline_mode():
        return True
    return tabla not in sa.inspect(op.get_bind()).get_table_names()


def _agregar_si_falta(tabla: str, columna: sa.Column) -> None:
    """Agrega la columna a una tabla que ya existía (base anterior a Alembic) si todavía no la tiene."""
    if context.is_offline_mode():
        return
    insp = sa.inspect(op.get_bind())
    if tabla in insp.get_table_names() and columna.name not in {c["name"] for c in insp.get_columns(tabla)}:
        op.add_column(tabla, columna)


def _nombrar_unicos_sin_nombre() -> None:
    """SQLite: las bases creadas antes de Alembic tienen UNIQUE sin nombre en estas dos tablas. Se reconstruyen (sin perder
    filas) para darles el nombre que ya tienen las bases nuevas; así los dos tipos de base quedan idénticos y
    `alembic revision --autogenerate` no inventa cambios."""
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    for tabla in ("especificacion_item", "perfil_costos"):
        insp = sa.inspect(bind)
        if tabla in insp.get_table_names() and any(u["name"] is None for u in insp.get_unique_constraints(tabla)):
            with op.batch_alter_table(tabla, recreate="always",
                                      naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"}):
                pass


def _asegurar_fk_de_apu_a_grupo() -> None:
    """apu.grupo_id se agregó con ALTER TABLE en bases antiguas y así quedó SIN su clave foránea. Se agrega para que esas bases
    queden idénticas a las nuevas. Una referencia a un grupo que ya no existe se deja en NULL (es lo que haría ON DELETE SET NULL)."""
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "apu" not in insp.get_table_names() or "grupo_apu" not in insp.get_table_names():
        return
    if any(fk["referred_table"] == "grupo_apu" for fk in insp.get_foreign_keys("apu")):
        return
    op.execute("UPDATE apu SET grupo_id = NULL WHERE grupo_id IS NOT NULL AND grupo_id NOT IN (SELECT id FROM grupo_apu)")
    with op.batch_alter_table("apu") as batch_op:
        batch_op.create_foreign_key(op.f("fk_apu_grupo_id_grupo_apu"), "grupo_apu", ["grupo_id"], ["id"], ondelete="SET NULL")


def upgrade() -> None:
    if _nueva('confirmacion'):
        op.create_table('confirmacion',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dato', sa.String(length=10), nullable=False),
        sa.Column('clave', sa.String(length=300), nullable=False),
        sa.Column('contexto', sa.String(length=400), nullable=False),
        sa.Column('valor', sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=True),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('actualizado_en', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_confirmacion')),
        sa.UniqueConstraint('dato', 'clave', 'contexto', name='uq_confirmacion')
        )
        with op.batch_alter_table('confirmacion', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_confirmacion_clave'), ['clave'], unique=False)

    if _nueva('equivalencia_recurso'):
        op.create_table('equivalencia_recurso',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('nombre_a', sa.String(length=200), nullable=False),
        sa.Column('nombre_b', sa.String(length=200), nullable=False),
        sa.Column('clave_a', sa.String(length=200), nullable=False),
        sa.Column('clave_b', sa.String(length=200), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_equivalencia_recurso')),
        sa.UniqueConstraint('tipo', 'clave_a', 'clave_b', name='uq_equivalencia_recurso')
        )
        with op.batch_alter_table('equivalencia_recurso', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_equivalencia_recurso_clave_a'), ['clave_a'], unique=False)
            batch_op.create_index(batch_op.f('ix_equivalencia_recurso_clave_b'), ['clave_b'], unique=False)

    if _nueva('perfil_costos'):
        op.create_table('perfil_costos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column('definicion', sa.JSON(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_perfil_costos')),
        sa.UniqueConstraint('nombre', name=op.f('uq_perfil_costos_nombre'))
        )

    if _nueva('region'):
        op.create_table('region',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=120), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('padre_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['padre_id'], ['region.id'], name=op.f('fk_region_padre_id_region')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_region'))
        )

    if _nueva('unidad'):
        op.create_table('unidad',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('simbolo', sa.String(length=20), nullable=False),
        sa.Column('clave', sa.String(length=20), nullable=False),
        sa.Column('nombre', sa.String(length=60), nullable=True),
        sa.Column('predefinida', sa.Boolean(), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_unidad')),
        sa.UniqueConstraint('tipo', 'clave', name='uq_unidad_tipo_clave')
        )

    if _nueva('biblioteca'):
        op.create_table('biblioteca',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=True),
        sa.Column('publica', sa.Boolean(), nullable=False),
        sa.Column('region_id', sa.Integer(), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('prioridad', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['region_id'], ['region.id'], name=op.f('fk_biblioteca_region_id_region')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_biblioteca'))
        )

    if _nueva('proyecto'):
        op.create_table('proyecto',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('entidad', sa.String(length=200), nullable=True),
        sa.Column('ubicacion', sa.String(length=200), nullable=True),
        sa.Column('notas', sa.Text(), nullable=True),
        sa.Column('region_id', sa.Integer(), nullable=True),
        sa.Column('archivo_b1', sa.String(length=255), nullable=True),
        sa.Column('modo_recursos', sa.String(length=20), nullable=False),
        sa.Column('modelo_costos', sa.JSON(), nullable=True),
        sa.Column('precio_referencial', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.Column('es_plantilla', sa.Boolean(), server_default='0', nullable=False),
        sa.ForeignKeyConstraint(['region_id'], ['region.id'], name=op.f('fk_proyecto_region_id_region')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_proyecto'))
        )
        with op.batch_alter_table('proyecto', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_proyecto_es_plantilla'), ['es_plantilla'], unique=False)

    if _nueva('alerta_importacion'):
        op.create_table('alerta_importacion',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), nullable=False),
        sa.Column('item_numero', sa.Integer(), nullable=True),
        sa.Column('origen', sa.String(length=20), nullable=False),
        sa.Column('nivel', sa.String(length=20), nullable=False),
        sa.Column('codigo', sa.String(length=60), nullable=False),
        sa.Column('mensaje', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_alerta_importacion_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_alerta_importacion'))
        )
        with op.batch_alter_table('alerta_importacion', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_alerta_importacion_proyecto_id'), ['proyecto_id'], unique=False)

    if _nueva('grupo_apu'):
        op.create_table('grupo_apu',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('biblioteca_id', sa.Integer(), nullable=False),
        sa.Column('padre_id', sa.Integer(), nullable=True),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['biblioteca_id'], ['biblioteca.id'], name=op.f('fk_grupo_apu_biblioteca_id_biblioteca'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['padre_id'], ['grupo_apu.id'], name=op.f('fk_grupo_apu_padre_id_grupo_apu'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_grupo_apu'))
        )
        with op.batch_alter_table('grupo_apu', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_grupo_apu_biblioteca_id'), ['biblioteca_id'], unique=False)

    if _nueva('modulo'):
        op.create_table('modulo',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), nullable=False),
        sa.Column('codigo', sa.String(length=20), nullable=False),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_modulo_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_modulo'))
        )
        with op.batch_alter_table('modulo', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_modulo_proyecto_id'), ['proyecto_id'], unique=False)

    if _nueva('pregunta_omitida'):
        op.create_table('pregunta_omitida',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('proyecto_id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=400), nullable=False),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_pregunta_omitida_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_pregunta_omitida')),
        sa.UniqueConstraint('proyecto_id', 'clave', name='uq_pregunta_omitida')
        )
        with op.batch_alter_table('pregunta_omitida', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_pregunta_omitida_proyecto_id'), ['proyecto_id'], unique=False)

    if _nueva('recurso'):
        op.create_table('recurso',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('biblioteca_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('nombre', sa.String(length=200), nullable=False),
        sa.Column('nombre_normalizado', sa.String(length=200), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=False),
        sa.Column('precio_referencia', sa.Numeric(precision=18, scale=4), nullable=True),
        sa.ForeignKeyConstraint(['biblioteca_id'], ['biblioteca.id'], name=op.f('fk_recurso_biblioteca_id_biblioteca'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_recurso'))
        )
        with op.batch_alter_table('recurso', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_recurso_biblioteca_id'), ['biblioteca_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_recurso_nombre_normalizado'), ['nombre_normalizado'], unique=False)

    if _nueva('apu'):
        op.create_table('apu',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('biblioteca_id', sa.Integer(), nullable=True),
        sa.Column('proyecto_id', sa.Integer(), nullable=True),
        sa.Column('origen_apu_id', sa.Integer(), nullable=True),
        sa.Column('codigo', sa.String(length=40), nullable=True),
        sa.Column('nombre', sa.String(length=300), nullable=False),
        sa.Column('nombre_normalizado', sa.String(length=300), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=False),
        sa.Column('unidad_normalizada', sa.String(length=20), nullable=False),
        sa.Column('grupo_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['biblioteca_id'], ['biblioteca.id'], name=op.f('fk_apu_biblioteca_id_biblioteca'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['grupo_id'], ['grupo_apu.id'], name=op.f('fk_apu_grupo_id_grupo_apu'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['origen_apu_id'], ['apu.id'], name=op.f('fk_apu_origen_apu_id_apu'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_apu_proyecto_id_proyecto'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_apu'))
        )
        with op.batch_alter_table('apu', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_apu_nombre_normalizado'), ['nombre_normalizado'], unique=False)

    if _nueva('precio_recurso'):
        op.create_table('precio_recurso',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recurso_id', sa.Integer(), nullable=False),
        sa.Column('region_id', sa.Integer(), nullable=True),
        sa.Column('valor', sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column('moneda', sa.String(length=3), nullable=False),
        sa.Column('condicion', sa.String(length=20), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('fuente', sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(['recurso_id'], ['recurso.id'], name=op.f('fk_precio_recurso_recurso_id_recurso'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['region_id'], ['region.id'], name=op.f('fk_precio_recurso_region_id_region')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_precio_recurso'))
        )
        with op.batch_alter_table('precio_recurso', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_precio_recurso_recurso_id'), ['recurso_id'], unique=False)

    if _nueva('apu_linea'):
        op.create_table('apu_linea',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('apu_id', sa.Integer(), nullable=False),
        sa.Column('recurso_id', sa.Integer(), nullable=True),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('descripcion', sa.String(length=300), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=False),
        sa.Column('cantidad', sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column('precio_unitario', sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column('origen_dato', sa.String(length=20), nullable=False),
        sa.Column('origen_rendimiento', sa.String(length=20), nullable=False),
        sa.Column('requerido_por_pliego', sa.Boolean(), nullable=False),
        sa.Column('estado', sa.String(length=20), nullable=False),
        sa.Column('formula', sa.Text(), nullable=True),
        sa.Column('fuente', sa.String(length=300), nullable=True),
        sa.Column('confianza', sa.String(length=12), nullable=True),
        sa.Column('estimacion', sa.Text(), nullable=True),
        sa.Column('valores_base', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['apu_id'], ['apu.id'], name=op.f('fk_apu_linea_apu_id_apu'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recurso_id'], ['recurso.id'], name=op.f('fk_apu_linea_recurso_id_recurso'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_apu_linea'))
        )
        with op.batch_alter_table('apu_linea', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_apu_linea_apu_id'), ['apu_id'], unique=False)

    if _nueva('equivalencia'):
        op.create_table('equivalencia',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('clave', sa.String(length=400), nullable=False),
        sa.Column('apu_id', sa.Integer(), nullable=False),
        sa.Column('creado_en', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['apu_id'], ['apu.id'], name=op.f('fk_equivalencia_apu_id_apu'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_equivalencia'))
        )
        with op.batch_alter_table('equivalencia', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_equivalencia_clave'), ['clave'], unique=True)

    if _nueva('item'):
        op.create_table('item',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('modulo_id', sa.Integer(), nullable=False),
        sa.Column('numero', sa.Integer(), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False),
        sa.Column('descripcion', sa.Text(), nullable=False),
        sa.Column('descripcion_original', sa.Text(), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=False),
        sa.Column('unidad_normalizada', sa.String(length=20), nullable=False),
        sa.Column('cantidad', sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column('cantidad_texto', sa.String(length=40), nullable=False),
        sa.Column('pagina', sa.Integer(), nullable=False),
        sa.Column('bloqueado', sa.Boolean(), nullable=False),
        sa.Column('origen', sa.String(length=20), nullable=False),
        sa.Column('modo_precio', sa.String(length=20), nullable=False),
        sa.Column('precio_unitario', sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column('apu_id', sa.Integer(), nullable=True),
        sa.Column('vinculo_confianza', sa.String(length=10), nullable=True),
        sa.Column('vinculo_confirmado', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['apu_id'], ['apu.id'], name=op.f('fk_item_apu_id_apu'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['modulo_id'], ['modulo.id'], name=op.f('fk_item_modulo_id_modulo'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_item'))
        )
        with op.batch_alter_table('item', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_item_modulo_id'), ['modulo_id'], unique=False)

    if _nueva('dato_tecnico_item'):
        op.create_table('dato_tecnico_item',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=30), nullable=False),
        sa.Column('valor', sa.String(length=120), nullable=False),
        sa.Column('fragmento', sa.Text(), nullable=False),
        sa.Column('pagina', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['item_id'], ['item.id'], name=op.f('fk_dato_tecnico_item_item_id_item'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_dato_tecnico_item'))
        )
        with op.batch_alter_table('dato_tecnico_item', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_dato_tecnico_item_item_id'), ['item_id'], unique=False)

    if _nueva('especificacion_item'):
        op.create_table('especificacion_item',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('titulo', sa.Text(), nullable=False),
        sa.Column('unidad_spec', sa.String(length=40), nullable=True),
        sa.Column('modulo_spec', sa.String(length=200), nullable=True),
        sa.Column('pagina', sa.Integer(), nullable=False),
        sa.Column('archivo', sa.String(length=255), nullable=True),
        sa.Column('sin_materiales', sa.Boolean(), nullable=False),
        sa.Column('caracteristicas', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['item_id'], ['item.id'], name=op.f('fk_especificacion_item_item_id_item'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_especificacion_item')),
        sa.UniqueConstraint('item_id', name=op.f('uq_especificacion_item_item_id'))
        )

    if _nueva('requisito_recurso'):
        op.create_table('requisito_recurso',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('nombre', sa.String(length=300), nullable=False),
        sa.Column('unidad', sa.String(length=20), nullable=True),
        sa.Column('unidad_normalizada', sa.String(length=20), nullable=True),
        sa.Column('detalle', sa.String(length=300), nullable=True),
        sa.Column('pagina', sa.Integer(), nullable=False),
        sa.Column('fragmento', sa.Text(), nullable=False),
        sa.Column('estado', sa.String(length=20), nullable=False),
        sa.Column('recurso_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['item_id'], ['item.id'], name=op.f('fk_requisito_recurso_item_id_item'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recurso_id'], ['recurso.id'], name=op.f('fk_requisito_recurso_recurso_id_recurso'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_requisito_recurso'))
        )
        with op.batch_alter_table('requisito_recurso', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_requisito_recurso_item_id'), ['item_id'], unique=False)

    # Columnas que se agregaron DESPUÉS de crear su tabla, en bases anteriores a Alembic (en una base nueva ya vienen en
    # el create_table de arriba y esto no hace nada).
    _agregar_si_falta("proyecto", sa.Column("modelo_costos", sa.JSON(), nullable=True))
    _agregar_si_falta("proyecto", sa.Column("ubicacion", sa.String(length=200), nullable=True))
    _agregar_si_falta("proyecto", sa.Column("notas", sa.Text(), nullable=True))
    _agregar_si_falta("proyecto", sa.Column("es_plantilla", sa.Boolean(), server_default="0", nullable=False))
    _agregar_si_falta("proyecto", sa.Column("precio_referencial", sa.Numeric(precision=18, scale=2), nullable=True))
    _agregar_si_falta("apu", sa.Column("grupo_id", sa.Integer(), nullable=True))
    _agregar_si_falta("biblioteca", sa.Column("prioridad", sa.Integer(), server_default="100", nullable=False))
    _agregar_si_falta("recurso", sa.Column("precio_referencia", sa.Numeric(precision=18, scale=4), nullable=True))
    _agregar_si_falta("apu_linea", sa.Column("confianza", sa.String(length=12), nullable=True))
    _agregar_si_falta("apu_linea", sa.Column("estimacion", sa.Text(), nullable=True))
    _agregar_si_falta("apu_linea", sa.Column("valores_base", sa.Text(), nullable=True))
    _nombrar_unicos_sin_nombre()
    _asegurar_fk_de_apu_a_grupo()


def downgrade() -> None:
    raise NotImplementedError("El esquema base no se puede deshacer: borraría todas las tablas y todos los datos.")
