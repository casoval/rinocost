"""Modelo de datos (primera versión).

Ya incluye lo que se usa hoy (proyecto, módulos, ítems del B-1, alertas) y la base
de lo que viene (regiones, bibliotecas, recursos con precio por región, APU con
origen por línea).

Si cambias algo aquí (tabla, columna, índice), crea su migración desde backend/:
    alembic revision --autogenerate -m "qué cambia"      (revisa el archivo generado en alembic/versions/)
Se aplica sola al arrancar la app, o a mano con:  alembic upgrade head
La prueba tests/test_migraciones.py falla si olvidas la migración. Empezar de cero (BORRA todo):  python -m app.db.init_db --reset
"""
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import event, inspect, JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class Region(Base):
    __tablename__ = "region"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(20))  # pais | departamento | ciudad | zona
    padre_id: Mapped[Optional[int]] = mapped_column(ForeignKey("region.id"))


# ---- Proyecto importado desde la convocatoria ------------------------------


class Proyecto(Base):
    __tablename__ = "proyecto"
    cronograma_form: Mapped[Optional[dict]] = mapped_column(JSON)  # opciones del último cronograma calculado
    numeracion: Mapped[Optional[dict]] = mapped_column(JSON)  # None = estándar (M01, ítems corridos)
    estructura: Mapped[Optional[dict]] = mapped_column(JSON)  # None = lo importado está fijo; si no, edición libre (ver services/estructura.py)
    vista_columnas: Mapped[Optional[list]] = mapped_column(JSON)  # orden y visibilidad de las columnas de la tabla: [{id, visible}]; None = la de siempre
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    nombre: Mapped[str] = mapped_column(String(200))
    entidad: Mapped[Optional[str]] = mapped_column(String(200))
    ubicacion: Mapped[Optional[str]] = mapped_column(String(200))
    notas: Mapped[Optional[str]] = mapped_column(Text)
    region_id: Mapped[Optional[int]] = mapped_column(ForeignKey("region.id"))
    archivo_b1: Mapped[Optional[str]] = mapped_column(String(255))
    modo_recursos: Mapped[str] = mapped_column(String(20), default="hibrido")  # pliego | biblioteca | hibrido
    modelo_costos: Mapped[Optional[dict]] = mapped_column(JSON)  # copia congelada del modelo de cálculo (None = solo costo directo)
    # Tope de la convocatoria o del cliente (precio referencial). Solo sirve para comparar y para el ajuste del presupuesto.
    precio_referencial: Mapped[Optional[float]] = mapped_column(Numeric(18, 2))
    # Cómo se presenta la propuesta: «fisica» (impresa, con el B-1 en PDF) o «virtual» (por el RUPE del SICOES, con el Excel del
    # Formulario 100). En la virtual cada ítem lleva el código del SICOES y el presupuesto se devuelve en los formatos del RUPE.
    modalidad: Mapped[str] = mapped_column(String(10), default="fisica", server_default="fisica")
    cuce: Mapped[Optional[str]] = mapped_column(String(40))  # código único de contratación (ej.: 26-0389-00-1698236-2-1)
    # Moneda en la que se trabaja y presenta el proyecto. TODO se guarda en bolivianos; esto solo decide cómo se ve y cómo se escribe.
    # `tc_valor` = bolivianos por 1 unidad de `moneda`, congelado al elegirla (cambia solo si la persona lo actualiza). BOB: sin cambio.
    moneda: Mapped[str] = mapped_column(String(3), default="BOB", server_default="BOB")
    tc_valor: Mapped[Optional[float]] = mapped_column(Numeric(24, 10))
    tc_fecha: Mapped[Optional[date]] = mapped_column(Date)  # fecha del dato (o en que la persona lo escribió)
    tc_fuente: Mapped[Optional[str]] = mapped_column(String(60))  # «BCB», «BCB+BCRP», «manual»…
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    # Una plantilla es un proyecto «de molde» (módulos e ítems con cantidades fijas): no sale en la lista de proyectos y se
    # administra desde Bibliotecas → Plantillas. Su descripción se guarda en `notas`.
    es_plantilla: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)

    modulos: Mapped[list["Modulo"]] = relationship(
        back_populates="proyecto", cascade="all, delete-orphan", order_by="Modulo.orden"
    )
    alertas: Mapped[list["AlertaImportacion"]] = relationship(
        back_populates="proyecto", cascade="all, delete-orphan", order_by="AlertaImportacion.id"
    )
    columnas: Mapped[list["ColumnaProyecto"]] = relationship(
        back_populates="proyecto", cascade="all, delete-orphan", order_by="ColumnaProyecto.orden, ColumnaProyecto.id"
    )
    apus: Mapped[list["Apu"]] = relationship(back_populates="proyecto", cascade="all, delete-orphan")


class Modulo(Base):
    __tablename__ = "modulo"
    nombre_original: Mapped[Optional[str]] = mapped_column(String(200))  # el leído del documento, si se corrigió
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    codigo: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(Integer)

    proyecto: Mapped["Proyecto"] = relationship(back_populates="modulos")
    items: Mapped[list["Item"]] = relationship(
        back_populates="modulo", cascade="all, delete-orphan", order_by="Item.orden"
    )


class ColumnaProyecto(Base):
    """Columna propia del presupuesto de un proyecto (observaciones, proveedor, cálculos auxiliares…). Sus valores viven en `Item.extras`
    bajo `clave`, que no cambia aunque se renombre el título."""
    __tablename__ = "columna_proyecto"
    __table_args__ = (UniqueConstraint("proyecto_id", "clave", name="uq_columna_proyecto_clave"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    clave: Mapped[str] = mapped_column(String(20))
    titulo: Mapped[str] = mapped_column(String(80))
    tipo: Mapped[str] = mapped_column(String(20))  # texto | texto_largo | numero | moneda | porcentaje | fecha | casilla | lista
    orden: Mapped[int] = mapped_column(Integer, default=0)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # decimales, opciones, total, ancho, visible

    proyecto: Mapped["Proyecto"] = relationship(back_populates="columnas")


class Item(Base):
    """Ítem del proyecto. Los campos del B-1 son de solo lectura (bloqueado=True)."""

    __tablename__ = "item"
    id: Mapped[int] = mapped_column(primary_key=True)
    modulo_id: Mapped[int] = mapped_column(ForeignKey("modulo.id", ondelete="CASCADE"), index=True)
    numero: Mapped[int] = mapped_column(Integer)  # numeración original del B-1
    codigo: Mapped[Optional[str]] = mapped_column(String(20))  # código del ítem en el SICOES (propuesta virtual; el RUPE identifica los ítems por él)
    orden: Mapped[int] = mapped_column(Integer)
    descripcion: Mapped[str] = mapped_column(Text)
    descripcion_original: Mapped[str] = mapped_column(Text)
    unidad: Mapped[str] = mapped_column(String(20))
    unidad_normalizada: Mapped[str] = mapped_column(String(20))
    cantidad: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    cantidad_texto: Mapped[str] = mapped_column(String(40))
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    bloqueado: Mapped[bool] = mapped_column(Boolean, default=True)
    codigo_interno: Mapped[Optional[str]] = mapped_column(String(40))  # el de la biblioteca (distinto del SICOES)
    original: Mapped[Optional[dict]] = mapped_column(JSON)  # lo leído del documento, antes de «Corregir» (None = sin correcciones)
    origen: Mapped[str] = mapped_column(String(20), default="b1")  # b1 | biblioteca | manual | ifc | plantilla
    modo_precio: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente | directo | apu | global
    precio_unitario: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    # Si la persona escribió el precio directo en otra moneda: cuál y cuánto escribió (el precio en bolivianos sale de ahí). Vacío = en Bs.
    moneda_origen: Mapped[Optional[str]] = mapped_column(String(3))
    monto_origen: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    apu_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apu.id", ondelete="SET NULL"), index=True)
    vinculo_confianza: Mapped[Optional[str]] = mapped_column(String(10))  # alta | media | baja (del vínculo con la biblioteca)
    vinculo_confirmado: Mapped[bool] = mapped_column(Boolean, default=False)  # True si la persona lo eligió o confirmó
    # Valores de las columnas propias del proyecto ({clave de la columna: valor}). Son auxiliares: NO entran en ningún precio ni total.
    # Al cambiarlos se reasigna el diccionario entero (SQLAlchemy no detecta cambios hechos dentro de un JSON).
    extras: Mapped[Optional[dict]] = mapped_column(JSON)

    modulo: Mapped["Modulo"] = relationship(back_populates="items")
    apu: Mapped[Optional["Apu"]] = relationship(foreign_keys="Item.apu_id")
    especificacion: Mapped[Optional["EspecificacionItem"]] = relationship(cascade="all, delete-orphan", uselist=False)
    requisitos: Mapped[list["RequisitoRecurso"]] = relationship(
        cascade="all, delete-orphan", order_by="RequisitoRecurso.id"
    )
    datos_tecnicos: Mapped[list["DatoTecnicoItem"]] = relationship(
        cascade="all, delete-orphan", order_by="DatoTecnicoItem.id"
    )


class EspecificacionItem(Base):
    """Especificación técnica asignada a un ítem (por número). El B-1 sigue mandando."""

    __tablename__ = "especificacion_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"), unique=True)
    titulo: Mapped[str] = mapped_column(Text)
    unidad_spec: Mapped[Optional[str]] = mapped_column(String(40))
    modulo_spec: Mapped[Optional[str]] = mapped_column(String(200))
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    archivo: Mapped[Optional[str]] = mapped_column(String(255))
    sin_materiales: Mapped[bool] = mapped_column(Boolean, default=False)
    caracteristicas: Mapped[Optional[list]] = mapped_column(JSON)


class RequisitoRecurso(Base):
    """Recurso que la especificación pide para el ítem (sin cantidad: eso lo define el APU)."""

    __tablename__ = "requisito_recurso"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    nombre: Mapped[str] = mapped_column(String(300))
    unidad: Mapped[Optional[str]] = mapped_column(String(20))
    unidad_normalizada: Mapped[Optional[str]] = mapped_column(String(20))
    detalle: Mapped[Optional[str]] = mapped_column(String(300))
    pagina: Mapped[int] = mapped_column(Integer)
    fragmento: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente | vinculado | confirmado | descartado
    recurso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recurso.id", ondelete="SET NULL"), index=True)


class DatoTecnicoItem(Base):
    __tablename__ = "dato_tecnico_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(30))  # dosificacion | espesor | cemento_minimo | rendimiento_declarado | espera
    valor: Mapped[str] = mapped_column(String(120))
    fragmento: Mapped[str] = mapped_column(Text)
    pagina: Mapped[int] = mapped_column(Integer)


class AlertaImportacion(Base):
    __tablename__ = "alerta_importacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    item_numero: Mapped[Optional[int]] = mapped_column(Integer)
    origen: Mapped[str] = mapped_column(String(20), default="b1")  # b1 | especificaciones
    nivel: Mapped[str] = mapped_column(String(20))  # error | advertencia | info
    codigo: Mapped[str] = mapped_column(String(60))
    mensaje: Mapped[str] = mapped_column(Text)

    proyecto: Mapped["Proyecto"] = relationship(back_populates="alertas")


# ---- Bibliotecas, recursos y APU (se usan en los próximos pasos) -------------


class Biblioteca(Base):
    __tablename__ = "biblioteca"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    nombre: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    publica: Mapped[bool] = mapped_column(Boolean, default=False)
    region_id: Mapped[Optional[int]] = mapped_column(ForeignKey("region.id"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    # Número de prioridad: 1 = la primera que se consulta. Si un recurso o un ítem está en varias bibliotecas, gana el de la
    # biblioteca con menor número (también desempata entre APU igual de parecidos y completos).
    prioridad: Mapped[int] = mapped_column(Integer, default=100)

    apus: Mapped[list["Apu"]] = relationship(
        cascade="all, delete-orphan", foreign_keys="Apu.biblioteca_id", order_by="Apu.id"
    )
    recursos: Mapped[list["Recurso"]] = relationship(cascade="all, delete-orphan", order_by="Recurso.id")
    grupos: Mapped[list["GrupoApu"]] = relationship(cascade="all, delete-orphan", order_by="GrupoApu.orden, GrupoApu.id")


class Recurso(Base):
    __tablename__ = "recurso"
    id: Mapped[int] = mapped_column(primary_key=True)
    biblioteca_id: Mapped[int] = mapped_column(ForeignKey("biblioteca.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    nombre: Mapped[str] = mapped_column(String(200))
    nombre_normalizado: Mapped[str] = mapped_column(String(200), index=True)
    unidad: Mapped[str] = mapped_column(String(20))
    # precio con el que se propone el recurso al agregarlo a un ítem (las listas de precios por ciudad llegan después)
    precio_referencia: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    codigo: Mapped[Optional[str]] = mapped_column(String(40))
    grupo: Mapped[Optional[str]] = mapped_column(String(100))
    fecha_cotizacion: Mapped[Optional[date]] = mapped_column(Date)
    actualizado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_ahora, onupdate=_ahora)
    # Si la persona escribió el precio en otra moneda: cuál y cuánto escribió (el precio en bolivianos sale de ahí con el cambio de ese día).
    moneda_origen: Mapped[Optional[str]] = mapped_column(String(3))
    monto_origen: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))


class Unidad(Base):
    """Unidades de medida que se ofrecen al elegir (predefinidas + las que agrega la persona), por tipo de recurso."""

    __tablename__ = "unidad"
    __table_args__ = (UniqueConstraint("usuario_id", "tipo", "clave", name="uq_unidad_usuario_tipo_clave"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # None = predefinida (la ven todos); con valor = la agregó esa persona
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo | item
    simbolo: Mapped[str] = mapped_column(String(20))
    clave: Mapped[str] = mapped_column(String(20))  # símbolo normalizado (kg == KG == Kg)
    nombre: Mapped[Optional[str]] = mapped_column(String(60))
    predefinida: Mapped[bool] = mapped_column(Boolean, default=False)
    orden: Mapped[int] = mapped_column(Integer, default=1000)


class GrupoApu(Base):
    """Grupo (capítulo) para ordenar los ítems de una biblioteca; opcional y anidable."""

    __tablename__ = "grupo_apu"
    id: Mapped[int] = mapped_column(primary_key=True)
    biblioteca_id: Mapped[int] = mapped_column(ForeignKey("biblioteca.id", ondelete="CASCADE"), index=True)
    padre_id: Mapped[Optional[int]] = mapped_column(ForeignKey("grupo_apu.id", ondelete="SET NULL"), index=True)
    nombre: Mapped[str] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(Integer, default=0)


class PrecioRecurso(Base):
    __tablename__ = "precio_recurso"
    id: Mapped[int] = mapped_column(primary_key=True)
    recurso_id: Mapped[int] = mapped_column(ForeignKey("recurso.id", ondelete="CASCADE"), index=True)
    region_id: Mapped[Optional[int]] = mapped_column(ForeignKey("region.id"))
    valor: Mapped[float] = mapped_column(Numeric(18, 4))
    moneda: Mapped[str] = mapped_column(String(3), default="BOB")
    condicion: Mapped[str] = mapped_column(String(20), default="puesto_en_obra")  # puesto_en_obra | en_deposito
    fecha: Mapped[date] = mapped_column(Date)
    fuente: Mapped[Optional[str]] = mapped_column(String(120))


class Apu(Base):
    """Análisis de precio unitario: de una biblioteca, o copia dentro de un proyecto."""

    __tablename__ = "apu"
    id: Mapped[int] = mapped_column(primary_key=True)
    biblioteca_id: Mapped[Optional[int]] = mapped_column(ForeignKey("biblioteca.id", ondelete="CASCADE"), index=True)
    proyecto_id: Mapped[Optional[int]] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    origen_apu_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apu.id", ondelete="SET NULL"), index=True)
    codigo: Mapped[Optional[str]] = mapped_column(String(40))
    nombre: Mapped[str] = mapped_column(String(300))
    nombre_normalizado: Mapped[str] = mapped_column(String(300), default="", index=True)
    unidad: Mapped[str] = mapped_column(String(20), default="")
    unidad_normalizada: Mapped[str] = mapped_column(String(20), default="")
    grupo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("grupo_apu.id", ondelete="SET NULL"), index=True)
    fecha: Mapped[Optional[date]] = mapped_column(Date)
    actualizado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_ahora, onupdate=_ahora)

    proyecto: Mapped[Optional["Proyecto"]] = relationship(back_populates="apus", foreign_keys="Apu.proyecto_id")
    lineas: Mapped[list["ApuLinea"]] = relationship(
        back_populates="apu", cascade="all, delete-orphan", order_by="ApuLinea.id"
    )


class ApuLinea(Base):
    __tablename__ = "apu_linea"
    id: Mapped[int] = mapped_column(primary_key=True)
    apu_id: Mapped[int] = mapped_column(ForeignKey("apu.id", ondelete="CASCADE"), index=True)
    recurso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recurso.id", ondelete="SET NULL"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    descripcion: Mapped[str] = mapped_column(String(300))
    unidad: Mapped[str] = mapped_column(String(20))
    cantidad: Mapped[Optional[float]] = mapped_column(Numeric(18, 6))  # consumo o rendimiento
    precio_unitario: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    # Si la persona escribió el precio en otra moneda: cuál y cuánto escribió. Permite, al actualizar el cambio del proyecto, mantener
    # ese precio en la moneda original (p. ej. un equipo importado cotizado en USD). Vacío = lo escribió en Bs o no lo escribió ella.
    moneda_origen: Mapped[Optional[str]] = mapped_column(String(3))
    monto_origen: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    origen_dato: Mapped[str] = mapped_column(String(20), default="manual")  # pliego | biblioteca | ambos | manual
    origen_rendimiento: Mapped[str] = mapped_column(String(20), default="pendiente")
    # biblioteca | medido | calculado | similar | comunitario | referencial | manual | pendiente
    requerido_por_pliego: Mapped[bool] = mapped_column(Boolean, default=False)
    estado: Mapped[str] = mapped_column(String(20), default="completo")  # completo | pendiente
    formula: Mapped[Optional[str]] = mapped_column(Text)
    fuente: Mapped[Optional[str]] = mapped_column(String(300))  # p. ej. página del pliego
    # Qué tan confiable es el dato que armó el método automático: exacta (el mismo recurso) | equivalente (equivalencia
    # confirmada) | supuesta (nombre parecido, o cantidad tomada de otro APU similar). Vacío: lo puso la persona o está pendiente.
    confianza: Mapped[Optional[str]] = mapped_column(String(12))
    # exacta | equivalente | supuesta | estimada | por_defecto. El semáforo (verde, amarillo, naranja, rojo) sale de aquí.
    # Qué campos estimó el modo automático, con su rango y su nota (JSON; ver matching/estimacion.py). Vacío = nada estimado.
    estimacion: Mapped[Optional[str]] = mapped_column(Text)
    # Valor que la línea tenía ANTES de que la persona lo cambiara a mano (JSON; ver services/apu.py): permite volver con la flecha
    # circular al valor de la biblioteca, del pliego o del método automático. Vacío = la persona no ha cambiado nada.
    valores_base: Mapped[Optional[str]] = mapped_column(Text)

    apu: Mapped["Apu"] = relationship(back_populates="lineas")
    fecha_precio: Mapped[Optional[date]] = mapped_column(Date)  # cuándo se puso o cotizó el precio (None = no se sabe)
    recurso: Mapped[Optional["Recurso"]] = relationship()

    def fecha_del_precio(self) -> Optional[date]:
        """La de la cotización del recurso si la línea usa ese mismo precio; si no, la de la propia línea."""
        r = self.recurso
        if r is not None and r.fecha_cotizacion and r.precio_referencia is not None and self.precio_unitario is not None \
                and float(r.precio_referencia) == float(self.precio_unitario):
            return r.fecha_cotizacion
        return self.fecha_precio


class EquivalenciaRecurso(Base):
    """Dos nombres de recurso que son lo mismo (p. ej. «Plomero» y «Plomero certificado»). Vale en los dos sentidos."""

    __tablename__ = "equivalencia_recurso"
    __table_args__ = (UniqueConstraint("usuario_id", "tipo", "clave_a", "clave_b", name="uq_equivalencia_recurso_usuario"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    nombre_a: Mapped[str] = mapped_column(String(200))
    nombre_b: Mapped[str] = mapped_column(String(200))
    clave_a: Mapped[str] = mapped_column(String(200), index=True)  # nombre normalizado (sin tildes ni mayúsculas)
    clave_b: Mapped[str] = mapped_column(String(200), index=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Equivalencia(Base):
    """Vínculo ítem -> APU que la persona confirmó: la próxima vez se propone con confianza alta."""

    __tablename__ = "equivalencia"
    __table_args__ = (UniqueConstraint("usuario_id", "clave", name="uq_equivalencia_usuario_clave"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    clave: Mapped[str] = mapped_column(String(400), index=True)
    apu_id: Mapped[int] = mapped_column(ForeignKey("apu.id", ondelete="CASCADE"), index=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Confirmacion(Base):
    """Un precio o una cantidad que la persona confirmó. Vale para TODOS sus proyectos: la próxima vez que aparezca el mismo
    recurso (y, para cantidades, un ítem igual) se usa como dato confiable (verde) y ya no se pregunta."""

    __tablename__ = "confirmacion"
    __table_args__ = (UniqueConstraint("usuario_id", "dato", "clave", "contexto", name="uq_confirmacion_usuario"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    dato: Mapped[str] = mapped_column(String(10))  # precio | cantidad
    clave: Mapped[str] = mapped_column(String(300), index=True)  # tipo|nombre normalizado del recurso
    contexto: Mapped[str] = mapped_column(String(400), default="")  # cantidad: ítem normalizado; precio: vacío
    valor: Mapped[float] = mapped_column(Numeric(18, 6))
    unidad: Mapped[Optional[str]] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(200))  # cómo se llamaba el recurso, para mostrarlo
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PreguntaOmitida(Base):
    """Pregunta del modo semi que la persona decidió dejar para después (se puede volver a mostrar)."""

    __tablename__ = "pregunta_omitida"
    __table_args__ = (UniqueConstraint("proyecto_id", "clave", name="uq_pregunta_omitida"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    clave: Mapped[str] = mapped_column(String(400))


class PerfilCostos(Base):
    """Perfil de cálculo creado por la persona (copia de un modelo, con sus porcentajes y bases)."""

    __tablename__ = "perfil_costos"
    __table_args__ = (UniqueConstraint("usuario_id", "nombre", name="uq_perfil_costos_usuario_nombre"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    nombre: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    definicion: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class ConjuntoColumnas(Base):
    """Juego de columnas propias (sin valores) que la persona guarda para usarlo en otros proyectos."""

    __tablename__ = "conjunto_columnas"
    __table_args__ = (UniqueConstraint("usuario_id", "nombre", name="uq_conjunto_columnas_usuario_nombre"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    columnas: Mapped[list] = mapped_column(JSON)  # [{titulo, tipo, config}]
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class VistaGuardada(Base):
    """Una forma de ver la tabla (columnas visibles, orden y ancho) que la persona guarda para usarla en cualquier proyecto."""

    __tablename__ = "vista_guardada"
    __table_args__ = (UniqueConstraint("usuario_id", "nombre", name="uq_vista_guardada_usuario_nombre"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    columnas: Mapped[list] = mapped_column(JSON)  # [{id, visible, ancho}] o, las propias, [{titulo, visible, ancho}]
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PerfilEmpresa(Base):
    """Datos de la empresa y del profesional responsable (una fila por persona). Alimentan los encabezados, pies, marca de agua y
    firma de los formularios B-1 y B-2 (PDF y Excel). El logo se guarda aquí mismo (PNG o JPG, hasta 1 MB)."""

    __tablename__ = "perfil_empresa"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True, unique=True)  # una por persona
    nombre: Mapped[str] = mapped_column(String(200), default="")
    nit: Mapped[str] = mapped_column(String(40), default="")
    direccion: Mapped[str] = mapped_column(String(300), default="")
    ciudad: Mapped[str] = mapped_column(String(120), default="")
    telefonos: Mapped[list] = mapped_column(JSON, default=list)
    correo: Mapped[str] = mapped_column(String(200), default="")
    sitio_web: Mapped[str] = mapped_column(String(200), default="")
    eslogan: Mapped[str] = mapped_column(String(200), default="")
    representante: Mapped[str] = mapped_column(String(200), default="")
    cargo: Mapped[str] = mapped_column(String(120), default="")
    registro_profesional: Mapped[str] = mapped_column(String(80), default="")
    logo: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    logo_tipo: Mapped[Optional[str]] = mapped_column(String(30))  # image/png | image/jpeg
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class DisenoGuardado(Base):
    """Diseño de formularios creado por la persona (ver exportadores/diseno.py)."""

    __tablename__ = "diseno_guardado"
    __table_args__ = (UniqueConstraint("usuario_id", "nombre", name="uq_diseno_guardado_usuario_nombre"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # dueño; None = sin dueño (aún no asignado)
    nombre: Mapped[str] = mapped_column(String(120))
    definicion: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


# ---- Cuentas y sesiones (Etapa 0.1) ----------------------------------------


class Usuario(Base):
    """Cuenta de una persona. `rol` es «usuario» o «admin». El correo se guarda siempre en minúsculas."""

    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    correo: Mapped[str] = mapped_column(String(254), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    clave_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(String(20), default="usuario", server_default="usuario")  # usuario | admin
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # False = suspendida por el administrador
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    ultimo_acceso: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bloqueado_hasta: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    correo_verificado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # None = el correo nunca se confirmó con un código

    sesiones: Mapped[list["Sesion"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")


class PerfilUsuario(Base):
    """Datos personales que se piden al registrarse (1 a 1 con la cuenta). Todo es opcional en la base porque las cuentas anteriores no lo tienen:
    qué falta para considerarlo completo lo decide `auth/perfil.py`. El celular se guarda en formato internacional (E.164, «+59171234567»).
    Aparte de `PerfilComunidad`, que es lo que se ve en público: estos datos NO se muestran a otras personas.
    """

    __tablename__ = "perfil_usuario"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    nombres: Mapped[Optional[str]] = mapped_column(String(80))
    apellidos: Mapped[Optional[str]] = mapped_column(String(80))
    pais: Mapped[Optional[str]] = mapped_column(String(2))  # país de residencia, ISO 3166-1 alfa-2
    ciudad: Mapped[Optional[str]] = mapped_column(String(120))
    telefono: Mapped[Optional[str]] = mapped_column(String(20))  # E.164
    telefono_pais: Mapped[Optional[str]] = mapped_column(String(2))  # el país elegido en el selector (+1 sirve para varios)
    fecha_nacimiento: Mapped[Optional[date]] = mapped_column(Date)
    profesion: Mapped[Optional[str]] = mapped_column(String(30))  # código de la lista de auth/opciones.py
    profesion_otro: Mapped[Optional[str]] = mapped_column(String(80))
    como_supo: Mapped[Optional[str]] = mapped_column(String(30))  # «¿Cómo supo de la aplicación?»: código de la lista
    como_supo_detalle: Mapped[Optional[str]] = mapped_column(String(120))
    empresa: Mapped[Optional[str]] = mapped_column(String(120))
    acepta_novedades: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    acepto_terminos_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    version_terminos: Mapped[Optional[str]] = mapped_column(String(20))
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class RegistroPendiente(Base):
    """Alguien que pidió crear su cuenta y todavía no escribió el código que le llegó al correo. La cuenta NO existe hasta entonces.

    Guarda la contraseña ya con hash y del código solo un hash con sal (vive 10 minutos). Los contadores sirven para limitar los envíos
    (por correo, por IP y en total) y los intentos de adivinar el código. Al verificar, la fila pierde la clave y el código pero se queda
    24 horas (`verificado_en`) para que esos envíos sigan contando en los límites; después, las filas viejas se borran solas.
    """

    __tablename__ = "registro_pendiente"
    id: Mapped[int] = mapped_column(primary_key=True)
    correo: Mapped[str] = mapped_column(String(254), unique=True)
    nombres: Mapped[str] = mapped_column(String(80))
    apellidos: Mapped[str] = mapped_column(String(80))
    clave_hash: Mapped[str] = mapped_column(String(255))
    sal: Mapped[str] = mapped_column(String(32))
    codigo_hash: Mapped[str] = mapped_column(String(64))
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # veces que se escribió mal el código vigente
    envios_hora: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # correos enviados en la ventana de una hora
    ventana_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    ultimo_envio_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    verificado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # ya se creó la cuenta: la fila queda 24 h solo para contar envíos
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class RecuperacionClave(Base):
    """Alguien que pidió cambiar su contraseña con un código enviado a su correo.

    Hay una fila por cada correo que se escribió en «¿Olvidaste tu contraseña?», EXISTA O NO la cuenta (`usuario_id` queda vacío si no existe y
    nunca se manda correo): así la respuesta, los tiempos de espera y los topes son los mismos y el formulario no sirve para averiguar qué correos
    están registrados. Del código solo se guarda un hash con sal (vive 10 minutos). Al usarlo la fila pierde el código y se queda 24 horas
    (`usado_en`) para que siga contando en los límites de envío; después se borra sola.
    """

    __tablename__ = "recuperacion_clave"
    id: Mapped[int] = mapped_column(primary_key=True)
    correo: Mapped[str] = mapped_column(String(254), unique=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    sal: Mapped[str] = mapped_column(String(32), default="")
    codigo_hash: Mapped[str] = mapped_column(String(64), default="")
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # veces que se escribió mal el código vigente
    envios_hora: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    ventana_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    ultimo_envio_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), index=True)
    usado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Sesion(Base):
    """Sesión iniciada. Solo se guarda el hash (SHA-256) del token: quien lea la base no puede usarlo. Se revoca al cerrar sesión."""

    __tablename__ = "sesion"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revocada: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    ip: Mapped[Optional[str]] = mapped_column(String(45))
    agente: Mapped[Optional[str]] = mapped_column(String(255))

    usuario: Mapped["Usuario"] = relationship(back_populates="sesiones")


# ---- Planes, suscripciones y auditoría (Etapa 0.3) ---------------------------------------------------------
# Todo lo que cobra el administrador se guarda como DATOS editables desde la app: precios, límites, descuentos y promociones.


class Plan(Base):
    """Un plan (Gratis, Independiente…). Los límites vacíos (None) significan «sin límite»."""

    __tablename__ = "plan"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)  # gratis | independiente | profesional | empresa (no se edita: lo usa el código)
    nombre: Mapped[str] = mapped_column(String(60))  # lo que ve la persona; se puede cambiar
    descripcion: Mapped[Optional[str]] = mapped_column(String(300))
    precio_mensual: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    moneda: Mapped[str] = mapped_column(String(3), default="BOB", server_default="BOB")
    max_proyectos: Mapped[Optional[int]] = mapped_column(Integer)  # proyectos (sin contar plantillas)
    max_bibliotecas: Mapped[Optional[int]] = mapped_column(Integer)
    max_plantillas: Mapped[Optional[int]] = mapped_column(Integer)
    max_usuarios: Mapped[Optional[int]] = mapped_column(Integer)  # usuarios internos (Empresa); aún sin aplicar: no hay organizaciones
    tipo: Mapped[str] = mapped_column(String(10), default="base", server_default="base")  # base = el plan de la cuenta | ia = complemento de IA (se contrata aparte, sobre cualquier plan)
    creditos_mensuales: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0")  # créditos de IA que entrega cada mes (solo complementos de IA)
    funciones: Mapped[dict] = mapped_column(JSON, default=dict)  # banderas: marca_agua, logo_propio… (las usa la interfaz y las exportaciones)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # False = ya no se ofrece (quien lo tiene lo conserva)
    orden: Mapped[int] = mapped_column(Integer, default=100)


class PlanDuracion(Base):
    """Duraciones que se pueden contratar (1, 3, 6, 12 meses) y su descuento sobre el precio mensual."""

    __tablename__ = "plan_duracion"
    id: Mapped[int] = mapped_column(primary_key=True)
    meses: Mapped[int] = mapped_column(Integer, unique=True)
    descuento_pct: Mapped[float] = mapped_column(Numeric(5, 2), default=0)  # 0 a 100
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Promocion(Base):
    """Descuento por tiempo limitado. Alcance: todos los planes o uno; todas las personas o una sola (la individual gana sobre la general)."""

    __tablename__ = "promocion"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(12))  # porcentaje | monto
    valor: Mapped[float] = mapped_column(Numeric(12, 2))  # % (0 a 100) o monto fijo en la moneda del plan
    plan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("plan.id"), index=True)  # None = todos los planes
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # None = todas las personas
    inicio: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # None = ya empezó
    fin: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # None = sin fecha de fin
    activa: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # el borrado es lógico: queda el historial
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Suscripcion(Base):
    """Un periodo contratado. Guarda el PRECIO APLICADO (lista, descuentos, final): cambiar precios después no altera lo ya cobrado."""

    __tablename__ = "suscripcion"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plan.id"))
    meses: Mapped[int] = mapped_column(Integer)
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(15), default="activa", server_default="activa")  # activa | reemplazada | cancelada
    origen: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")  # manual | qr
    referencia: Mapped[Optional[str]] = mapped_column(String(120))  # nota del administrador o comprobante
    moneda: Mapped[str] = mapped_column(String(3), default="BOB", server_default="BOB")
    precio_lista: Mapped[float] = mapped_column(Numeric(12, 2))  # precio mensual × meses
    descuento_duracion: Mapped[float] = mapped_column(Numeric(12, 2), default=0)  # monto descontado por la duración
    promocion_id: Mapped[Optional[int]] = mapped_column(ForeignKey("promocion.id"))
    descuento_promocion: Mapped[float] = mapped_column(Numeric(12, 2), default=0)  # monto descontado por la promoción
    precio_final: Mapped[float] = mapped_column(Numeric(12, 2))
    creditos_mensuales: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0")  # lo que entregaba el plan al contratar: cambiar el plan después no altera lo ya vendido
    creado_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"))  # el administrador que la registró, si fue manual
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)

    plan: Mapped["Plan"] = relationship()


class ConfiguracionPlataforma(Base):
    """Ajustes generales que cambia el administrador. Una sola fila (id 1)."""

    __tablename__ = "configuracion_plataforma"
    id: Mapped[int] = mapped_column(primary_key=True)
    combinar_descuentos: Mapped[str] = mapped_column(String(10), default="acumular", server_default="acumular")  # acumular | mayor
    dias_gracia: Mapped[int] = mapped_column(Integer, default=7, server_default="7")  # días que se conserva el plan tras vencer


class Auditoria(Base):
    """Registro de lo que hace el administrador (y los pagos). Solo se agregan filas; nunca se editan ni se borran."""

    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"), index=True)  # None = el sistema
    accion: Mapped[str] = mapped_column(String(60), index=True)  # p. ej. PLAN_EDITADO, PROMOCION_CREADA, SUSCRIPCION_ACREDITADA
    objeto: Mapped[Optional[str]] = mapped_column(String(60))  # p. ej. «plan:2»
    detalle: Mapped[Optional[dict]] = mapped_column(JSON)  # antes y después
    ip: Mapped[Optional[str]] = mapped_column(String(45))


# ---- IA: modelos, créditos y uso (Etapa 1.1) ---------------------------------------------------------------
# La IA es opcional y se paga por uso con créditos prepagados. Modelos, precios, tipo de cambio y márgenes son DATOS que cambia
# el administrador: los precios de los proveedores cambian y no deben estar escritos en el código.


class ConfiguracionIa(Base):
    """Ajustes de la IA para toda la plataforma. Una sola fila (id 1).
    crédito = costo real (USD) × tipo de cambio × margen ÷ bs_por_credito.  Con bs_por_credito = 1, un crédito equivale a 1 Bs cobrado."""

    __tablename__ = "configuracion_ia"
    id: Mapped[int] = mapped_column(primary_key=True)
    ia_activa: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # interruptor general: apagado, nadie puede usar IA
    tipo_cambio_bob_usd: Mapped[float] = mapped_column(Numeric(10, 4), default=6.96)  # Bs por dólar
    margen: Mapped[float] = mapped_column(Numeric(6, 3), default=2)  # multiplicador sobre el costo real (2 = cobras el doble)
    bs_por_credito: Mapped[float] = mapped_column(Numeric(10, 4), default=1)
    tope_solicitud_creditos: Mapped[float] = mapped_column(Numeric(12, 4), default=20)  # una sola tarea no puede costar más (estimado)
    tope_dia_creditos: Mapped[float] = mapped_column(Numeric(12, 4), default=100)  # tope diario por persona
    bono_bienvenida_creditos: Mapped[float] = mapped_column(Numeric(12, 4), default=0)  # se acredita una vez al crear la cuenta
    # Llamada de voz en vivo (se cobra por tiempo). Arranca APAGADA: el administrador revisa el precio y la enciende.
    llamada_activa: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    llamada_modelo: Mapped[str] = mapped_column(String(80), default="gemini-3.8-live", server_default="gemini-3.8-live")
    llamada_voz: Mapped[str] = mapped_column(String(40), default="Charon", server_default="Charon")
    llamada_usd_minuto: Mapped[float] = mapped_column(Numeric(10, 4), default=0.03, server_default="0.03")  # costo real por minuto, en USD
    llamada_max_minutos: Mapped[int] = mapped_column(Integer, default=5, server_default="5")


class ModeloIa(Base):
    """Qué modelo se usa en cada nivel (rapido | estandar | experto) y cuánto cuesta. Un solo modelo por nivel.
    Precios en USD por millón de tokens, tal como los publica el proveedor: el administrador los mantiene al día."""

    __tablename__ = "modelo_ia_config"
    id: Mapped[int] = mapped_column(primary_key=True)
    nivel: Mapped[str] = mapped_column(String(12), unique=True)  # rapido | estandar | experto
    proveedor: Mapped[str] = mapped_column(String(20), default="gemini")
    modelo_id: Mapped[str] = mapped_column(String(80))  # el identificador que entiende el proveedor
    precio_entrada_usd: Mapped[float] = mapped_column(Numeric(10, 4), default=0)  # por 1M de tokens de entrada
    precio_salida_usd: Mapped[float] = mapped_column(Numeric(10, 4), default=0)  # por 1M de tokens de salida (incluye el razonamiento)
    activo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # inactivo = ese nivel no está disponible
    nota: Mapped[Optional[str]] = mapped_column(String(300))


class CreditoCuenta(Base):
    """Saldo de créditos de una persona. Es la suma de su libro (credito_movimiento) y se actualiza en la misma transacción que cada
    movimiento, con una resta condicional: nunca queda negativo. Lo reservado por tareas en curso ya está descontado."""

    __tablename__ = "credito_cuenta"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), unique=True)
    saldo: Mapped[float] = mapped_column(Numeric(14, 4), default=0)


class CreditoMovimiento(Base):
    """Libro de créditos: solo se agregan filas. Todo cambio de saldo deja aquí su rastro."""

    __tablename__ = "credito_movimiento"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    tipo: Mapped[str] = mapped_column(String(12))  # recarga | bono | reserva | consumo | liberacion | reembolso | ajuste
    creditos: Mapped[float] = mapped_column(Numeric(14, 4))  # positivo suma, negativo resta
    saldo_despues: Mapped[float] = mapped_column(Numeric(14, 4))
    uso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("uso_ia.id", ondelete="SET NULL"))
    referencia: Mapped[Optional[str]] = mapped_column(String(160))  # nota del administrador, comprobante de pago…
    clave: Mapped[Optional[str]] = mapped_column(String(80), unique=True)  # idempotencia: repetir la misma operación no cobra ni acredita dos veces
    creado_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"))  # quien lo registró (administrador); None = el sistema


class UsoIa(Base):
    """Una llamada a la IA con su gasto REAL (tokens que informa el proveedor). Es la base del cobro y de las estadísticas."""

    __tablename__ = "uso_ia"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    agente: Mapped[str] = mapped_column(String(30))  # asistente | apu | cronograma | especificaciones | planos | importacion
    tarea: Mapped[Optional[str]] = mapped_column(String(60))
    canal: Mapped[str] = mapped_column(String(10), default="texto", server_default="texto")  # texto | nota_voz | llamada
    nivel: Mapped[str] = mapped_column(String(12))
    proveedor: Mapped[str] = mapped_column(String(20))
    modelo_id: Mapped[str] = mapped_column(String(80))
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0)
    tokens_salida: Mapped[int] = mapped_column(Integer, default=0)  # incluye los tokens de razonamiento
    costo_usd: Mapped[float] = mapped_column(Numeric(12, 6), default=0)  # costo real con los precios vigentes en ese momento
    creditos: Mapped[float] = mapped_column(Numeric(14, 4), default=0)  # lo cobrado
    creditos_reservados: Mapped[float] = mapped_column(Numeric(14, 4), default=0)  # lo retenido mientras corría
    estado: Mapped[str] = mapped_column(String(10), default="en_curso", server_default="en_curso")  # en_curso | ok | error
    error: Mapped[Optional[str]] = mapped_column(String(300))
    duracion_ms: Mapped[Optional[int]] = mapped_column(Integer)


# ---- Agentes: consentimiento, sesiones y registro (Etapa 1.2) -----------------------------------------------
# La sesión la crea y la guarda el SERVIDOR; el cliente nunca elige su identificador (en Medic Bolivia sí, y eso permitía leer sesiones ajenas).


class ConsentimientoIa(Base):
    """Aceptación de la privacidad de la IA y cuánto puede ver el agente. Una fila por persona.
    nivel_acceso: 0 = nada de la base (solo lo que la persona escribe) · 1 = el proyecto de la conversación · 2 = todos sus proyectos y bibliotecas.
    (El 3, escribir mediante propuestas con aprobación, llega con el agente de APU.)"""

    __tablename__ = "consentimiento_ia"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), unique=True)
    aceptado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))  # None = aún no aceptó: no puede usar la IA
    nivel_acceso: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    proyectos_excluidos: Mapped[list] = mapped_column(JSON, default=list)  # ids de proyectos que la IA nunca puede leer
    permite_propuestas: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # puede PROPONER cambios (siempre los aprueba la persona)


class AgenteSesion(Base):
    __tablename__ = "agente_sesion"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    proyecto_id: Mapped[Optional[int]] = mapped_column(ForeignKey("proyecto.id", ondelete="SET NULL"), index=True)  # el proyecto de esta conversación
    titulo: Mapped[Optional[str]] = mapped_column(String(120))
    canal: Mapped[str] = mapped_column(String(10), default="texto", server_default="texto")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)

    mensajes: Mapped[list["AgenteMensaje"]] = relationship(cascade="all, delete-orphan", order_by="AgenteMensaje.id")


class AgenteMensaje(Base):
    __tablename__ = "agente_mensaje"
    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("agente_sesion.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    rol: Mapped[str] = mapped_column(String(10))  # user | model
    texto: Mapped[str] = mapped_column(Text)
    canal: Mapped[str] = mapped_column(String(10), default="texto", server_default="texto")
    uso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("uso_ia.id", ondelete="SET NULL"))  # la última llamada que produjo esta respuesta
    meta: Mapped[Optional[dict]] = mapped_column(JSON)  # prompt y versión, pasos, herramientas usadas, créditos
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PropuestaIa(Base):
    """Un cambio que la IA propone y la persona aprueba, rechaza o deshace. La IA nunca escribe sola: aplicar es una acción de la persona.
    estado: pendiente | aplicada | rechazada | deshecha. `cambios` = las operaciones validadas; `efectos` = lo que se hizo, para poder deshacerlo."""

    __tablename__ = "propuesta_ia"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    sesion_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agente_sesion.id", ondelete="SET NULL"), index=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    agente: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(String(160))
    estado: Mapped[str] = mapped_column(String(12), default="pendiente", server_default="pendiente", index=True)
    cambios: Mapped[list] = mapped_column(JSON)
    vista_previa: Mapped[Optional[dict]] = mapped_column(JSON)
    efectos: Mapped[Optional[list]] = mapped_column(JSON)
    resultado: Mapped[Optional[dict]] = mapped_column(JSON)  # avisos al aplicar o deshacer
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    resuelta_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class AgenteAccionLog(Base):
    """Cada herramienta que el agente ejecutó (o intentó): qué, con qué argumentos y si salió bien. Solo se agregan filas."""

    __tablename__ = "agente_accion_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    sesion_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agente_sesion.id", ondelete="SET NULL"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)
    herramienta: Mapped[str] = mapped_column(String(40))
    argumentos: Mapped[Optional[dict]] = mapped_column(JSON)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    resumen: Mapped[Optional[str]] = mapped_column(String(300))


# ---- Modelos BIM (IFC) -----------------------------------------------------
# Las cantidades del modelo NO tocan Item.cantidad: el B-1 manda. Se guardan aparte, con su trazabilidad (GlobalId), para
# compararlas con el B-1 y, en proyectos en blanco, proponerlas como cantidad.


class ModeloBim(Base):
    """Un archivo IFC subido a un proyecto."""

    __tablename__ = "modelo_bim"
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    archivo: Mapped[str] = mapped_column(String(255))
    esquema: Mapped[Optional[str]] = mapped_column(String(20))  # IFC2X3 | IFC4 | IFC4X3_ADD2 …
    huella: Mapped[Optional[str]] = mapped_column(String(64))  # SHA-256 del archivo: detecta el mismo modelo subido dos veces
    unidad_longitud: Mapped[Optional[str]] = mapped_column(String(20))  # informativo: unidad con la que venía el archivo
    avisos: Mapped[Optional[list]] = mapped_column(JSON)  # lo dudoso del archivo, siempre reportado (nunca en silencio)
    # «importando» mientras llegan los lotes del navegador; «listo» cuando se finaliza (o cuando el servidor leyó el archivo entero).
    estado: Mapped[str] = mapped_column(String(12), default="listo", server_default="listo")
    origen: Mapped[str] = mapped_column(String(12), default="servidor", server_default="servidor")  # servidor | navegador
    ignorados: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # elementos con GlobalId repetido que se descartaron
    conteos: Mapped[Optional[dict]] = mapped_column(JSON)  # acumulados de la importación por lotes (para los avisos al finalizar)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)

    elementos: Mapped[list["ElementoBim"]] = relationship(
        back_populates="modelo", cascade="all, delete-orphan", order_by="ElementoBim.id"
    )


class ElementoBim(Base):
    """Un elemento constructivo del IFC (muro, losa, columna…) con las cantidades que trae el archivo."""

    __tablename__ = "elemento_bim"
    id: Mapped[int] = mapped_column(primary_key=True)
    modelo_id: Mapped[int] = mapped_column(ForeignKey("modelo_bim.id", ondelete="CASCADE"), index=True)
    global_id: Mapped[str] = mapped_column(String(22), index=True)  # GlobalId del IFC: enlaza el visor con la tabla
    clase: Mapped[str] = mapped_column(String(60), index=True)  # IfcWall, IfcSlab…
    nombre: Mapped[Optional[str]] = mapped_column(String(255))
    tipo: Mapped[Optional[str]] = mapped_column(String(255), index=True)  # nombre del tipo (p. ej. «Muro ladrillo 12 cm»)
    nivel: Mapped[Optional[str]] = mapped_column(String(120), index=True)  # piso o nivel que lo contiene
    materiales: Mapped[Optional[list]] = mapped_column(JSON)  # nombres de material, en orden
    # Lista de {conjunto, nombre, tipo, valor, unidad}; valores ya en unidades SI (m, m², m³, kg, u).
    cantidades: Mapped[Optional[list]] = mapped_column(JSON)

    modelo: Mapped["ModeloBim"] = relationship(back_populates="elementos")


class VinculoBim(Base):
    """Regla que une elementos de un modelo IFC con un ítem del presupuesto: «los elementos que cumplan este filtro aportan esta
    cantidad al ítem». Se guarda la REGLA, no el número: la cantidad se recalcula con lo que hay en el modelo. Nunca modifica
    Item.cantidad (el B-1 manda): solo se compara con ella."""

    __tablename__ = "vinculo_bim"
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="CASCADE"), index=True)
    modelo_id: Mapped[int] = mapped_column(ForeignKey("modelo_bim.id", ondelete="CASCADE"), index=True)
    # {clases: [], tipos: [], niveles: [], materiales: [], global_ids: []}; lista vacía = «cualquiera». En tipos y niveles, "" = «sin tipo / sin nivel».
    filtro: Mapped[dict] = mapped_column(JSON)
    conjunto: Mapped[Optional[str]] = mapped_column(String(120))  # conjunto de cantidades (Qto_WallBaseQuantities…); None = el primero que tenga ese nombre
    nombre: Mapped[str] = mapped_column(String(120))  # cantidad a sumar (NetSideArea…) o «__elementos__» para contar elementos
    factor: Mapped[float] = mapped_column(Numeric(12, 6), default=1)  # p. ej. 2 si el revoque va por ambas caras
    nota: Mapped[Optional[str]] = mapped_column(String(300))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


# ---- Comunidad: publicar, calificar y comentar -------------------------------------------------------------
# Una publicación es la FICHA de algo que la persona ya tiene (una biblioteca, una plantilla o un proyecto). Nada se publica solo.
# Estas tablas NO se filtran por dueño (ver db/alcance.py): lo que otros pueden ver lo decide services/comunidad.py. Si el autor borra
# la biblioteca o el proyecto, la publicación desaparece sola (ON DELETE CASCADE).


class Publicacion(Base):
    __tablename__ = "publicacion"
    __table_args__ = (UniqueConstraint("biblioteca_id", name="uq_publicacion_biblioteca"), UniqueConstraint("proyecto_id", name="uq_publicacion_proyecto"))
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)  # autor
    tipo: Mapped[str] = mapped_column(String(12))  # biblioteca | plantilla | proyecto
    biblioteca_id: Mapped[Optional[int]] = mapped_column(ForeignKey("biblioteca.id", ondelete="CASCADE"))
    proyecto_id: Mapped[Optional[int]] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"))  # proyecto o plantilla
    titulo: Mapped[str] = mapped_column(String(200))
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    visibilidad: Mapped[str] = mapped_column(String(10), default="publica")  # publica | usuarios (solo las personas elegidas) | privada
    comentarios_habilitados: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    estado: Mapped[str] = mapped_column(String(10), default="activa", server_default="activa")  # activa | retirada (por el administrador)
    motivo_retiro: Mapped[Optional[str]] = mapped_column(String(300))
    # De dónde son los precios y a qué fecha están al día: lo declara el autor (la biblioteca no guarda cuándo se tocó por última vez).
    precios_ciudad: Mapped[Optional[str]] = mapped_column(String(120))
    precios_moneda: Mapped[Optional[str]] = mapped_column(String(3))   # código de 3 letras: BOB, USD…
    precios_fecha: Mapped[Optional[date]] = mapped_column(Date)
    # Compartir solo una parte: ids de los ítems (APU de la biblioteca o ítems del proyecto) que se comparten. NULL = todo.
    seleccion: Mapped[Optional[list]] = mapped_column(JSON(none_as_null=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PublicacionAcceso(Base):
    """Persona con la que el autor compartió una publicación de visibilidad «usuarios»."""

    __tablename__ = "publicacion_acceso"
    __table_args__ = (UniqueConstraint("publicacion_id", "usuario_id", name="uq_publicacion_acceso"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(ForeignKey("publicacion.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)


class PublicacionLlevada(Base):
    """Una persona que llevó la publicación a su cuenta (cuenta una vez por persona; el autor no cuenta)."""

    __tablename__ = "publicacion_llevada"
    __table_args__ = (UniqueConstraint("publicacion_id", "usuario_id", name="uq_publicacion_llevada"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(ForeignKey("publicacion.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Calificacion(Base):
    """Estrellas (1 a 5) que una persona le dio a una publicación. Una por persona: volver a calificar la reemplaza."""

    __tablename__ = "calificacion"
    __table_args__ = (UniqueConstraint("publicacion_id", "usuario_id", name="uq_calificacion_publicacion_usuario"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(ForeignKey("publicacion.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    estrellas: Mapped[int] = mapped_column(Integer)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Comentario(Base):
    __tablename__ = "comentario"
    id: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(ForeignKey("publicacion.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    texto: Mapped[str] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PerfilComunidad(Base):
    """Cómo se presenta la persona en la comunidad: alias, foto, ciudad y una línea sobre ella. Es opcional: sin alias se muestra su nombre.

    `alias_norm` (minúsculas, sin tildes ni separadores) es único, para que nadie se haga pasar por otra persona con «Ana_G» y «ana.g».
    La foto se guarda ya reducida (cuadrada, WebP): ocupa pocos KB y se sirve con caché.
    """

    __tablename__ = "perfil_comunidad"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    alias: Mapped[Optional[str]] = mapped_column(String(30))
    alias_norm: Mapped[Optional[str]] = mapped_column(String(30), unique=True)
    bio: Mapped[Optional[str]] = mapped_column(String(300))
    ciudad: Mapped[Optional[str]] = mapped_column(String(120))
    foto: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    foto_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Reporte(Base):
    """Queja de una persona sobre otra (opcionalmente con la publicación o el comentario que la motivó). Solo la ve el administrador:
    ni la persona reportada ni nadie más sabe quién reportó."""

    __tablename__ = "reporte"
    id: Mapped[int] = mapped_column(primary_key=True)
    reportante_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    reportado_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    publicacion_id: Mapped[Optional[int]] = mapped_column(ForeignKey("publicacion.id", ondelete="SET NULL"))
    comentario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("comentario.id", ondelete="SET NULL"))
    tema_id: Mapped[Optional[int]] = mapped_column(ForeignKey("foro_tema.id", ondelete="SET NULL"))                 # el tema del foro que motivó el reporte
    foro_respuesta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("foro_respuesta.id", ondelete="SET NULL"))  # o la respuesta del foro
    motivo: Mapped[str] = mapped_column(String(20))  # spam | ofensivo | suplantacion | datos_falsos | derechos | otro
    detalle: Mapped[Optional[str]] = mapped_column(Text)
    evidencia: Mapped[Optional[str]] = mapped_column(Text)   # copia del comentario o del título de la publicación al momento del reporte (si la borran, queda la prueba)
    estado: Mapped[str] = mapped_column(String(12), default="pendiente", server_default="pendiente", index=True)  # pendiente | atendido | descartado
    nota_admin: Mapped[Optional[str]] = mapped_column(String(500))
    resuelto_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    resuelto_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


# ---- Foro de la comunidad ----------------------------------------------------------------------------------------------------------------
# Como el resto de la comunidad, estas tablas NO se filtran por dueño (ver db/alcance.py): lo que cada visita puede ver lo decide
# services/foro.py. Mirar el foro es público; abrir temas, responder, dar «me sirvió» y reportar piden sesión.


class ForoTema(Base):
    __tablename__ = "foro_tema"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)  # quien abrió el tema
    categoria: Mapped[str] = mapped_column(String(20), index=True)   # una de services/foro.CATEGORIAS
    titulo: Mapped[str] = mapped_column(String(160))
    texto: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(10), default="abierto", server_default="abierto")  # abierto | cerrado (no admite respuestas) | oculto (moderación)
    motivo_oculto: Mapped[Optional[str]] = mapped_column(String(300))
    fijado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")   # lo fija el administrador: sale primero
    resuelto: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    respuesta_util_id: Mapped[Optional[int]] = mapped_column(Integer)  # la respuesta marcada como solución (sin clave foránea: si se borra, se limpia en el servicio)
    vistas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    editado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    ultima_actividad: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora, index=True)


class ForoRespuesta(Base):
    __tablename__ = "foro_respuesta"
    id: Mapped[int] = mapped_column(primary_key=True)
    tema_id: Mapped[int] = mapped_column(ForeignKey("foro_tema.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    texto: Mapped[str] = mapped_column(Text)
    oculta: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")   # moderación: se muestra «respuesta retirada»
    editado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class ForoMeSirve(Base):
    """«Me sirvió»: una marca por persona en un tema o en una respuesta (nunca en lo propio). Volver a marcarla la quita."""

    __tablename__ = "foro_me_sirve"
    __table_args__ = (
        UniqueConstraint("usuario_id", "tema_id", name="uq_foro_me_sirve_tema"),
        UniqueConstraint("usuario_id", "respuesta_id", name="uq_foro_me_sirve_respuesta"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    tema_id: Mapped[Optional[int]] = mapped_column(ForeignKey("foro_tema.id", ondelete="CASCADE"), index=True)
    respuesta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("foro_respuesta.id", ondelete="CASCADE"), index=True)


@event.listens_for(ApuLinea, "before_update")
def _fechar_precio(_mapper, _conexion, linea: ApuLinea) -> None:
    """Si cambia el precio y nadie fijó la fecha, es de hoy."""
    estado = inspect(linea)
    h = estado.attrs.precio_unitario.history
    if not h.added or estado.attrs.fecha_precio.history.has_changes():
        return
    nuevo, viejo = h.added[0], h.deleted[0] if h.deleted else None
    if nuevo is not None and viejo is not None and float(nuevo) == float(viejo):
        return
    linea.fecha_precio = None if nuevo is None else date.today()
# ---------------------------------------------------------------- monedas y cotizaciones
class TipoCambio(Base):
    """Cotización de una moneda en bolivianos, tal como la publica (o se calcula desde) un banco central. Es una tabla COMPARTIDA: la misma
    para todos; lo que cada persona escribe a mano vive en `PreferenciaMoneda.cambios_manuales`. Se guarda cada dato con su fuente y fecha."""

    __tablename__ = "tipo_cambio"
    __table_args__ = (UniqueConstraint("moneda", "fecha", "fuente", name="uq_tipo_cambio_moneda_fecha_fuente"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    moneda: Mapped[str] = mapped_column(String(3), index=True)
    bob_por_unidad: Mapped[float] = mapped_column(Numeric(24, 10))  # bolivianos por 1 unidad de la moneda
    fecha: Mapped[date] = mapped_column(Date)  # fecha del dato según el banco central
    fuente: Mapped[str] = mapped_column(String(40))  # «BCB», «BCB+BCRP»…
    tipo: Mapped[str] = mapped_column(String(10), default="oficial")  # oficial (lo publica el BCB) | cruzado (se calcula pasando por el dólar)
    detalle: Mapped[Optional[str]] = mapped_column(String(400))  # cómo se obtuvo, para mostrarlo a la persona
    obtenido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PreferenciaMoneda(Base):
    """Cómo ve los montos cada persona: moneda principal, una secundaria opcional y los cambios que escribió ella misma.
    Si no hay cambio manual para una moneda, se usa la última cotización oficial."""

    __tablename__ = "preferencia_moneda"
    __table_args__ = (UniqueConstraint("usuario_id", name="uq_preferencia_moneda_usuario"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    moneda: Mapped[str] = mapped_column(String(3), default="BOB", server_default="BOB")  # la que ve en primer lugar
    secundaria: Mapped[Optional[str]] = mapped_column(String(3))
    ver_ambas: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # True: principal y secundaria, una al lado de la otra
    cambios_manuales: Mapped[Optional[dict]] = mapped_column(JSON)  # {"USD": "11.50"}: bolivianos por unidad


class CuentaApp(Base):
    """La app gratuita que eligió cada cuenta Casoval (se puede cambiar una sola vez)."""

    __tablename__ = "cuenta_app"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True)
    gratuita: Mapped[str] = mapped_column(String(20))
    cambios: Mapped[int] = mapped_column(default=0, server_default="0")
    extras: Mapped[str] = mapped_column(String(100), default="", server_default="")  # apps que habilitó el administrador
