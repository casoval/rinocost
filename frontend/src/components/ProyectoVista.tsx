import { Fragment, useMemo, useRef, useState } from 'react';
import { api, descargar, mensajeDe, nombreArchivo } from '../api';
import type { BibliotecaOut, ModoRecursos, ProyectoOut, ModeloCostos, RecursoProyectoOut } from '../types';
import { CeldaPrecio } from './CeldaPrecio';
import { ModeloProyecto } from './ModeloProyecto';
import { Cronograma } from './Cronograma';
import { DetalleItem } from './DetalleItem';
import { HojaB2Modal } from './HojaB2Modal';
import './hojab2.css';
import { DescargasFormularios } from './DescargasFormularios';
import { Preguntas } from './Preguntas';
import { ChipSemaforo, ResumenConfianza } from './Semaforo';

const TITULO_GRUPO = { material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo' } as const;
const formatoBs = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const formatoNum = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const bs = (v: string | null) => (v == null ? '—' : formato.format(Number(v)));
type Pestana = 'presupuesto' | 'apu' | 'precios' | 'calculo' | 'cronograma' | 'avisos';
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
  onBorrar: () => void;
}

/** Texto al pasar el mouse sobre el precio de un recurso: de dónde sale, o en qué ítems difiere. */
function origenPrecioRecurso(r: RecursoProyectoOut): string {
  if (r.estado === 'sin_precio') return 'Sin precio: escríbelo aquí y se aplica a todos los ítems que usan este recurso.';
  if (r.estado === 'varios') {
    const lineas = r.usado_en.map((u) => `Ítem ${u.item_numero}: ${u.precio == null ? 'sin precio' : formatoBs.format(Number(u.precio))}`);
    return `Precios distintos o incompletos entre ítems (usa «Unificar precios…» o escribe uno aquí).\n${lineas.join('\n')}`;
  }
  const u = r.usado_en[0];
  return `Un solo precio en ${r.usos} ${r.usos === 1 ? 'ítem' : 'ítems'}.${u?.origen_precio ? ` ${u.origen_precio}` : ''}`;
}

export function ProyectoVista({ proyecto, bibliotecas, modelos, onModelosCambiaron, onActualizar, onBorrar }: Props) {
  const [pestana, setPestana] = useState<Pestana>('presupuesto');
  const [busqueda, setBusqueda] = useState('');
  const [cerrados, setCerrados] = useState<Set<number>>(new Set());
  const [abiertos, setAbiertos] = useState<Set<number>>(new Set());
  const [hojaItem, setHojaItem] = useState<number | null>(null);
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
  const entradaEsp = useRef<HTMLInputElement>(null);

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
      onActualizar(await api.fijarPrecio(itemId, valor));
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  async function fijarPrecioRecurso(clave: string, valor: string | null) {
    try {
      setError('');
      onActualizar(await api.fijarPrecioRecurso(proyecto.id, clave, valor));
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

  const descargarExcel = () =>
    ejecutar(async () => {
      descargar(await api.exportar(proyecto.id, null), nombreArchivo(`presupuesto-${proyecto.nombre}`, 'xlsx'));
    });

  const subirEspecificaciones = (archivo: File) =>
    ejecutar(async () => onActualizar(await api.importarEspecificaciones(proyecto.id, archivo)));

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

  const pasos: { titulo: string; detalle: string; hecho: boolean; ir: () => void }[] = [
    { titulo: 'Importar el B-1', detalle: `${total} ítems`, hecho: true, ir: () => setPestana('presupuesto') },
    { titulo: 'Especificaciones', detalle: `${proyecto.items_con_especificacion} de ${total}`, hecho: proyecto.items_con_especificacion > 0, ir: () => setPestana('apu') },
    { titulo: 'Vincular APU', detalle: `${proyecto.items_con_apu} de ${total}`, hecho: total > 0 && proyecto.items_con_apu === total, ir: () => setPestana('apu') },
    { titulo: 'Completar precios', detalle: `${proyecto.items_con_precio} de ${total}`, hecho: total > 0 && proyecto.items_con_precio === total, ir: () => setPestana('precios') },
    { titulo: 'Descargar Excel', detalle: 'Presupuesto final', hecho: false, ir: () => void descargarExcel() },
  ];
  const actual = pasos.findIndex((p) => !p.hecho);

  const PESTANAS: { id: Pestana; titulo: string; insignia?: number }[] = [
    { id: 'presupuesto', titulo: 'Presupuesto' },
    { id: 'apu', titulo: 'Armar APU' },
    { id: 'precios', titulo: 'Precios', insignia: sinPrecioRec || undefined },
    { id: 'calculo', titulo: 'Cálculo' },
    { id: 'cronograma', titulo: 'Cronograma' },
    { id: 'avisos', titulo: 'Avisos', insignia: avisos.length || undefined },
  ];

  return (
    <section>
      <header className="cabecera">
        <div>
          <h2>{proyecto.nombre}</h2>
          <p className="tenue">
            {total} ítems en {proyecto.modulos.length} módulos{proyecto.archivo_b1 ? ` · ${proyecto.archivo_b1}` : ''}
          </p>
        </div>
        <div className="cabecera-der">
          <div className="acciones">
            <DescargasFormularios proyecto={proyecto} />
            <button type="button" className="boton peligro" onClick={onBorrar}>Eliminar</button>
          </div>
          <div className="total-proyecto">
            <span className="tenue">Total del proyecto</span>
            <strong>Bs {bs(proyecto.total)}</strong>
          </div>
        </div>
      </header>

      <ResumenConfianza resumen={proyecto.resumen_confianza} />

      <ol className="pasos" aria-label="Avance del presupuesto">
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
      </ol>

      {error && <p className="mensaje error" role="alert">{error}</p>}
      {info && <p className="mensaje" role="status">{info}</p>}

      <div className="pestanas" role="tablist" aria-label="Secciones del proyecto">
        {PESTANAS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={pestana === t.id}
                  className={pestana === t.id ? 'pestana activa' : 'pestana'} onClick={() => setPestana(t.id)}>
            {t.titulo}
            {t.insignia !== undefined && <span className={t.id === 'avisos' && hayError ? 'insignia error' : 'insignia'}>{t.insignia}</span>}
          </button>
        ))}
      </div>

      {pestana === 'presupuesto' && (
        <>
          {avisos.length > 0 && (
            <p className="resumen-avisos" role="status">
              Hay {avisos.length} {avisos.length === 1 ? 'aviso' : 'avisos'} de la lectura de los PDF; los ítems afectados están marcados con una barra de color.{' '}
              <button type="button" onClick={() => setPestana('avisos')}>Ver avisos</button>
            </p>
          )}
          <div className="barra">
            <input type="search" value={busqueda} onChange={(e) => setBusqueda(e.target.value)}
                   placeholder="Buscar por número o descripción" aria-label="Buscar ítems" />
            <span className="tenue">Escribe el precio unitario directo en la columna «Precio unitario»; con APU se calcula solo.</span>
          </div>
          <div className="tabla-caja">
            <table>
              <thead>
                <tr>
                  <th className="num">N°</th><th>Descripción</th><th>Unidad</th>
                  <th className="num">Cantidad</th><th className="num">Precio unitario</th><th className="num">Total (Bs)</th>
                </tr>
              </thead>
              <tbody>
                {proyecto.modulos.map((m) => {
                  const items = m.items.filter((it) => !q || String(it.numero) === q || it.descripcion.toLowerCase().includes(q));
                  if (q && items.length === 0) return null;
                  const cerrado = !q && cerrados.has(m.id);
                  return (
                    <Fragment key={m.id}>
                      <tr className="modulo">
                        <td colSpan={6}>
                          <button type="button" aria-expanded={!cerrado} onClick={() => alternar(cerrados, setCerrados, m.id)}>
                            <span>{cerrado ? '▸' : '▾'} {m.codigo || '—'}</span>
                            <span>{m.nombre}</span>
                            <span className="resumen-modulo">{m.items_con_precio}/{m.items.length} con precio · Bs {bs(m.total)}</span>
                          </button>
                        </td>
                      </tr>
                      {!cerrado && items.map((it) => {
                        const av = avisosPorItem.get(it.numero);
                        const clase = av ? (av.some((a) => a.error) ? 'marcado error' : 'marcado') : '';
                        const abierto = abiertos.has(it.id);
                        return (
                          <Fragment key={it.id}>
                            <tr className={clase} title={av?.map((a) => a.texto).join('\n')}>
                              <td className="num tenue">{it.numero}</td>
                              <td>
                                {it.descripcion}
                                {it.apu && (
                                  <span className={`chip ${it.apu.estado}`}>APU {it.apu.estado}
                                    {it.vinculo_confianza && !it.vinculo_confirmado ? ` · auto (${it.vinculo_confianza})` : ''}
                                  </span>
                                )}
                                <ChipSemaforo valor={it.semaforo} />
                                {' '}
                                <button type="button" className="enlace" aria-expanded={abierto} onClick={() => alternar(abiertos, setAbiertos, it.id)}>
                                  {abierto ? 'Ocultar' : 'Ver'} detalle
                                  {it.tiene_especificacion ? ` (${it.requisitos.length} ${it.requisitos.length === 1 ? 'recurso' : 'recursos'} del pliego)` : ''}
                                </button>
                                {it.apu && it.apu.lineas.length > 0 && (
                                  <button type="button" className="boton-hoja" title="Ver el análisis de precio unitario de este ítem (Formulario B-2)"
                                          onClick={() => setHojaItem(it.id)}>Hoja B-2</button>
                                )}
                                {hojaItem === it.id && <HojaB2Modal itemId={it.id} onCerrar={() => setHojaItem(null)} />}
                              </td>
                              <td title={it.unidad !== it.unidad_normalizada ? `Se compara como: ${it.unidad_normalizada}` : undefined}>{it.unidad}</td>
                              <td className="num">{it.cantidad_texto}</td>
                              <td className="num">
                                {it.modo_precio === 'apu' ? (
                                  <span title={it.precio_unitario == null ? 'El APU tiene líneas pendientes' : 'Calculado con el APU'}>{bs(it.precio_unitario)}</span>
                                ) : (
                                  <CeldaPrecio valor={it.precio_unitario} onGuardar={(v) => fijarPrecio(it.id, v)} />
                                )}
                              </td>
                              <td className="num">{bs(it.total)}</td>
                            </tr>
                            {abierto && (
                              <tr className="detalle">
                                <td colSpan={6}>
                                  <DetalleItem item={it} modo={modo} bibliotecaIds={bibliotecaIds} onActualizar={onActualizar} />
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}

      {pestana === 'apu' && (
        <div className="dos-columnas">
          <section className="panel">
            <h3>1. Especificaciones del pliego</h3>
            <p className="tenue nota">
              Se asignan a cada ítem por su número. Dicen qué recursos pide el pliego, no cuánto; las cantidades quedan pendientes.
              {proyecto.items_con_especificacion > 0 && ` Ya hay ${proyecto.items_con_especificacion} de ${total} ítems con especificación.`}
            </p>
            <button type="button" className="boton" disabled={ocupado} onClick={() => entradaEsp.current?.click()}>
              {proyecto.items_con_especificacion ? 'Reemplazar especificaciones (PDF)' : 'Importar especificaciones (PDF)'}
            </button>
            <input ref={entradaEsp} type="file" accept="application/pdf,.pdf" hidden
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) void subirEspecificaciones(f); e.target.value = ''; }} />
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
                <strong>Manual:</strong> el sistema no decide nada. Abre cada ítem en «Presupuesto» → «Ver detalle»: allí puedes buscar un ítem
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
          <p className="tenue">Aún no hay recursos. Vincula los APU primero (pestaña «Armar APU») y aquí podrás ponerles precio.</p>
        ) : (
          <section className="panel">
            <h3>Precios de los recursos ({proyecto.recursos.length}{sinPrecioRec ? ` · ${sinPrecioRec} sin precio completo` : ''})</h3>
            <p className="tenue nota">
              Cada recurso se usa en varios ítems. Escribe su precio una sola vez (sin IVA) y se aplica en todos los APU del proyecto donde aparezca.
            </p>
            <p className="nota">
              <button type="button" className="boton" onClick={() => void unificarRecursos()}>Unificar precios de recursos repetidos</button>{' '}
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
                        <tr><th>Recurso</th><th>Unidad</th><th>Usado en</th><th className="num">Precio (Bs)</th></tr>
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
                                  <CeldaPrecio valor={r.precio} grupo="recurso" ancho={104} etiqueta={`Precio de ${r.nombre}`}
                                               onGuardar={(v) => fijarPrecioRecurso(r.clave, v)} />
                                  {r.estado === 'varios' && <div className="tenue">precios distintos o incompletos</div>}
                                </td>
                              </tr>
                              {abierto && (
                                <tr className="uso-fila">
                                  <td colSpan={4}>
                                    <table className="tabla-apu uso-tabla">
                                      <thead>
                                        <tr><th>Ítem</th><th className="num">Cantidad</th><th className="num">Precio (Bs)</th><th className="num">Importe (Bs)</th><th><span className="solo-lector">Confianza</span></th></tr>
                                      </thead>
                                      <tbody>
                                        {r.usado_en.map((u) => (
                                          <tr key={u.linea_id} className={u.importe == null ? 'pendiente' : ''}>
                                            <td><b>{u.item_numero}</b> {u.item_descripcion}</td>
                                            <td className="num" title={u.origen_cantidad ? `Cantidad — ${u.origen_cantidad}` : undefined}>{u.cantidad == null ? '—' : `${formatoNum.format(Number(u.cantidad))} ${u.unidad}`}</td>
                                            <td className="num" title={u.origen_precio ? `Precio — ${u.origen_precio}` : undefined}>{u.precio == null ? '—' : formatoBs.format(Number(u.precio))}</td>
                                            <td className="num" title="Cantidad × precio de esta línea, sin indirectos.">{u.importe == null ? '—' : formatoBs.format(Number(u.importe))}</td>
                                            <td><ChipSemaforo valor={u.confianza} /></td>
                                          </tr>
                                        ))}
                                      </tbody>
                                      {r.importe_total != null && (
                                        <tfoot><tr><td colSpan={3} className="num">Total del recurso en el proyecto</td><td className="num">{formatoBs.format(Number(r.importe_total))}</td><td /></tr></tfoot>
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
          <ModeloProyecto proyecto={proyecto} modelos={modelos} onActualizar={onActualizar} onModelosCambiaron={onModelosCambiaron} />
        </>
      )}

      {pestana === 'cronograma' && <Cronograma proyecto={proyecto} />}

      {pestana === 'avisos' && (
        <ul className="alertas">
          {proyecto.alertas.length === 0 ? (
            <li><b className="ok">Sin avisos.</b> Las dos lecturas del PDF coinciden.</li>
          ) : (
            proyecto.alertas.map((a) => (
              <li key={a.id} className={a.nivel}>
                <b>{ROTULO[a.nivel]}{ORIGEN_ALERTA[a.origen]}:</b> {a.mensaje}
              </li>
            ))
          )}
        </ul>
      )}
    </section>
  );
}
