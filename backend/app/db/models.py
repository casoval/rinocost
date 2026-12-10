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

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint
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
    id: Mapped[int] = mapped_column(primary_key=True)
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
    apus: Mapped[list["Apu"]] = relationship(back_populates="proyecto", cascade="all, delete-orphan")


class Modulo(Base):
    __tablename__ = "modulo"
    id: Mapped[int] = mapped_column(primary_key=True)
    proyecto_id: Mapped[int] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)
    codigo: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(Integer)

    proyecto: Mapped["Proyecto"] = relationship(back_populates="modulos")
    items: Mapped[list["Item"]] = relationship(
        back_populates="modulo", cascade="all, delete-orphan", order_by="Item.orden"
    )


class Item(Base):
    """Ítem del proyecto. Los campos del B-1 son de solo lectura (bloqueado=True)."""

    __tablename__ = "item"
    id: Mapped[int] = mapped_column(primary_key=True)
    modulo_id: Mapped[int] = mapped_column(ForeignKey("modulo.id", ondelete="CASCADE"), index=True)
    numero: Mapped[int] = mapped_column(Integer)  # numeración original del B-1
    orden: Mapped[int] = mapped_column(Integer)
    descripcion: Mapped[str] = mapped_column(Text)
    descripcion_original: Mapped[str] = mapped_column(Text)
    unidad: Mapped[str] = mapped_column(String(20))
    unidad_normalizada: Mapped[str] = mapped_column(String(20))
    cantidad: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    cantidad_texto: Mapped[str] = mapped_column(String(40))
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    bloqueado: Mapped[bool] = mapped_column(Boolean, default=True)
    origen: Mapped[str] = mapped_column(String(20), default="b1")  # b1 | biblioteca | manual | ifc | plantilla
    modo_precio: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente | directo | apu | global
    precio_unitario: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    apu_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apu.id", ondelete="SET NULL"))
    vinculo_confianza: Mapped[Optional[str]] = mapped_column(String(10))  # alta | media | baja (del vínculo con la biblioteca)
    vinculo_confirmado: Mapped[bool] = mapped_column(Boolean, default=False)  # True si la persona lo eligió o confirmó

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
    recurso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recurso.id", ondelete="SET NULL"))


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


class Unidad(Base):
    """Unidades de medida que se ofrecen al elegir (predefinidas + las que agrega la persona), por tipo de recurso."""

    __tablename__ = "unidad"
    __table_args__ = (UniqueConstraint("tipo", "clave", name="uq_unidad_tipo_clave"),)
    id: Mapped[int] = mapped_column(primary_key=True)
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
    padre_id: Mapped[Optional[int]] = mapped_column(ForeignKey("grupo_apu.id", ondelete="SET NULL"))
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
    biblioteca_id: Mapped[Optional[int]] = mapped_column(ForeignKey("biblioteca.id", ondelete="CASCADE"))
    proyecto_id: Mapped[Optional[int]] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"))
    origen_apu_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apu.id", ondelete="SET NULL"))
    codigo: Mapped[Optional[str]] = mapped_column(String(40))
    nombre: Mapped[str] = mapped_column(String(300))
    nombre_normalizado: Mapped[str] = mapped_column(String(300), default="", index=True)
    unidad: Mapped[str] = mapped_column(String(20), default="")
    unidad_normalizada: Mapped[str] = mapped_column(String(20), default="")
    grupo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("grupo_apu.id", ondelete="SET NULL"))

    proyecto: Mapped[Optional["Proyecto"]] = relationship(back_populates="apus", foreign_keys="Apu.proyecto_id")
    lineas: Mapped[list["ApuLinea"]] = relationship(
        back_populates="apu", cascade="all, delete-orphan", order_by="ApuLinea.id"
    )


class ApuLinea(Base):
    __tablename__ = "apu_linea"
    id: Mapped[int] = mapped_column(primary_key=True)
    apu_id: Mapped[int] = mapped_column(ForeignKey("apu.id", ondelete="CASCADE"), index=True)
    recurso_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recurso.id", ondelete="SET NULL"))
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    descripcion: Mapped[str] = mapped_column(String(300))
    unidad: Mapped[str] = mapped_column(String(20))
    cantidad: Mapped[Optional[float]] = mapped_column(Numeric(18, 6))  # consumo o rendimiento
    precio_unitario: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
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
    recurso: Mapped[Optional["Recurso"]] = relationship()


class EquivalenciaRecurso(Base):
    """Dos nombres de recurso que son lo mismo (p. ej. «Plomero» y «Plomero certificado»). Vale en los dos sentidos."""

    __tablename__ = "equivalencia_recurso"
    __table_args__ = (UniqueConstraint("tipo", "clave_a", "clave_b", name="uq_equivalencia_recurso"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20))  # material | mano_obra | equipo
    nombre_a: Mapped[str] = mapped_column(String(200))
    nombre_b: Mapped[str] = mapped_column(String(200))
    clave_a: Mapped[str] = mapped_column(String(200), index=True)  # nombre normalizado (sin tildes ni mayúsculas)
    clave_b: Mapped[str] = mapped_column(String(200), index=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Equivalencia(Base):
    """Vínculo ítem -> APU que la persona confirmó: la próxima vez se propone con confianza alta."""

    __tablename__ = "equivalencia"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(400), unique=True, index=True)
    apu_id: Mapped[int] = mapped_column(ForeignKey("apu.id", ondelete="CASCADE"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Confirmacion(Base):
    """Un precio o una cantidad que la persona confirmó. Vale para TODOS sus proyectos: la próxima vez que aparezca el mismo
    recurso (y, para cantidades, un ítem igual) se usa como dato confiable (verde) y ya no se pregunta."""

    __tablename__ = "confirmacion"
    __table_args__ = (UniqueConstraint("dato", "clave", "contexto", name="uq_confirmacion"),)
    id: Mapped[int] = mapped_column(primary_key=True)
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
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    descripcion: Mapped[Optional[str]] = mapped_column(Text)
    definicion: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class PerfilEmpresa(Base):
    """Datos de la empresa y del profesional responsable (una sola fila, id 1). Alimentan los encabezados, pies, marca de agua y
    firma de los formularios B-1 y B-2 (PDF y Excel). El logo se guarda aquí mismo (PNG o JPG, hasta 1 MB)."""

    __tablename__ = "perfil_empresa"
    id: Mapped[int] = mapped_column(primary_key=True)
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
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    definicion: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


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
