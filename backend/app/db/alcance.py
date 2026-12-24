"""Aislamiento de datos por persona (multi-tenencia). Es la red de seguridad central: no depende de que cada servicio se acuerde de filtrar.

Cómo funciona
  * Al iniciar sesión, `usuario_actual` (auth/dependencias.py) marca la sesión de base de datos de esa petición con el dueño:
        db.info["usuario_id"] = 7
  * LECTURA: mientras la sesión tenga dueño, TODA consulta ORM (select, get, update, delete y las cargas perezosas) agrega sola
    el filtro del dueño. Lo de otra persona simplemente «no existe»: db.get(...) devuelve None y las rutas responden 404.
      - Las tablas raíz (proyecto, biblioteca, perfiles…) filtran por su columna usuario_id.
      - Las tablas hijas (módulo, ítem, APU, líneas, recursos…) filtran por su padre, sin columna propia.
  * ESCRITURA (antes de guardar): las filas nuevas con dueño heredan el de la sesión, y no se puede guardar una fila que apunte
    (por clave foránea) a algo de otra persona, por ejemplo vincular un ítem con el APU de alguien más.
  * Una sesión SIN dueño (migraciones, tareas de mantenimiento, el panel de administración y las pruebas de servicios) no se filtra:
    por eso solo las rutas de la API de usuarios la reciben con dueño.

Unidad es un caso aparte: las predefinidas (sin dueño y con predefinida=True) las ven todos; las demás son de quien las agregó.
Las filas sin dueño (datos de antes de las cuentas) no las ve nadie hasta asignarlas: python -m app.auth.adoptar.
"""
from functools import lru_cache

from sqlalchemy import and_, event, inspect, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

from . import models as m

CLAVE = "usuario_id"


class ErrorAislamiento(Exception):
    """Se intentó guardar algo que apunta a datos de otra persona."""


def fijar(db: Session, usuario_id: int | None) -> None:
    """Marca (o con None, quita) el dueño de esta sesión."""
    if usuario_id is None:
        db.info.pop(CLAVE, None)
    else:
        db.info[CLAVE] = usuario_id


def dueno(db: Session) -> int | None:
    return db.info.get(CLAVE)


# ---- Qué se filtra ----------------------------------------------------------

# Tablas con columna usuario_id propia.
_RAICES = (m.Proyecto, m.Biblioteca, m.Equivalencia, m.EquivalenciaRecurso, m.Confirmacion, m.PerfilCostos, m.ConjuntoColumnas, m.VistaGuardada, m.PerfilEmpresa, m.DisenoGuardado,
           m.CreditoCuenta, m.CreditoMovimiento, m.UsoIa, m.ConsentimientoIa, m.AgenteSesion, m.AgenteMensaje, m.AgenteAccionLog, m.PropuestaIa, m.PreferenciaMoneda)


def _t(modelo):
    return modelo.__table__.c


@lru_cache(maxsize=512)
def _criterios(uid: int) -> tuple:
    """Un filtro por cada tabla protegida. Los subselects usan las tablas «a pelo» (Core) para no volver a disparar el filtro."""
    proyectos = select(_t(m.Proyecto).id).where(_t(m.Proyecto).usuario_id == uid)
    bibliotecas = select(_t(m.Biblioteca).id).where(_t(m.Biblioteca).usuario_id == uid)
    modulos = select(_t(m.Modulo).id).where(_t(m.Modulo).proyecto_id.in_(proyectos))
    items = select(_t(m.Item).id).where(_t(m.Item).modulo_id.in_(modulos))
    recursos = select(_t(m.Recurso).id).where(_t(m.Recurso).biblioteca_id.in_(bibliotecas))
    apus = select(_t(m.Apu).id).where(or_(_t(m.Apu).biblioteca_id.in_(bibliotecas), _t(m.Apu).proyecto_id.in_(proyectos)))
    modelos_bim = select(_t(m.ModeloBim).id).where(_t(m.ModeloBim).proyecto_id.in_(proyectos))

    reglas = [(c, c.usuario_id == uid) for c in _RAICES]
    reglas += [
        (m.Unidad, or_(and_(m.Unidad.usuario_id.is_(None), m.Unidad.predefinida.is_(True)), m.Unidad.usuario_id == uid)),
        (m.Modulo, m.Modulo.proyecto_id.in_(proyectos)),
        (m.Item, m.Item.modulo_id.in_(modulos)),
        (m.ColumnaProyecto, m.ColumnaProyecto.proyecto_id.in_(proyectos)),
        (m.EspecificacionItem, m.EspecificacionItem.item_id.in_(items)),
        (m.RequisitoRecurso, m.RequisitoRecurso.item_id.in_(items)),
        (m.DatoTecnicoItem, m.DatoTecnicoItem.item_id.in_(items)),
        (m.AlertaImportacion, m.AlertaImportacion.proyecto_id.in_(proyectos)),
        (m.PreguntaOmitida, m.PreguntaOmitida.proyecto_id.in_(proyectos)),
        (m.Recurso, m.Recurso.biblioteca_id.in_(bibliotecas)),
        (m.GrupoApu, m.GrupoApu.biblioteca_id.in_(bibliotecas)),
        (m.PrecioRecurso, m.PrecioRecurso.recurso_id.in_(recursos)),
        (m.Apu, or_(m.Apu.biblioteca_id.in_(bibliotecas), m.Apu.proyecto_id.in_(proyectos))),
        (m.ApuLinea, m.ApuLinea.apu_id.in_(apus)),
        (m.ModeloBim, m.ModeloBim.proyecto_id.in_(proyectos)),
        (m.ElementoBim, m.ElementoBim.modelo_id.in_(modelos_bim)),
        (m.VinculoBim, m.VinculoBim.proyecto_id.in_(proyectos)),
    ]
    # En caché por persona: armar estas ~25 reglas en CADA consulta costaba ~1 ms y las de una pantalla grande suman segundos.
    return tuple(with_loader_criteria(clase, expr, include_aliases=True) for clase, expr in reglas)


@event.listens_for(Session, "do_orm_execute")
def _filtrar_lecturas(estado) -> None:
    uid = estado.session.info.get(CLAVE)
    if uid is None:
        return
    if estado.is_column_load or estado.is_relationship_load:
        return  # esas cargas heredan el filtro de la consulta que las originó
    if estado.is_select or estado.is_update or estado.is_delete:
        estado.statement = estado.statement.options(*_criterios(uid))


# ---- Qué se puede guardar ---------------------------------------------------

# (tabla, columna, tabla a la que apunta): lo que se guarda debe apuntar a algo VISIBLE para la persona.
_ENLACES = (
    (m.Modulo, "proyecto_id", m.Proyecto), (m.Item, "modulo_id", m.Modulo), (m.Item, "apu_id", m.Apu),
    (m.ColumnaProyecto, "proyecto_id", m.Proyecto),
    (m.EspecificacionItem, "item_id", m.Item), (m.RequisitoRecurso, "item_id", m.Item), (m.RequisitoRecurso, "recurso_id", m.Recurso),
    (m.DatoTecnicoItem, "item_id", m.Item), (m.AlertaImportacion, "proyecto_id", m.Proyecto), (m.PreguntaOmitida, "proyecto_id", m.Proyecto),
    (m.Recurso, "biblioteca_id", m.Biblioteca), (m.GrupoApu, "biblioteca_id", m.Biblioteca), (m.GrupoApu, "padre_id", m.GrupoApu),
    (m.PrecioRecurso, "recurso_id", m.Recurso), (m.Apu, "biblioteca_id", m.Biblioteca), (m.Apu, "proyecto_id", m.Proyecto),
    (m.Apu, "origen_apu_id", m.Apu), (m.Apu, "grupo_id", m.GrupoApu), (m.ApuLinea, "apu_id", m.Apu), (m.ApuLinea, "recurso_id", m.Recurso),
    (m.Equivalencia, "apu_id", m.Apu),
    (m.ModeloBim, "proyecto_id", m.Proyecto), (m.ElementoBim, "modelo_id", m.ModeloBim),
    (m.VinculoBim, "proyecto_id", m.Proyecto), (m.VinculoBim, "item_id", m.Item), (m.VinculoBim, "modelo_id", m.ModeloBim),
    (m.AgenteSesion, "proyecto_id", m.Proyecto), (m.AgenteMensaje, "sesion_id", m.AgenteSesion), (m.AgenteAccionLog, "sesion_id", m.AgenteSesion),
)
_POR_CLASE: dict = {}
for _c, _col, _padre in _ENLACES:
    _POR_CLASE.setdefault(_c, []).append((_col, _padre))


def _tiene_dueno_propio(obj) -> bool:
    return isinstance(obj, _RAICES) or isinstance(obj, m.Unidad)


@event.listens_for(Session, "before_flush")
def _controlar_escrituras(db: Session, _ctx, _instancias) -> None:
    uid = db.info.get(CLAVE)
    if uid is None:
        return
    visto: set = set()
    pendientes = {(type(o), o.id) for o in db.new if getattr(o, "id", None) is not None}  # padres que se guardan en este mismo momento
    with db.no_autoflush:
        for obj in list(db.new):
            if _tiene_dueno_propio(obj):
                if isinstance(obj, m.Unidad) and obj.predefinida:
                    continue  # las predefinidas son de todos y las siembra el sistema, no una persona
                if obj.usuario_id is None:
                    obj.usuario_id = uid
                elif obj.usuario_id != uid:
                    raise ErrorAislamiento("No puedes crear datos a nombre de otra persona.")
        sucios = db.dirty  # una sola vez: cada acceso a db.dirty recorre toda la sesión (con miles de filas, crecía al cuadrado)
        for obj in list(db.new) + list(sucios):
            for col, padre in _POR_CLASE.get(type(obj), ()):
                if obj in sucios and not inspect(obj).attrs[col].history.has_changes():
                    continue
                valor = getattr(obj, col)
                if valor is None or (padre, valor) in visto or (padre, valor) in pendientes:
                    continue
                if db.get(padre, valor) is None:  # la consulta ya viene filtrada: lo ajeno «no existe»
                    raise ErrorAislamiento(f"{type(obj).__name__}.{col} apunta a algo que no es tuyo o no existe.")
                visto.add((padre, valor))
        for obj in db.dirty:
            if isinstance(obj, _RAICES) and inspect(obj).attrs.usuario_id.history.has_changes():
                raise ErrorAislamiento("No se puede cambiar el dueño de un dato.")
