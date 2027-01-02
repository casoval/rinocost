import { rastrear } from './actividad';
import type { ConjuntoColumnas, RupeVerificacion } from './types';
import type { ActualizacionCotizaciones, CambioEfectivo, CotizacionMoneda, EstadoMonedaProyecto, MonedaDef, PreferenciaMoneda } from './moneda';
import type {
  AgregarOut, ApuBusquedaOut, CompletarOut, ConfirmacionOut, PreguntasOut, RespuestaOut, BibliotecaOut, CandidatoOut, RecursoBusquedaOut, Confianza, CronogramaIn, CronogramaOut, CronogramaPdfIn, ImportacionBibliotecaOut, ModoRecursos, ProyectoOut, ProyectoResumen, ProyectoNuevo, ProyectoDatos, ApuLibreOut,
  ModeloCostos, ColumnaOut, VistaColumna, VistaGuardada, ConfigColumna, FormulaAyuda, FormulaPrueba, TipoColumna, ValorExtra, AjusteIn, AjusteOut, AjusteAplicadoOut, PlanPdfOut, OpcionesPapel, PlantillaOut, ProbarModeloOut, ApuOtraOut, ItemUsoOut, ResultadoBusqueda, TipoBusqueda, ResultadoCopiaOut, CalculoItemOut, VincularAutoOut, UnidadOut, EquivalenciaRecursoOut, GrupoOut, ApuResumenOut, RecursoBibOut, ApuBibDetalleOut, LineaNueva, TipoRecurso, HojaB2Out,
  ReferenciaAceroOut, PlanillaAceroOut, CuantiaAceroOut, VerificacionAceroOut,
  ResultadoCalculoOut, OpcionesCalculoOut, DatosPliegoOut, RangoBibliotecaOut, ResistenciaOut, OpcionesExtraOut,
  EmpresaIn, EmpresaOut, DisenoDef, DisenoOut, DisenosOut, VistaPreviaIn,
  ModeloBimOut, LoteBimOut, ResumenBimGrupo, ElementosBimPagina,
  ComparacionBimOut, RevisionBib, VinculoBimIn, VinculoBimOut, FiltroBim, PrevisualizacionBim, OpcionesBim, CoberturaBim,
} from './types';
import type {
  AccesoOut, CatalogoOut, EditarPublicacionIn, EstadoReporte, LlevarIn, LlevarOut, MiPerfilComunidad, OrdenCatalogo, PerfilEdicion, PerfilPublicoOut,
  PublicacionDetalle, PublicacionTarjeta, PublicarIn, ContenidoBiblioteca, ContenidoProyecto, ReporteIn, ReportesOut, ResolverReporteIn, ResumenComunidad, TipoPublicacion,
  CategoriaForo, EstadoTemaForo, FiltrosForo, ReporteForoIn, ResumenForo, TemaDetalle, TemasOut,
} from './tiposComunidad';
import type { ElementoCrudo } from './bim/extraerIfc';
import type {
  ConfiguracionAdmin, CotizacionOut, DuracionAdmin, EstadisticasAdmin, MiSuscripcion, PlanAdmin, PlanEdicion, PlanOferta, PromocionAdmin,
  PromocionNueva, RegistroAuditoria, SuscripcionAdmin, UsuarioAdmin,
} from './tiposAdmin';

import type {
  AgenteIa, ChatEnvio, ChatRespuesta, PropuestaIa, ConfiguracionIaAdmin, ConsentimientoEnvio, ConsentimientoIa, ConsumoIaAdmin, CreditosEnvio, EstimacionIa, MensajeIa, ModeloIaAdmin,
  ModeloIaEnvio, MovimientoIa, NivelElegido, NivelModelo, ProbarModeloIa, SaldoIa, SesionIa, UsoIa, LlamadaEstado, Transcripcion,
} from './tiposIa';

const BASE = '/api';

/** Las fotos de perfil vienen como «/comunidad/usuarios/3/foto?v=2» (relativas a la API): esto las vuelve una dirección usable en <img>. */
export const urlFoto = (ruta: string | null | undefined) => (ruta ? `${BASE}${ruta}` : undefined);

/** Se dispara cuando la API responde «sin sesión» a una petición normal (sesión vencida o cerrada en otro lado). */
export const EVENTO_SESION_VENCIDA = 'rinocost:sesion-vencida';

const SIN_CONEXION = 'No se pudo conectar con el servidor. Revisa tu conexión a internet e inténtalo de nuevo.';

/** Toda llamada a la API pasa por aquí: así la barra y el aviso de espera («Calculando…») funcionan en toda la app sin tocar cada botón. */
function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  return rastrear(ruta, init?.method ?? 'GET', pedirSinRastro<T>(ruta, init));
}

async function pedirSinRastro<T>(ruta: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(BASE + ruta, init);
  } catch {
    throw new Error(SIN_CONEXION);
  }
  if (r.status === 401 && !ruta.startsWith('/auth/')) window.dispatchEvent(new Event(EVENTO_SESION_VENCIDA)); // la sesión venció: vuelve a la pantalla de acceso
  if (!r.ok) {
    let detalle = `La API respondió con el error ${r.status}.`;
    try {
      const j = await r.json();
      if (typeof j.detail === 'string') detalle = j.detail;
    } catch {
      /* respuesta sin JSON */
    }
    throw new Error(detalle);
  }
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export const URL_PLANTILLA = `${BASE}/bibliotecas/plantilla.xlsx`;
/** Excel de una biblioteca (mismo formato que se importa), para llevarla a otra base. */
export const urlExportarBiblioteca = (id: number, modelo?: string) =>
  `${BASE}/bibliotecas/${id}/exportar.xlsx${modelo ? `?modelo=${encodeURIComponent(modelo)}` : ''}`;

const JSON_HEADERS = { 'Content-Type': 'application/json' };

const J = (metodo: string, cuerpo?: unknown): RequestInit => ({ method: metodo, headers: JSON_HEADERS, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });

export type Formulario = 'b1' | 'b2';

/** Pide un archivo a la API y devuelve su contenido; traduce los errores a mensajes claros. */
function descargaBlob(ruta: string, opciones: RequestInit): Promise<Blob> {
  return rastrear(ruta, opciones.method ?? 'GET', descargaBlobSinRastro(ruta, opciones));
}

async function descargaBlobSinRastro(ruta: string, opciones: RequestInit): Promise<Blob> {
  let r: Response;
  try {
    r = await fetch(`${BASE}${ruta}`, opciones);
  } catch {
    throw new Error(SIN_CONEXION);
  }
  if (r.status === 401) window.dispatchEvent(new Event(EVENTO_SESION_VENCIDA));
  if (!r.ok) {
    let detalle = `La API respondió con el error ${r.status}.`;
    try {
      const j = await r.json();
      if (typeof j.detail === 'string') detalle = j.detail;
    } catch {
      /* respuesta sin JSON */
    }
    throw new Error(detalle);
  }
  return r.blob();
}

/** Abre un PDF del servidor en una pestaña nueva (el visor del navegador permite imprimirlo o guardarlo). */
export function abrirPdf(ruta: string): void {
  window.open(`${BASE}${ruta}`, '_blank', 'noopener');
}

/** Abre en una pestaña nueva un PDF que el servidor calcula a partir de datos enviados por POST (p. ej. el cronograma).
 *  La pestaña se abre al instante, dentro del clic, para que el navegador no la bloquee; luego se le pone el PDF. */
export async function abrirPdfPorPost(ruta: string, cuerpo: unknown): Promise<void> {
  const ventana = window.open('', '_blank');
  if (ventana) ventana.document.title = 'Preparando PDF…';
  try {
    const blob = await descargaBlob(ruta, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) });
    const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
    if (ventana) ventana.location.href = url;
    else window.open(url, '_blank');
    setTimeout(() => URL.revokeObjectURL(url), 5 * 60 * 1000);
  } catch (e) {
    ventana?.close();
    throw e;
  }
}

/** `?papel=…&orientacion=…` para los PDF de B-1 y B-2; sin opciones, el servidor usa carta vertical. */
function consultaPapel(opciones?: OpcionesPapel): string {
  if (!opciones) return '';
  const q = new URLSearchParams({ papel: opciones.papel, diseno: opciones.diseno });
  if (opciones.orientacion !== 'auto') q.set('orientacion', opciones.orientacion);
  if (opciones.moneda) q.set('moneda', opciones.moneda);
  return `?${q}`;
}

export const URL_LOGO = `${BASE}/configuracion/empresa/logo`;

export interface UsuarioActual {
  id: number; correo: string; nombre: string; rol: 'usuario' | 'admin';
  correo_verificado: boolean;
  /** false: faltan datos personales y la app se los pide antes de seguir (cuentas nuevas y anteriores a la verificación del correo). */
  perfil_completo: boolean;
}

// ---- Registro con verificación de correo y perfil personal ----
export interface OpcionRegistro { codigo: string; texto: string }
export interface OpcionesRegistro { profesiones: OpcionRegistro[]; como_supo: OpcionRegistro[]; edad_minima: number; version_terminos: string }
export interface EnvioCodigo { correo: string; vence_en_seg: number; reenviar_en_seg: number }
export interface SolicitudRegistro { correo: string; nombres: string; apellidos: string; clave: string }
/** Lo que se envía al guardar el perfil. `telefono` va en formato internacional («+59171234567») y `telefono_pais` es el país elegido en el selector. */
export interface PerfilEnvio {
  nombres: string; apellidos: string; pais: string; ciudad: string; telefono: string; telefono_pais: string; fecha_nacimiento: string;
  profesion: string; profesion_otro: string; como_supo: string; como_supo_detalle: string; empresa: string;
  acepta_novedades: boolean; acepto_terminos: boolean;
}
export interface PerfilPersonal {
  nombres: string; apellidos: string; pais: string | null; ciudad: string | null; telefono: string | null; telefono_pais: string | null;
  fecha_nacimiento: string | null; profesion: string | null; profesion_otro: string | null; como_supo: string | null; como_supo_detalle: string | null;
  empresa: string | null; acepta_novedades: boolean; acepto_terminos: boolean; completo: boolean; faltan: string[];
}

export interface CambiosLinea {
  /** Moneda en la que se ESCRIBIÓ el precio (vacío = bolivianos). Solo para lo que teclea la persona. */
  moneda?: string;
  cantidad?: string | null;
  precio_unitario?: string | null;
  unidad?: string;
  origen_rendimiento?: string;
  /** Cómo se calculó la cantidad (si vino de una calculadora). */
  formula?: string;
  /** Marca la cantidad como estimación (naranja): valor elegido de una tabla de referencia. */
  estimacion?: { minimo: string; maximo: string; n?: number; nota?: string };
  aplicar_precio_a_recurso?: boolean;
}

/** Respuesta corta al editar una línea: los ítems que cambiaron y el recurso tocado (ver aplicarCambioItem). */
export interface CambioLineas {
  parcial: true;
  cambios: Omit<CambioItem, 'parcial'>[];
  recursos: NonNullable<ProyectoOut['recursos']>;
}

/** Respuesta corta al editar un ítem: solo ese ítem (ver aplicarCambioItem). Con columnas fórmula el servidor manda el proyecto entero. */
export interface CambioItem {
  parcial: true;
  item: ProyectoOut['modulos'][number]['items'][number];
  antes_semaforo: string | null;
  antes_total: string | null;
}

export interface MisAppsOut {
  apps: { app: 'rinocost' | 'rinogest'; nombre: string; gratuita: boolean }[];
  gratuita: 'rinocost' | 'rinogest' | null;
  cambios_restantes: number;
}

export interface PropuestaPrecio {
  clave: string; nombre: string; unidad: string; actuales: string[]; faltan: boolean; propuesto: string | null; motivo: string;
}

export interface CambioRecursos {
  claves: string[]; nombre?: string; unidad?: string; tipo?: string; precio_de?: string; factores?: Record<string, string>; quitar?: boolean;
}

export const api = {
  misApps: () => pedir<MisAppsOut>('/auth/apps'),
  elegirApp: (app: string) => pedir<MisAppsOut>('/auth/apps/gratuita', J('PUT', { app })),
  cambiarItem: (id: number, cambios: { descripcion?: string; unidad?: string; cantidad?: string }, bloqueado: boolean) =>
    bloqueado ? pedir<CambioItem | ProyectoOut>(`/proyectos/items/${id}/corregir?parcial=true`, J('POST', cambios))
      : pedir<CambioItem | ProyectoOut>(`/proyectos/items/${id}?parcial=true`, J('PATCH', cambios)),
  cambiarPrecioItem: (id: number, precio: string | null, moneda?: string) =>
    pedir<CambioItem | ProyectoOut>(`/proyectos/items/${id}/precio?parcial=true`, J('PATCH', { precio_unitario: precio, moneda })),
  // ---- Comunidad (mirar es público: no pide sesión) ----
  comunidadResumen: () => pedir<ResumenComunidad>('/comunidad/resumen'),
  comunidadCatalogo: (f: { q?: string; tipo?: TipoPublicacion | ''; orden?: OrdenCatalogo; ciudad?: string; pagina?: number; por_pagina?: number }) => {
    const p = new URLSearchParams();
    if (f.q) p.set('q', f.q);
    if (f.tipo) p.set('tipo', f.tipo);
    if (f.orden) p.set('orden', f.orden);
    if (f.ciudad) p.set('ciudad', f.ciudad);
    if (f.pagina) p.set('pagina', String(f.pagina));
    if (f.por_pagina) p.set('por_pagina', String(f.por_pagina));
    return pedir<CatalogoOut>(`/comunidad/publicaciones?${p}`);
  },
  comunidadPublicacion: (id: number) => pedir<PublicacionDetalle>(`/comunidad/publicaciones/${id}`),
  comunidadPerfil: (id: number) => pedir<PerfilPublicoOut>(`/comunidad/usuarios/${id}`),
  // ---- Comunidad (con sesión) ----
  comunidadMias: () => pedir<PublicacionTarjeta[]>('/comunidad/mias'),
  comunidadMiPerfil: () => pedir<MiPerfilComunidad>('/comunidad/perfil'),
  comunidadGuardarPerfil: (d: PerfilEdicion) => pedir<MiPerfilComunidad>('/comunidad/perfil', J('PUT', d)),
  comunidadSubirFoto: (archivo: File) => { const f = new FormData(); f.append('archivo', archivo); return pedir<MiPerfilComunidad>('/comunidad/perfil/foto', { method: 'PUT', body: f }); },
  comunidadQuitarFoto: () => pedir<MiPerfilComunidad>('/comunidad/perfil/foto', { method: 'DELETE' }),
  comunidadReportar: (d: ReporteIn) => pedir<{ id: number; mensaje: string }>('/comunidad/reportes', J('POST', d)),
  comunidadReportes: (estado: EstadoReporte | 'todos' = 'pendiente') => pedir<ReportesOut>(`/comunidad/reportes?estado=${estado}`),
  comunidadResolverReporte: (id: number, d: ResolverReporteIn) => pedir<{ id: number; estado: EstadoReporte }>(`/comunidad/reportes/${id}/resolver`, J('POST', d)),
  comunidadContenidoPropio: (tipo: TipoPublicacion, objetoId: number) => pedir<ContenidoBiblioteca | ContenidoProyecto>(`/comunidad/mio/${tipo}/${objetoId}`),
  comunidadPublicar: (d: PublicarIn) => pedir<PublicacionDetalle>('/comunidad/publicaciones', J('POST', d)),
  comunidadEditar: (id: number, d: EditarPublicacionIn) => pedir<PublicacionDetalle>(`/comunidad/publicaciones/${id}`, J('PATCH', d)),
  comunidadDespublicar: (id: number) => pedir<void>(`/comunidad/publicaciones/${id}`, { method: 'DELETE' }),
  comunidadAcceso: (id: number, correos: string[]) => pedir<AccesoOut>(`/comunidad/publicaciones/${id}/acceso`, J('PUT', { correos })),
  comunidadLlevar: (id: number, d: LlevarIn) => pedir<LlevarOut>(`/comunidad/publicaciones/${id}/llevar`, J('POST', d)),
  comunidadCalificar: (id: number, estrellas: number) => pedir<void>(`/comunidad/publicaciones/${id}/calificacion`, J('PUT', { estrellas })),
  comunidadQuitarCalificacion: (id: number) => pedir<void>(`/comunidad/publicaciones/${id}/calificacion`, { method: 'DELETE' }),
  comunidadComentar: (id: number, texto: string) => pedir<PublicacionDetalle>(`/comunidad/publicaciones/${id}/comentarios`, J('POST', { texto })),
  comunidadBorrarComentario: (id: number) => pedir<void>(`/comunidad/comentarios/${id}`, { method: 'DELETE' }),
  comunidadRetirar: (id: number, motivo: string) => pedir<void>(`/comunidad/publicaciones/${id}/retirar`, J('POST', { motivo })),
  comunidadRestaurar: (id: number) => pedir<void>(`/comunidad/publicaciones/${id}/restaurar`, { method: 'POST' }),

  // ---- Foro de la comunidad (mirar es público; escribir pide sesión) ----
  foroResumen: () => pedir<ResumenForo>('/foro/resumen'),
  foroTemas: (f: FiltrosForo) => {
    const p = new URLSearchParams();
    if (f.categoria) p.set('categoria', f.categoria);
    if (f.q) p.set('q', f.q);
    if (f.orden) p.set('orden', f.orden);
    if (f.pagina) p.set('pagina', String(f.pagina));
    if (f.por_pagina) p.set('por_pagina', String(f.por_pagina));
    if (f.mios) p.set('mios', 'true');
    return pedir<TemasOut>(`/foro/temas?${p}`);
  },
  foroTema: (id: number) => pedir<TemaDetalle>(`/foro/temas/${id}`),
  foroAbrirTema: (d: { categoria: CategoriaForo; titulo: string; texto: string }) => pedir<TemaDetalle>('/foro/temas', J('POST', d)),
  foroEditarTema: (id: number, d: { categoria?: CategoriaForo; titulo?: string; texto?: string }) => pedir<TemaDetalle>(`/foro/temas/${id}`, J('PATCH', d)),
  foroBorrarTema: (id: number) => pedir<void>(`/foro/temas/${id}`, { method: 'DELETE' }),
  foroResponder: (id: number, texto: string) => pedir<TemaDetalle>(`/foro/temas/${id}/respuestas`, J('POST', { texto })),
  foroEditarRespuesta: (id: number, texto: string) => pedir<TemaDetalle>(`/foro/respuestas/${id}`, J('PATCH', { texto })),
  foroBorrarRespuesta: (id: number) => pedir<void>(`/foro/respuestas/${id}`, { method: 'DELETE' }),
  foroMeSirveTema: (id: number) => pedir<{ activo: boolean; total: number }>(`/foro/temas/${id}/me-sirve`, { method: 'PUT' }),
  foroMeSirveRespuesta: (id: number) => pedir<{ activo: boolean; total: number }>(`/foro/respuestas/${id}/me-sirve`, { method: 'PUT' }),
  foroSolucion: (id: number, respuestaId: number | null) => pedir<{ resuelto: boolean }>(`/foro/temas/${id}/solucion`, J('PUT', { respuesta_id: respuestaId })),
  foroCerrar: (id: number, cerrado: boolean) => pedir<{ estado: EstadoTemaForo }>(`/foro/temas/${id}/cerrado`, J('PUT', { cerrado })),
  foroReportar: (d: ReporteForoIn) => pedir<{ id: number; mensaje: string }>('/foro/reportes', J('POST', d)),
  foroFijar: (id: number, fijado: boolean) => pedir<{ fijado: boolean }>(`/foro/temas/${id}/fijado`, J('PUT', { fijado })),
  foroOcultarTema: (id: number, motivo: string) => pedir<void>(`/foro/temas/${id}/ocultar`, J('POST', { motivo })),
  foroRestaurarTema: (id: number) => pedir<void>(`/foro/temas/${id}/restaurar`, { method: 'POST' }),
  foroOcultarRespuesta: (id: number) => pedir<void>(`/foro/respuestas/${id}/ocultar`, { method: 'POST' }),
  foroRestaurarRespuesta: (id: number) => pedir<void>(`/foro/respuestas/${id}/restaurar`, { method: 'POST' }),

  // Cuentas
  yo: () => pedir<UsuarioActual>('/auth/yo'),
  login: (correo: string, clave: string) => pedir<UsuarioActual>('/auth/login', J('POST', { correo, clave })),
  opcionesRegistro: () => pedir<OpcionesRegistro>('/auth/opciones-registro'),
  /** Paso 1 del registro: guarda la solicitud y manda un código de 6 dígitos al correo (la cuenta todavía no existe). */
  solicitarRegistro: (d: SolicitudRegistro) => pedir<EnvioCodigo>('/auth/registro/solicitar', J('POST', d)),
  reenviarCodigo: (correo: string) => pedir<EnvioCodigo>('/auth/registro/reenviar', J('POST', { correo })),
  /** Paso 2: con el código correcto se crea la cuenta y queda la sesión abierta. */
  verificarRegistro: (correo: string, codigo: string) => pedir<UsuarioActual>('/auth/registro/verificar', J('POST', { correo, codigo })),
  /** «¿Olvidaste tu contraseña?»: manda un código al correo si hay una cuenta. La respuesta es la misma exista o no (no se puede averiguar qué correos están registrados). */
  solicitarRecuperacion: (correo: string) => pedir<EnvioCodigo>('/auth/recuperar/solicitar', J('POST', { correo })),
  /** Con el código del correo cambia la contraseña, cierra las demás sesiones y deja la sesión abierta. */
  restablecerClave: (correo: string, codigo: string, clave: string) => pedir<UsuarioActual>('/auth/recuperar/restablecer', J('POST', { correo, codigo, clave })),
  perfil: () => pedir<PerfilPersonal>('/auth/perfil'),
  guardarPerfil: (d: PerfilEnvio) => pedir<UsuarioActual>('/auth/perfil', J('PUT', d)),
  logout: () => pedir<void>('/auth/logout', { method: 'POST' }),
  cambiarClave: (actual: string, nueva: string) => pedir<void>('/auth/cambiar-clave', J('POST', { actual, nueva })),
  // Mi plan
  planesOfrecidos: () => pedir<PlanOferta[]>('/planes'),
  miSuscripcion: () => pedir<MiSuscripcion>('/suscripcion'),
  // Administración (solo cuentas administradoras; el servidor lo comprueba)
  adminEstadisticas: () => pedir<EstadisticasAdmin>('/admin/estadisticas'),
  adminUsuarios: (q = '', activo?: boolean) => pedir<UsuarioAdmin[]>(`/admin/usuarios?${new URLSearchParams({ ...(q ? { q } : {}), ...(activo === undefined ? {} : { activo: String(activo) }) })}`),
  adminCuentaActiva: (id: number, activo: boolean, motivo?: string) => pedir<{ id: number; activo: boolean }>(`/admin/usuarios/${id}`, J('PATCH', { activo, motivo: motivo || null })),
  adminPlanes: () => pedir<PlanAdmin[]>('/admin/planes'),
  adminEditarPlan: (id: number, plan: PlanEdicion) => pedir<PlanAdmin>(`/admin/planes/${id}`, J('PUT', plan)),
  adminDuraciones: () => pedir<DuracionAdmin[]>('/admin/duraciones'),
  adminGuardarDuracion: (meses: number, descuento_pct: number, activo: boolean) => pedir<DuracionAdmin>('/admin/duraciones', J('PUT', { meses, descuento_pct, activo })),
  adminConfiguracion: () => pedir<ConfiguracionAdmin>('/admin/configuracion'),
  adminGuardarConfiguracion: (c: ConfiguracionAdmin) => pedir<ConfiguracionAdmin>('/admin/configuracion', J('PUT', c)),
  adminPromociones: () => pedir<PromocionAdmin[]>('/admin/promociones'),
  adminCrearPromocion: (p: PromocionNueva) => pedir<PromocionAdmin>('/admin/promociones', J('POST', p)),
  adminDesactivarPromocion: (id: number) => pedir<void>(`/admin/promociones/${id}`, { method: 'DELETE' }),
  adminCotizar: (plan_id: number, meses: number, usuario_id?: number) =>
    pedir<CotizacionOut>(`/admin/cotizar?${new URLSearchParams({ plan_id: String(plan_id), meses: String(meses), ...(usuario_id ? { usuario_id: String(usuario_id) } : {}) })}`),
  adminSuscripciones: (usuario_id?: number) => pedir<SuscripcionAdmin[]>(`/admin/suscripciones${usuario_id ? `?usuario_id=${usuario_id}` : ''}`),
  adminAcreditar: (usuario_id: number, plan_id: number, meses: number, referencia?: string) =>
    pedir<SuscripcionAdmin>('/admin/suscripciones', J('POST', { usuario_id, plan_id, meses, referencia: referencia || null })),
  adminCancelarSuscripcion: (id: number) => pedir<SuscripcionAdmin>(`/admin/suscripciones/${id}/cancelar`, { method: 'POST' }),
  // IA: la persona
  iaSaldo: () => pedir<SaldoIa>('/ia/saldo'),
  iaMovimientos: (limite = 100) => pedir<MovimientoIa[]>(`/ia/movimientos?limite=${limite}`),
  iaUso: (limite = 100) => pedir<UsoIa[]>(`/ia/uso?limite=${limite}`),
  iaConsentimiento: () => pedir<ConsentimientoIa>('/ia/consentimiento'),
  iaFijarConsentimiento: (c: ConsentimientoEnvio) => pedir<ConsentimientoIa>('/ia/consentimiento', J('PUT', c)),
  iaEstimar: (nivel: NivelElegido, caracteres: number, agente: AgenteIa = 'asistente', sesionId?: number | null) =>
    pedir<EstimacionIa>(`/ia/estimar?${new URLSearchParams({ nivel, caracteres: String(caracteres), agente, ...(sesionId ? { sesion_id: String(sesionId) } : {}) })}`),
  iaPropuestas: (proyectoId: number) => pedir<PropuestaIa[]>(`/ia/propuestas?proyecto_id=${proyectoId}`),
  iaAplicarPropuesta: (id: number) => pedir<PropuestaIa>(`/ia/propuestas/${id}/aplicar`, { method: 'POST' }),
  iaRechazarPropuesta: (id: number) => pedir<PropuestaIa>(`/ia/propuestas/${id}/rechazar`, { method: 'POST' }),
  iaDeshacerPropuesta: (id: number) => pedir<PropuestaIa>(`/ia/propuestas/${id}/deshacer`, { method: 'POST' }),
  iaVoz: (audio: Blob) => {
    const cuerpo = new FormData();
    cuerpo.append('audio', audio, 'nota');
    return pedir<Transcripcion>('/ia/voz', { method: 'POST', body: cuerpo });
  },
  iaLlamadaEstado: () => pedir<LlamadaEstado>('/ia/llamada'),
  iaChat: (c: ChatEnvio) => pedir<ChatRespuesta>('/ia/chat', J('POST', c)),
  iaSesiones: () => pedir<SesionIa[]>('/ia/sesiones'),
  iaMensajes: (id: number) => pedir<MensajeIa[]>(`/ia/sesiones/${id}/mensajes`),
  iaBorrarSesion: (id: number) => pedir<void>(`/ia/sesiones/${id}`, { method: 'DELETE' }),
  // IA: administración
  adminIaConfiguracion: () => pedir<ConfiguracionIaAdmin>('/admin/ia/configuracion'),
  adminIaGuardarConfiguracion: (c: ConfiguracionIaAdmin) => pedir<ConfiguracionIaAdmin>('/admin/ia/configuracion', J('PUT', c)),
  adminIaModelos: () => pedir<ModeloIaAdmin[]>('/admin/ia/modelos'),
  adminIaGuardarModelo: (nivel: NivelModelo, m: ModeloIaEnvio) => pedir<ModeloIaAdmin>(`/admin/ia/modelos/${nivel}`, J('PUT', m)),
  adminIaProbarModelo: (nivel: NivelModelo) => pedir<ProbarModeloIa>(`/admin/ia/modelos/${nivel}/probar`, { method: 'POST' }),
  adminIaAcreditar: (usuario_id: number, c: CreditosEnvio) => pedir<MovimientoIa>(`/admin/ia/usuarios/${usuario_id}/creditos`, J('POST', c)),
  adminIaMovimientos: (usuario_id: number) => pedir<MovimientoIa[]>(`/admin/ia/usuarios/${usuario_id}/creditos`),
  adminIaConsumo: (dias = 30) => pedir<ConsumoIaAdmin>(`/admin/ia/consumo?dias=${dias}`),
  adminAuditoria: (accion = '') => pedir<RegistroAuditoria[]>(`/admin/auditoria${accion ? `?accion=${encodeURIComponent(accion)}` : ''}`),
  // --- datos de la empresa y diseño de los formularios
  empresa: () => pedir<EmpresaOut>('/configuracion/empresa'),
  guardarEmpresa: (d: Partial<EmpresaIn>) => pedir<EmpresaOut>('/configuracion/empresa', J('PUT', d)),
  subirLogo: (archivo: File) => {
    const form = new FormData();
    form.append('archivo', archivo);
    return pedir<EmpresaOut>('/configuracion/empresa/logo', { method: 'PUT', body: form });
  },
  borrarLogo: () => pedir<EmpresaOut>('/configuracion/empresa/logo', { method: 'DELETE' }),
  disenos: () => pedir<DisenosOut>('/disenos'),
  crearDiseno: (nombre: string, definicion: DisenoDef) => pedir<DisenoOut>('/disenos', J('POST', { nombre, definicion })),
  actualizarDiseno: (id: number, nombre: string, definicion: DisenoDef) => pedir<DisenoOut>(`/disenos/${id}`, J('PUT', { nombre, definicion })),
  borrarDiseno: (id: number) => pedir<void>(`/disenos/${id}`, { method: 'DELETE' }),
  /** PDF de un formulario con el diseño que se está editando (sin guardarlo). */
  vistaPrevia: (cuerpo: VistaPreviaIn): Promise<Blob> =>
    descargaBlob('/disenos/vista-previa', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  rutaPdfItem: (itemId: number, opciones?: OpcionesPapel) => `/proyectos/items/${itemId}/pdf-b2${consultaPapel(opciones)}`,
  /** PDF de la tabla con las columnas que se ven en el proyecto (sin orientación elegida sale en horizontal). */
  rutaPdfTabla: (proyectoId: number, opciones?: OpcionesPapel) => `/proyectos/${proyectoId}/pdf/tabla${consultaPapel(opciones)}`,
  rutaPdf: (proyectoId: number, formulario: Formulario, opciones?: OpcionesPapel) =>
    `/proyectos/${proyectoId}/pdf/${formulario}${consultaPapel(opciones)}`,
  hojaB2: (itemId: number) => pedir<HojaB2Out>(`/proyectos/items/${itemId}/hoja-b2`),
  // --- equivalencias de recursos (Plomero = Plomero certificado)
  equivalencias: () => pedir<EquivalenciaRecursoOut[]>('/equivalencias-recursos'),
  agregarEquivalencia: (c: { tipo: TipoRecurso; nombre_a: string; nombre_b: string }) =>
    pedir<EquivalenciaRecursoOut>('/equivalencias-recursos', J('POST', c)),
  borrarEquivalencia: (id: number) => pedir<void>(`/equivalencias-recursos/${id}`, J('DELETE')),
  // --- editor de bibliotecas
  edUnidades: () => pedir<UnidadOut[]>('/unidades'),
  edCrearUnidad: (u: { tipo: string; simbolo: string; nombre: string }) => pedir<UnidadOut>('/unidades', J('POST', u)),
  edCambiarUnidad: (id: number, u: { tipo: string; simbolo: string; nombre: string }) => pedir<UnidadOut>(`/unidades/${id}`, J('PATCH', u)),
  edBorrarUnidad: (id: number) => pedir<void>(`/unidades/${id}`, { method: 'DELETE' }),
  edCrearBiblioteca: (nombre: string) => pedir<BibliotecaOut>('/bibliotecas', J('POST', { nombre })),
  edRenombrarBiblioteca: (id: number, nombre: string) => pedir<BibliotecaOut>(`/bibliotecas/${id}`, J('PATCH', { nombre })),
  edPrioridadBiblioteca: (id: number, prioridad: number) => pedir<BibliotecaOut>(`/bibliotecas/${id}`, J('PATCH', { prioridad })),
  edGrupos: (bid: number) => pedir<GrupoOut[]>(`/bibliotecas/${bid}/grupos`),
  edCrearGrupo: (bid: number, nombre: string, padre_id: number | null) => pedir<GrupoOut>(`/bibliotecas/${bid}/grupos`, J('POST', { nombre, padre_id })),
  edCambiarGrupo: (gid: number, cambios: { nombre?: string }) => pedir<GrupoOut>(`/bibliotecas/grupos/${gid}`, J('PATCH', cambios)),
  edBorrarGrupo: (gid: number) => pedir<void>(`/bibliotecas/grupos/${gid}`, { method: 'DELETE' }),
  /** Ítems de la biblioteca; con `modelo` (clave de un modelo de cálculo) cada uno trae también su precio con ese cálculo. */
  edApusDe: (bid: number, modelo?: string, filtro: { despues?: number; limite?: number; ids?: number[]; recurso_id?: number } = {}) => {
    const q = new URLSearchParams();
    if (modelo) q.set('modelo', modelo);
    if (filtro.despues != null) q.set('despues', String(filtro.despues));
    if (filtro.limite != null) q.set('limite', String(filtro.limite));
    if (filtro.recurso_id != null) q.set('recurso_id', String(filtro.recurso_id));
    filtro.ids?.forEach((id) => q.append('ids', String(id)));
    const cola = q.toString();  // no usar q.size: en navegadores antiguos no existe y se perderían los filtros
    return pedir<ApuResumenOut[]>(`/bibliotecas/${bid}/apus${cola ? `?${cola}` : ''}`);
  },
  edCalculoItem: (id: number, modelo: string) => pedir<CalculoItemOut>(`/bibliotecas/apus/${id}/calculo?modelo=${encodeURIComponent(modelo)}`),
  /** Orden de consulta: la primera de la lista queda con prioridad 1, la siguiente con 2… */
  ordenarBibliotecas: (ids: number[]) => pedir<BibliotecaOut[]>('/bibliotecas/orden', J('POST', { ids })),
  /** Busca ítems o recursos en todas las bibliotecas (`alcance` = 'todas') o solo en una (su id). */
  edBuscar: (bid: number, q: string, tipo: TipoBusqueda, alcance: string) =>
    pedir<ResultadoBusqueda[]>(`/bibliotecas/${bid}/buscar?q=${encodeURIComponent(q)}&tipo=${tipo}&alcance=${encodeURIComponent(alcance)}`),
  /** Todos los ítems que usan un recurso, con la cantidad que lleva cada uno. */
  edItemsDeRecurso: (id: number) => pedir<ItemUsoOut[]>(`/bibliotecas/recursos/${id}/items`),
  edApusDeOtras: (bid: number, q: string) => pedir<ApuOtraOut[]>(`/bibliotecas/${bid}/apus-de-otras?q=${encodeURIComponent(q)}`),
  edCopiarItems: (bid: number, apu_ids: number[]) => pedir<ResultadoCopiaOut>(`/bibliotecas/${bid}/apus/copiar`, J('POST', { apu_ids })),
  edFusionarExcel: (bid: number, archivo: File, fecha?: string) => {
    const form = new FormData();
    form.append('archivo', archivo);
    if (fecha) form.append('fecha', fecha);
    return pedir<ResultadoCopiaOut>(`/bibliotecas/${bid}/fusionar-excel`, { method: 'POST', body: form });
  },
  edRecursosDe: (bid: number, tipo?: TipoRecurso) => pedir<RecursoBibOut[]>(`/bibliotecas/${bid}/recursos${tipo ? `?tipo=${tipo}` : ''}`),
  edCrearRecurso: (bid: number, r: { tipo: TipoRecurso; nombre: string; unidad: string; precio_referencia: string | null; moneda?: string }) =>
    pedir<RecursoBibOut>(`/bibliotecas/${bid}/recursos`, J('POST', r)),
  edCambiarRecurso: (rid: number, cambios: { nombre?: string; unidad?: string; precio_referencia?: string | null; codigo?: string; grupo?: string; fecha_cotizacion?: string | null; moneda?: string }) =>
    pedir<RecursoBibOut>(`/bibliotecas/recursos/${rid}`, J('PATCH', cambios)),
  edBorrarRecurso: (rid: number, forzar: boolean) => pedir<void>(`/bibliotecas/recursos/${rid}?forzar=${forzar}`, { method: 'DELETE' }),
  edRecursosDeOtras: (bid: number, q: string, tipo: TipoRecurso) => pedir<RecursoBibOut[]>(`/bibliotecas/${bid}/recursos-de-otras?q=${encodeURIComponent(q)}&tipo=${tipo}`),
  edCopiarRecurso: (bid: number, recurso_id: number) => pedir<RecursoBibOut>(`/bibliotecas/${bid}/recursos/copiar`, J('POST', { recurso_id })),
  edCrearItem: (bid: number, d: { nombre: string; unidad: string; grupo_id: number | null }) => pedir<ApuBibDetalleOut>(`/bibliotecas/${bid}/apus`, J('POST', d)),
  edDetalleItem: (id: number) => pedir<ApuBibDetalleOut>(`/bibliotecas/apus/${id}`),
  edCambiarItem: (id: number, c: { nombre?: string; unidad?: string; grupo_id?: number | null; codigo?: string; fecha?: string | null }) => pedir<ApuBibDetalleOut>(`/bibliotecas/apus/${id}`, J('PATCH', c)),
  edBorrarItem: (id: number) => pedir<void>(`/bibliotecas/apus/${id}`, { method: 'DELETE' }),
  edDuplicarItem: (id: number) => pedir<ApuBibDetalleOut>(`/bibliotecas/apus/${id}/duplicar`, J('POST')),
  edAgregarLinea: (id: number, l: LineaNueva) => pedir<ApuBibDetalleOut>(`/bibliotecas/apus/${id}/lineas`, J('POST', l)),
  edCambiarLinea: (lid: number, c: { cantidad?: string | null; precio_unitario?: string | null; moneda?: string; origen_rendimiento?: string }) => pedir<ApuBibDetalleOut>(`/bibliotecas/lineas/${lid}`, J('PATCH', c)),
  /** Vuelve a calcular, con tu cambio de hoy, los precios de la biblioteca que escribiste en esa moneda. */
  edActualizarCambio: (bid: number, moneda: string) => pedir<{ moneda: string; cambio: string; fuente: string; recursos: number; lineas: number }>(`/bibliotecas/${bid}/actualizar-cambio`, J('POST', { moneda })),
  edBorrarLinea: (lid: number) => pedir<ApuBibDetalleOut>(`/bibliotecas/lineas/${lid}`, { method: 'DELETE' }),
  fijarModeloCostos: (proyectoId: number, modelo: ModeloCostos) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/modelo-costos`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify(modelo) }),
  crearPerfil: (nombre: string, modelo: ModeloCostos) =>
    pedir<ModeloCostos>('/modelos-costos/perfiles', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ nombre, modelo }) }),
  actualizarPerfil: (id: number, nombre: string, modelo: ModeloCostos) =>
    pedir<ModeloCostos>(`/modelos-costos/perfiles/${id}`, { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify({ nombre, modelo }) }),
  borrarPerfil: (id: number) => pedir<void>(`/modelos-costos/perfiles/${id}`, { method: 'DELETE' }),
  plantillas: () => pedir<PlantillaOut[]>('/plantillas'),
  crearPlantilla: (nombre: string, descripcion?: string) => pedir<PlantillaOut>('/plantillas', J('POST', { nombre, descripcion: descripcion || null })),
  plantillaDesdeProyecto: (proyecto_id: number, nombre: string, descripcion?: string) =>
    pedir<PlantillaOut>('/plantillas/desde-proyecto', J('POST', { proyecto_id, nombre, descripcion: descripcion || null })),
  editarPlantilla: (id: number, cambios: { nombre?: string; descripcion?: string }) => pedir<PlantillaOut>(`/plantillas/${id}`, J('PATCH', cambios)),
  duplicarPlantilla: (id: number, nombre?: string) => pedir<PlantillaOut>(`/plantillas/${id}/duplicar`, J('POST', { nombre: nombre || null })),
  borrarPlantilla: (id: number) => pedir<void>(`/plantillas/${id}`, { method: 'DELETE' }),
  aplicarPlantilla: (id: number, datos: ProyectoNuevo) =>
    pedir<ProyectoOut>(`/plantillas/${id}/aplicar`, J('POST', { nombre: datos.nombre, entidad: datos.entidad || null, ubicacion: datos.ubicacion || null, notas: datos.notas || null, modelo: datos.modelo || null })),
  probarModelo: (modelo: ModeloCostos, materiales: string, mano_obra: string, equipo: string) =>
    pedir<ProbarModeloOut>('/modelos-costos/probar', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ modelo, materiales, mano_obra, equipo }) }),
  modelosCosto: () => pedir<ModeloCostos[]>('/modelos-costos'),
  listar: () => pedir<ProyectoResumen[]>('/proyectos'),
  obtener: (id: number) => pedir<ProyectoOut>(`/proyectos/${id}`),
  /** Proyecto vacío para armarlo desde cero. */
  crearProyecto: (datos: ProyectoNuevo) => pedir<ProyectoOut>('/proyectos', J('POST', datos)),
  simularAjuste: (id: number, cuerpo: AjusteIn) => pedir<AjusteOut>(`/proyectos/${id}/ajuste/simular`, J('POST', cuerpo)),
  aplicarAjuste: (id: number, cuerpo: AjusteIn) => pedir<AjusteAplicadoOut>(`/proyectos/${id}/ajuste/aplicar`, J('POST', cuerpo)),
  editarDatos: (id: number, cambios: ProyectoDatos) => pedir<ProyectoOut>(`/proyectos/${id}`, J('PATCH', cambios)),
  numeracion: (id: number, datos: { modulo: string; items: string; ocultar_modulos: boolean }) =>
    pedir<ProyectoOut>(`/proyectos/${id}/numeracion`, J('PUT', datos)),
  crearModulo: (proyectoId: number, nombre: string, codigo?: string) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/modulos`, J('POST', { nombre, codigo: codigo || null })),
  editarModulo: (moduloId: number, cambios: { nombre?: string; codigo?: string }) =>
    pedir<ProyectoOut>(`/proyectos/modulos/${moduloId}`, J('PATCH', cambios)),
  borrarModulo: (moduloId: number) => pedir<ProyectoOut>(`/proyectos/modulos/${moduloId}`, J('DELETE')),
  crearItem: (moduloId: number, d: { descripcion: string; unidad: string; cantidad: string }) =>
    pedir<ProyectoOut>(`/proyectos/modulos/${moduloId}/items`, J('POST', d)),
  editarItem: (itemId: number, cambios: { codigo?: string; descripcion?: string; unidad?: string; cantidad?: string }) =>
    pedir<ProyectoOut>(`/proyectos/items/${itemId}`, J('PATCH', cambios)),
  codigoItem: (id: number, codigo: string) => pedir<ProyectoOut>(`/proyectos/items/${id}/codigo`, J('PUT', { codigo })),
  corregirItem: (id: number, cambios: { descripcion?: string; unidad?: string; cantidad?: string }) =>
    pedir<ProyectoOut>(`/proyectos/items/${id}/corregir`, J('POST', cambios)),
  restaurarItem: (id: number, campo?: 'descripcion' | 'unidad' | 'cantidad') =>
    pedir<ProyectoOut>(`/proyectos/items/${id}/restaurar${campo ? `?campo=${campo}` : ''}`, J('POST', {})),
  revisarABiblioteca: (pid: number, biblioteca_id: number, item_ids: number[]) =>
    pedir<RevisionBib>(`/proyectos/${pid}/a-biblioteca`, J('POST', { biblioteca_id, item_ids })),
  guardarABiblioteca: (pid: number, biblioteca_id: number, acciones_items: Record<number, string>, acciones_recursos: Record<string, string>) =>
    pedir<{ guardados: number }>(`/proyectos/${pid}/a-biblioteca`, J('POST', { biblioteca_id, acciones_items, acciones_recursos })),
  moverModulo: (moduloId: number, direccion: 'arriba' | 'abajo') =>
    pedir<ProyectoOut>(`/proyectos/modulos/${moduloId}/mover`, J('POST', { direccion })),
  moverItem: (itemId: number, destino: { direccion: 'arriba' | 'abajo' } | { modulo_id: number }) =>
    pedir<ProyectoOut>(`/proyectos/items/${itemId}/mover`, J('POST', destino)),
  duplicarProyecto: (id: number, nombre?: string) => pedir<ProyectoOut>(`/proyectos/${id}/duplicar`, J('POST', { nombre: nombre || null })),
  borrarItem: (itemId: number) => pedir<ProyectoOut>(`/proyectos/items/${itemId}`, J('DELETE')),
  // Columnas propias del presupuesto (auxiliares: no entran en ningún precio ni total)
  crearColumna: (proyectoId: number, d: { titulo: string; tipo: TipoColumna; config?: ConfigColumna; junto_a?: string; lado?: 'izquierda' | 'derecha' }) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/columnas`, J('POST', d)),
  editarColumna: (columnaId: number, d: { titulo?: string; tipo?: TipoColumna; config?: ConfigColumna }) =>
    pedir<ProyectoOut>(`/proyectos/columnas/${columnaId}`, J('PATCH', d)),
  /** Orden y visibilidad de las columnas de la tabla (de este proyecto). `[]` = la vista de siempre en las integradas. Responde corto. */
  guardarVista: (proyectoId: number, columnas: { id: string; visible?: boolean }[]) =>
    pedir<{ vista_columnas: VistaColumna[]; columnas: ColumnaOut[] }>(`/proyectos/${proyectoId}/vista-columnas`, J('PUT', { columnas })),
  vistasGuardadas: () => pedir<VistaGuardada[]>('/vistas-columnas'),
  guardarVistaConNombre: (nombre: string, proyectoId: number) => pedir<VistaGuardada>('/vistas-columnas', J('POST', { nombre, proyecto_id: proyectoId })),
  borrarVistaGuardada: (id: number) => pedir<void>(`/vistas-columnas/${id}`, J('DELETE')),
  aplicarVistaGuardada: (id: number, proyectoId: number) =>
    pedir<{ vista_columnas: VistaColumna[]; columnas: ColumnaOut[]; avisos: string[] }>(`/vistas-columnas/${id}/aplicar`, J('POST', { proyecto_id: proyectoId })),
  conjuntos: () => pedir<ConjuntoColumnas[]>('/conjuntos-columnas'),
  guardarConjunto: (nombre: string, proyectoId: number) => pedir<ConjuntoColumnas>('/conjuntos-columnas', J('POST', { nombre, proyecto_id: proyectoId })),
  borrarConjunto: (id: number) => pedir<void>(`/conjuntos-columnas/${id}`, J('DELETE')),
  aplicarConjunto: (id: number, proyectoId: number) =>
    pedir<{ proyecto: ProyectoOut; agregadas: string[]; avisos: string[] }>(`/conjuntos-columnas/${id}/aplicar`, J('POST', { proyecto_id: proyectoId })),
  pegarEnItems: (proyectoId: number, campo: 'cantidad' | 'precio', celdas: { item_id: number; valor: string }[], moneda?: string) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/items/pegar`, J('POST', { campo, celdas, moneda })),
  duplicarColumna: (columnaId: number) => pedir<ProyectoOut>(`/proyectos/columnas/${columnaId}/duplicar`, J('POST', {})),
  borrarColumna: (columnaId: number) => pedir<ProyectoOut>(`/proyectos/columnas/${columnaId}`, J('DELETE')),
  fijarExtra: (itemId: number, clave: string, valor: ValorExtra, moneda?: string) =>
    pedir<ProyectoOut>(`/proyectos/items/${itemId}/extras`, J('PATCH', { valores: { [clave]: valor }, moneda })),
  ayudaFormulas: () => pedir<FormulaAyuda>('/proyectos/formulas/ayuda'),
  probarFormula: (proyectoId: number, d: { formula: string; columna_id?: number; titulo?: string }) =>
    pedir<FormulaPrueba>(`/proyectos/${proyectoId}/columnas/probar`, J('POST', d)),
  pegarExtras: (proyectoId: number, celdas: { item_id: number; clave: string; valor: string }[], moneda?: string) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/extras/pegar`, J('POST', { celdas, moneda })),
  buscarApusBiblioteca: (texto: string, bibliotecaIds: number[]) => {
    const q = new URLSearchParams({ q: texto });
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    return pedir<ApuLibreOut[]>(`/proyectos/buscar-apus-biblioteca?${q.toString()}`);
  },
  crearItemsDesdeBiblioteca: (moduloId: number, items: { apu_id: number; cantidad: string }[]) =>
    pedir<ProyectoOut>(`/proyectos/modulos/${moduloId}/items/desde-biblioteca`, J('POST', { items })),
  importarB1: (archivo: File, modelo?: string, nombre?: string) => {
    const form = new FormData();
    form.append('archivo', archivo);
    if (modelo) form.append('modelo', modelo);
    if (nombre?.trim()) form.append('nombre', nombre.trim());
    return pedir<ProyectoOut>('/proyectos/importar-b1', { method: 'POST', body: form });
  },
  /** Propuesta virtual: crea el proyecto desde el Excel del Formulario 100 del SICOES (ítems con su código). */
  importarForm100: (archivo: File, modelo?: string, nombre?: string) => {
    const form = new FormData();
    form.append('archivo', archivo);
    if (modelo) form.append('modelo', modelo);
    if (nombre?.trim()) form.append('nombre', nombre.trim());
    return pedir<ProyectoOut>('/proyectos/importar-form100', { method: 'POST', body: form });
  },
  /** DBC y/o especificaciones técnicas (Word o PDF): el servidor reconoce cada archivo y arma el proyecto. */
  importarLicitacion: (archivos: File[], modelo?: string, nombre?: string) => {
    const form = new FormData();
    archivos.forEach((a) => form.append('archivos', a));
    if (modelo) form.append('modelo', modelo);
    if (nombre?.trim()) form.append('nombre', nombre.trim());
    return pedir<ProyectoOut>('/proyectos/importar-licitacion', { method: 'POST', body: form });
  },
  estructura: (proyectoId: number, accion: 'liberar' | 'restaurar') => pedir<ProyectoOut>(`/proyectos/${proyectoId}/estructura/${accion}`, J('POST', {})),
  cargarLicitacion: (proyectoId: number, archivos: File[]) => {
    const form = new FormData();
    archivos.forEach((a) => form.append('archivos', a));
    return pedir<ProyectoOut>(`/proyectos/${proyectoId}/licitacion`, { method: 'POST', body: form });
  },
  rupeVerificacion: (proyectoId: number) => pedir<RupeVerificacion>(`/proyectos/${proyectoId}/rupe/verificacion`),
  /** Archivo del RUPE: b3_materiales | b3_mano_obra | b3_equipo | cantidades | control | todo (ZIP). */
  rupeDescargar: (proyectoId: number, archivo: string, forzar = false): Promise<Blob> =>
    descargaBlob(`/proyectos/${proyectoId}/rupe/${archivo}${forzar ? '?forzar=true' : ''}`, { method: 'GET' }),
  importarEspecificaciones: (proyectoId: number, archivo: File) => {
    const form = new FormData();
    form.append('archivo', archivo);
    return pedir<ProyectoOut>(`/proyectos/${proyectoId}/especificaciones`, { method: 'POST', body: form });
  },
  borrar: (id: number) => pedir<void>(`/proyectos/${id}`, { method: 'DELETE' }),
  editarLinea: (
    lineaId: number,
    cambios: CambiosLinea,
  ) =>
    pedir<ProyectoOut>(`/proyectos/apu-lineas/${lineaId}`, {
      method: 'PATCH', headers: JSON_HEADERS, body: JSON.stringify(cambios),
    }),
  // Calculadoras opcionales: no guardan nada; la persona decide si aplica el resultado a una línea.
  opcionesCalculo: () => pedir<OpcionesCalculoOut>('/rendimientos/opciones'),
  interpretarDatos: (datos: object[]) =>
    pedir<DatosPliegoOut>('/rendimientos/interpretar-datos', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ datos }) }),
  opcionesExtra: () => pedir<OpcionesExtraOut>('/rendimientos/opciones-extra'),
  rangoBiblioteca: (consulta: string, kgBolsa?: number) =>
    pedir<RangoBibliotecaOut>(`/rendimientos/biblioteca/${encodeURIComponent(consulta)}${kgBolsa ? `?kg_bolsa=${kgBolsa}` : ''}`),
  similaresBiblioteca: (cuerpo: { descripcion: string; unidad: string; tipo?: string; unidad_resultado?: string }) =>
    pedir<RangoBibliotecaOut>('/rendimientos/biblioteca/similares', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  resistencia: (cuerpo: { fck_kgcm2?: number; fck_mpa?: number; factor_volumen?: number; densidad_cemento?: number }) =>
    pedir<ResistenciaOut>('/rendimientos/resistencia', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  calcular: (calculadora: 'mezcla' | 'cobertura' | 'piezas' | 'muro' | 'lineal' | 'razon' | 'cuadrilla' | 'encofrado' | 'tierras/equipo' | 'tierras/transporte' | 'tierras/volumenes' | 'perfiles' | 'madera' | 'capa', cuerpo: object) =>
    pedir<ResultadoCalculoOut>(`/rendimientos/${calculadora}`, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  referenciaAcero: () => pedir<ReferenciaAceroOut>('/rendimientos/acero/referencia'),
  planillaAcero: (cuerpo: object) =>
    pedir<PlanillaAceroOut>('/rendimientos/acero/planilla', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  cuantiaAcero: (cuerpo: object) =>
    pedir<CuantiaAceroOut>('/rendimientos/acero/desde-cuantia', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  verificarAcero: (cuerpo: object) =>
    pedir<VerificacionAceroOut>('/rendimientos/acero/verificar', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo) }),
  /** Devuelve la cantidad y/o el precio de una línea a su valor por defecto (el de la biblioteca, el pliego o el método automático). */
  restablecerLinea: (lineaId: number, campos: ('cantidad' | 'precio_unitario')[], aplicarPrecioARecurso = true) =>
    pedir<ProyectoOut>(`/proyectos/apu-lineas/${lineaId}/restablecer`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ campos, aplicar_precio_a_recurso: aplicarPrecioARecurso }),
    }),
  editarLineaParcial: (lineaId: number, cambios: CambiosLinea) =>
    pedir<CambioLineas | ProyectoOut>(`/proyectos/apu-lineas/${lineaId}?parcial=true`, J('PATCH', cambios)),
  restablecerLineaParcial: (lineaId: number, campos: ('cantidad' | 'precio_unitario')[], aplicarPrecioARecurso = true) =>
    pedir<CambioLineas | ProyectoOut>(`/proyectos/apu-lineas/${lineaId}/restablecer?parcial=true`,
      J('POST', { campos, aplicar_precio_a_recurso: aplicarPrecioARecurso })),
  eliminarLinea: (lineaId: number) => pedir<ProyectoOut>(`/proyectos/apu-lineas/${lineaId}`, { method: 'DELETE' }),
  agregarLinea: (
    itemId: number,
    cuerpo: {
      tipo: string; descripcion: string; unidad: string; cantidad: string | null; precio_unitario: string | null;
      /** Moneda en la que se escribió el precio (vacío = bolivianos). */
      moneda?: string;
      /** Cuando la línea nace de una calculadora. */
      origen_rendimiento?: string; formula?: string; estimacion?: { minimo: string; maximo: string; n?: number; nota?: string };
    },
  ) =>
    pedir<ProyectoOut>(`/proyectos/items/${itemId}/lineas`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo),
    }),
  fijarPrecioRecurso: (proyectoId: number, clave: string, precio: string | null, moneda?: string) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/precio-recurso`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ clave, precio_unitario: precio, moneda }),
    }),
  restablecerPrecioRecurso: (proyectoId: number, clave: string) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/precio-recurso/restablecer`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ clave }),
    }),
  editarRecursos: (proyectoId: number, cuerpo: CambioRecursos) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/editar-recursos`, J('POST', cuerpo)),
  proponerPrecios: (proyectoId: number) => pedir<PropuestaPrecio[]>(`/proyectos/${proyectoId}/unificar-recursos/propuesta`),
  aprobarPrecios: (proyectoId: number, precios: Record<string, string>) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/unificar-recursos/aprobar`, J('POST', { precios })),
  unificarRecursos: (proyectoId: number) =>
    pedir<ProyectoOut>(`/proyectos/${proyectoId}/unificar-recursos`, { method: 'POST' }),
  opcionesCronograma: (proyectoId: number) => pedir<Record<string, unknown>>(`/proyectos/${proyectoId}/cronograma/opciones`),
  guardarOpcionesCronograma: (proyectoId: number, datos: Record<string, unknown>) =>
    pedir<Record<string, unknown>>(`/proyectos/${proyectoId}/cronograma/opciones`, J('PUT', datos)),
  cronograma: (proyectoId: number, cuerpo: CronogramaIn) =>
    pedir<CronogramaOut>(`/proyectos/${proyectoId}/cronograma`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo),
    }),
  /** PDF del cronograma (diseño tipo MS Project) en una pestaña nueva. */
  planPdfCronograma: (proyectoId: number, cuerpo: CronogramaPdfIn) => pedir<PlanPdfOut>(`/proyectos/${proyectoId}/cronograma/pdf/plan`, J('POST', cuerpo)),
  abrirPdfCronograma: (proyectoId: number, cuerpo: CronogramaPdfIn) =>
    abrirPdfPorPost(`/proyectos/${proyectoId}/cronograma/pdf`, cuerpo),
  /** Excel del proyecto. Con `opciones`, el papel y la orientación de impresión de las hojas (`auto` = la habitual de cada hoja). */
  exportar: (proyectoId: number, cronograma: CronogramaIn | null, solo: Formulario | null = null, opciones?: OpcionesPapel): Promise<Blob> =>
    descargaBlob(`/proyectos/${proyectoId}/exportar`, {
      method: 'POST', headers: JSON_HEADERS,
      body: JSON.stringify({
        cronograma, solo, papel: opciones?.papel, diseno: opciones?.diseno, moneda: opciones?.moneda,
        orientacion: opciones && opciones.orientacion !== 'auto' ? opciones.orientacion : null,
      }),
    }),
  /** PDF listo para imprimir del Formulario B-1 (presupuesto) o B-2 (análisis de precios), formato del DBC. */
  bibliotecas: () => pedir<BibliotecaOut[]>('/bibliotecas'),
  importarBiblioteca: (archivo: File, fecha?: string) => {
    const form = new FormData();
    form.append('archivo', archivo);
    if (fecha) form.append('fecha', fecha);
    return pedir<ImportacionBibliotecaOut>('/bibliotecas/importar-excel', { method: 'POST', body: form });
  },
  borrarBiblioteca: (id: number) => pedir<void>(`/bibliotecas/${id}`, { method: 'DELETE' }),
  candidatos: (itemId: number, bibliotecaIds: number[]) => {
    const q = new URLSearchParams();
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    const texto = q.toString();
    return pedir<CandidatoOut[]>(`/proyectos/items/${itemId}/candidatos${texto ? `?${texto}` : ''}`);
  },
  preguntas: (proyectoId: number, bibliotecaIds: number[]) => {
    const q = new URLSearchParams();
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    return pedir<PreguntasOut>(`/proyectos/${proyectoId}/preguntas?${q.toString()}`);
  },
  responderPregunta: (proyectoId: number, cuerpo: {
    id: string; opcion?: string | null; valor?: string | null; /** moneda en la que se escribió `valor` (vacío = bolivianos) */ moneda?: string; valores?: Record<number, string> | null; modo: string; biblioteca_ids: number[] | null;
  }) => pedir<RespuestaOut>(`/proyectos/${proyectoId}/preguntas/responder`, J('POST', cuerpo)),
  omitirPregunta: (proyectoId: number, id: string) => pedir<RespuestaOut>(`/proyectos/${proyectoId}/preguntas/omitir`, J('POST', { id })),
  restaurarPreguntas: (proyectoId: number) => pedir<RespuestaOut>(`/proyectos/${proyectoId}/preguntas/restaurar`, J('POST')),
  completarConEstimaciones: (proyectoId: number, bibliotecaIds: number[]) => {
    const q = new URLSearchParams();
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    return pedir<CompletarOut>(`/proyectos/${proyectoId}/completar-con-estimaciones?${q.toString()}`, J('POST'));
  },
  confirmaciones: () => pedir<ConfirmacionOut[]>('/confirmaciones'),
  borrarConfirmacion: (id: number) => pedir<void>(`/confirmaciones/${id}`, J('DELETE')),
  buscarApus: (itemId: number, texto: string, bibliotecaIds: number[]) => {
    const q = new URLSearchParams({ q: texto });
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    return pedir<ApuBusquedaOut[]>(`/proyectos/items/${itemId}/buscar-apus?${q.toString()}`);
  },
  buscarRecursos: (itemId: number, texto: string, tipo: string, bibliotecaIds: number[]) => {
    const q = new URLSearchParams({ q: texto, tipo });
    bibliotecaIds.forEach((id) => q.append('biblioteca_ids', String(id)));
    return pedir<RecursoBusquedaOut[]>(`/proyectos/items/${itemId}/buscar-recursos?${q.toString()}`);
  },
  agregarDesdeApu: (itemId: number, cuerpo: { apu_id: number; linea_ids: number[] | null }) =>
    pedir<AgregarOut>(`/proyectos/items/${itemId}/agregar-desde-apu`, J('POST', cuerpo)),
  agregarRecursoBiblioteca: (itemId: number, cuerpo: { recurso_id: number; cantidad?: string | null; precio?: string | null }) =>
    pedir<AgregarOut>(`/proyectos/items/${itemId}/agregar-recurso`, J('POST', cuerpo)),
  vincular: (
    itemId: number,
    cuerpo: { apu_id: number | null; modo: ModoRecursos; recordar?: boolean; confianza?: Confianza | null },
  ) =>
    pedir<ProyectoOut>(`/proyectos/items/${itemId}/vincular`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo),
    }),
  vincularAuto: (proyectoId: number, cuerpo: { modo: ModoRecursos; biblioteca_ids: number[] | null; minimo_confianza?: 'alta' | 'media'; estimar?: boolean }) =>
    pedir<VincularAutoOut>(`/proyectos/${proyectoId}/vincular-auto`, {
      method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(cuerpo),
    }),

  // --- Monedas y cotizaciones (todo se guarda en bolivianos; esto solo decide cómo se ve y cómo se escribe) ---
  monedas: () => pedir<MonedaDef[]>('/monedas'),
  cotizaciones: () => pedir<{ cotizaciones: CotizacionMoneda[]; preferencia: PreferenciaMoneda }>('/cotizaciones'),
  actualizarCotizaciones: () => pedir<ActualizacionCotizaciones>('/cotizaciones/actualizar', { method: 'POST' }),
  cambioEfectivo: (moneda: string) => pedir<CambioEfectivo>(`/cotizaciones/efectiva?moneda=${encodeURIComponent(moneda)}`),
  preferenciaMoneda: () => pedir<PreferenciaMoneda>('/configuracion/moneda'),
  guardarPreferenciaMoneda: (c: { moneda: string; secundaria: string | null; ver_ambas: boolean }) => pedir<PreferenciaMoneda>('/configuracion/moneda', J('PUT', c)),
  fijarCambioManual: (moneda: string, valor: string | null) => pedir<PreferenciaMoneda>('/configuracion/moneda/cambio', J('PUT', { moneda, valor })),
  monedaProyecto: (id: number) => pedir<EstadoMonedaProyecto>(`/proyectos/${id}/moneda`),
  fijarMonedaProyecto: (id: number, c: { moneda: string; valor?: string | null; mantener?: 'bs' | 'origen' }) => pedir<EstadoMonedaProyecto>(`/proyectos/${id}/moneda`, J('PUT', c)),

  // --- Modelos BIM (IFC): el navegador lee el archivo y manda solo lo extraído, por lotes ---
  modelosBim: (proyectoId: number) => pedir<ModeloBimOut[]>(`/proyectos/${proyectoId}/bim`),
  abrirImportacionBim: (proyectoId: number, cuerpo: { archivo: string; huella: string; esquema: string; unidad_longitud: string }) =>
    pedir<ModeloBimOut>(`/proyectos/${proyectoId}/bim/importaciones`, J('POST', cuerpo)),
  enviarLoteBim: (proyectoId: number, modeloId: number, elementos: ElementoCrudo[]) =>
    pedir<LoteBimOut>(`/proyectos/${proyectoId}/bim/${modeloId}/lote`, J('POST', { elementos })),
  finalizarImportacionBim: (proyectoId: number, modeloId: number, cantidadesConUnidadPropia: number) =>
    pedir<ModeloBimOut>(`/proyectos/${proyectoId}/bim/${modeloId}/finalizar`, J('POST', { cantidades_con_unidad_propia: cantidadesConUnidadPropia })),
  resumenBim: (proyectoId: number, modeloId: number) => pedir<ResumenBimGrupo[]>(`/proyectos/${proyectoId}/bim/${modeloId}/resumen`),
  elementosBim: (proyectoId: number, modeloId: number, filtros: { clase?: string; nivel?: string; tipo?: string; buscar?: string; limite?: number; desde?: number; global_ids?: string[] } = {}) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(filtros)) {
      if (k === 'global_ids') (v as string[] | undefined)?.forEach((g) => q.append('global_id', g)); // el servidor los recibe repetidos: ?global_id=a&global_id=b
      else if (v !== undefined && v !== '') q.set(k, String(v));
    }
    return pedir<ElementosBimPagina>(`/proyectos/${proyectoId}/bim/${modeloId}/elementos${q.size ? `?${q}` : ''}`);
  },
  comparacionBim: (proyectoId: number) => pedir<ComparacionBimOut>(`/proyectos/${proyectoId}/bim/comparacion`),
  previsualizarVinculoBim: (proyectoId: number, cuerpo: { modelo_id: number; filtro: FiltroBim; conjunto: string | null; nombre: string | null; factor: number; item_id: number | null }) =>
    pedir<PrevisualizacionBim>(`/proyectos/${proyectoId}/bim/vinculos/previsualizar`, J('POST', cuerpo)),
  crearVinculoBim: (proyectoId: number, cuerpo: VinculoBimIn) => pedir<VinculoBimOut>(`/proyectos/${proyectoId}/bim/vinculos`, J('POST', cuerpo)),
  editarVinculoBim: (proyectoId: number, vinculoId: number, cuerpo: VinculoBimIn) => pedir<VinculoBimOut>(`/proyectos/${proyectoId}/bim/vinculos/${vinculoId}`, J('PUT', cuerpo)),
  borrarVinculoBim: (proyectoId: number, vinculoId: number) => pedir<void>(`/proyectos/${proyectoId}/bim/vinculos/${vinculoId}`, { method: 'DELETE' }),
  aplicarCantidadBim: (proyectoId: number, itemId: number) => pedir<{ item_id: number; cantidad: string }>(`/proyectos/${proyectoId}/bim/items/${itemId}/aplicar-cantidad`, { method: 'POST' }),
  opcionesBim: (proyectoId: number, modeloId: number) => pedir<OpcionesBim>(`/proyectos/${proyectoId}/bim/${modeloId}/opciones`),
  coberturaBim: (proyectoId: number, modeloId: number) => pedir<CoberturaBim>(`/proyectos/${proyectoId}/bim/${modeloId}/cobertura`),
  estadosBim: (proyectoId: number, modeloId: number) => pedir<Record<string, string[]>>(`/proyectos/${proyectoId}/bim/${modeloId}/estados`),
  avisoCopiaBim: (proyectoId: number, destino: 'rino' | 'duplicado') => pedir<{ aviso: string | null }>(`/proyectos/${proyectoId}/bim/aviso-copia?destino=${destino}`),
  borrarModeloBim: (proyectoId: number, modeloId: number) => pedir<void>(`/proyectos/${proyectoId}/bim/${modeloId}`, { method: 'DELETE' }),
};

export const mensajeDe = (e: unknown): string => (e instanceof Error ? e.message : 'Ocurrió un error inesperado.');

/** Descarga un archivo generado en el navegador (por ejemplo el Excel exportado). */
export function descargar(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  enlace.click();
  URL.revokeObjectURL(url);
}

export const nombreArchivo = (texto: string, extension: string): string =>
  `${texto.replace(/[^\w-]+/g, '_').replace(/^_+|_+$/g, '') || 'proyecto'}.${extension}`;
