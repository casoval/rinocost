import { aBolivianos, simbolo, textoEditable } from '../moneda';
import { Monto } from './Monto';
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { CampoFecha } from './CampoFecha';
import { api, descargar, mensajeDe, nombreArchivo } from '../api';
import type { ActividadCronoOut, CronogramaIn, CronogramaOut, EscalaPdf, ForzadoOut, ObjetivoCrono, OrientacionPdf, PapelPdf, PlanPdfOut, ProyectoOut, RecomendacionTiempoOut, Secuencia, TipoCalendario, TipoPlazo } from '../types';
import type { SugerenciaCronograma } from '../tiposIa';
import { HacerConIa } from './ia/HacerConIa';
import { DISENO_CLASICO, SelectorDiseno, usePapelFormularios } from './SelectorPapel';
import './cronograma.css';

const SECUENCIAS: { valor: Secuencia; titulo: string }[] = [
  { valor: 'logica_constructiva', titulo: 'Lógica constructiva (cada etapa espera a la anterior; predecesoras editables)' },
  { valor: 'modulos_en_serie', titulo: 'Un módulo tras otro (los ítems de cada módulo, en paralelo)' },
  { valor: 'todo_en_serie', titulo: 'Todos los ítems uno tras otro' },
  { valor: 'todo_en_paralelo', titulo: 'Todo en paralelo' },
  { valor: 'frentes_de_trabajo', titulo: 'Frentes de trabajo (cada frente hace sus ítems en orden)' },
];

/** Cada método de cálculo dice qué indicas tú, qué calcula el programa y qué no se usa. */
type Quien = 'tu' | 'auto' | 'no';
interface Metodo {
  valor: ObjetivoCrono; titulo: string; para: string;
  plazo: 'requerido' | 'opcional'; personas: Quien; tope: Quien; secuencia: Quien; costos: 'requerido' | 'opcional';
}
const METODOS: Metodo[] = [
  { valor: 'cumplir_plazo', titulo: 'Por tiempo', para: 'Tú pones el plazo y el programa calcula cuántas personas lleva cada actividad para cumplirlo.',
    plazo: 'requerido', personas: 'auto', tope: 'auto', secuencia: 'auto', costos: 'opcional' },
  { valor: 'equilibrado', titulo: 'Equilibrado', para: 'Busca el mejor tiempo sin desperdiciar gente: suma personas mientras acortan la obra de verdad y se detiene cuando ya casi no compensa. No necesita plazo.',
    plazo: 'opcional', personas: 'auto', tope: 'auto', secuencia: 'auto', costos: 'opcional' },
  { valor: 'menor_costo', titulo: 'Por costo', para: 'Busca el plan más barato: suma gente mientras lo que ahorras por terminar antes supere lo que cuesta sumarla.',
    plazo: 'opcional', personas: 'tu', tope: 'tu', secuencia: 'tu', costos: 'requerido' },
  { valor: 'mas_rapido', titulo: 'Por velocidad', para: 'Acelera la ruta crítica hasta el tope de personas por actividad: lo más corto posible, y lo que más gente pide.',
    plazo: 'opcional', personas: 'tu', tope: 'tu', secuencia: 'tu', costos: 'opcional' },
  { valor: 'manual', titulo: 'Manual', para: 'No se optimiza nada: la obra dura lo que resulte con las personas que tú pones en cada actividad.',
    plazo: 'opcional', personas: 'tu', tope: 'no', secuencia: 'tu', costos: 'opcional' },
];

/** Días de la semana (0 = lunes … 6 = domingo) y jornadas habituales en obra. */
const SEMANA = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
const JORNADAS: { horas: string; titulo: string }[] = [
  { horas: '8', titulo: 'Normal' }, { horas: '10', titulo: 'Con horas extra' },
  { horas: '12', titulo: 'Extendida' }, { horas: '16', titulo: 'Doble turno' },
];

const dmy = (s: string | null) => (s ? s.split('-').reverse().join('/') : '—');
const ms = (s: string) => Date.parse(`${s}T00:00:00Z`);
const dias = (a: string, b: string) => Math.round((ms(b) - ms(a)) / 86400000);
const numero = (texto: string) => Number(texto.replace(',', '.'));

type Cambios = Partial<{
  personas: Record<number, number>; predecesoras: Record<number, number[]>; hitos: Record<number, string>;
  objetivo: ObjetivoCrono; secuencia: Secuencia; frentes: number; rendimiento: number; plazo: string;
  duraciones: Record<number, number>; inicios: Record<number, string>; horasHombre: Record<number, number>;
  esperas: Record<number, number>; usarEsperas: boolean; plazoExacto: boolean;
}>;

const bs = (t: string) => <Monto v={t} />; // montos en la moneda del proyecto

/** Lo calculado y las opciones de cada proyecto se guardan en memoria mientras la app esté abierta: al ir a Configuración, Bibliotecas u
 *  otra pantalla y volver, el cronograma sigue ahí (se pierde solo al recargar la página). */
const ALMACEN = new Map<number, Map<string, unknown>>();

function useEstadoCrono<T>(proyectoId: number, clave: string, inicial: T): [T, (v: T | ((previo: T) => T)) => void] {
  const [valor, poner] = useState<T>(() => {
    const guardado = ALMACEN.get(proyectoId);
    return guardado?.has(clave) ? (guardado.get(clave) as T) : inicial;
  });
  useEffect(() => {
    if (!ALMACEN.has(proyectoId)) ALMACEN.set(proyectoId, new Map());
    ALMACEN.get(proyectoId)!.set(clave, valor);
  }, [proyectoId, clave, valor]);
  const cambiar = useCallback((nuevo: T | ((previo: T) => T)) => poner(nuevo), []);
  return [valor, cambiar];
}

function Forzado({ f, ocupado, aplicar }: {
  f: ForzadoOut; ocupado: boolean; aplicar: (r: RecomendacionTiempoOut) => void;
}) {
  const grave = f.alertas.some((a) => a.nivel === 'alta');
  return (
    <div className={grave ? 'crono-forzado grave' : 'crono-forzado'} role="alert">
      <h3>⚠ {f.titulo}</h3>
      {f.cambios.length > 0 && (
        <table className="crono-tabla-opc">
          <thead><tr><th>Qué cambia</th><th>Antes</th><th>Ahora</th></tr></thead>
          <tbody>{f.cambios.map((c) => <tr key={c.concepto}><td>{c.concepto}</td><td>{c.antes}</td><td><strong>{c.despues}</strong></td></tr>)}</tbody>
        </table>
      )}
      <ul className="crono-forzado-alertas">
        {f.alertas.map((a) => (
          <li key={a.titulo} className={`nivel-${a.nivel}`}>
            <strong>{a.nivel === 'alta' ? 'Importante: ' : a.nivel === 'media' ? 'Ojo: ' : ''}{a.titulo}.</strong> {a.detalle}
            {a.recomendacion && <div className="crono-forzado-reco">Recomendación: {a.recomendacion}</div>}
          </li>
        ))}
      </ul>
      {f.recomendaciones.length > 0 && (
        <div className="crono-forzado-opciones">
          <strong>Tiempos que conviene probar</strong>
          {f.recomendaciones.map((r) => (
            <div key={r.titulo} className="crono-forzado-opcion">
              <div><strong>{r.titulo}.</strong> {r.detalle}</div>
              <button type="button" className="boton" disabled={ocupado} onClick={() => aplicar(r)}>Probar esto</button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Los parámetros que sugirió la IA, traducidos a los campos del formulario (solo los que mandó; el resto no se toca). */
export function formularioDeSugerencia(p: Record<string, string | number | boolean | null>) {
  const txt = (v: unknown) => (v === null || v === undefined ? '' : String(v));
  const f: { inicio?: string; horas?: string; personasDef?: string; calendario?: TipoCalendario; diasLab?: number[]; secuencia?: Secuencia; plazo?: string; objetivo?: ObjetivoCrono;
             maxPersonas?: string; frentes?: string; costoDia?: string; costoPersona?: string; rendimiento?: string } = {};
  if ('fecha_inicio' in p) f.inicio = txt(p.fecha_inicio);
  if ('horas_jornada' in p) f.horas = txt(p.horas_jornada);
  if ('personas_por_defecto' in p) f.personasDef = txt(p.personas_por_defecto);
  if (p.calendario === 'corridos' || p.calendario === 'habiles') f.calendario = p.calendario;
  if ('trabaja_sabados' in p && p.calendario !== 'corridos') f.diasLab = p.trabaja_sabados ? [0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 4];
  if (typeof p.secuencia === 'string') f.secuencia = p.secuencia as Secuencia;
  if ('plazo_maximo' in p) f.plazo = txt(p.plazo_maximo);
  if (typeof p.objetivo === 'string') f.objetivo = p.objetivo as ObjetivoCrono;
  if ('max_personas' in p) f.maxPersonas = txt(p.max_personas);
  if ('frentes' in p) f.frentes = txt(p.frentes);
  // la IA propone los costos en bolivianos; el formulario los muestra en la moneda del proyecto
  if ('costo_indirecto_dia' in p) f.costoDia = txt(p.costo_indirecto_dia) === '' ? '' : textoEditable(txt(p.costo_indirecto_dia));
  if ('costo_por_persona' in p) f.costoPersona = txt(p.costo_por_persona) === '' ? '' : textoEditable(txt(p.costo_por_persona));
  if ('rendimiento_pct' in p) f.rendimiento = txt(p.rendimiento_pct);
  return f;
}

/** Una sugerencia de la IA para cargar en el formulario; `n` cambia con cada una, para que la misma sugerencia se pueda volver a probar. */
export interface SugerenciaParaProbar { n: number; s: SugerenciaCronograma }

type PropsCrono = { proyecto: ProyectoOut; sugerencia?: SugerenciaParaProbar | null; onSugerencia?: (s: SugerenciaCronograma) => void };

/** Antes de dibujar, trae las opciones guardadas del proyecto (sobreviven a recargar o cerrar el navegador). */
export function Cronograma(props: PropsCrono) {
  const id = props.proyecto.id;
  const [listo, setListo] = useState(ALMACEN.has(id));
  useEffect(() => {
    if (ALMACEN.has(id)) return;
    let vigente = true;
    api.opcionesCronograma(id)
      .then((o) => { if (vigente && Object.keys(o).length) ALMACEN.set(id, new Map(Object.entries(o))); })
      .catch(() => undefined)  // sin opciones guardadas se empieza de cero
      .finally(() => { if (vigente) setListo(true); });
    return () => { vigente = false; };
  }, [id]);
  return listo ? <PanelCronograma {...props} /> : <p className="tenue">Cargando cronograma…</p>;
}

function PanelCronograma({ proyecto, sugerencia, onSugerencia }: PropsCrono) {
  const [inicio, setInicio] = useEstadoCrono(proyecto.id, 'inicio', '');  // vacío = sin fecha: el plazo se cuenta en días (la mayoría de las propuestas no trae fecha)
  const [horas, setHoras] = useEstadoCrono(proyecto.id, 'horas', '8');
  const [personasDef, setPersonasDef] = useEstadoCrono(proyecto.id, 'personasDef', '2');
  const [calendario, setCalendario] = useEstadoCrono<TipoCalendario>(proyecto.id, 'calendario', 'habiles');
  const [diasLab, setDiasLab] = useEstadoCrono<number[]>(proyecto.id, 'diasLab', [0, 1, 2, 3, 4]);
  const [secuencia, setSecuencia] = useEstadoCrono<Secuencia>(proyecto.id, 'secuencia', 'logica_constructiva');
  const [feriados, setFeriados] = useEstadoCrono(proyecto.id, 'feriados', '');
  const [personas, setPersonas] = useEstadoCrono<Record<number, number>>(proyecto.id, 'personas', {});
  const [hitos, setHitos] = useEstadoCrono<Record<number, string>>(proyecto.id, 'hitos', {});
  const [plazo, setPlazo] = useEstadoCrono(proyecto.id, 'plazo', '');
  const [objetivo, setObjetivo] = useEstadoCrono<ObjetivoCrono>(proyecto.id, 'objetivo', 'manual');
  const [maxPersonas, setMaxPersonas] = useEstadoCrono(proyecto.id, 'maxPersonas', '30');
  const [predecesoras, setPredecesoras] = useEstadoCrono<Record<number, number[]>>(proyecto.id, 'predecesoras', {});
  const [duraciones, setDuraciones] = useEstadoCrono<Record<number, number>>(proyecto.id, 'duraciones', {});
  const [inicios, setInicios] = useEstadoCrono<Record<number, string>>(proyecto.id, 'inicios', {});
  const [horasHombre, setHorasHombre] = useEstadoCrono<Record<number, number>>(proyecto.id, 'horasHombre', {});
  const [esperas, setEsperas] = useEstadoCrono<Record<number, number>>(proyecto.id, 'esperas', {});
  const [usarEsperas, setUsarEsperas] = useEstadoCrono(proyecto.id, 'usarEsperas', true);
  const [plazoExacto, setPlazoExacto] = useEstadoCrono(proyecto.id, 'plazoExacto', false);
  const [frentes, setFrentes] = useEstadoCrono(proyecto.id, 'frentes', '2');
  const [costoDia, setCostoDia] = useEstadoCrono(proyecto.id, 'costoDia', '');
  const [costoPersona, setCostoPersona] = useEstadoCrono(proyecto.id, 'costoPersona', '');
  const [rendimiento, setRendimiento] = useEstadoCrono(proyecto.id, 'rendimiento', '100');  // % de rendimiento de la mano de obra respecto del APU
  const [papel, setPapel] = useEstadoCrono<PapelPdf>(proyecto.id, 'papel', 'carta');
  const [escalaPdf, setEscalaPdf] = useEstadoCrono<EscalaPdf>(proyecto.id, 'escalaPdf', 'auto');
  const [orientacion, setOrientacion] = useEstadoCrono<OrientacionPdf>(proyecto.id, 'orientacion', 'horizontal');
  const [repetirNombres, setRepetirNombres] = useEstadoCrono(proyecto.id, 'repetirNombres', false);  // por defecto, hojas para pegar: las que continúan llevan solo el Gantt
  const [opcionesForm, setOpcionesForm] = usePapelFormularios();  // el diseño elegido es el mismo de B-1 y B-2
  const diseno = opcionesForm.diseno === DISENO_CLASICO ? null : opcionesForm.diseno;  // Clásico = el cronograma de siempre
  const [plan, setPlan] = useState<PlanPdfOut | null>(null);  // cuántas hojas saldrán con las opciones elegidas
  const [resultado, setResultado] = useEstadoCrono<CronogramaOut | null>(proyecto.id, 'resultado', null);
  const firmaProyecto = `${proyecto.total ?? ''}|${proyecto.modulos.length}|${proyecto.modulos.reduce((n, m) => n + m.items.length, 0)}`;
  const [firmaCalculada, setFirmaCalculada] = useEstadoCrono(proyecto.id, 'firmaCalculada', '');  // cómo estaba el presupuesto cuando se calculó
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [deLaIa, setDeLaIa] = useState('');  // título de la sugerencia de la IA cargada (hasta calcular)

  // Una sugerencia de la IA llena el formulario con SUS parámetros (los que mandó); la persona los ve y pulsa «Calcular cronograma».
  useEffect(() => {
    if (!sugerencia) return;
    const f = formularioDeSugerencia(sugerencia.s.parametros);
    if (f.inicio !== undefined) setInicio(f.inicio);
    if (f.horas !== undefined) setHoras(f.horas);
    if (f.personasDef !== undefined) setPersonasDef(f.personasDef);
    if (f.calendario !== undefined) setCalendario(f.calendario);
    if (f.diasLab !== undefined) setDiasLab(f.diasLab);
    if (f.secuencia !== undefined) setSecuencia(f.secuencia);
    if (f.plazo !== undefined) setPlazo(f.plazo);
    if (f.objetivo !== undefined) setObjetivo(f.objetivo);
    if (f.maxPersonas !== undefined) setMaxPersonas(f.maxPersonas);
    if (f.frentes !== undefined) setFrentes(f.frentes);
    if (f.costoDia !== undefined) setCostoDia(f.costoDia);
    if (f.costoPersona !== undefined) setCostoPersona(f.costoPersona);
    if (f.rendimiento !== undefined) setRendimiento(f.rendimiento);
    setDeLaIa(sugerencia.s.titulo);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sugerencia?.n]);

  // Vista previa de hojas: se recalcula al cambiar papel, orientación, escala o el cronograma (el servidor decide, igual que al imprimir).
  useEffect(() => {
    if (!resultado || resultado.actividades.length === 0) { setPlan(null); return; }
    let vigente = true;
    const espera = window.setTimeout(() => {
      api.planPdfCronograma(proyecto.id, { ...cuerpo(), papel, escala: escalaPdf, orientacion, repetir_nombres: repetirNombres, diseno, cronograma: resultado })
        .then((p) => { if (vigente) setPlan(p); })
        .catch(() => { if (vigente) setPlan(null); });
    }, 350);
    return () => { vigente = false; window.clearTimeout(espera); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultado, papel, escalaPdf, orientacion, repetirNombres, diseno, proyecto.id]);

  function cuerpo(cambios?: Cambios): CronogramaIn {
    const tipoPlazo: TipoPlazo = calendario === 'corridos' ? 'calendario' : 'habiles';
    const h = numero(horas);
    const obj = cambios?.objetivo ?? objetivo;
    const m = METODOS.find((x) => x.valor === obj) ?? METODOS[METODOS.length - 1];
    const auto = m.personas === 'auto';  // en este método el programa decide las personas y el tope
    const p = auto ? 1 : Math.floor(numero(personasDef));
    if (!(h > 0 && h <= 24)) throw new Error('Las horas de jornada deben estar entre 1 y 24.');
    if (!(p >= 1)) throw new Error('Las personas por actividad deben ser al menos 1.');
    const hitosUsados = cambios?.hitos ?? hitos;
    const seq = m.secuencia === 'auto' ? 'logica_constructiva' : (cambios?.secuencia ?? secuencia);
    const nFrentes = cambios?.frentes ?? Math.floor(numero(frentes));
    if (seq === 'frentes_de_trabajo' && !(nFrentes >= 1)) throw new Error('El número de frentes debe ser al menos 1.');
    if (calendario === 'habiles' && diasLab.length === 0) throw new Error('Marca al menos un día laboral de la semana.');
    const plazoTxt = cambios?.plazo ?? plazo;
    const plazoNum = plazoTxt.trim() === '' ? null : Number(plazoTxt.replace(',', '.'));
    if (plazoNum !== null && !(Number.isInteger(plazoNum) && plazoNum >= 1)) throw new Error('El plazo máximo debe ser un número entero de días (1 o más), o déjalo vacío.');
    const tope = m.tope === 'tu' ? Math.floor(numero(maxPersonas)) : 30;
    if (!(tope >= 1)) throw new Error('El tope de personas por actividad debe ser al menos 1.');
    // lo escrito vale en la moneda del proyecto; el cálculo trabaja en bolivianos
    const cDia = costoDia.trim() === '' ? 0 : aBolivianos(numero(costoDia));
    const cPersona = costoPersona.trim() === '' ? 0 : aBolivianos(numero(costoPersona));
    if (!(cDia >= 0) || !(cPersona >= 0)) throw new Error('Los costos deben ser números de 0 en adelante.');
    if (m.plazo === 'requerido' && plazoNum === null) throw new Error(`Para el método «${m.titulo}» escribe el plazo máximo de la obra.`);
    if (obj === 'menor_costo' && !(cDia > 0)) throw new Error('Para el método «Por costo» escribe el costo por día de obra (gastos generales diarios).');
    const rend = cambios?.rendimiento ?? numero(rendimiento);
    if (!(rend >= 10 && rend <= 300)) throw new Error('El rendimiento de la mano de obra debe estar entre 10 % y 300 % (100 % = como dice el APU).');
    return {
      rendimiento_pct: rend,
      plazo_maximo: plazoNum,
      tipo_plazo: tipoPlazo,  // el plazo se cuenta en los días del calendario elegido
      objetivo: obj,
      max_personas: tope,
      costo_indirecto_dia: cDia,
      costo_por_persona: cPersona,
      fecha_inicio: inicio || null,
      horas_jornada: h,
      personas_por_defecto: p,
      trabaja_sabados: diasLab.includes(5),
      calendario,
      dias_laborales: [...diasLab].sort((a, b) => a - b),
      feriados: calendario === 'corridos' ? [] : feriados.split(/[\s,;]+/).filter((t) => /^\d{4}-\d{2}-\d{2}$/.test(t)),
      secuencia: seq,
      frentes: nFrentes >= 1 ? nFrentes : 1,
      personas: auto ? {} : (cambios?.personas ?? personas),
      predecesoras: seq === 'logica_constructiva' ? (cambios?.predecesoras ?? predecesoras) : {},
      duraciones: cambios?.duraciones ?? duraciones,
      inicios: cambios?.inicios ?? inicios,
      horas_hombre: cambios?.horasHombre ?? horasHombre,
      esperas: cambios?.esperas ?? esperas,
      usar_esperas_pliego: cambios?.usarEsperas ?? usarEsperas,
      plazo_exacto: cambios?.plazoExacto ?? plazoExacto,
      hitos: Object.fromEntries(Object.entries(hitosUsados).filter(([, f]) => f)) as Record<number, string>,
    };
  }

  // si ya se había calculado, se recalcula solo con las mismas opciones y el presupuesto de hoy
  useEffect(() => {
    if (!resultado && ALMACEN.get(proyecto.id)?.get('calculado')) void calcular();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    const opciones = ALMACEN.get(proyecto.id);
    if (!resultado || !opciones) return;
    opciones.set('calculado', true);
    const guardar = Object.fromEntries([...opciones].filter(([k]) => k !== 'resultado' && k !== 'firmaCalculada'));
    void api.guardarOpcionesCronograma(proyecto.id, guardar).catch(() => undefined);
  }, [proyecto.id, resultado]);

  async function calcular(cambios?: Cambios) {
    try {
      setError('');
      setOcupado(true);
      const nuevo = await api.cronograma(proyecto.id, cuerpo(cambios));
      if (cambios?.objetivo) setObjetivo(cambios.objetivo);
      if (cambios?.rendimiento) setRendimiento(String(cambios.rendimiento));
      if (cambios?.plazo !== undefined) setPlazo(cambios.plazo);
      if (cambios?.secuencia) setSecuencia(cambios.secuencia);
      if (cambios?.frentes) setFrentes(String(cambios.frentes));
      if (cambios?.predecesoras) setPredecesoras(cambios.predecesoras);
      if (cambios?.personas) setPersonas(cambios.personas);
      if (cambios?.duraciones) setDuraciones(cambios.duraciones);
      if (cambios?.inicios) setInicios(cambios.inicios);
      if (cambios?.horasHombre) setHorasHombre(cambios.horasHombre);
      if (cambios?.esperas) setEsperas(cambios.esperas);
      if (cambios?.usarEsperas !== undefined) setUsarEsperas(cambios.usarEsperas);
      if (cambios?.plazoExacto !== undefined) setPlazoExacto(cambios.plazoExacto);
      setResultado(nuevo);
      setDeLaIa('');
      setFirmaCalculada(firmaProyecto);
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  async function descargarExcel() {
    try {
      setError('');
      setOcupado(true);
      const blob = await api.exportar(proyecto.id, cuerpo());
      descargar(blob, nombreArchivo(`cronograma-${proyecto.nombre}`, 'xlsx'));
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  async function abrirPdf() {
    try {
      setError('');
      setOcupado(true);
      await api.abrirPdfCronograma(proyecto.id, { ...cuerpo(), papel, escala: escalaPdf, orientacion, repetir_nombres: repetirNombres, diseno, cronograma: resultado });
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  /** Un cambio en la tabla. Si las personas eran automáticas, se pasa a «Manual» conservando las calculadas. */
  function editar(cambios: Cambios) {
    const fijas = resultado?.automatico
      ? { objetivo: 'manual' as const, secuencia: 'logica_constructiva' as const,
          personas: { ...Object.fromEntries(resultado.actividades.map((a) => [a.item_id, a.personas])), ...cambios.personas } }
      : {};
    void calcular({ ...cambios, ...fijas });
  }

  const sin = <T,>(mapa: Record<number, T>, id: number) => { const { [id]: _quitado, ...resto } = mapa; return resto; };
  /** Vaciar una celda (valor null) vuelve al dato calculado. */
  const con = <T,>(mapa: Record<number, T>, id: number, valor: T | null) => (valor === null ? sin(mapa, id) : { ...mapa, [id]: valor });

  function cambiarNumero(a: ActividadCronoOut, campo: 'personas' | 'dias' | 'hh', texto: string) {
    const n = texto.trim() === '' ? null : numero(texto);
    if (n !== null && !(n > 0 && (campo === 'hh' || Number.isInteger(n)))) {
      setError(campo === 'hh' ? 'Las horas-hombre deben ser un número mayor que 0.' : 'Escribe un número entero de 1 o más.');
      return;
    }
    if (campo === 'hh') editar({ horasHombre: con(horasHombre, a.item_id, n) });
    // personas y días se calculan uno a partir del otro: fijar uno suelta el otro
    else if (campo === 'dias') editar({ duraciones: con(duraciones, a.item_id, n) });
    else editar({ personas: con(personas, a.item_id, n), duraciones: sin(duraciones, a.item_id) });
  }

  /** Cambiar el fin = cambiar los días: se cuentan los días de trabajo entre el inicio y la nueva fecha. */
  function cambiarFin(a: ActividadCronoOut, fin: string) {
    if (!fin) { editar({ duraciones: sin(duraciones, a.item_id) }); return; }
    const libres = new Set(feriados.split(/[\s,;]+/));
    let n = 0;
    for (let t = ms(a.inicio); t <= ms(fin) && n < 5000; t += 86400000) {
      const d = new Date(t);
      if (calendario === 'corridos' || (diasLab.includes((d.getUTCDay() + 6) % 7) && !libres.has(d.toISOString().slice(0, 10)))) n += 1;
    }
    const total = n - (a.duracion_total - a.duracion_dias);  // la espera de curado no es trabajo
    if (total < 1) { setError('El fin debe dejar al menos un día de trabajo después del inicio.'); return; }
    editar({ duraciones: { ...duraciones, [a.item_id]: total } });
  }

  /** El usuario escribe N° de ítem («3, 5»); se traducen a ids. Vacío = sin predecesoras. */
  function cambiarPredecesoras(a: ActividadCronoOut, texto: string) {
    if (!resultado) return;
    const porNumero = new Map(resultado.actividades.map((x) => [x.numero, x.item_id]));
    const numeros = texto.split(/[\s,;]+/).filter(Boolean).map(Number);
    const malo = numeros.find((n) => !Number.isInteger(n) || !porNumero.has(n));
    if (malo !== undefined) {
      setError(`«${Number.isNaN(malo) ? texto : malo}» no es un ítem programado. Escribe los N° de ítem separados por coma, por ejemplo: 3, 5.`);
      return;
    }
    const ids = [...new Set(numeros.map((n) => porNumero.get(n)!))].filter((id) => id !== a.item_id);
    const igual = ids.length === a.predecesoras_definidas.length && ids.every((id) => a.predecesoras_definidas.includes(id));
    if (igual) return;
    editar({ predecesoras: { ...predecesoras, [a.item_id]: ids }, secuencia: 'logica_constructiva' });
  }

  function restaurarPredecesoras(itemId: number) {
    const { [itemId]: _quitada, ...resto } = predecesoras;
    void calcular({ predecesoras: resto });
  }

  function cambiarHito(moduloId: number, valor: string) {
    if ((hitos[moduloId] ?? '') === valor) return;
    const nuevo = { ...hitos, [moduloId]: valor };
    setHitos(nuevo);
    void calcular({ hitos: nuevo });
  }

  const unidadPlazo = calendario === 'corridos' ? 'días calendario' : 'días hábiles';
  const metodo = METODOS.find((x) => x.valor === objetivo) ?? METODOS[METODOS.length - 1];
  const auto = metodo.personas === 'auto';
  const numeroDe = new Map((resultado?.actividades ?? []).map((x) => [x.item_id, x.numero]));
  const hayEditadas = (resultado?.actividades ?? []).some((x) => x.predecesora_manual);
  const hayAjustes = [duraciones, inicios, horasHombre, esperas].some((m) => Object.keys(m).length > 0);
  /** Celda de fecha: calendario si la obra tiene fecha; si no, el número de día. */
  const celdaFecha = (a: ActividadCronoOut, etiqueta: string, iso: string, fijada: boolean, guardar: (v: string) => void) => (
    <div className={fijada ? 'crono-fijada' : undefined}>
      {sinFecha && resultado ? (
        <Celda etiqueta={`${etiqueta} de ${a.nombre} (día)`} valor={String(dias(resultado.fecha_inicio, iso) + 1)}
               guardar={(t) => guardar(Number(t) >= 1 ? new Date(ms(resultado.fecha_inicio) + (Math.floor(Number(t)) - 1) * 86400000).toISOString().slice(0, 10) : '')} />
      ) : <CampoFecha etiqueta={`${etiqueta} de ${a.nombre}`} valor={iso} alConfirmar={(v) => { if (v !== iso) guardar(v); }} />}
    </div>
  );
  const conCostos = numero(costoDia || '0') > 0 || numero(costoPersona || '0') > 0;
  const sinFecha = !!resultado?.sin_fecha;
  const enCalendario = resultado?.calendario === 'corridos';  // plazo en días calendario: sin «hábiles» ni horas
  const fd = (s: string | null) => (s && resultado ? (sinFecha ? `Día ${dias(resultado.fecha_inicio, s) + 1}` : dmy(s)) : '—');
  const total = resultado?.fecha_fin ? dias(resultado.fecha_inicio, resultado.fecha_fin) + 1 : 1;
  const escala = resultado?.fecha_fin
    ? (sinFecha ? marcasDeSemana(total) : marcasDeMes(resultado.fecha_inicio, resultado.fecha_fin, total)) : [];
  const pct = (n: number) => `${Math.min(Math.max(n, 0), 100)}%`;

  return (
    <div className="crono">
      {deLaIa && <p className="mensaje" role="status">Cargué los parámetros de la sugerencia de la IA «{deLaIa}». Revísalos y pulsa «Calcular cronograma»; hasta entonces no cambió nada.</p>}
      <div className="crono-acciones crono-barra-herramientas">
        <label>Método{' '}
          <select value={objetivo} disabled={ocupado} onChange={(e) => setObjetivo(e.target.value as ObjetivoCrono)}>
            {METODOS.map((m) => <option key={m.valor} value={m.valor}>{m.titulo}</option>)}
          </select>
        </label>
        <button type="button" className="boton primario" disabled={ocupado} onClick={() => void calcular()}>
          {ocupado ? 'Calculando…' : 'Calcular cronograma'}
        </button>
        {!proyecto.es_plantilla && <HacerConIa proyecto={proyecto} onActualizar={() => {}} tarea="cronograma" tareas={['cronograma']} onSugerencia={onSugerencia} />}
        {hayEditadas && (
          <button type="button" className="boton" disabled={ocupado} onClick={() => void calcular({ predecesoras: {} })}>
            Restaurar predecesoras propuestas
          </button>
        )}
        {hayAjustes && (
          <button type="button" className="boton" disabled={ocupado} onClick={() => void calcular({ duraciones: {}, inicios: {}, horasHombre: {}, esperas: {} })}>
            Quitar mis cambios de la tabla
          </button>
        )}
        <button type="button" className="boton" disabled={ocupado} onClick={() => void descargarExcel()}>
          Descargar Excel con cronograma
        </button>
        <button type="button" className="boton" disabled={ocupado} onClick={() => void abrirPdf()}>
          Abrir PDF (diseño Project)
        </button>
      </div>
      <fieldset className="crono-params" disabled={ocupado}>
        <legend>Datos del método «{metodo.titulo}»</legend>
        <p className="crono-nota crono-ancho-total">{metodo.para}</p>
        <label className="crono-repetir crono-ancho-total">
          <input type="checkbox" checked={usarEsperas}
                 onChange={(e) => { if (resultado) void calcular({ usarEsperas: e.target.checked }); else setUsarEsperas(e.target.checked); }} />
          Aplicar las esperas del pliego (curado, fraguado). Puedes cambiarlas por ítem en la columna «Espera».
        </label>
        <label className={metodo.plazo === 'requerido' && !plazo.trim() ? 'crono-campo falta' : 'crono-campo'}>
          <span>Plazo de la obra <small>({unidadPlazo}, {metodo.plazo === 'requerido' ? 'obligatorio' : 'opcional: solo avisa si cumple'})</small></span>
          <input inputMode="numeric" value={plazo} placeholder="Ej.: 33" onChange={(e) => setPlazo(e.target.value)} />
        </label>
        <div className="crono-campo" role="radiogroup" aria-label="Cómo se usa el plazo">
          <span>¿Qué significa ese plazo?</span>
          {[false, true].map((exacto) => (
            <label key={String(exacto)} className="crono-repetir">
              <input type="radio" name="plazo-exacto" checked={plazoExacto === exacto}
                     onChange={() => { if (resultado) void calcular({ plazoExacto: exacto }); else setPlazoExacto(exacto); }} />
              {exacto ? 'Exacto: la obra debe durar justo eso' : 'Máximo: puede terminar antes'}
            </label>
          ))}
        </div>
        <label className="crono-campo">
          <span>Rendimiento de la mano de obra <small>(%, 100 = como dice el APU; bájalo para alargar la obra)</small></span>
          <input inputMode="decimal" value={rendimiento} placeholder="100" onChange={(e) => setRendimiento(e.target.value)} />
        </label>
        <label className={metodo.personas === 'auto' ? 'crono-campo bloqueado' : 'crono-campo'}>
          <span>Personas por actividad{metodo.personas === 'auto' && <span className="crono-auto">automático</span>}
            {metodo.personas === 'tu' && metodo.valor !== 'manual' && <small> (punto de partida)</small>}</span>
          <input inputMode="numeric" value={auto ? (resultado?.automatico ? 'calculadas (ver tabla)' : 'se calculan') : personasDef}
                 disabled={auto} readOnly={auto} onChange={(e) => setPersonasDef(e.target.value)} />
        </label>
        {metodo.tope !== 'no' && (
          <label className={metodo.tope === 'auto' ? 'crono-campo bloqueado' : 'crono-campo'}>
            <span>Máx. personas por actividad{metodo.tope === 'auto' && <span className="crono-auto">automático</span>}</span>
            <input inputMode="numeric"
                   value={metodo.tope === 'auto' ? (resultado?.automatico ? String(resultado.max_personas_usado) : 'se calcula') : maxPersonas}
                   disabled={metodo.tope === 'auto'} readOnly={metodo.tope === 'auto'} onChange={(e) => setMaxPersonas(e.target.value)} />
          </label>
        )}
        <label className={metodo.secuencia === 'auto' ? 'crono-campo crono-ancho bloqueado' : 'crono-campo crono-ancho'}>
          <span>Secuencia{metodo.secuencia === 'auto' && <span className="crono-auto">automático: lógica constructiva</span>}</span>
          <select value={metodo.secuencia === 'auto' ? 'logica_constructiva' : secuencia} disabled={metodo.secuencia === 'auto'}
                  onChange={(e) => setSecuencia(e.target.value as Secuencia)}>
            {SECUENCIAS.map((x) => <option key={x.valor} value={x.valor}>{x.titulo}</option>)}
          </select>
        </label>
        {metodo.secuencia === 'tu' && secuencia === 'frentes_de_trabajo' && (
          <label className="crono-campo">
            <span>Número de frentes</span>
            <input inputMode="numeric" value={frentes} onChange={(e) => setFrentes(e.target.value)} />
          </label>
        )}
        {metodo.costos === 'requerido' ? (
          <>
            <label className={!(numero(costoDia || '0') > 0) ? 'crono-campo falta' : 'crono-campo'}>
              <span>Costo por día de obra <small>({simbolo()}, gastos generales; obligatorio)</small></span>
              <input inputMode="decimal" value={costoDia} placeholder="Ej.: 1500" onChange={(e) => setCostoDia(e.target.value)} />
            </label>
            <label className="crono-campo">
              <span>Costo por persona adicional <small>({simbolo()}, opcional)</small></span>
              <input inputMode="decimal" value={costoPersona} placeholder="Ej.: 300" onChange={(e) => setCostoPersona(e.target.value)} />
            </label>
          </>
        ) : (
          <details className="crono-ancho-total crono-costos-op">
            <summary>Costos (opcional): para comparar el costo de cada opción</summary>
            <div className="crono-params-int">
              <label className="crono-campo">
                <span>Costo por día de obra <small>({simbolo()}, gastos generales)</small></span>
                <input inputMode="decimal" value={costoDia} placeholder="Ej.: 1500" onChange={(e) => setCostoDia(e.target.value)} />
              </label>
              <label className="crono-campo">
                <span>Costo por persona adicional <small>({simbolo()})</small></span>
                <input inputMode="decimal" value={costoPersona} placeholder="Ej.: 300" onChange={(e) => setCostoPersona(e.target.value)} />
              </label>
            </div>
          </details>
        )}
      </fieldset>

      {error && <p className="mensaje error" role="alert">{error}</p>}

      {resultado && firmaCalculada !== firmaProyecto && (
        <p className="mensaje" role="status">El presupuesto cambió después de calcular este cronograma. Pulsa «Calcular cronograma» para actualizarlo.</p>
      )}

      {resultado && (
        <>
          {resultado.fecha_fin ? (
            <div className="crono-resumen">
              <div><span>Inicio</span><strong>{sinFecha ? 'Día 1' : fd(resultado.fecha_inicio)}</strong></div>
              <div><span>Fin</span><strong>{sinFecha ? `Día ${total}` : fd(resultado.fecha_fin)}</strong></div>
              <div><span>Duración</span><strong>{resultado.dias_calendario} días calendario</strong>
                <small>{enCalendario ? 'todos los días' : `${resultado.dias_habiles} días hábiles · ${resultado.horas_jornada} h por día`}</small></div>
              {resultado.frentes > 0 && (
                <div><span>Personal necesario</span><strong>{resultado.personal_total} personas</strong>
                  <small>{resultado.frentes} {resultado.frentes === 1 ? 'frente' : 'frentes'}</small></div>
              )}
              <div><span>Personas a la vez (máx.)</span><strong>{resultado.pico_personas}</strong></div>
              {resultado.automatico && (
                <div><span>Tope por actividad</span><strong>{resultado.max_personas_usado}</strong><small>calculado automáticamente</small></div>
              )}
              <div><span>Actividades</span><strong>{resultado.actividades.length}</strong></div>
              {resultado.plazo_maximo !== null && resultado.cumple_plazo !== null && (
                <div className={resultado.cumple_plazo ? 'crono-plazo bien' : 'crono-plazo mal'}>
                  <span>{plazoExacto ? 'Plazo exacto' : 'Plazo máximo'}</span>
                  <strong>{resultado.cumple_plazo ? 'Cumple' : 'No cumple'}</strong>
                  <small>{resultado.plazo_maximo} {resultado.tipo_plazo === 'habiles' ? 'días hábiles' : 'días calendario'}</small>
                </div>
              )}
            </div>
          ) : (
            <p className="crono-nota">Todavía no hay actividades que programar.</p>
          )}
          {resultado.actividades.length > 0 && (
            <>
              <p className="crono-ayuda">Escribe en cualquier celda con borde y pulsa Enter. Lo que cambies queda resaltado; vacía la celda para volver al cálculo. Estos cambios no modifican el presupuesto.</p>
              <p className="crono-leyenda" aria-hidden="true">
                <span><i className="crono-muestra critica" /> Ruta crítica (sin holgura)</span>
                <span><i className="crono-muestra" /> Con holgura</span>
                <span><i className="crono-muestra espera" /> Espera obligatoria (curado, fraguado)</span>
              </p>
              <div className="crono-caja">
                <table className="crono-tabla">
                  <colgroup>
                    {[40, 240, 76, 100, 70, 70, 100, 125, 125, 70].map((w, i) => <col key={i} style={{ width: w }} />)}<col />
                  </colgroup>
                  <thead>
                    <tr>
                      <th className="c-num">N°</th>
                      <th className="c-act">Actividad</th>
                      <th className="c-der">Personas</th>
                      <th className="c-der">Horas-hombre</th>
                      <th className="c-der" title="Incluye la espera de curado o fraguado">{enCalendario ? 'Días' : 'Días háb.'}</th>
                      <th className="c-der" title="Días corridos de curado o fraguado después de terminar. 0 = sin espera">Espera (días)</th>
                      <th title="N° de los ítems que deben terminar antes, separados por coma">Predecesoras</th>
                      <th>Inicio</th>
                      <th>Fin</th>
                      <th className="c-der">Holgura</th>
                      <th className="c-gantt">
                        <div className="crono-escala" aria-hidden="true">
                          {escala.map((m) => <span key={m.clave} style={{ left: pct(m.izq) }}>{m.texto}</span>)}
                        </div>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {resultado.modulos.map((m) => {
                      const acts = resultado.actividades.filter((a) => a.modulo_id === m.id);
                      if (acts.length === 0) return null;
                      return (
                        <FilasModulo key={m.id}>
                          <tr className="crono-modulo">
                            <td colSpan={11}>
                              <div className="crono-modulo-info">
                                <strong>{m.codigo}</strong> <span>{m.nombre}</span>
                                <span className="tenue"> · {fd(m.inicio)} – {fd(m.fin)}</span>
                                {!sinFecha && <label className="crono-hito">
                                  Hito (fecha límite)
                                  <CampoFecha etiqueta={`Hito de ${m.nombre ?? 'la etapa'}`} valor={m.hito ?? ''} alConfirmar={(v) => cambiarHito(m.id, v)} />
                                </label>}
                                {m.atraso_dias > 0 && <span className="crono-chip mal">atraso: {m.atraso_dias} días{enCalendario ? '' : ' hábiles'}</span>}
                                {!sinFecha && m.hito && m.atraso_dias === 0 && <span className="crono-chip bien">cumple el hito</span>}
                              </div>
                            </td>
                          </tr>
                          {acts.map((a) => (
                            <tr key={a.item_id} title={a.nota || undefined}>
                              <td className="c-num">{a.etiqueta || a.numero}</td>
                              <td className="c-act">
                                {a.nombre}
                                {resultado.frentes > 1 && a.frente > 0 && <span className="crono-chip frente"> F{a.frente}</span>}
                                {a.fase && <span className="crono-chip fase">{a.fase}</span>}
                              </td>
                              <td><Celda etiqueta={`Personas en ${a.nombre}`} valor={String(a.personas)} fijada={a.item_id in personas && !resultado.automatico}
                                         guardar={(t) => cambiarNumero(a, 'personas', t)} /></td>
                              <td><Celda etiqueta={`Horas-hombre de ${a.nombre}`} valor={a.horas_hombre} fijada={a.item_id in horasHombre}
                                         guardar={(t) => cambiarNumero(a, 'hh', t)} /></td>
                              <td title={a.espera_dias > 0 ? `${a.duracion_dias} de trabajo + ${a.duracion_total - a.duracion_dias} de espera (curado/fraguado)` : undefined}>
                                <Celda etiqueta={`Días de trabajo de ${a.nombre}`} valor={String(a.duracion_dias)} fijada={a.item_id in duraciones}
                                       guardar={(t) => cambiarNumero(a, 'dias', t)} />
                              </td>
                              <td><Celda etiqueta={`Días de espera de ${a.nombre}`} valor={String(a.espera_dias)} fijada={a.item_id in esperas}
                                         guardar={(t) => {
                                           const n = t.trim() === '' ? null : numero(t);
                                           if (n !== null && !(Number.isInteger(n) && n >= 0 && n <= 365)) { setError('La espera va de 0 a 365 días.'); return; }
                                           void calcular({ esperas: con(esperas, a.item_id, n) });
                                         }} /></td>
                              <td className="crono-celda-pred">
                                <input className={a.predecesora_manual ? 'crono-pred editada' : 'crono-pred'}
                                       style={{ width: a.predecesora_manual ? 'calc(100% - 30px)' : '100%' }}
                                       placeholder="—" aria-label={`Predecesoras de ${a.nombre} (N° de ítem)`}
                                       key={`${a.item_id}-${a.predecesoras_definidas.join('.')}-${a.predecesoras.join('.')}`}
                                       defaultValue={(resultado.secuencia_usada === 'logica_constructiva' ? a.predecesoras_definidas : a.predecesoras).map((id) => numeroDe.get(id)).join(', ')}
                                       onBlur={(e) => { if (e.target.value !== e.target.defaultValue) cambiarPredecesoras(a, e.target.value); }}
                                       onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
                                {a.predecesora_manual && (
                                  <button type="button" className="crono-restaurar" title="Volver a la propuesta"
                                          aria-label={`Restaurar predecesoras de ${a.nombre}`} onClick={() => restaurarPredecesoras(a.item_id)}>↺</button>
                                )}
                              </td>
                              <td>{celdaFecha(a, 'Inicio', a.inicio, a.item_id in inicios, (v) => editar({ inicios: con(inicios, a.item_id, v || null) }))}</td>
                              <td>{celdaFecha(a, 'Fin', a.fin_total ?? a.fin, a.item_id in duraciones, (v) => cambiarFin(a, v))}</td>
                              <td className="c-der">
                                {a.critica ? <span className="crono-chip mal">crítica</span> : `${a.holgura_dias} d`}
                              </td>
                              <td className="c-gantt">
                                {/* La barra se posiciona dentro de esta pista (position: relative), nunca respecto de la página. */}
                                <div className="crono-pista">
                                  <div
                                    className={a.critica ? 'crono-barra critica' : 'crono-barra'}
                                    style={{
                                      left: pct((dias(resultado.fecha_inicio, a.inicio) / total) * 100),
                                      width: pct(Math.min(Math.max(((dias(a.inicio, a.fin) + 1) / total) * 100, 0.8),
                                                          100 - (dias(resultado.fecha_inicio, a.inicio) / total) * 100)),
                                    }}
                                    role="img"
                                    aria-label={`${a.nombre}: del ${fd(a.inicio)} al ${fd(a.fin)}`}
                                    title={`${fd(a.inicio)} – ${fd(a.fin)}`}
                                  />
                                  {a.espera_dias > 0 && a.espera_fin && (
                                    <div
                                      className="crono-espera-barra"
                                      style={{
                                        left: pct(((dias(resultado.fecha_inicio, a.fin) + 1) / total) * 100),
                                        width: pct(Math.min((dias(a.fin, a.espera_fin) / total) * 100,
                                                            100 - ((dias(resultado.fecha_inicio, a.fin) + 1) / total) * 100)),
                                      }}
                                      role="img"
                                      aria-label={`Espera obligatoria de ${a.nombre}: hasta el ${fd(a.espera_fin)}`}
                                      title={`Espera obligatoria (curado/fraguado): ${a.espera_dias} días, del ${fd(a.fin)} al ${fd(a.espera_fin)}. Es parte de la ejecución del ítem y corre en paralelo con el resto de la obra.`}
                                    />
                                  )}
                                </div>
                              </td>
                            </tr>
                          ))}
                        </FilasModulo>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <details className="crono-bloque" open={!!resultado.forzado?.alertas.some((a) => a.nivel === 'alta')}>
            <summary><span className="crono-bloque-titulo">Avisos y opciones de tiempo</span></summary>
            <div className="crono-bloque-cuerpo">
          {resultado.forzado && (
            <Forzado f={resultado.forzado} ocupado={ocupado} aplicar={(r) => void calcular({
              ...(r.rendimiento !== null ? { rendimiento: r.rendimiento } : {}),
              ...(r.objetivo !== null ? { objetivo: r.objetivo } : {}),
              ...(r.plazo !== null && r.objetivo !== 'equilibrado' ? { plazo: String(r.plazo) } : {}),
            })} />
          )}
          {resultado.plazo_info && (
            <div className="crono-limites">
              <p>
                <strong>¿Entre qué duraciones se puede mover la obra?</strong> Con el rendimiento actual ({resultado.rendimiento_pct.toLocaleString('es-BO')} %),
                no baja de <strong>{resultado.plazo_info.mas_corto}</strong> ni sube de <strong>{resultado.plazo_info.mas_largo}</strong> {resultado.plazo_info.unidad}:
                el mínimo es con el tope de personas por actividad y el máximo con una sola persona por actividad.
              </p>
              {!plazoExacto && resultado.plazo_maximo !== null && resultado.plazo_maximo > resultado.plazo_info.mas_largo && (
                <p>
                  Tu plazo ({resultado.plazo_maximo} {resultado.plazo_info.unidad}) es mayor que lo que dura la obra con la gente mínima, así que la obra termina antes.
                  {resultado.plazo_info.rendimiento_sugerido !== null
                    ? <> Para que ocupe el plazo puedes bajar el rendimiento de la mano de obra (más horas por el mismo trabajo): con <strong>{resultado.plazo_info.rendimiento_sugerido} %</strong> dura cerca de {resultado.plazo_maximo}. No cambia los precios del presupuesto.{' '}
                      <button type="button" className="boton" disabled={ocupado} onClick={() => void calcular({ rendimiento: resultado.plazo_info!.rendimiento_sugerido! })}>
                        Aplicar {resultado.plazo_info.rendimiento_sugerido} % y recalcular
                      </button></>
                    : ' Con un rendimiento mínimo del 10 % tampoco se llega: amplía el plazo o reduce las horas de jornada.'}
                </p>
              )}
              {resultado.rendimiento_pct !== 100 && (
                <button type="button" className="boton" disabled={ocupado} onClick={() => void calcular({ rendimiento: 100 })}>Volver al 100 %</button>
              )}
            </div>
          )}
          {resultado.frentes_detalle.length > 0 && (
            <div className="crono-opciones">
              <h3>Frentes y cuadrillas</h3>
              <div className="crono-caja-chica">
                <table className="crono-tabla-opc">
                  <thead>
                    <tr>
                      <th>Frente</th><th className="c-der">Cuadrilla (personas)</th><th className="c-der">Ítems</th><th>N° de ítems, en orden</th>
                      <th className="c-der">Horas-hombre</th><th className="c-der">{enCalendario ? 'Días' : 'Días hábiles'}</th><th>Inicio</th><th>Fin</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resultado.frentes_detalle.map((f) => (
                      <tr key={f.frente}>
                        <td><strong>F{f.frente}</strong></td>
                        <td className="c-der">{f.personas}</td>
                        <td className="c-der">{f.actividades}</td>
                        <td className="crono-lista-num">{f.numeros.join(', ')}</td>
                        <td className="c-der">{Number(f.horas_hombre).toLocaleString('es-BO', { maximumFractionDigits: 0 })}</td>
                        <td className="c-der">{f.dias_habiles}</td>
                        <td>{fd(f.inicio)}</td>
                        <td>{fd(f.fin)}</td>
                      </tr>
                    ))}
                    <tr className="sel">
                      <td>Total</td><td className="c-der">{resultado.personal_total}</td>
                      <td className="c-der">{resultado.actividades.length}</td><td colSpan={5}>personas a contratar (una cuadrilla por frente)</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p className="crono-ayuda">Cada frente hace sus ítems uno tras otro; los frentes trabajan a la vez. Revisa que no haya dependencias técnicas entre ítems de frentes distintos.</p>
            </div>
          )}
          {resultado.escenarios.length > 1 && (
            <div className="crono-opciones">
              <h3>Opciones de tiempo{conCostos ? ' y costo' : ''}</h3>
              <div className="crono-caja-chica">
                <table className="crono-tabla-opc">
                  <thead>
                    <tr>
                      <th>Opción</th><th className="c-der">Días calendario</th>{!enCalendario && <th className="c-der">Días hábiles</th>}<th>Fin</th>
                      <th className="c-der">Personas a la vez</th><th className="c-der">Personal necesario</th>
                      {conCostos && <th className="c-der">Costo plazo + personas ({simbolo()})</th>}
                      {resultado.plazo_maximo !== null && <th>Plazo</th>}
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {resultado.escenarios.map((e) => (
                      <tr key={e.clave} className={e.seleccionado ? 'sel' : undefined}>
                        <td>{e.titulo}</td>
                        <td className="c-der">{e.dias_calendario}</td>
                        {!enCalendario && <td className="c-der">{e.dias_habiles}</td>}
                        <td>{fd(e.fecha_fin)}</td>
                        <td className="c-der">{e.pico_personas}</td>
                        <td className="c-der">{e.personal_total}</td>
                        {conCostos && <td className="c-der">{bs(e.costo_total)}</td>}
                        {resultado.plazo_maximo !== null && (
                          <td>{e.cumple_plazo === null ? '—' : e.cumple_plazo ? <span className="crono-chip bien">cumple</span> : <span className="crono-chip mal">no cumple</span>}</td>
                        )}
                        <td className="c-der">
                          {e.seleccionado
                            ? <span className="tenue">en uso</span>
                            : <button type="button" className="boton" disabled={ocupado} onClick={() => void calcular({ objetivo: e.clave })}>Usar</button>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
          {resultado.avisos.length > 0 && (
            <ul className="crono-avisos">
              {resultado.avisos.map((a, i) => <li key={i}>{a}</li>)}
            </ul>
          )}

            </div>
          </details>

          {resultado.sin_programar.length > 0 && (
            <details className="crono-sin">
              <summary>{resultado.sin_programar.length} ítems sin programar</summary>
              <ul>
                {resultado.sin_programar.map((s) => (
                  <li key={s.item_id}><strong>Ítem {s.numero}</strong> {s.nombre} — <span className="tenue">{s.motivo}</span></li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
      <details className="crono-bloque" open={!resultado}>
        <summary>
          <span className="crono-bloque-titulo">Más ajustes del cálculo</span>
          <span className="crono-bloque-resumen">
            {metodo.titulo} · {calendario === 'corridos' ? 'días calendario' : 'días hábiles'} · {horas} h por día
          </span>
        </summary>
      <div className="crono-bloque-cuerpo">
      <p className="crono-nota">
        {calendario === 'corridos'
          ? 'La duración de cada ítem sale de la mano de obra de su APU y de las personas que lo ejecutan, en días calendario.'
          : 'La duración de cada ítem sale de la mano de obra de su APU: horas-hombre ÷ (personas × horas de jornada), en días hábiles.'}{' '}
        Solo se programan los ítems cuyo APU tiene <strong>toda</strong> su mano de obra con cantidad.
      </p>


      <fieldset className="crono-params crono-metodos" disabled={ocupado}>
        <legend>Calendario y jornada de trabajo</legend>
        <label className={calendario === 'corridos' ? 'crono-metodo sel' : 'crono-metodo'}>
          <input type="radio" name="calendario-crono" checked={calendario === 'corridos'} onChange={() => setCalendario('corridos')} />
          <strong>Días calendario</strong>
          <span>Se trabaja todos los días, sin excepción: sábados, domingos y feriados cuentan. El plazo se mide en días corridos.</span>
        </label>
        <label className={calendario === 'habiles' ? 'crono-metodo sel' : 'crono-metodo'}>
          <input type="radio" name="calendario-crono" checked={calendario === 'habiles'} onChange={() => setCalendario('habiles')} />
          <strong>Días hábiles</strong>
          <span>Tú eliges qué días de la semana se trabaja y los feriados que se descansan.</span>
        </label>
        {calendario === 'habiles' && (
          <div className="crono-campo crono-ancho-total">
            <span>Días laborales de la semana</span>
            <div className="crono-dias">
              {SEMANA.map((nombre, d) => (
                <label key={d} className={diasLab.includes(d) ? 'crono-dia sel' : 'crono-dia'}>
                  <input type="checkbox" checked={diasLab.includes(d)}
                         onChange={(e) => setDiasLab(e.target.checked ? [...diasLab, d] : diasLab.filter((x) => x !== d))} />
                  {nombre}
                </label>
              ))}
            </div>
          </div>
        )}
        <label className="crono-campo">
          <span>Inicio de obra <small>(opcional: sin fecha, el cronograma se cuenta en «Día 1, Día 2…»)</small></span>
          <CampoFecha etiqueta="Inicio de obra" valor={inicio} alCambiar={setInicio} />
        </label>
        <div className="crono-campo">
          <span>Horas de trabajo por día <small>(normal: 8; edítalo si hay horas extra o turnos)</small></span>
          <input inputMode="decimal" value={horas} onChange={(e) => setHoras(e.target.value)} />
          <div className="crono-dias">
            {JORNADAS.map((j) => (
              <button key={j.horas} type="button" className={horas === j.horas ? 'crono-dia sel' : 'crono-dia'} onClick={() => setHoras(j.horas)}>
                {j.horas} h · {j.titulo}
              </button>
            ))}
          </div>
        </div>
        {calendario === 'habiles' && (
          <label className="crono-campo crono-ancho">
            <span>Feriados <small>(AAAA-MM-DD, separados por coma o espacio)</small></span>
            <input value={feriados} placeholder="2026-12-25, 2027-01-01" onChange={(e) => setFeriados(e.target.value)} />
          </label>
        )}
        <p className="crono-nota crono-ancho-total">
          El nombre de la empresa (contratista), el logo, el encabezado y el pie del PDF salen de <strong>Configuración</strong> y del
          <strong> Diseño de formularios</strong>, igual que en el B-1 y el B-2.
        </p>
        {calendario === 'habiles' && <p className="crono-nota crono-ancho-total">
          Las horas por día valen para los dos calendarios: la duración de cada ítem es horas-hombre ÷ (personas × horas por día).
          Más horas por día (extras o doble turno) acortan los días, pero no cambian las horas-hombre del APU.
        </p>}
      </fieldset>
      </div>
      </details>

      <details className="crono-bloque">
        <summary>
          <span className="crono-bloque-titulo">Opciones de impresión (PDF)</span>
          <span className="crono-bloque-resumen">{papel} · {orientacion} · Gantt {escalaPdf.replace('_', ' ')}</span>
        </summary>
      <div className="crono-bloque-cuerpo">
      <div className="crono-impresion">
        <label>Papel del PDF{' '}
          <select value={papel} onChange={(e) => setPapel(e.target.value as PapelPdf)}>
            <option value="carta">Carta (21,6 × 27,9 cm)</option>
            <option value="oficio">Oficio (21,6 × 33 cm)</option>
            <option value="a4">A4 (21 × 29,7 cm)</option>
            <option value="a3">A3 (29,7 × 42 cm)</option>
            <option value="tabloide">Tabloide 11 × 17 pulg.</option>
          </select>
        </label>
        <label>Orientación{' '}
          <select value={orientacion} onChange={(e) => setOrientacion(e.target.value as OrientacionPdf)}>
            <option value="horizontal">Horizontal (apaisada)</option>
            <option value="auto">Automática (la que use menos hojas)</option>
            <option value="vertical">Vertical</option>
          </select>
        </label>
        <SelectorDiseno valor={opcionesForm.diseno} onCambiar={(clave) => setOpcionesForm({ ...opcionesForm, diseno: clave })} />
        <label>Escala del Gantt{' '}
          <select value={escalaPdf} onChange={(e) => setEscalaPdf(e.target.value as EscalaPdf)}>
            <option value="auto">Automática (una hoja si se lee bien; si no, varias)</option>
            <option value="una_hoja">Todo en una hoja (se ajusta al ancho y al alto)</option>
            <option value="meses">Por meses (obras largas: cada mes con su nombre, en varias hojas)</option>
            <option value="semanas">Por semanas (más detalle: cada semana con su fecha, en varias hojas)</option>
            <option value="dias">Por días (el máximo detalle: cada día numerado, en más hojas)</option>
          </select>
        </label>
        <label className="crono-repetir" title="Para armar una «súper hoja»: la primera hoja lleva la tabla y las que continúan solo el Gantt a todo el ancho, con la escala y las filas a la misma altura, así se recortan y se pegan de lado. Desmárcalo si prefieres que cada hoja lleve también los nombres de las tareas.">
          <input type="checkbox" checked={!repetirNombres} onChange={(e) => setRepetirNombres(!e.target.checked)} />
          Hojas para pegar (las que continúan llevan solo el Gantt, sin nombres de tareas)
        </label>
        {plan && <PlanHojas plan={plan} escala={escalaPdf} orientacionPedida={orientacion} repetir={repetirNombres} />}
        <details className="crono-consejos">
          <summary>Consejos para imprimir cronogramas largos</summary>
          <ul>
            <li>Un papel más grande (Oficio, A3 o Tabloide) reparte el plazo en menos hojas; en una impresora común, Carta o A4 y la escala «Por semanas». La orientación «Automática» elige horizontal o vertical según cuál use menos hojas.</li>
            <li>Con plazos de más de ~90 días, «Automática» reparte el Gantt en hojas seguidas. Cada hoja dice en el pie su columna y su fila, y «Continúa en la hoja siguiente».</li>
            <li>Para armar una «súper hoja», deja marcado «Hojas para pegar»: solo la primera lleva la tabla; las demás, el Gantt con la escala y las filas a la misma altura. Pega a tope, recortando el margen blanco que dejó la impresora.</li>
            <li>Para pegar en pared o plano, en el visor del PDF imprime con «Tamaño real» (sin «Ajustar a la página») para no perder la escala.</li>
            <li>Para presentar, usa «Todo en una hoja» solo si el plazo es corto; si no, las barras quedan muy finas.</li>
            <li>El Excel ya sale configurado para imprimir a un ancho de página, con el encabezado repetido en cada hoja.</li>
          </ul>
        </details>
      </div>
      </div>
      </details>
    </div>
  );
}

/** Celda editable: guarda al salir o con Enter; Escape deshace. */
function Celda({ etiqueta, valor, fijada, guardar }: { etiqueta: string; valor: string; fijada?: boolean; guardar: (texto: string) => void }) {
  return (
    <input key={valor} className={fijada ? 'crono-celda fijada' : 'crono-celda'} inputMode="decimal" aria-label={etiqueta} defaultValue={valor}
           onFocus={(e) => e.currentTarget.select()}
           onBlur={(e) => { if (e.target.value !== valor) guardar(e.target.value); }}
           onKeyDown={(e) => {
             if (e.key === 'Escape') e.currentTarget.value = valor;
             if (e.key === 'Enter' || e.key === 'Escape') e.currentTarget.blur();
           }} />
  );
}

/** Marcas de mes para la escala del diagrama: una por cada día 1 dentro del rango (más la fecha de inicio). */
function marcasDeMes(inicio: string, fin: string, total: number): { clave: string; texto: string; izq: number }[] {
  const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  const marcas: { clave: string; texto: string; izq: number }[] = [];
  const [a, m] = inicio.split('-').map(Number);
  const ultimo = ms(fin);
  let anio = a;
  let mes = m - 1;
  let primera = true;
  for (let guardia = 0; guardia < 240; guardia++) {
    const iso = primera ? inicio : `${anio}-${String(mes + 1).padStart(2, '0')}-01`;
    if (ms(iso) > ultimo) break;
    const texto = `${MESES[mes]}${primera ? ` ${String(anio).slice(2)}` : ''}`;  // el año solo en la primera marca
    marcas.push({ clave: iso, texto, izq: (dias(inicio, iso) / total) * 100 });
    primera = false;
    mes += 1;
    if (mes > 11) { mes = 0; anio += 1; }
  }
  // si la marca del inicio y la del primer mes quedan casi encimadas, se deja la del mes
  if (marcas.length > 1 && marcas[1].izq - marcas[0].izq < 6) {
    marcas.shift();
    marcas[0].texto = `${marcas[0].texto} ${String(marcas[0].clave.slice(2, 4))}`;
  }
  return marcas;
}

/** Agrupa las filas de un módulo sin agregar elementos al DOM. */
function FilasModulo({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

/** Escala del diagrama sin fecha de inicio: una marca por semana («S1», «S2»…), más espaciada si la obra es larga. */
function marcasDeSemana(total: number): { clave: string; texto: string; izq: number }[] {
  const semanas = Math.ceil(total / 7);
  const paso = Math.max(1, Math.ceil(semanas / 12));
  const marcas: { clave: string; texto: string; izq: number }[] = [];
  for (let w = 0; w < semanas; w += paso) marcas.push({ clave: `s${w}`, texto: `S${w + 1}`, izq: ((w * 7) / total) * 100 });
  return marcas;
}


const NOMBRE_ESCALA: Record<PlanPdfOut['escala'], string> = { una_hoja: 'comprimida a una hoja', meses: 'por meses', semanas: 'por semanas', dias: 'por días' };

/** Dice cuántas hojas saldrán con las opciones elegidas y cómo armarlas; avisa cuando una opción no cambia nada o no hace lo que parece. */
function PlanHojas({ plan, escala, orientacionPedida, repetir }: { plan: PlanPdfOut; escala: EscalaPdf; orientacionPedida: OrientacionPdf; repetir: boolean }) {
  const notas: string[] = [];
  if (plan.columnas === 1 && plan.escala !== 'una_hoja' && plan.gantt_ocupa_pct < 85) {
    const pt = plan.puntos_por_dia.toString().replace('.', ',');
    notas.push(`Con esta escala fija cada día mide ${pt} pt, así que tus ${plan.dias_totales} días ocupan solo el ${plan.gantt_ocupa_pct} % del ancho del Gantt. Para aprovechar toda la hoja usa «Todo en una hoja»; las escalas por semanas y por días sirven para plazos largos repartidos en hojas.`);
  }
  if (plan.escala === 'una_hoja' && plan.texto_pct < 100 && plan.filas === 1) {
    notas.push(`Para que las ${plan.filas_tabla} filas entren en una sola hoja, todo el contenido se reduce al ${plan.texto_pct} % de su tamaño normal.${plan.texto_pct < 65 ? ' El texto queda pequeño: un papel más grande o la orientación vertical lo mejoran.' : ''}`);
  }
  if (escala === 'una_hoja' && plan.filas > 1) {
    notas.push(`No entra en una sola hoja: ${plan.filas_tabla} filas son demasiadas incluso reduciendo el contenido al ${plan.texto_pct} % (el mínimo que se lee). Usa un papel más grande (A3, Tabloide) o la orientación vertical.`);
  }
  if (orientacionPedida === 'auto' && plan.orientacion === 'vertical') notas.push('Se eligió vertical porque así sale en menos hojas.');
  if (plan.escala === 'una_hoja' && plan.dias_totales > 90) notas.push(`Los ${plan.dias_totales} días van comprimidos en una sola hoja (${plan.puntos_por_dia.toString().replace('.', ',')} puntos por día): las barras salen finas. Para un plazo largo conviene «Por semanas» y pegar las hojas.`);
  return (
    <div className="crono-plan" aria-live="polite">
      <p>
        <b>Saldrán {plan.hojas} {plan.hojas === 1 ? 'hoja' : 'hojas'}</b>
        {plan.hojas > 1 && <> ({plan.columnas} de ancho × {plan.filas} de alto)</>} · {plan.orientacion === 'vertical' ? 'vertical' : 'horizontal'} · escala {NOMBRE_ESCALA[plan.escala]}.
      </p>
      {plan.hojas > 1 && (
        <p className="tenue">
          Para armarlas: cada hoja dice en el pie su {plan.columnas > 1 && plan.filas > 1 ? 'columna y su fila' : plan.columnas > 1 ? 'columna' : 'fila'}.{' '}
          {plan.columnas > 1 && `Pega las columnas de izquierda a derecha${plan.filas > 1 ? ' y las filas de arriba abajo' : ''}${!repetir ? '; sin los nombres repetidos, el Gantt sigue continuo' : ''}.`}
          {plan.columnas === 1 && 'Pega las hojas una debajo de otra, de arriba abajo.'}
        </p>
      )}
      {notas.map((n) => <p key={n} className="tenue crono-plan-nota">{n}</p>)}
    </div>
  );
}
