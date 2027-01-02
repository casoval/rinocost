import './plantillas.css';
import { DocumentosLicitacion, SIN_SELECCION, type Seleccion } from './DocumentosLicitacion';
import { IconoC, useCinta, type GrupoCinta, type IconoCinta } from '../cintaContexto';
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode, useLayoutEffect } from 'react';
import { type CambioItem, type CambioLineas, api, mensajeDe } from '../api';
import type { BibliotecaOut, ColumnaOut, ModoRecursos, ProyectoDatos, ProyectoOut, ModeloCostos, RecursoProyectoOut, ValorExtra, VistaColumna } from '../types';
import { fijarVistaProyecto, importe, ladoDe, monedaDeEntrada, restaurarVistaUsuario, simbolo, vistaActual, vistaDeProyecto } from '../moneda';
import { Monto, SegundaMoneda } from './Monto';
import { cambioDe, useMonedas } from '../monedaContexto';
import { MonedaProyecto } from './MonedaProyecto';
import type { SugerenciaCronograma } from '../tiposIa';
import { CeldaPrecio } from './CeldaPrecio';
import { cssInmovil, guardarComodidad, leerComodidad, type Comodidad } from '../inmovilizar';
import { CeldaCalculada } from './CeldaCalculada';
import { CeldaAnalisis, CeldaCosto, CeldaHoras, CeldaObra, CeldaPeso, CeldaTotal, CeldaTotalCosto } from './CeldaTotal';
import { CeldaExtra } from './CeldaExtra';
import { EncabezadoColumna, EncabezadoIntegrada, MenuColumnas, VentanaColumna, type DatosColumna } from './ColumnasPropias';
import { alternarVisible, columnaFiltrable, columnasEnOrden, hayColumnasExtra, moverVisible, mostrarIds, mostrarTodas, moverJunto, pegadas, ponerAncho, repartoDelRotulo, soloVisibles, vistaCompleta, type ColTabla } from '../vistaColumnas';
import { esCalculada, esMonto, visibles } from '../columnas';
import { colorDe } from '../reglas';
import { filtroActivo, ordenar, pasa, type Filtros, type Orden } from '../vista';
import { VentanaVistas } from './VistasGuardadas';
import { VentanaConjuntos } from './ConjuntosColumnas';
import { ModeloProyecto } from './ModeloProyecto';
import { AjustePresupuesto } from './AjustePresupuesto';
import { ReajusteDS5775 } from './ReajusteDS5775';
import { ConflictosRupe } from './ConflictosRupe';
import { Cronograma, type SugerenciaParaProbar } from './Cronograma';
import { ModeloBim } from './ModeloBim';
import { DetalleItem } from './DetalleItem';
import { HojaB2Modal } from './HojaB2Modal';
import './hojab2.css';
import './tabla-clara.css';
import { DescargasFormularios } from './DescargasFormularios';
import { MenuMas } from './MenuMas';
import { HacerConIa } from './ia/HacerConIa';
import { Preguntas } from './Preguntas';
import { DatosProyecto } from './DatosProyecto';
import { FormItem, type DatosItem } from './FormItem';
import { TraerDeBiblioteca } from './TraerDeBiblioteca';
import './nuevo.css';
import { CeldaEditable } from './CeldaEditable';
import { MAS_FILAS, useTandas } from './useTandas';
import { ConfigNumeracion } from './ConfigNumeracion';
import { LlevarABiblioteca } from './LlevarABiblioteca';
import { ChipSemaforo, ResumenConfianza } from './Semaforo';
import { BarraInferior, type ModuloBarra } from './BarraInferior';
import { useVistaModulos } from '../vistaModulos';
import { useBarraInferior } from '../barraInferior';
import { confirmar } from '../avisos';

const TITULO_GRUPO = { material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo' } as const;
/** El número de una celda propia (llega como texto); un error o un Sí/No no tienen monto. */
const textoDe = (v: unknown): string | null => (typeof v === 'string' ? v : null);
const formatoNum = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });

type Pestana = 'presupuesto' | 'apu' | 'precios' | 'calculo' | 'cronograma' | 'bim' | 'avisos';
const ROTULO = { error: 'Error', advertencia: 'Advertencia', info: 'Información' } as const;
const ORIGEN_ALERTA = { b1: '', especificaciones: ' (especificaciones)', apu: ' (APU)' } as const;
type Forma = 'automatico' | 'semi' | 'manual';
const FORMAS: { valor: Forma; titulo: string; ayuda: string }[] = [
  { valor: 'automatico', titulo: 'Automático', ayuda: 'Pone precio a todo. Lo que no encuentra lo estima y lo marca con color.' },
  { valor: 'semi', titulo: 'Semi', ayuda: 'Vincula lo seguro y te pregunta lo dudoso, de mayor a menor impacto. Aprende de tus respuestas.' },
  { valor: 'manual', titulo: 'Manual', ayuda: 'Tú armas cada ítem desde tus bibliotecas con el buscador.' },
];

const MODOS: { valor: ModoRecursos; titulo: string; ayuda: string }[] = [
  { valor: 'pliego', titulo: 'Solo el pliego', ayuda: 'Cada ítem lleva únicamente los materiales, mano de obra y equipo de las especificaciones. De tus bibliotecas solo toma unidad, precio y cantidad.' },
  { valor: 'hibrido', titulo: 'Pliego + biblioteca', ayuda: 'Lo del pliego, más lo que traiga el ítem más parecido y completo de tus bibliotecas.' },
  { valor: 'biblioteca', titulo: 'Solo biblioteca', ayuda: 'Copia los recursos del ítem igual o parecido de tus bibliotecas. Si no hay ninguno, el ítem queda sin vincular y te aviso.' },
];

interface Props {
  proyecto: ProyectoOut;
  bibliotecas: BibliotecaOut[];
  modelos: ModeloCostos[];
  onModelosCambiaron: () => void;
  onActualizar: (p: ProyectoOut) => void;
  onCambioItem: (c: CambioItem | CambioLineas | ProyectoOut) => void;
  onBorrar: () => void;
  onDuplicar: () => void;
  onGuardarPlantilla: () => void;
  onVolverPlantillas: () => void;
}

/** Texto al pasar el mouse sobre el precio de un recurso: de dónde sale, o en qué ítems difiere. */
function origenPrecioRecurso(r: RecursoProyectoOut): string {
  if (r.estado === 'sin_precio') return 'Sin precio: escríbelo aquí y se aplica a todos los ítems que usan este recurso.';
  if (r.estado === 'varios') {
    const lineas = r.usado_en.map((u) => `Ítem ${u.item_numero}: ${u.precio == null ? 'sin precio' : importe(u.precio)}`);
    return `Precios distintos o incompletos entre ítems (usa «Unificar precios…» o escribe uno aquí).\n${lineas.join('\n')}`;
  }
  const u = r.usado_en[0];
  return `Un solo precio en ${r.usos} ${r.usos === 1 ? 'ítem' : 'ítems'}.${u?.origen_precio ? ` ${u.origen_precio}` : ''}`;
}

const MAX_DETALLES = 50;

export function ProyectoVista({ proyecto, bibliotecas, modelos, onModelosCambiaron, onActualizar, onCambioItem, onBorrar, onDuplicar, onGuardarPlantilla, onVolverPlantillas }: Props) {
  const [pestana, setPestana] = useState<Pestana>('presupuesto');
  const [sugerenciaCrono, setSugerenciaCrono] = useState<SugerenciaParaProbar | null>(null);  // una sugerencia de la IA para cargar en el cronograma
  const [cronogramaVisto, setCronogramaVisto] = useState(false);  // true desde que se abre la pestaña por primera vez
  useEffect(() => { if (pestana === 'cronograma') setCronogramaVisto(true); }, [pestana]);
  // En el teléfono la fila de pestañas se desliza de lado: la elegida se trae a la vista
  useEffect(() => { document.querySelector('.pestanas-proyecto .pestana.activa')?.scrollIntoView?.({ inline: 'center', block: 'nearest' }); }, [pestana]);
  const probarSugerencia = (s: SugerenciaCronograma) => { setSugerenciaCrono((previa) => ({ n: (previa?.n ?? 0) + 1, s })); setCronogramaVisto(true); setPestana('cronograma'); };
  const [busqueda, setBusqueda] = useState('');
  const { cerrados, setCerrados, limiteDe, mostrarMas } = useTandas(proyecto);  // proyectos grandes: módulos cerrados y filas por tandas
  const [abiertos, setAbiertos] = useState<Set<number>>(new Set());
  const [hojaItem, setHojaItem] = useState<number | null>(null);
  // Lo que va sobre la tabla (moneda, avance, avisos) se pliega para dar el espacio a los ítems; se recuerda en este navegador.
  const [verResumen, setVerResumen] = useState(() => { try { return localStorage.getItem('rinocost.resumen') === 'si'; } catch { return false; } });
  const alternarResumen = () => setVerResumen((v) => { try { localStorage.setItem('rinocost.resumen', v ? 'no' : 'si'); } catch { /* sin almacenamiento */ } return !v; });
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [modo, setModo] = useState<ModoRecursos>(proyecto.modo_recursos);
  const [recursosAbiertos, setRecursosAbiertos] = useState<Set<string>>(new Set()); // recursos de «Precios» con su lista de ítems desplegada
  const alternarRecurso = (clave: string) => setRecursosAbiertos((prev) => {
    const sig = new Set(prev);
    if (!sig.delete(clave)) sig.add(clave);
    return sig;
  });
  const [bibliotecaSel, setBibliotecaSel] = useState<number | 'todas'>('todas');
  const [confianzaMin, setConfianzaMin] = useState<'alta' | 'media'>('alta');
  const [forma, setForma] = useState<Forma>('automatico'); // cómo se arma el presupuesto
  const estimar = forma === 'automatico'; // solo el automático estima; el semi pregunta y el manual lo haces tú
  const [documentos, setDocumentos] = useState<Seleccion>(SIN_SELECCION);
  const [cargas, setCargas] = useState(0);
  const [editandoDatos, setEditandoDatos] = useState(false);
  // Moneda: el proyecto se ve en la suya, con el cambio que quedó congelado. `referencia` = otra moneda solo para mirar (no se guarda nada).
  const { defs, pref, cotizaciones, vistaUsuario } = useMonedas();
  const [referencia, setReferencia] = useState<string | null>(null);
  const vistaProyecto = useMemo(() => {
    if (referencia) {
      const lado = ladoDe(defs.find((d) => d.codigo === referencia), cambioDe(referencia, pref, cotizaciones));
      if (lado) return { principal: lado, secundaria: null };
    }
    return vistaDeProyecto(proyecto.moneda ?? 'BOB', proyecto.tc_valor ?? null, defs, vistaUsuario);
  }, [referencia, defs, pref, cotizaciones, vistaUsuario, proyecto.moneda, proyecto.tc_valor]);
  fijarVistaProyecto(vistaProyecto); // sin avisar: este componente ya vuelve a dibujar a sus hijos
  useEffect(() => () => restaurarVistaUsuario(), []);
  useEffect(() => setReferencia(null), [proyecto.id]);
  const [reajustando, setReajustando] = useState(false);
  const [ajustando, setAjustando] = useState(false); // ventana «Ajustar presupuesto»
  const [formModulo, setFormModulo] = useState<'nuevo' | number | null>(null); // 'nuevo' = módulo nuevo; número = renombrar ese módulo
  const [nombreModulo, setNombreModulo] = useState('');
  const [formItem, setFormItem] = useState<{ moduloId: number } | { itemId: number } | null>(null);
  const [numerando, setNumerando] = useState(false);
  const sinModulos = proyecto.numeracion.ocultar_modulos && proyecto.modulos.length === 1;
  const [llevando, setLlevando] = useState(false);
  const [traerModulo, setTraerModulo] = useState<number | null>(null); // módulo al que se traen ítems de las bibliotecas
  const [vistaMod, setVistaMod] = useVistaModulos(); // módulos en lista o en pestañas (barra inferior)
  const [barraInf, setBarraInf] = useBarraInferior(); // se puede ocultar desde «Apariencia y menú»
  const [moduloActivo, setModuloActivo] = useState<number | null>(proyecto.modulos[0]?.id ?? null);

  const [ventanaColumna, setVentanaColumna] = useState<ColumnaOut | 'nueva' | null>(null); // crear o editar una columna propia
  const [insercion, setInsercion] = useState<{ junto_a: string; lado: 'izquierda' | 'derecha' } | null>(null); // dónde va la columna nueva

  const [verConjuntos, setVerConjuntos] = useState(false);
  const [verVistas, setVerVistas] = useState(false);
  // Filtros y orden por columnas propias: son de la vista, no se guardan.
  const [vista, setVista] = useState<{ proyecto: number; orden: Orden | null; filtros: Filtros }>({ proyecto: proyecto.id, orden: null, filtros: {} });
  const { orden: ordenVista, filtros } = vista.proyecto === proyecto.id ? vista : { orden: null, filtros: {} as Filtros };
  const ponerOrden = (o: Orden | null) => setVista({ proyecto: proyecto.id, orden: o, filtros });
  const ponerFiltros = (f: Filtros) => setVista({ proyecto: proyecto.id, orden: ordenVista, filtros: f });
  // Se calcula al cambiar el criterio (o al entrar y salir ítems), no al editar un valor: como en Excel, la fila no salta mientras escribes.
  const todas = columnasEnOrden(proyecto.vista_columnas, proyecto.columnas ?? []); // todas las columnas, en el orden de la vista del proyecto
  const vis = soloVisibles(todas);
  // Se filtra y ordena por cualquier columna que se vea: las propias y las integradas (estas como «columnas virtuales», ver vistaColumnas.ts).
  // Una columna que se oculta deja de filtrar y de ordenar: lo que no se ve no puede esconder filas sin que se note.
  const camposVista = vis.map((c) => (c.propia ? c.col : columnaFiltrable(c.def)));
  const columnasFiltradas = camposVista.filter((c) => filtroActivo(filtros[c.clave]));
  const columnaOrden = camposVista.find((c) => c.clave === ordenVista?.clave);
  const firmaVista = JSON.stringify([proyecto.id, columnaOrden ? ordenVista : null, columnasFiltradas.map((c) => [c.clave, filtros[c.clave]]),
    proyecto.modulos.map((m) => [m.id, m.items.map((i) => i.id)])]);
  const { ocultos, rango } = useMemo(() => {
    const ocultos = new Set<number>();
    const rango = new Map<number, number>();
    for (const m of proyecto.modulos) {
      for (const it of m.items) if (!columnasFiltradas.every((c) => pasa(it, c, filtros[c.clave]))) ocultos.add(it.id);
      if (columnaOrden && ordenVista) ordenar(m.items, columnaOrden, ordenVista.dir).forEach((it, i) => rango.set(it.id, i));
    }
    return { ocultos, rango };
  }, [firmaVista, vistaActual().principal.tc]); // a propósito solo la firma
  const enOrden = <T extends { id: number }>(items: T[]) => (rango.size ? [...items].sort((a, b) => (rango.get(a.id) ?? 0) - (rango.get(b.id) ?? 0)) : items);
  const vistaActiva = columnasFiltradas.length > 0 || rango.size > 0;

  const bibliotecaIds = bibliotecaSel === 'todas' ? bibliotecas.map((b) => b.id) : [bibliotecaSel];

  // Las alertas de nivel "información" no marcan la fila; las demás sí.
  const avisosPorItem = useMemo(() => {
    const m = new Map<number, { texto: string; error: boolean }[]>();
    for (const a of proyecto.alertas) {
      if (a.item_numero == null || a.nivel === 'info') continue;
      m.set(a.item_numero, [...(m.get(a.item_numero) ?? []), { texto: a.mensaje, error: a.nivel === 'error' }]);
    }
    return m;
  }, [proyecto.alertas]);

  async function ejecutar(accion: () => Promise<void>) {
    try {
      setError('');
      setInfo('');
      setOcupado(true);
      await accion();
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  async function fijarPrecio(itemId: number, valor: string | null) {
    try {
      setError('');
      onCambioItem(await api.cambiarPrecioItem(itemId, valor, monedaDeEntrada()));
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  async function fijarPrecioRecurso(clave: string, valor: string | null) {
    try {
      setError('');
      onActualizar(await api.fijarPrecioRecurso(proyecto.id, clave, valor, monedaDeEntrada()));
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  async function restablecerPrecioRecurso(clave: string) {
    try {
      setError('');
      onActualizar(await api.restablecerPrecioRecurso(proyecto.id, clave));
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  const unificarRecursos = () =>
    ejecutar(async () => {
      const antes = proyecto.recursos.filter((r) => r.estado === 'varios').length;
      const nuevo = await api.unificarRecursos(proyecto.id);
      onActualizar(nuevo);
      const despues = nuevo.recursos.filter((r) => r.estado === 'varios').length;
      setInfo(
        antes === 0
          ? 'Ningún recurso tenía precios distintos; se revisó que cada uno use la línea de biblioteca de nombre más completo.'
          : `Recursos con precios distintos: antes ${antes}, ahora ${despues}. El detalle de cada cambio está en los avisos del proyecto.`,
      );
    });

  const guardarDatos = (cambios: ProyectoDatos) =>
    ejecutar(async () => {
      onActualizar(await api.editarDatos(proyecto.id, cambios));
      setEditandoDatos(false);
    });

  function abrirFormModulo(que: 'nuevo' | number, nombreInicial = '') {
    setFormItem(null);
    setNombreModulo(nombreInicial);
    setFormModulo(que);
  }

  const guardarModulo = () =>
    ejecutar(async () => {
      const nuevo = typeof formModulo === 'number'
        ? await api.editarModulo(formModulo, { nombre: nombreModulo })
        : await api.crearModulo(proyecto.id, nombreModulo);
      onActualizar(nuevo);
      if (formModulo === 'nuevo' && nuevo.modulos.length > 0) setModuloActivo(nuevo.modulos[nuevo.modulos.length - 1].id); // el módulo nuevo queda a la vista
      setFormModulo(null);
      setNombreModulo('');
    });

  const liberarEstructura = async () => {
    if (!(await confirmar({
      titulo: 'Editar la estructura del pliego', peligro: true, aceptar: 'Entiendo, permitir',
      mensaje: 'Estos ítems vienen del documento de la convocatoria. Si cambias su orden, numeración o módulos, o quitas ítems, tu propuesta puede no coincidir con el pliego y ser descalificada. Se guarda la configuración actual para que puedas volver.',
    }))) return;
    await ejecutar(async () => onActualizar(await api.estructura(proyecto.id, 'liberar')));
  };
  const restaurarEstructura = async () => {
    if (!(await confirmar({
      titulo: 'Volver a la configuración inicial', peligro: true, aceptar: 'Volver',
      mensaje: 'Se reponen módulos, orden, numeración, descripciones, unidades, cantidades y lo que quitaste. Los ítems y módulos que agregaste después se eliminan. Los precios de los ítems que siguen no cambian.',
    }))) return;
    await ejecutar(async () => onActualizar(await api.estructura(proyecto.id, 'restaurar')));
  };

  const borrarModulo = async (id: number, nombre: string, n: number) => {
    if (!(await confirmar({ titulo: 'Eliminar el módulo', mensaje: `¿Eliminar el módulo “${nombre}”${n ? ` con sus ${n} ítems` : ''}? ${proyecto.estructura_libre ? 'Puedes recuperarlo con «Volver a la configuración inicial».' : 'No se puede deshacer.'}`, peligro: true, aceptar: 'Eliminar' }))) return;
    await ejecutar(async () => onActualizar(await api.borrarModulo(id)));
  };

  const guardarItem = (d: DatosItem) =>
    ejecutar(async () => {
      if (formItem && 'itemId' in formItem) onActualizar(await api.editarItem(formItem.itemId, d));
      else if (formItem) onActualizar(await api.crearItem(formItem.moduloId, d));
      setFormItem(null);
    });

  const mover = (hacer: () => Promise<ProyectoOut>) => ejecutar(async () => onActualizar(await hacer()));

  type Item = ProyectoOut['modulos'][number]['items'][number];
  const [borrador, setBorrador] = useState<{ id: number; descripcion: string; unidad: string; cantidad: string; codigo: string } | null>(null);
  const [borradorMod, setBorradorMod] = useState<{ id: number; nombre: string } | null>(null);
  const editarEnLinea = (it: Item) => {
    setFormItem(null);
    setBorrador({ id: it.id, descripcion: it.descripcion, unidad: it.unidad, cantidad: it.cantidad_texto, codigo: it.codigo ?? '' });
  };
  const aceptarItem = (it: Item) => {
    if (!borrador) return;
    const cambios: { descripcion?: string; unidad?: string; cantidad?: string } = {};
    if (borrador.descripcion.trim() !== it.descripcion) cambios.descripcion = borrador.descripcion.trim();
    if (borrador.unidad.trim() !== it.unidad) cambios.unidad = borrador.unidad.trim();
    if (borrador.cantidad.trim() !== it.cantidad_texto) cambios.cantidad = borrador.cantidad.trim();
    const codigo = borrador.codigo.trim();
    const hayCodigo = codigo !== (it.codigo ?? '');
    setBorrador(null);
    if (!hayCodigo && Object.keys(cambios).length === 0) return;
    if (!hayCodigo) {  // el caso normal: cantidad o texto de un solo ítem
      void ejecutar(async () => onCambioItem(await api.cambiarItem(it.id, cambios, it.bloqueado)));
      return;
    }
    void mover(async () => {
      let salida = proyecto;
      if (Object.keys(cambios).length) salida = await (it.bloqueado ? api.corregirItem(it.id, cambios) : api.editarItem(it.id, cambios));
      if (hayCodigo) salida = await api.codigoItem(it.id, codigo);
      return salida;
    });
  };
  const aceptarModulo = () => {
    const b = borradorMod;
    setBorradorMod(null);
    if (b && b.nombre.trim()) void mover(() => api.editarModulo(b.id, { nombre: b.nombre.trim() }));
  };
  const campoItem = (it: Item, campo: 'descripcion' | 'unidad' | 'cantidad', largo?: boolean) => (
    <CeldaEditable largo={largo} onPegar={campo === 'cantidad' ? (m) => pegarEnColumna(it.id, 'cantidad', m) : undefined} etiqueta={{ descripcion: 'Descripción', unidad: 'Unidad', cantidad: 'Cantidad' }[campo]}
      valor={campo === 'cantidad' ? it.cantidad_texto : it[campo]}
      nuevo={borrador?.id === it.id ? borrador[campo] : undefined}
      onCambiar={(v) => setBorrador((b) => b && { ...b, [campo]: v })} onAceptar={() => aceptarItem(it)} onCancelar={() => setBorrador(null)}
      original={it.original && (campo === 'cantidad' ? it.original.cantidad_texto : it.original[campo])}
      onRestaurar={() => void mover(() => api.restaurarItem(it.id, campo))} />
  );

  const borrarItem = async (id: number, numero: number) => {
    if (!(await confirmar({ titulo: 'Quitar el ítem', mensaje: `¿Quitar el ítem ${numero} del proyecto? Se pierde su análisis de precios.`, peligro: true, aceptar: 'Quitar' }))) return;
    await ejecutar(async () => onActualizar(await api.borrarItem(id)));
  };

  const subirDocumentos = () =>
    ejecutar(async () => {
      const { archivos } = documentos;
      // Un solo PDF sobre un proyecto sin especificaciones: el lector de siempre, por número de ítem.
      const unSoloPdf = total > 0 && !documentos.conDbc && !proyecto.items_con_especificacion && archivos.length === 1 && /\.pdf$/i.test(archivos[0].name);
      onActualizar(unSoloPdf ? await api.importarEspecificaciones(proyecto.id, archivos[0]) : await api.cargarLicitacion(proyecto.id, archivos));
      setDocumentos(SIN_SELECCION);
      setCargas((n) => n + 1);
    });

  const vincularAuto = () =>
    ejecutar(async () => {
      const r = await api.vincularAuto(proyecto.id, {
        modo, biblioteca_ids: bibliotecaIds.length ? bibliotecaIds : null, minimo_confianza: confianzaMin, estimar,
      });
      onActualizar(r.proyecto);
      setInfo(
        `Vinculados con tu biblioteca${estimar ? '' : ` (${confianzaMin === 'alta' ? 'solo confianza alta' : 'confianza alta y media'})`}: ${r.vinculados}` +
          (r.solo_pliego ? ` · solo con el pliego: ${r.solo_pliego}` : '') +
          (estimar ? ` · ítems que siguen sin precio: ${r.sin_precio}${r.sin_candidato + r.por_revisar > 0 ? ` · sin vincular, con aviso: ${r.sin_candidato + r.por_revisar}` : ''}` : ` · por revisar: ${r.por_revisar} · sin candidato: ${r.sin_candidato}`) +
          (r.omitidos ? ` · ya tenían APU con datos (no se tocaron): ${r.omitidos}` : '') +
          (forma === 'semi' ? ' · lo dudoso está en las preguntas de abajo' : '') +
          (r.fallidos ? ` · con error: ${r.fallidos} (${r.errores.slice(0, 2).join(' | ')})` : '') + '.',
      );
    });

  function alternar(conjunto: Set<number>, poner: (s: Set<number>) => void, id: number) {
    const nuevo = new Set(conjunto);
    if (!nuevo.delete(id)) nuevo.add(id);
    poner(nuevo);
  }

  const q = busqueda.trim().toLowerCase();
  const total = proyecto.total_items;
  const sinPrecioRec = proyecto.recursos.filter((r) => r.estado !== 'completo').length;
  const avisos = proyecto.alertas.filter((a) => a.nivel !== 'info');
  const hayError = avisos.some((a) => a.nivel === 'error');

  const esPlantilla = !!proyecto.es_plantilla;

  // ---- Módulos: lista o pestañas, y contraer / expandir todo ----
  const coincide = (it: { id: number; numero: number; descripcion: string }) => !ocultos.has(it.id) && (!q || String(it.numero) === q || it.descripcion.toLowerCase().includes(q));
  const enPestanas = vistaMod === 'pestanas' && barraInf; // las pestañas viven en la barra: sin ella, los módulos se ven en lista
  const idActivo = proyecto.modulos.some((m) => m.id === moduloActivo) ? moduloActivo : (proyecto.modulos[0]?.id ?? null); // si el módulo activo se borró, vale el primero
  const modulosVisibles = enPestanas ? proyecto.modulos.filter((m) => m.id === idActivo) : proyecto.modulos;
  // ---- Columnas propias (auxiliares: no entran en ningún precio ni total) ----
  const columnas = proyecto.columnas ?? [];
  const cols = visibles(columnas);
  // Vista de columnas (de este proyecto): TODAS las de la tabla en un solo orden: las del presupuesto, las de costos y las propias.
  const listaVista = vistaCompleta(proyecto.vista_columnas, columnas);
  const nCols = vis.length; // columnas que se ven: sirve para las filas que ocupan todo el ancho
  const conExtras = hayColumnasExtra(vis); // más ancha que la pantalla: se desplaza de lado y N° y Descripción se inmovilizan
  const { izquierda: izqPega, ultima: ultimaPega } = pegadas(vis);
  const reparto = repartoDelRotulo(vis); // cómo se reparten las celdas de la fila del módulo y del pie (el rótulo llega hasta la primera columna con total)
  const totalesCostos = proyecto.totales_costos ?? {};
  const totalDeModulo = (c: ColTabla, m: ProyectoOut['modulos'][number]) => c.propia
    ? <CeldaTotal key={c.id} c={c.col} valor={m.totales_extras?.[c.col.clave]} clase="total-extra" ayuda={c.col.config.total === 'promedio' ? 'Promedio del módulo' : c.col.config.total === 'suma' ? 'Suma del módulo' : undefined} />
    : c.id === 'inc_proyecto' ? <CeldaPeso key={c.id} titulo={c.def.titulo} valor={m.incidencia} />
    : c.id === 'parcial_horas_hombre' ? <CeldaHoras key={c.id} titulo={c.def.titulo} valor={m.horas_hombre} />
    : <CeldaTotalCosto key={c.id} c={c} valores={m.totales_costos} ayuda="Suma del módulo, solo con los ítems que tienen un APU completo" />;
  const totalDelProyecto = (c: ColTabla) => c.propia
    ? <CeldaTotal key={c.id} c={c.col} valor={totalesExtras[c.col.clave]} clase="num" />
    : c.id === 'inc_proyecto' ? <CeldaPeso key={c.id} titulo={c.def.titulo} valor={proyecto.modulos.some((m) => m.incidencia != null) ? '100' : null} pie />
    : c.id === 'parcial_horas_hombre' ? <CeldaHoras key={c.id} titulo={c.def.titulo} valor={proyecto.horas_hombre} pie />
    : <CeldaTotalCosto key={c.id} c={c} valores={totalesCostos} ayuda="Suma de todo el proyecto, solo con los ítems que tienen un APU completo" pie />;
  const pegaDe = (id: string, base = '') => [base, id === 'n' ? 'col-n' : '', id === 'descripcion' ? 'col-desc' : '', izqPega.has(id) ? 'pega' : '', ultimaPega === id ? 'pega-fin' : ''].filter(Boolean).join(' ') || undefined;
  const estiloPega = (id: string) => (izqPega.has(id) ? { left: izqPega.get(id) } : undefined);
  const totalesExtras = proyecto.totales_extras ?? {};
  /** Ítems en el orden en que se ven en pantalla (módulo de la pestaña, módulos abiertos, búsqueda y filas ya mostradas): el pegado se reparte por ellos. */
  const filasVisibles = modulosVisibles.flatMap((m) =>
    !enPestanas && !q && cerrados.has(m.id) ? [] : enOrden(m.items.filter(coincide)).slice(0, limiteDe(m.id)).map((it) => it.id));

  async function guardarColumna(d: DatosColumna) {
    // Si la API rechaza algo, el error sube a la ventana (que sigue abierta) y se muestra allí.
    const nuevo = ventanaColumna === 'nueva' || ventanaColumna === null
      ? await api.crearColumna(proyecto.id, { ...d, ...insercion })
      : await api.editarColumna(ventanaColumna.id, d);
    onActualizar(nuevo);
    setVentanaColumna(null);
  }
  // Orden y visibilidad de TODAS las columnas: una sola llamada, respuesta corta (no se rearma el proyecto). `[]` = la vista de siempre.
  const guardarVista = (lista: VistaColumna[]) => ejecutar(async () => {
    const r = await api.guardarVista(proyecto.id, lista);
    const ahora = proyectoActual.current; // el de ahora, no el del clic: un precio editado mientras tanto ya está en `ahora`
    if (ahora.id === proyecto.id) onActualizar({ ...ahora, vista_columnas: r.vista_columnas, columnas: r.columnas });
  });
  const alternarColumna = (id: string, visible: boolean) => guardarVista(alternarVisible(listaVista, id, visible));
  const ajustesDe = (id: string) => ({
    id, ocupado,
    onAncho: (px: number | null) => guardarVista(ponerAncho(listaVista, id, px)),
    onSoltar: (origen: string, antes: boolean) => {
      const nueva = moverJunto(listaVista, origen, id, antes);
      if (nueva !== listaVista) void guardarVista(nueva);
    },
  });
  const insertarColumna = (junto_a: string, lado: 'izquierda' | 'derecha') => { setInsercion({ junto_a, lado }); setVentanaColumna('nueva'); };
  const duplicarColumna = (c: ColumnaOut) => ejecutar(async () => onActualizar(await api.duplicarColumna(c.id)));
  const moverColumna = (id: string, direccion: 'izquierda' | 'derecha') => guardarVista(moverVisible(listaVista, id, direccion));
  const borrarColumna = (c: ColumnaOut) =>
    window.confirm(`¿Borrar la columna “${c.titulo}”${c.en_uso ? ` y sus ${c.en_uso} ${c.en_uso === 1 ? 'valor' : 'valores'}` : ''}? No se puede deshacer.`)
      ? ejecutar(async () => onActualizar(await api.borrarColumna(c.id)))
      : undefined;

  // Cada respuesta de la API trae el proyecto completo: si dos ediciones viajan a la vez y la más vieja responde al final, la pantalla
  // mostraría un estado desactualizado (aunque el servidor guardó todo). Por eso las ediciones de columnas propias van una detrás de otra.
  const cola = useRef<Promise<unknown>>(Promise.resolve());
  const proyectoActual = useRef(proyecto); // siempre el último: una respuesta que llega tarde no debe pisar lo que se editó mientras tanto
  proyectoActual.current = proyecto;
  function enCola<T>(tarea: () => Promise<T>): Promise<T> {
    const r = cola.current.then(tarea, tarea);
    cola.current = r.catch(() => undefined);
    return r;
  }

  async function fijarExtra(itemId: number, clave: string, valor: ValorExtra) {
    try {
      setError('');
      onActualizar(await enCola(() => api.fijarExtra(itemId, clave, valor, monedaDeEntrada())));
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  /** Pegado desde Excel: la matriz se reparte hacia abajo y a la derecha desde la celda donde se pegó, por las filas y columnas que se ven. */
  function pegarDesde(itemId: number, clave: string, matriz: string[][]) {
    if (referencia) { setError('Estás viendo otra moneda solo como referencia: vuelve a la del proyecto para pegar.'); return; }
    const fila0 = filasVisibles.indexOf(itemId);
    const col0 = cols.findIndex((c) => c.clave === clave);
    if (fila0 < 0 || col0 < 0) return;
    const celdas: { item_id: number; clave: string; valor: string }[] = [];
    let fuera = 0;
    matriz.forEach((fila, di) => fila.forEach((valor, dj) => {
      const id = filasVisibles[fila0 + di];
      const col = cols[col0 + dj];
      if (id === undefined || col === undefined) fuera++;
      else celdas.push({ item_id: id, clave: col.clave, valor });
    }));
    if (celdas.length === 0) { setError('Lo pegado queda fuera de la tabla: no hay filas ni columnas propias donde ponerlo.'); return; }
    void ejecutar(async () => {
      onActualizar(await enCola(() => api.pegarExtras(proyecto.id, celdas, monedaDeEntrada())));
      setInfo(`Se pegaron ${celdas.length} ${celdas.length === 1 ? 'celda' : 'celdas'}.${fuera ? ` ${fuera} quedaron fuera de la tabla (no hay más filas o columnas) y no se pegaron.` : ''}`);
    });
  }

  /** Pegado de una columna de Excel sobre Cantidad o Precio: hacia abajo, por las filas que se ven. */
  function pegarEnColumna(itemId: number, campo: 'cantidad' | 'precio', matriz: string[][]) {
    if (referencia) { setError('Estás viendo otra moneda solo como referencia: vuelve a la del proyecto para pegar.'); return; }
    const fila0 = filasVisibles.indexOf(itemId);
    if (fila0 < 0 || matriz.length === 0) return;
    const celdas = matriz.flatMap((fila, di) => (filasVisibles[fila0 + di] === undefined ? [] : [{ item_id: filasVisibles[fila0 + di], valor: (fila[0] ?? '').trim() }]));
    const fuera = matriz.length - celdas.length;
    const ancha = matriz.some((f) => f.length > 1);
    void ejecutar(async () => {
      onActualizar(await enCola(() => api.pegarEnItems(proyecto.id, campo, celdas, monedaDeEntrada())));
      setBorrador(null);
      setInfo(`Se pegaron ${celdas.length} ${celdas.length === 1 ? 'celda' : 'celdas'} de ${campo}.${fuera ? ` ${fuera} quedaron fuera de la tabla.` : ''}${ancha ? ' Solo se usó la primera columna de lo copiado.' : ''}`);
    });
  }

  // Comodidad de la tabla (de quien mira, en este navegador): columnas inmovilizadas y alto de las filas
  const [comodidad, setComodidad] = useState(() => leerComodidad(proyecto.id));
  useEffect(() => setComodidad(leerComodidad(proyecto.id)), [proyecto.id]);
  const cambiarComodidad = (c: Comodidad) => { setComodidad(c); guardarComodidad(proyecto.id, c); };
  const tabla = useRef<HTMLTableElement>(null);
  const [estiloInmovil, setEstiloInmovil] = useState('');
  useLayoutEffect(() => { // sin dependencias: los anchos cambian con casi cualquier cambio; si el CSS queda igual no se vuelve a pintar
    const medir = () => {
      const t = tabla.current;
      const celdas = Array.from(t?.querySelectorAll<HTMLTableCellElement>(':scope > thead > tr > th') ?? []);
      const k = celdas.findIndex((th) => th.dataset.columna === comodidad.hasta);
      setEstiloInmovil(k < 0 ? '' : cssInmovil(celdas.slice(0, k + 1).map((th) => th.offsetWidth), t?.parentElement?.clientWidth ?? 0));
    };
    medir();
    window.addEventListener('resize', medir);
    return () => window.removeEventListener('resize', medir);
  });

  const modulosBarra: ModuloBarra[] = proyecto.modulos.map((m) => ({
    id: m.id, codigo: m.codigo, nombre: m.nombre, total: m.total, items: m.items.length, conPrecio: m.items_con_precio,
    coincidencias: q ? m.items.filter(coincide).length : null,
  }));
  // Al buscar con pestañas, si el módulo elegido no tiene coincidencias se pasa al primero que sí las tenga
  useEffect(() => {
    if (!q || !enPestanas) return;
    const actualM = modulosBarra.find((m) => m.id === idActivo);
    if (actualM && (actualM.coincidencias ?? 0) > 0) return;
    const otro = modulosBarra.find((m) => (m.coincidencias ?? 0) > 0);
    if (otro) setModuloActivo(otro.id);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  function irAModulo(id: number) {
    setPestana('presupuesto');
    setModuloActivo(id);
    if (vistaMod === 'lista') {
      setCerrados((c) => { const n = new Set(c); n.delete(id); return n; });
      window.setTimeout(() => document.getElementById(`modulo-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
    }
  }
  const enPrecios = pestana === 'precios';
  const puedePlegar = pestana === 'presupuesto' || enPrecios;
  /** Cierra los detalles abiertos y, en lista, también los módulos; en «Precios», la lista de ítems de cada recurso. */
  function contraerTodo() {
    if (enPrecios) { setRecursosAbiertos(new Set()); return; }
    setAbiertos(new Set());
    setFormItem(null);
    if (!enPestanas) setCerrados(new Set(proyecto.modulos.map((m) => m.id)));
  }
  /** Abre todos los módulos (en «Precios», todos los recursos). Los detalles de cada ítem se abren a mano: cargan datos. */
  function expandirTodo() {
    if (enPrecios) { setRecursosAbiertos(new Set(proyecto.recursos.map((r) => r.clave))); return; }
    setCerrados(new Set());
  }
  /** Abre el APU de los ítems a la vista. Con un tope: cada detalle carga datos y cientos a la vez traban el navegador. */
  function expandirDetalles() {
    const enPantalla = proyecto.modulos
      .filter((m) => !enPestanas || m.id === idActivo)
      .flatMap((m) => enOrden(m.items.filter(coincide)).slice(0, limiteDe(m.id)).map((it) => ({ m: m.id, id: it.id })));
    const elegidos = enPantalla.slice(0, MAX_DETALLES);
    setCerrados((c) => { const n = new Set(c); elegidos.forEach((e) => n.delete(e.m)); return n; });
    setAbiertos(new Set(elegidos.map((e) => e.id)));
  }
  const puedeExpandir = enPrecios || (pestana === 'presupuesto' && !enPestanas);
  const ayudaExpandir = enPrecios ? 'Expandir todo: muestra los ítems de cada recurso'
    : enPestanas ? 'Con pestañas cada módulo ya se ve completo' : 'Expandir todo: abre todos los módulos';
  const pasosProyecto: { titulo: string; detalle: string; hecho: boolean; ir: () => void }[] = [
    proyecto.archivo_b1
      ? { titulo: 'Importar el B-1', detalle: `${total} ítems`, hecho: true, ir: () => setPestana('presupuesto') }
      : { titulo: 'Armar los ítems', detalle: total === 0 ? 'Aún sin ítems' : `${total} ítems`, hecho: total > 0, ir: () => setPestana('presupuesto') },
    { titulo: 'Especificaciones', detalle: `${proyecto.items_con_especificacion} de ${total}`, hecho: proyecto.items_con_especificacion > 0, ir: () => setPestana('apu') },
    { titulo: 'Vincular APU', detalle: `${proyecto.items_con_apu} de ${total}`, hecho: total > 0 && proyecto.items_con_apu === total, ir: () => setPestana('apu') },
    { titulo: 'Completar precios', detalle: `${proyecto.items_con_precio} de ${total}`, hecho: total > 0 && proyecto.items_con_precio === total, ir: () => setPestana('precios') },
    { titulo: 'Descargar formularios', detalle: 'Excel y PDF', hecho: false, ir: () => window.dispatchEvent(new Event('rinocost:descargas')) },
  ];
  // La plantilla es un molde genérico armado a mano: sin pliego, sin automático/semi, sin cronograma.
  const pasosPlantilla: typeof pasosProyecto = [
    { titulo: 'Armar los ítems', detalle: total === 0 ? 'Aún sin ítems' : `${total} ítems`, hecho: total > 0, ir: () => setPestana('presupuesto') },
    { titulo: 'APU de cada ítem', detalle: `${proyecto.items_con_apu} de ${total}`, hecho: total > 0 && proyecto.items_con_apu === total, ir: () => setPestana('presupuesto') },
    { titulo: 'Precios', detalle: `${proyecto.items_con_precio} de ${total}`, hecho: total > 0 && proyecto.items_con_precio === total, ir: () => setPestana('precios') },
  ];
  const pasos = esPlantilla ? pasosPlantilla : pasosProyecto;
  const actual = pasos.findIndex((p) => !p.hecho);

  const TODAS_PESTANAS: { id: Pestana; titulo: string; insignia?: number }[] = [
    { id: 'presupuesto', titulo: 'Presupuesto' },
    { id: 'apu', titulo: 'Armar APU' },
    { id: 'precios', titulo: 'Precios', insignia: sinPrecioRec || undefined },
    { id: 'calculo', titulo: 'Cálculo' },
    { id: 'cronograma', titulo: 'Cronograma' },
    { id: 'bim', titulo: 'Modelo BIM' },
    { id: 'avisos', titulo: 'Avisos', insignia: avisos.length || undefined },
  ];
  const PESTANAS = esPlantilla ? TODAS_PESTANAS.filter((t) => ['presupuesto', 'precios', 'calculo'].includes(t.id)) : TODAS_PESTANAS;

  // Acciones de este proyecto en la cinta de la barra superior
  const ICONO_PESTANA: Record<Pestana, IconoCinta> = { presupuesto: 'lista', apu: 'vinculo', precios: 'precios', calculo: 'calculo', cronograma: 'cronograma', bim: 'modulo', avisos: 'aviso' };
  const cmdDescargar: GrupoCinta['comandos'][number] = {
    id: 'descargar', titulo: 'Descargar formularios', icono: 'descargar', destacado: true, ayuda: 'Descargar el presupuesto y los formularios en Excel o PDF',
    onClick: () => window.dispatchEvent(new Event('rinocost:descargas')),
  };
  const gruposCinta: GrupoCinta[] = [
    esPlantilla
      ? { titulo: 'Plantilla', comandos: [
          { id: 'volver', titulo: 'Volver a plantillas', icono: 'volver', onClick: onVolverPlantillas },
          { id: 'datos', titulo: 'Editar datos', icono: 'editar', activo: editandoDatos, ayuda: 'Cambiar el nombre y los datos', onClick: () => setEditandoDatos((v) => !v) },
          cmdDescargar,
        ] }
      : { titulo: 'Proyecto', comandos: [
          cmdDescargar,
          { id: 'ajustar', titulo: 'Ajustar presupuesto', icono: 'ajustar', deshabilitado: proyecto.items_con_precio === 0,
            ayuda: proyecto.items_con_precio === 0 ? 'Primero arma los precios de los ítems' : 'Bajar o subir el presupuesto hasta un precio referencial', onClick: () => setAjustando(true) },
          { id: 'datos', titulo: 'Editar datos', icono: 'editar', activo: editandoDatos, ayuda: 'Cambiar el nombre y los datos del proyecto', onClick: () => setEditandoDatos((v) => !v) },
          { id: 'plantilla', titulo: 'Guardar como plantilla', icono: 'plantilla', ayuda: 'Guardar una copia como plantilla para empezar otros', onClick: onGuardarPlantilla },
          { id: 'duplicar', titulo: 'Duplicar', icono: 'duplicar', ayuda: 'Crear una copia completa de este proyecto', onClick: onDuplicar },
          { id: 'eliminar', titulo: 'Eliminar', icono: 'papelera', peligro: true, onClick: onBorrar },
        ] },
    { titulo: 'Secciones', comandos: PESTANAS.map((t) => ({ id: `p-${t.id}`, titulo: t.titulo, icono: ICONO_PESTANA[t.id], activo: pestana === t.id, insignia: t.insignia, onClick: () => setPestana(t.id) })) },
    ...(pestana === 'presupuesto' ? [
      { titulo: 'Presupuesto', comandos: [{ id: 'modulo', titulo: 'Nuevo módulo', icono: 'modulo' as IconoCinta, ayuda: 'Agregar un módulo al presupuesto', onClick: () => abrirFormModulo('nuevo') }] },
      { titulo: 'Ver módulos', comandos: [
        { id: 'v-lista', titulo: 'En lista', icono: 'lista' as IconoCinta, activo: !enPestanas, ayuda: 'Todos los módulos, uno bajo otro', onClick: () => setVistaMod('lista') },
        { id: 'v-pest', titulo: 'En pestañas', icono: 'pestanas' as IconoCinta, activo: enPestanas, ayuda: 'Un módulo a la vez, con pestañas en la barra inferior', onClick: () => { setVistaMod('pestanas'); setBarraInf(true); } },
        ...(enPestanas ? [] : [
          { id: 'plegar', titulo: 'Contraer todo', icono: 'plegar' as IconoCinta, ayuda: 'Cierra los módulos y los detalles abiertos', onClick: contraerTodo },
          { id: 'desplegar', titulo: 'Expandir todo', icono: 'desplegar' as IconoCinta, deshabilitado: !puedeExpandir, ayuda: ayudaExpandir, onClick: expandirTodo },
        ]),
      ] },
    ] : enPrecios ? [
      { titulo: 'Recursos', comandos: [
        { id: 'plegar', titulo: 'Contraer todo', icono: 'plegar' as IconoCinta, onClick: contraerTodo },
        { id: 'desplegar', titulo: 'Expandir todo', icono: 'desplegar' as IconoCinta, ayuda: ayudaExpandir, onClick: expandirTodo },
      ] },
    ] : []),
  ];
  useCinta('proyecto', 1, gruposCinta);

  return (
    <section>
      {proyecto.es_plantilla && (
        <div className="aviso-plantilla" role="status">
          <span><strong>Estás editando la plantilla «{proyecto.nombre}».</strong> Los cambios valen para los proyectos que crees desde ahora; los que ya se crearon con ella no cambian.</span>
          <button type="button" className="boton" onClick={onVolverPlantillas}>← Volver a Plantillas</button>
        </div>
      )}
      <header className="cabecera">
        <div>
          <div className="titulo-editable">
            <h2>{proyecto.nombre}</h2>
            {esPlantilla && (
              <button type="button" className="boton chico" aria-expanded={editandoDatos} onClick={() => setEditandoDatos((v) => !v)}
                      title="Cambiar el nombre y los datos de la plantilla">✎ Editar datos</button>
            )}
          </div>
          <p className="tenue resumen-datos">
            <span>{total} ítems en {proyecto.modulos.length} {proyecto.modulos.length === 1 ? 'módulo' : 'módulos'}</span>
            {proyecto.entidad && <span>Cliente: {proyecto.entidad}</span>}
            {proyecto.ubicacion && <span>Ubicación: {proyecto.ubicacion}</span>}
            {proyecto.archivo_b1 && <span>Archivo: {proyecto.archivo_b1}</span>}
          </p>
          {proyecto.notas && <p className="tenue">{proyecto.notas}</p>}
        </div>
        <div className="cabecera-der">
          <div className="acciones">
            <DescargasFormularios proyecto={proyecto} />
            {proyecto.es_plantilla ? (
              <span className="tenue">Para duplicar o eliminar esta plantilla, usa Bibliotecas → Plantillas.</span>
            ) : (
              <>
                <HacerConIa proyecto={proyecto} onActualizar={onActualizar} onSugerencia={probarSugerencia} />
                <button type="button" className="boton primario btn-ajustar" onClick={() => setAjustando(true)} disabled={proyecto.items_con_precio === 0}
                        title={proyecto.items_con_precio === 0 ? 'Primero arma los precios de los ítems' : 'Bajar o subir el presupuesto hasta un precio referencial, probando qué cambiar'}>Ajustar presupuesto</button>
                <button type="button" className="boton" onClick={() => setReajustando(true)}>Reajuste D.S. 5775</button>
                <MenuMas items={[
                  { id: 'datos', titulo: 'Editar nombre y datos', ayuda: 'Cambiar el nombre y los datos del proyecto', onClick: () => setEditandoDatos((v) => !v) },
                  { id: 'plantilla', titulo: 'Guardar como plantilla', ayuda: 'Guardar una copia de este proyecto como plantilla para empezar otros', onClick: onGuardarPlantilla },
                  { id: 'duplicar', titulo: 'Duplicar proyecto', ayuda: 'Crear una copia completa de este proyecto', onClick: onDuplicar },
                  { id: 'eliminar', titulo: 'Eliminar proyecto', peligro: true, onClick: onBorrar },
                ]} />
              </>
            )}
          </div>
          <div className="total-proyecto">
            <span className="tenue">Total del proyecto</span>
            <strong>{importe(proyecto.total)}</strong>
          </div>
        </div>
      </header>

      {!esPlantilla && (
        <div hidden={!verResumen && !referencia}>
          <MonedaProyecto proyecto={proyecto} referencia={referencia} onReferencia={setReferencia} onActualizar={onActualizar} />
        </div>
      )}

      {editandoDatos && (
        <DatosProyecto proyecto={proyecto} guardando={ocupado} onGuardar={(c) => void guardarDatos(c)} onCancelar={() => setEditandoDatos(false)} />
      )}

      {proyecto.modalidad === 'virtual' && !esPlantilla && <ConflictosRupe proyecto={proyecto} onActualizar={onActualizar} />}

      <div className={verResumen ? 'franja-resumen abierta' : 'franja-resumen'}>
        {!esPlantilla && <ResumenConfianza resumen={proyecto.resumen_confianza} />}
        <div className="franja-botones">
          {!verResumen && pasos[actual] && <button type="button" className="boton chico" onClick={pasos[actual].ir}>Siguiente: {pasos[actual].titulo}</button>}
          {!verResumen && avisos.length > 0 && <button type="button" className="boton chico franja-avisos" onClick={() => setPestana('avisos')}>⚠ {avisos.length} {avisos.length === 1 ? 'aviso' : 'avisos'}</button>}
          <button type="button" className="enlace" aria-expanded={verResumen} onClick={alternarResumen}>{verResumen ? 'Ocultar resumen ▴' : 'Ver resumen ▾'}</button>
        </div>
      </div>

      {verResumen && <ol className="pasos" aria-label="Avance del presupuesto">
        {pasos.map((p, i) => (
          <li key={p.titulo}>
            <button type="button" className={`paso${p.hecho ? ' hecho' : ''}${i === actual ? ' actual' : ''}`}
                    aria-current={i === actual ? 'step' : undefined} onClick={p.ir}>
              <span className="n" aria-hidden="true">{p.hecho ? '✓' : i + 1}</span>
              <strong>{p.titulo}</strong>
              <span className="tenue">{p.detalle}</span>
            </button>
          </li>
        ))}
      </ol>}

      {error && <p className="mensaje error" role="alert">{error}</p>}
      {info && <p className="mensaje" role="status">{info}</p>}

      <div className="pestanas pestanas-proyecto" role="tablist" aria-label="Secciones del proyecto">
        {PESTANAS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={pestana === t.id}
                  className={pestana === t.id ? 'pestana activa' : 'pestana'} onClick={() => setPestana(t.id)}>
            <IconoC forma={ICONO_PESTANA[t.id]} tam={16} />
            {t.titulo}
            {t.insignia !== undefined && <span className={t.id === 'avisos' && hayError ? 'insignia error' : 'insignia'}>{t.insignia}</span>}
          </button>
        ))}
      </div>

      {pestana === 'presupuesto' && (
        <>
          {verResumen && avisos.length > 0 && (
            <p className="resumen-avisos" role="status">
              Hay {avisos.length} {avisos.length === 1 ? 'aviso' : 'avisos'} de la lectura de los PDF; los ítems afectados están marcados con una barra de color.{' '}
              <button type="button" onClick={() => setPestana('avisos')}>Ver avisos</button>
            </p>
          )}
          {verResumen && <p className="tenue nota">Escribe el precio unitario directo en la columna «Precio unitario»; con APU se calcula solo.</p>}
          <div className="barra barra-tabla">
            <label className="buscador-items">
              <IconoC forma="buscar" tam={16} />
              <input type="search" value={busqueda} onChange={(e) => setBusqueda(e.target.value)}
                     placeholder="Buscar por número o descripción" aria-label="Buscar ítems" />
            </label>
            <div className="grupo-barra" role="group" aria-label="Estructura">
              <button type="button" className="boton" onClick={() => setNumerando(true)}><IconoC forma="numeracion" tam={16} />Numeración…</button>
              {proyecto.estructura_fija && (
                <button type="button" className="boton" disabled={ocupado} onClick={() => void liberarEstructura()}
                        title="Permite mover, renumerar y quitar los ítems que vienen del documento"><IconoC forma="candado" tam={16} />Editar estructura</button>
              )}
              {bibliotecas.length > 0 && <button type="button" className="boton" onClick={() => setLlevando(true)}><IconoC forma="libro" tam={16} />Guardar en biblioteca…</button>}
            </div>
            <div className="grupo-barra" role="group" aria-label="Detalles de los ítems">
              <button type="button" className="boton" onClick={expandirDetalles} title={`Abre el APU de los ítems que están en pantalla (hasta ${MAX_DETALLES})`}>
                <IconoC forma="desplegar" tam={16} />Expandir detalles
              </button>
              <button type="button" className="boton" disabled={abiertos.size === 0} onClick={() => setAbiertos(new Set())} title="Cierra el APU de todos los ítems; los módulos quedan como están">
                <IconoC forma="plegar" tam={16} />Contraer detalles{abiertos.size > 0 ? ` (${abiertos.size})` : ''}
              </button>
            </div>
            {numerando && <ConfigNumeracion proyecto={proyecto} onCerrar={() => setNumerando(false)}
                                            onGuardar={(c) => { setNumerando(false); void mover(() => api.numeracion(proyecto.id, c)); }} />}
            {llevando && <LlevarABiblioteca proyecto={proyecto} bibliotecas={bibliotecas} onCerrar={() => setLlevando(false)}
                                           onGuardado={() => void api.obtener(proyecto.id).then(onActualizar)} />}
          <div className="barra-columnas">
            {vistaActiva && (
              <p className="aviso-vista" role="status">
                Mostrando {proyecto.total_items - ocultos.size} de {proyecto.total_items} ítems{rango.size > 0 && columnaOrden ? `, ordenados por «${columnaOrden.titulo}»` : ''}. Los totales incluyen todos.{' '}
                <button type="button" className="enlace" onClick={() => setVista({ proyecto: proyecto.id, orden: null, filtros: {} })}>Quitar filtros y orden</button>
              </p>
            )}
            <MenuColumnas todas={todas} ocupado={ocupado} comodidad={comodidad} onComodidad={cambiarComodidad} onNueva={() => { setInsercion(null); setVentanaColumna('nueva'); }} onConjuntos={() => setVerConjuntos(true)} onVistas={() => setVerVistas(true)}
                          onAlternar={(id, v) => void alternarColumna(id, v)} onMover={(id, d) => void moverColumna(id, d)}
                          onMostrarTodas={() => void guardarVista(mostrarTodas(listaVista))} onMostrarGrupo={(ids) => void guardarVista(mostrarIds(listaVista, ids))}
                          onRestablecer={() => void guardarVista([])} />
          </div>
          </div>
          {proyecto.estructura_libre && (
            <p className="resumen-avisos" role="status">
              <strong>Estructura desbloqueada.</strong> Puedes mover, renumerar y quitar ítems; comprueba que coincida con el pliego antes de presentar.{' '}
              <button type="button" disabled={ocupado} onClick={() => void restaurarEstructura()}>Volver a la configuración inicial</button>
            </p>
          )}
          {formModulo !== null && (
            <form className="panel acciones" onSubmit={(e) => { e.preventDefault(); if (nombreModulo.trim()) void guardarModulo(); }}>
              <input className="campo" style={{ flex: '1 1 260px' }} value={nombreModulo} onChange={(e) => setNombreModulo(e.target.value)}
                     placeholder="Nombre del módulo (ej.: Obra gruesa)" aria-label="Nombre del módulo" maxLength={200} autoFocus />
              <button type="submit" className="boton primario" disabled={ocupado || !nombreModulo.trim()}>
                {typeof formModulo === 'number' ? 'Guardar nombre' : 'Crear módulo'}
              </button>
              <button type="button" className="boton" onClick={() => setFormModulo(null)}>Cancelar</button>
            </form>
          )}
          {proyecto.modulos.length === 0 && formModulo === null && (
            <div className="panel vacio-proyecto">
              <h3>Este proyecto aún no tiene módulos</h3>
              <p className="tenue nota">Crea un módulo (por ejemplo «Preliminares» u «Obra gruesa») y dentro agrega tus ítems: escritos por ti o traídos de tus bibliotecas con su análisis de precios.</p>
              <button type="button" className="boton primario" onClick={() => abrirFormModulo('nuevo')}>＋ Crear el primer módulo</button>{' '}
              <button type="button" className="boton" disabled={ocupado} onClick={() => void mover(async () => {
                await api.crearModulo(proyecto.id, 'General');
                return api.numeracion(proyecto.id, { ...proyecto.numeracion, ocultar_modulos: true });
              })}>Trabajar sin módulos</button>
            </div>
          )}
          {estiloInmovil && <style>{estiloInmovil}</style>}
          <div className="tabla-caja tabla-presupuesto">
            <table ref={tabla} className={[conExtras || vis.some((c) => !c.propia && c.ancho) ? 'con-extras' : '', estiloInmovil ? 'tabla-inmovil' : '', `densidad-${comodidad.densidad}`].filter(Boolean).join(' ')}>
              <thead>
                <tr>
                  {vis.map((c, i) => c.propia ? (
                    <EncabezadoColumna key={c.id} ajustes={ajustesDe(c.id)} columna={c.col} primera={i === 0} ultima={i === vis.length - 1} ocupado={ocupado}
                                       onDuplicar={() => void duplicarColumna(c.col)} onInsertar={(lado) => insertarColumna(c.id, lado)}
                                       onEditar={() => setVentanaColumna(c.col)} onMover={(d) => void moverColumna(c.id, d)}
                                       onOcultar={() => void alternarColumna(c.id, false)} onBorrar={() => void borrarColumna(c.col)}
                                       orden={ordenVista?.clave === c.col.clave ? ordenVista.dir : null} filtro={filtros[c.col.clave]}
                                       onOrdenar={(dir) => ponerOrden(dir ? { clave: c.col.clave, dir } : null)}
                                       onFiltrar={(f) => { const n = { ...filtros }; if (f) n[c.col.clave] = f; else delete n[c.col.clave]; ponerFiltros(n); }} />
                  ) : (
                    <EncabezadoIntegrada key={c.id} ajustes={ajustesDe(c.id)} ancho={c.ancho} def={c.def} titulo={c.id === 'total' ? `Total (${simbolo()})` : c.def.titulo} primera={i === 0} ultima={i === vis.length - 1} ocupado={ocupado}
                                         onInsertar={(lado) => insertarColumna(c.id, lado)}
                                         onMover={(d) => void moverColumna(c.id, d)} onOcultar={() => void alternarColumna(c.id, false)}
                                         campo={camposVista[i]} orden={ordenVista?.clave === camposVista[i].clave ? ordenVista.dir : null} filtro={filtros[camposVista[i].clave]}
                                         onOrdenar={(dir) => ponerOrden(dir ? { clave: camposVista[i].clave, dir } : null)}
                                         onFiltrar={(f) => { const n = { ...filtros }; if (f) n[camposVista[i].clave] = f; else delete n[camposVista[i].clave]; ponerFiltros(n); }}
                                         className={pegaDe(c.id)} style={estiloPega(c.id)} />
                  ))}
                </tr>
              </thead>
              <tbody>
                {modulosVisibles.map((m) => {
                  const mi = proyecto.modulos.indexOf(m); // lugar real (para subir y bajar), aunque solo se vea un módulo
                  const items = enOrden(m.items.filter(coincide));
                  if ((q || (columnasFiltradas.length > 0 && m.items.length > 0)) && items.length === 0) return null;
                  const cerrado = !enPestanas && !q && cerrados.has(m.id); // con pestañas, el módulo elegido siempre está abierto
                  return (
                    <Fragment key={m.id}>
                      <tr className="modulo" id={`modulo-${m.id}`}>
                        {reparto.antes.map((c) => totalDeModulo(c, m))}
                        <td colSpan={reparto.span}>
                          <div className="modulo-linea">
                            {enPestanas ? (
                              <div className="modulo-toggle fijo">
                                <span>{sinModulos ? '' : m.codigo || '—'}</span>

                              </div>
                            ) : (
                              <button type="button" className="modulo-toggle" aria-expanded={!cerrado} onClick={() => alternar(cerrados, setCerrados, m.id)}>
                                <span>{cerrado ? '▸' : '▾'} {sinModulos ? '' : m.codigo || '—'}</span>

                              </button>
                            )}
                            {sinModulos ? <span>Ítems</span> : (
                              <span className="modulo-nombre"><CeldaEditable etiqueta="Nombre del módulo" valor={m.nombre} original={m.nombre_original}
                                nuevo={borradorMod?.id === m.id ? borradorMod.nombre : undefined}
                                onCambiar={(v) => setBorradorMod({ id: m.id, nombre: v })} onAceptar={aceptarModulo} onCancelar={() => setBorradorMod(null)}
                                onRestaurar={() => void mover(() => api.editarModulo(m.id, { nombre: m.nombre_original! }))} /></span>
                            )}
                            {borradorMod?.id === m.id ? (
                              <>
                                <button type="button" className="boton chico primario" disabled={ocupado} onClick={aceptarModulo}>Aceptar</button>
                                <button type="button" className="boton chico" onClick={() => setBorradorMod(null)}>Cancelar</button>
                              </>
                            ) : !sinModulos && (
                              <button type="button" className="boton chico" onClick={() => setBorradorMod({ id: m.id, nombre: m.nombre })}>Editar</button>
                            )}
                            <span className="resumen-modulo" hidden={borradorMod?.id === m.id}>{m.items_con_precio}/{m.items.length} con precio · {importe(m.total)}</span>
                            <div className="modulo-acciones" hidden={borradorMod?.id === m.id}>
                              <button type="button" className="boton chico" title="Agregar un ítem escrito por ti a este módulo"
                                      onClick={() => { setFormModulo(null); setFormItem({ moduloId: m.id }); setCerrados((c) => { const n = new Set(c); n.delete(m.id); return n; }); }}>＋ Ítem</button>
                              <button type="button" className="boton chico" title="Traer ítems de tus bibliotecas, con su análisis de precios"
                                      onClick={() => setTraerModulo(m.id)}>＋ Biblioteca</button>
                              {m.editable && (
                                <>
                                  <button type="button" className="boton chico" disabled={ocupado || mi === 0} aria-label={`Subir el módulo ${m.nombre}`}
                                          title="Subir un lugar" onClick={() => void mover(() => api.moverModulo(m.id, 'arriba'))}>▲</button>
                                  <button type="button" className="boton chico" disabled={ocupado || mi === proyecto.modulos.length - 1} aria-label={`Bajar el módulo ${m.nombre}`}
                                          title="Bajar un lugar" onClick={() => void mover(() => api.moverModulo(m.id, 'abajo'))}>▼</button>
                                  <button type="button" className="boton chico peligro" onClick={() => void borrarModulo(m.id, m.nombre, m.items.length)}>Borrar</button>
                                </>
                              )}
                            </div>
                          </div>
                        </td>
                        {reparto.despues.map((c) => totalDeModulo(c, m))}
                      </tr>
                      {formItem && 'moduloId' in formItem && formItem.moduloId === m.id && (
                        <tr className="formulario-fila">
                          <td colSpan={nCols}>
                            <FormItem virtual={proyecto.modalidad === 'virtual'} textoBoton="Agregar ítem" ocupado={ocupado} onGuardar={(d) => void guardarItem(d)} onCancelar={() => setFormItem(null)} />
                          </td>
                        </tr>
                      )}
                      {!cerrado && m.items.length === 0 && !q && (
                        <tr><td colSpan={nCols} className="tenue fila-vacia">Módulo vacío: usa «＋ Ítem» o «＋ Biblioteca».</td></tr>
                      )}
                      {!cerrado && items.slice(0, limiteDe(m.id)).map((it, fila) => {
                        const av = avisosPorItem.get(it.numero);
                        const clase = av ? (av.some((a) => a.error) ? 'marcado error' : 'marcado') : '';
                        const abierto = abiertos.has(it.id);
                        // La flecha que despliega el detalle va junto al número; si la columna N° está oculta, junto a la descripción.
                        const rotuloDetalle = `${abierto ? 'Ocultar' : 'Ver'} detalle del ítem ${it.numero}`
                          + (it.tiene_especificacion ? ` (${it.requisitos.length} ${it.requisitos.length === 1 ? 'recurso' : 'recursos'} del pliego)` : '');
                        const flecha = (
                          <button type="button" className="flecha-detalle" aria-expanded={abierto} aria-label={rotuloDetalle} title={rotuloDetalle}
                                  onClick={() => alternar(abiertos, setAbiertos, it.id)}>{abierto ? '▾' : '▸'}</button>
                        );
                        // Una celda de la fila según la columna que toque en el orden de la vista (cada proyecto acomoda las suyas).
                        const celdaDe = (c: ColTabla): ReactNode => {
                          if (c.propia) {
                            const col = c.col;
                            return (
                                <td key={c.id} data-et={col.titulo} className={`celda-extra${esCalculada(col) ? ' celda-calculada' : ''} ${colorDe(col, esCalculada(col) ? it.calculados?.[col.clave] : it.extras?.[col.clave]) ? `color-${colorDe(col, esCalculada(col) ? it.calculados?.[col.clave] : it.extras?.[col.clave])}` : ''}`}>
                                  {esCalculada(col)
                                    ? <CeldaCalculada columna={col} valor={it.calculados?.[col.clave]} etiqueta={`${col.titulo} del ítem ${it.etiqueta}`} />
                                    : <CeldaExtra columna={col} valor={it.extras?.[col.clave]} etiqueta={`${col.titulo} del ítem ${it.etiqueta}`}
                                                  onGuardar={(v) => fijarExtra(it.id, col.clave, v)} onPegar={(m) => pegarDesde(it.id, col.clave, m)} soloLectura={!!referencia && esMonto(col)} />}
                                  {esMonto(col) && <SegundaMoneda v={textoDe(esCalculada(col) ? it.calculados?.[col.clave] : it.extras?.[col.clave])} />}
                                </td>

                            );
                          }
                          switch (c.id) {
                            case 'n':
                              return (
                              <td key={c.id} className={pegaDe(c.id, 'num tenue')} style={estiloPega(c.id)}>{flecha}{it.etiqueta}{it.codigo_interno && <small title="Código en tu biblioteca" style={{ display: 'block' }}>{it.codigo_interno}</small>}{it.codigo && <small className="codigo-sicoes" title="Código del ítem en el SICOES" style={{ display: 'block' }}>{it.codigo}</small>}</td>
                              );
                            case 'descripcion':
                              return (
                              <td key={c.id} className={pegaDe(c.id)} style={estiloPega(c.id)}>
                                <div className="fila-desc">
                                  <div className="fila-desc-texto">
                                    {!vis.some((v) => v.id === 'n') && flecha}
                                    {campoItem(it, 'descripcion', true)}
                                    {it.apu && (
                                      <span className={`chip ${it.apu.estado}`}>APU {it.apu.estado}
                                        {it.vinculo_confianza && !it.vinculo_confirmado ? ` · auto (${it.vinculo_confianza})` : ''}
                                      </span>
                                    )}
                                    {it.origen === 'manual' && <span className="chip manual" title="Ítem creado por ti, no viene del B-1">propio</span>}
                                    <ChipSemaforo valor={it.semaforo} />
                                  </div>
                                  <div className="fila-acciones">
                                    {it.apu && it.apu.lineas.length > 0 && (
                                      <button type="button" className="boton-hoja" title="Ver el análisis de precio unitario de este ítem (Formulario B-2)" aria-label={`Hoja B-2 del ítem ${it.numero}`}
                                              onClick={() => setHojaItem(it.id)}>B-2</button>
                                    )}
                                    {it.original && (
                                      <button type="button" className="enlace" onClick={() => void mover(() => api.restaurarItem(it.id))}>Restaurar todo</button>
                                    )}
                                    {borrador?.id === it.id ? (
                                      <>
                                        {proyecto.modalidad === 'virtual' && (!it.bloqueado || !it.codigo) && (
                                          <input className="campo" style={{ width: '9em' }} placeholder="Código SICOES" aria-label="Código SICOES" maxLength={20}
                                                 value={borrador.codigo} onChange={(e) => setBorrador({ ...borrador, codigo: e.target.value })} />
                                        )}
                                        <button type="button" className="boton chico primario" disabled={ocupado} onClick={() => aceptarItem(it)}>Aceptar</button>
                                        <button type="button" className="boton chico" onClick={() => setBorrador(null)}>Cancelar</button>
                                        {it.bloqueado && <small className="tenue">Debe coincidir con la convocatoria.</small>}
                                      </>
                                    ) : (
                                      <button type="button" className="enlace" onClick={() => editarEnLinea(it)}>Editar</button>
                                    )}
                                    {(!it.bloqueado || proyecto.estructura_libre) && (
                                      <>
                                        <button type="button" className="enlace quitar-fila" onClick={() => void borrarItem(it.id, it.numero)}>Quitar</button>
                                        <span className="fila-extra">
                                          <button type="button" className="enlace" disabled={ocupado || rango.size > 0 || m.items[0] === it} aria-label={`Subir el ítem ${it.numero}`}
                                                  title="Subir un lugar" onClick={() => void mover(() => api.moverItem(it.id, { direccion: 'arriba' }))}>▲</button>
                                          <button type="button" className="enlace" disabled={ocupado || rango.size > 0 || m.items[m.items.length - 1] === it} aria-label={`Bajar el ítem ${it.numero}`}
                                                  title="Bajar un lugar" onClick={() => void mover(() => api.moverItem(it.id, { direccion: 'abajo' }))}>▼</button>
                                          {proyecto.modulos.length > 1 && (
                                            <select className="mover-a" value="" disabled={ocupado} aria-label={`Mover el ítem ${it.numero} a otro módulo`}
                                                    onChange={(e) => e.target.value && void mover(() => api.moverItem(it.id, { modulo_id: Number(e.target.value) }))}>
                                              <option value="">Mover a…</option>
                                              {proyecto.modulos.filter((o) => o.id !== m.id).map((o) => <option key={o.id} value={o.id}>{o.codigo} {o.nombre}</option>)}
                                            </select>
                                          )}
                                        </span>
                                      </>
                                    )}
                                  </div>
                                </div>
                                {hojaItem === it.id && (
                                  <HojaB2Modal itemId={it.id} onCerrar={() => setHojaItem(null)} version={JSON.stringify(it)}
                                               editor={<DetalleItem item={it} modo={modo} bibliotecaIds={bibliotecaIds} onActualizar={onActualizar} onCambioLineas={onCambioItem} proyecto={proyecto} soloLectura={!!referencia} enHoja />} />
                                )}
                              </td>
                              );
                            case 'unidad':
                              return (
                              <td key={c.id} data-et="Unidad" data-col="unidad" title={it.unidad !== it.unidad_normalizada ? `Se compara como: ${it.unidad_normalizada}` : undefined}>{campoItem(it, 'unidad')}</td>
                              );
                            case 'cantidad':
                              return (
                              <td key={c.id} className="num" data-et="Cantidad" data-col="cantidad">{campoItem(it, 'cantidad')}</td>
                              );
                            case 'precio':
                              return (
                              <td key={c.id} className="num" data-et={`Precio unit. (${simbolo()})`} data-col="precio">
                                {it.modo_precio === 'apu' ? (
                                  <span title={it.precio_unitario == null ? 'El APU tiene líneas pendientes' : 'Calculado con el APU'}><Monto v={it.precio_unitario} /></span>
                                ) : (
                                  <CeldaPrecio valor={it.precio_unitario} onPegar={(m) => pegarEnColumna(it.id, 'precio', m)} convertir soloLectura={!!referencia} onGuardar={(v) => fijarPrecio(it.id, v)} />
                                )}
                              </td>
                              );
                            case 'total':
                              return (
                              <td key={c.id} className="num" data-et={`Total (${simbolo()})`} data-col="total"><Monto v={it.total} /></td>
                              );
                            default:
                              if (c.def.obra) return <CeldaObra key={c.id} def={c.def} item={it} />;
                              return c.def.analisis ? <CeldaAnalisis key={c.id} def={c.def} item={it} /> : <CeldaCosto key={c.id} def={c.def} item={it} />;
                          }
                        };
                        return (
                          <Fragment key={it.id}>
                            <tr className={`fila-item${fila % 2 ? ' par' : ''}${borrador?.id === it.id ? ' editando' : ''}${clase ? ` ${clase}` : ''}`} title={av?.map((a) => a.texto).join('\n')}>
                              {vis.map((c) => celdaDe(c))}
                            </tr>
                            {formItem && 'itemId' in formItem && formItem.itemId === it.id && (
                              <tr className="formulario-fila">
                                <td colSpan={nCols}>
                                  <FormItem virtual={proyecto.modalidad === 'virtual'} inicial={{ codigo: it.codigo ?? '', descripcion: it.descripcion, unidad: it.unidad, cantidad: it.cantidad_texto }} textoBoton="Guardar cambios"
                                            ocupado={ocupado} onGuardar={(d) => void guardarItem(d)} onCancelar={() => setFormItem(null)} />
                                </td>
                              </tr>
                            )}
                            {abierto && (
                              <tr className="detalle">
                                <td colSpan={nCols}>
                                  <DetalleItem item={it} modo={modo} bibliotecaIds={bibliotecaIds} onActualizar={onActualizar} onCambioLineas={onCambioItem} proyecto={proyecto} soloLectura={!!referencia} />
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                      {!cerrado && items.length > limiteDe(m.id) && (
                        <tr className="mas-filas">
                          <td colSpan={nCols} className="tenue fila-vacia">
                            Se muestran {limiteDe(m.id)} de {items.length} ítems.{' '}
                            <button type="button" className="boton chico" onClick={() => mostrarMas(m.id)}>Mostrar {Math.min(MAS_FILAS, items.length - limiteDe(m.id))} más</button>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
              {vis.some((c) => (c.propia ? c.col.clave in totalesExtras : c.id === 'inc_proyecto' || c.id === 'parcial_horas_hombre' || (c.def.grupo === 'costo_parcial' && Object.keys(totalesCostos).length > 0))) && (
                <tfoot>
                  <tr className="pie-extras">
                    {reparto.antes.map(totalDelProyecto)}
                    <td colSpan={reparto.span} className="num">{vis.some((c) => c.propia) ? 'Totales de las columnas' : 'Totales'}</td>
                    {reparto.despues.map(totalDelProyecto)}
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
          {enPestanas && q && modulosVisibles.every((m) => !m.items.some(coincide)) && (
            <p className="tenue nota">Este módulo no tiene ítems que coincidan con «{busqueda}». Las pestañas muestran cuántas coincidencias tiene cada módulo.</p>
          )}
        </>
      )}

      {!esPlantilla && pestana === 'apu' && (
        <div className="dos-columnas">
          <section className="panel">
            <h3>1. Especificaciones del pliego</h3>
            <p className="tenue nota">
              Se asignan a cada ítem por su número. Dicen qué recursos pide el pliego, no cuánto; las cantidades quedan pendientes.
              {proyecto.items_con_especificacion > 0 && ` Ya hay ${proyecto.items_con_especificacion} de ${total} ítems con especificación.`}
            </p>
            {proyecto.alertas.some((a) => a.codigo.startsWith('dbc_')) && (
              <dl className="doc-ficha">
                <h4>Datos del proyecto (tomados del DBC)</h4>
                {proyecto.alertas.filter((a) => a.codigo.startsWith('dbc_')).map((a) => {
                  const corte = a.mensaje.indexOf(': ');
                  return <Fragment key={a.codigo}><dt>{a.mensaje.slice(0, corte)}</dt><dd>{a.mensaje.slice(corte + 2)}</dd></Fragment>;
                })}
              </dl>
            )}
            <DocumentosLicitacion key={`${proyecto.id}-${cargas}`} pideDbc={total === 0} onCambio={setDocumentos} />
            {total === 0 && <p className="tenue nota">El proyecto todavía no tiene ítems: se toman de los volúmenes de obra del DBC.</p>}
            <button type="button" className="boton primario" disabled={ocupado || !documentos.completa} onClick={() => void subirDocumentos()}>
              Cargar documentos
            </button>
          </section>
          <fieldset className="panel-vinculo" disabled={ocupado}>
            <legend>2. Armar los APU</legend>
            <div className="paso-modo">
              <h4><span className="paso-letra">A</span> ¿Qué recursos lleva cada ítem?</h4>
              <div className="modos" role="radiogroup" aria-label="Qué recursos lleva cada ítem">
                {MODOS.map((m) => (
                  <label key={m.valor} className={modo === m.valor ? 'modo activo' : 'modo'}>
                    <input type="radio" name="modo" value={m.valor} checked={modo === m.valor} onChange={() => setModo(m.valor)} />
                    <span><strong>{m.titulo}</strong><span className="tenue">{m.ayuda}</span></span>
                  </label>
                ))}
              </div>
            </div>
            <div className="paso-modo">
              <h4><span className="paso-letra">B</span> ¿Quién decide lo dudoso?</h4>
              <div className="modos" role="radiogroup" aria-label="Quién decide lo dudoso">
                {FORMAS.map((f) => (
                  <label key={f.valor} className={forma === f.valor ? 'modo activo' : 'modo'}>
                    <input type="radio" name="forma" value={f.valor} checked={forma === f.valor} onChange={() => setForma(f.valor)} />
                    <span><strong>{f.titulo}</strong><span className="tenue">{f.ayuda}</span></span>
                  </label>
                ))}
              </div>
            </div>
            <p className="resumen-eleccion" role="status">
              Se armará con: <strong>{MODOS.find((m) => m.valor === modo)?.titulo}</strong> · <strong>{FORMAS.find((f) => f.valor === forma)?.titulo}</strong>
            </p>
            <div className="acciones">
              <label className="campo">Biblioteca
                <select value={bibliotecaSel} onChange={(e) => setBibliotecaSel(e.target.value === 'todas' ? 'todas' : Number(e.target.value))}>
                  <option value="todas">Todas</option>
                  {bibliotecas.map((b) => <option key={b.id} value={b.id}>{b.nombre} · prioridad {b.prioridad}</option>)}
                </select>
              </label>
              {forma === 'semi' && (
                <label className="campo">Aplicar sin preguntar
                  <select value={confianzaMin} onChange={(e) => setConfianzaMin(e.target.value === 'media' ? 'media' : 'alta')}>
                    <option value="alta">Solo las coincidencias seguras</option>
                    <option value="media">Seguras y probables</option>
                  </select>
                </label>
              )}
              {forma === 'manual' ? (
                <button type="button" className="boton primario" onClick={() => setPestana('presupuesto')}>Ir al presupuesto y armarlo ítem por ítem</button>
              ) : (
                <button type="button" className="boton primario" onClick={() => void vincularAuto()} disabled={modo !== 'pliego' && bibliotecas.length === 0}>
                  {forma === 'automatico' ? 'Armar en automático' : 'Armar y preguntarme lo dudoso'}
                </button>
              )}
            </div>
            <p className="tenue nota">
              {forma === 'automatico' && (<>
                <strong>Automático:</strong> ningún ítem queda sin precio si tus bibliotecas dan alguna base. Cada dato lleva un color:
                <em> verde</em> (dato real), <em>amarillo</em> (suposición), <em>naranja</em> (estimación: mediana de tus APU, con rango) y
                <em> rojo</em> (sin respaldo: revísalo). El resumen de arriba muestra cuánto del presupuesto es sólido. Lo que escribes
                tú nunca se pisa.</>)}
              {forma === 'semi' && (<>
                <strong>Semi:</strong> se vincula solo lo seguro y no se estima nada. Todo lo demás aparece abajo como preguntas, ordenadas por
                cuánto presupuesto dependen de la respuesta. Una respuesta sirve para todos los ítems afectados y se recuerda en tus
                próximos proyectos. Al final puedes resolver el resto en automático.</>)}
              {forma === 'manual' && (<>
                <strong>Manual:</strong> el sistema no decide nada. Abre cada ítem en «Presupuesto» → flecha ▸ del ítem: allí puedes buscar un ítem
                parecido o materiales, mano de obra y equipo en tus bibliotecas, o escribir los tuyos.</>)}
              {bibliotecas.length === 0 && modo !== 'pliego' && ' Aún no tienes bibliotecas: créalas o impórtalas en el menú Bibliotecas.'}
            </p>
          </fieldset>
          {forma === 'semi' && (
            <Preguntas proyectoId={proyecto.id} bibliotecaIds={bibliotecaIds} modo={modo} ocupado={ocupado}
                       version={JSON.stringify([proyecto.total, proyecto.resumen_confianza])}
                       onActualizar={onActualizar} onInfo={setInfo} onError={setError} />
          )}
        </div>
      )}

      {pestana === 'precios' && (
        proyecto.recursos.length === 0 ? (
          <p className="tenue">Aún no hay recursos. {esPlantilla ? 'Arma el APU de los ítems en «Presupuesto» → flecha ▸ del ítem y aquí podrás ponerles precio.' : 'Vincula los APU primero (pestaña «Armar APU») y aquí podrás ponerles precio.'}</p>
        ) : (
          <section className="panel">
            <h3>Precios de los recursos ({proyecto.recursos.length}{sinPrecioRec ? ` · ${sinPrecioRec} sin precio completo` : ''})</h3>
            <p className="tenue nota">
              Cada recurso se usa en varios ítems. Escribe su precio una sola vez (sin IVA) y se aplica en todos los APU del proyecto donde aparezca.
            </p>
            <p className="nota">
              <button type="button" className="boton" onClick={() => void unificarRecursos()}>Unificar precios de recursos repetidos</button>{' '}
              {!esPlantilla && <><HacerConIa proyecto={proyecto} onActualizar={onActualizar} tarea="materiales" tareas={['materiales']} />{' '}</>}
              <span className="tenue">Un mismo recurso (p. ej. «Plomero») toma una sola línea de tu biblioteca, la de nombre más completo, y su precio vale en todos los ítems. Lo que escribiste tú no se cambia.</span>
            </p>
            {(['material', 'mano_obra', 'equipo'] as const).map((tipo) => {
              const grupo = proyecto.recursos.filter((r) => r.tipo === tipo);
              if (grupo.length === 0) return null;
              return (
                <div key={tipo} className="grupo-recursos">
                  <h4>{TITULO_GRUPO[tipo]} <span className="tenue">({grupo.length})</span></h4>
                  <div className="tabla-caja">
                    <table className="tabla-apu">
                      <thead>
                        <tr><th>Recurso</th><th>Unidad</th><th>Usado en</th><th className="num">Precio ({simbolo()})</th></tr>
                      </thead>
                      <tbody>
                        {grupo.map((r) => {
                          const abierto = recursosAbiertos.has(r.clave);
                          return (
                            <Fragment key={r.clave}>
                              <tr className={r.estado === 'completo' ? '' : 'pendiente'}>
                                <td>{r.nombre}</td>
                                <td>{r.unidad || '—'}</td>
                                <td>
                                  <button type="button" className="enlace" aria-expanded={abierto} onClick={() => alternarRecurso(r.clave)}>
                                    {abierto ? '▾' : '▸'} {r.usos} {r.usos === 1 ? 'ítem' : 'ítems'}
                                  </button>
                                </td>
                                <td className="num" title={origenPrecioRecurso(r)}>
                                  <CeldaPrecio valor={r.precio} grupo="recurso" ancho={104} etiqueta={`Precio de ${r.nombre}`} convertir soloLectura={!!referencia}
                                               onGuardar={(v) => fijarPrecioRecurso(r.clave, v)}
                                               valorBase={r.precio_base}
                                               tituloRestablecer={r.precio_restablecible
                                                 ? (r.precio_base != null ? `Volver al valor por defecto: ${r.precio_base.replace('.', ',')}` : 'Volver a los valores por defecto (cada ítem recupera el suyo)')
                                                 : undefined}
                                               onRestablecer={r.precio_restablecible ? () => restablecerPrecioRecurso(r.clave) : undefined} />
                                  {r.estado === 'varios' && <div className="tenue">precios distintos o incompletos</div>}
                                </td>
                              </tr>
                              {abierto && (
                                <tr className="uso-fila">
                                  <td colSpan={4}>
                                    <table className="tabla-apu uso-tabla">
                                      <thead>
                                        <tr><th>Ítem</th><th className="num">Cantidad</th><th className="num">Precio ({simbolo()})</th><th className="num">Importe ({simbolo()})</th><th><span className="solo-lector">Confianza</span></th></tr>
                                      </thead>
                                      <tbody>
                                        {r.usado_en.map((u) => (
                                          <tr key={u.linea_id} className={u.importe == null ? 'pendiente' : ''}>
                                            <td><b>{u.item_numero}</b> {u.item_descripcion}</td>
                                            <td className="num" title={u.origen_cantidad ? `Cantidad — ${u.origen_cantidad}` : undefined}>{u.cantidad == null ? '—' : `${formatoNum.format(Number(u.cantidad))} ${u.unidad}`}</td>
                                            <td className="num" title={u.origen_precio ? `Precio — ${u.origen_precio}` : undefined}><Monto v={u.precio} /></td>
                                            <td className="num" title="Cantidad × precio de esta línea, sin indirectos."><Monto v={u.importe} /></td>
                                            <td><ChipSemaforo valor={u.confianza} /></td>
                                          </tr>
                                        ))}
                                      </tbody>
                                      {r.importe_total != null && (
                                        <tfoot><tr><td colSpan={3} className="num">Total del recurso en el proyecto</td><td className="num"><Monto v={r.importe_total} /></td><td /></tr></tfoot>
                                      )}
                                    </table>
                                  </td>
                                </tr>
                              )}
                            </Fragment>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              );
            })}
          </section>
        )
      )}

      {pestana === 'calculo' && (
        <>
          <p className="tenue nota">
            Define cómo se pasa del costo directo al precio unitario. Es una copia para este proyecto: cambiarla no altera los
            modelos base ni tus perfiles. Los precios se recalculan al guardar.
          </p>
          {!esPlantilla && (
            <div className="acciones">
              <HacerConIa proyecto={proyecto} onActualizar={onActualizar} tarea="calculo" tareas={['calculo']} />
              <span className="tenue">Pídele a la IA que te explique el cálculo de un ítem o compare modelos. Tú decides si cambias de modelo.</span>
            </div>
          )}
          <ModeloProyecto proyecto={proyecto} modelos={modelos} onActualizar={onActualizar} onModelosCambiaron={onModelosCambiaron} />
        </>
      )}

      {/* Una vez abierta, la pestaña del cronograma sigue montada (oculta) para no perder lo calculado al cambiar de pestaña. */}
      {!esPlantilla && cronogramaVisto && (
        <div hidden={pestana !== 'cronograma'}><Cronograma proyecto={proyecto} sugerencia={sugerenciaCrono} onSugerencia={probarSugerencia} /></div>
      )}

      {/* Siempre montada (solo se oculta): así una importación en curso sigue aunque cambies de pestaña. */}
      {!esPlantilla && <div hidden={pestana !== 'bim'}><ModeloBim proyecto={proyecto} onActualizar={onActualizar} /></div>}

      {!esPlantilla && pestana === 'avisos' && (
        <ul className="alertas">
          {proyecto.alertas.length === 0 ? (
            <li><b className="ok">Sin avisos.</b> {proyecto.archivo_b1 ? 'Las dos lecturas del PDF coinciden.' : 'No hay nada que revisar por ahora.'}</li>
          ) : (
            proyecto.alertas.map((a) => (
              <li key={a.id} className={a.nivel}>
                <b>{ROTULO[a.nivel]}{ORIGEN_ALERTA[a.origen]}:</b> {a.mensaje}
              </li>
            ))
          )}
        </ul>
      )}
      {barraInf && <BarraInferior
        modulos={modulosBarra} vista={vistaMod} onVista={setVistaMod} moduloActivo={idActivo} onModulo={irAModulo}
        onNuevoModulo={() => { setPestana('presupuesto'); abrirFormModulo('nuevo'); }}
        onContraer={contraerTodo} onExpandir={expandirTodo} contraerHabilitado={puedePlegar} expandirHabilitado={puedeExpandir} expandirAyuda={ayudaExpandir}
        total={proyecto.total} totalItems={total} itemsConPrecio={proyecto.items_con_precio}
        avisos={esPlantilla ? 0 : avisos.length} hayError={hayError} onAvisos={() => setPestana('avisos')}
        referencial={proyecto.precio_referencial ?? null} siguientePaso={actual >= 0 ? pasos[actual] : null} esPlantilla={esPlantilla}
      />}
      {reajustando && <ReajusteDS5775 id={proyecto.id} onCerrar={() => setReajustando(false)} />}
      {ajustando && (
        <AjustePresupuesto proyecto={proyecto} onCerrar={() => setAjustando(false)} onActualizar={onActualizar}
                           onAplicado={(p, aviso) => { onActualizar(p); setAjustando(false); setError(''); setInfo(aviso); }} />
      )}
      {verVistas && (
        <VentanaVistas proyectoId={proyecto.id} onCerrar={() => setVerVistas(false)}
                       onAplicada={(r, aviso) => {
                         const ahora = proyectoActual.current;
                         if (ahora.id === proyecto.id) onActualizar({ ...ahora, vista_columnas: r.vista_columnas, columnas: r.columnas });
                         setVerVistas(false); setError(''); setInfo(aviso);
                       }} />
      )}
      {verConjuntos && (
        <VentanaConjuntos proyectoId={proyecto.id} hayColumnas={columnas.length > 0} onCerrar={() => setVerConjuntos(false)}
                          onAplicado={(p, aviso) => { onActualizar(p); setVerConjuntos(false); setError(''); setInfo(aviso); }} />
      )}
      {ventanaColumna !== null && (
        <VentanaColumna proyectoId={proyecto.id} columnas={columnas} inicial={ventanaColumna === 'nueva' ? undefined : ventanaColumna} onGuardar={guardarColumna} onCerrar={() => setVentanaColumna(null)} />
      )}
      {traerModulo !== null && (
        <TraerDeBiblioteca
          moduloNombre={proyecto.modulos.find((m) => m.id === traerModulo)?.nombre ?? ''}
          bibliotecas={bibliotecas}
          onCerrar={() => setTraerModulo(null)}
          onAgregar={async (items) => {
            onActualizar(await api.crearItemsDesdeBiblioteca(traerModulo, items));
            setTraerModulo(null);
          }}
        />
      )}
    </section>
  );
}
