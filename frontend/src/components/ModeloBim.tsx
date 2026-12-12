import { HacerConIa } from './ia/HacerConIa';
import './modeloBim.css';
import { lazy, Suspense, useCallback, useEffect, useRef, useState, type ChangeEvent } from 'react';
import { api, mensajeDe } from '../api';
import { importarIfcDesdeNavegador, type Progreso } from '../bim/importarIfc';
import type { ComparacionBimOut, ModeloBimOut, ProyectoOut } from '../types';
import { ComparacionBim } from './ComparacionBim';
import { DetalleModeloBim } from './DetalleModeloBim';
import { VincularBim, type InicialVinculo } from './VincularBim';
import { confirmar } from '../avisos';

// three.js pesa ~550 KB: el visor se descarga solo cuando alguien abre la sección «Visor 3D».
const VisorBim = lazy(() => import('./VisorBim').then((m) => ({ default: m.VisorBim })));

const formatoEntero = new Intl.NumberFormat('es-BO');
const MB = 1024 * 1024;
const ARCHIVO_GRANDE = 150 * MB; // a partir de aquí se avisa que puede faltar memoria en equipos modestos

const fecha = (iso: string) => new Date(iso).toLocaleString('es-BO', { dateStyle: 'short', timeStyle: 'short' });

/** Lo que dice la barra según la fase. «Leyendo» no tiene porcentaje: abrir el archivo es lo que más tarda y no se puede medir. */
function textoProgreso(p: Progreso): string {
  if (p.fase === 'terminando') return 'Terminando…';
  if (p.total === 0) return 'Leyendo el archivo en este computador…';
  if (p.fase === 'leyendo') return `Modelo leído: ${formatoEntero.format(p.total)} elementos. Empezando a guardarlos…`;
  return `Guardando elementos: ${formatoEntero.format(p.enviados)} de ${formatoEntero.format(p.total)}`;
}

type Seccion = 'modelos' | 'comparar' | 'visor';
const SECCIONES: { id: Seccion; titulo: string }[] = [
  { id: 'modelos', titulo: 'Modelos' },
  { id: 'comparar', titulo: 'Comparar con el B-1' },
  { id: 'visor', titulo: 'Visor 3D' },
];

export function ModeloBim({ proyecto, onActualizar }: { proyecto: ProyectoOut; onActualizar: (p: ProyectoOut) => void }) {
  const pid = proyecto.id;
  const [modelos, setModelos] = useState<ModeloBimOut[] | null>(null);
  const [seleccionado, setSeleccionado] = useState<number | null>(null);
  const [progreso, setProgreso] = useState<(Progreso & { archivo: string; tamano: number }) | null>(null);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const cancelar = useRef<AbortController | null>(null);
  const [seccion, setSeccion] = useState<Seccion>('modelos');
  const [visorUsado, setVisorUsado] = useState(false); // el visor se monta la primera vez que se abre y luego solo se oculta (conserva el modelo cargado)
  const [comparacion, setComparacion] = useState<ComparacionBimOut | null>(null);
  const [vincular, setVincular] = useState<InicialVinculo | null>(null);

  const cargar = useCallback(async () => {
    try {
      setModelos(await api.modelosBim(pid));
    } catch (e) {
      setError(mensajeDe(e));
      setModelos([]);
    }
  }, [pid]);

  const cargarComparacion = useCallback(async () => {
    try {
      setComparacion(await api.comparacionBim(pid));
    } catch (e) {
      setError(mensajeDe(e));
    }
  }, [pid]);

  useEffect(() => { void cargar(); }, [cargar]);
  // La comparación se calcula al entrar en esa sección y cada vez que cambian los modelos o los ítems del proyecto.
  const firmaItems = proyecto.modulos.map((m) => m.items.map((i) => `${i.id}:${i.cantidad_texto ?? ''}:${i.unidad}`).join(',')).join('|');
  useEffect(() => { if (seccion !== 'modelos') void cargarComparacion(); }, [seccion, cargarComparacion, modelos, firmaItems]);
  useEffect(() => { if (seccion === 'visor') setVisorUsado(true); }, [seccion]);
  // Salir del proyecto cancela una importación en curso (y el modelo a medias se borra del servidor).
  useEffect(() => () => cancelar.current?.abort(), []);
  // Recargar o cerrar la pestaña a mitad de una importación la tiraría: se pregunta antes.
  const importando = progreso !== null;
  useEffect(() => {
    if (!importando) return;
    const avisar = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  }, [importando]);

  async function elegirArchivo(ev: ChangeEvent<HTMLInputElement>) {
    const archivo = ev.target.files?.[0];
    ev.target.value = ''; // permite elegir el mismo archivo otra vez
    if (!archivo) return;
    setError('');
    setInfo('');
    const nombre = archivo.name.toLowerCase();
    if (!nombre.endsWith('.ifc')) {
      setError(nombre.endsWith('.ifczip')
        ? 'Los archivos .ifczip todavía no se pueden leer aquí: descomprímelo y elige el .ifc.'
        : 'Elige un archivo con extensión .ifc.');
      return;
    }
    const ac = new AbortController();
    cancelar.current = ac;
    setProgreso({ archivo: archivo.name, tamano: archivo.size, fase: 'leyendo', enviados: 0, total: 0 });
    try {
      const r = await importarIfcDesdeNavegador(archivo, pid, (p) => setProgreso({ ...p, archivo: archivo.name, tamano: archivo.size }), ac.signal);
      await cargar();
      setSeleccionado(r.modelo.id);
      setInfo(`«${archivo.name}» importado: ${formatoEntero.format(r.modelo.elementos)} elementos.`
        + (r.descartadas ? ` ${formatoEntero.format(r.descartadas)} cantidades con valores inválidos no se importaron.` : ''));
    } catch (e) {
      if (ac.signal.aborted) setInfo('Importación cancelada. No quedó nada guardado.');
      else setError(mensajeDe(e));
    } finally {
      cancelar.current = null;
      setProgreso(null);
    }
  }

  async function quitar(m: ModeloBimOut) {
    if (!(await confirmar({ titulo: 'Quitar el modelo', mensaje: `¿Quitar el modelo «${m.archivo}» del proyecto? Se borran sus elementos, cantidades y los vínculos con ítems (tu archivo .ifc no se toca).`, peligro: true, aceptar: 'Quitar' }))) return;
    try {
      setError('');
      setInfo('');
      await api.borrarModeloBim(pid, m.id);
      if (seleccionado === m.id) setSeleccionado(null);
      await cargar();
    } catch (e) {
      setError(mensajeDe(e));
    }
  }

  const listos = (modelos ?? []).filter((m) => m.estado === 'listo');
  const abierto = modelos?.find((m) => m.id === seleccionado) ?? null;
  const pct = progreso && progreso.total > 0 ? Math.round((progreso.enviados / progreso.total) * 100) : null;

  return (
    <section className="bim">
      {progreso && (
        <div className="panel bim-progreso" role="status">
          <div className="bim-progreso-texto"><strong>{progreso.archivo}</strong> <span className="tenue">({(progreso.tamano / MB).toFixed(1)} MB)</span></div>
          <div className={pct === null ? 'bim-barra indeterminada' : 'bim-barra'} role="progressbar" aria-label="Avance de la importación"
               aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct ?? undefined}>
            <div style={pct === null ? undefined : { width: `${pct}%` }} />
          </div>
          <div className="tenue">{textoProgreso(progreso)}{pct !== null && progreso.fase === 'enviando' ? ` (${pct} %)` : ''}</div>
          {progreso.tamano > ARCHIVO_GRANDE && (
            <p className="mensaje bim-grande">Es un archivo grande: leerlo necesita bastante memoria libre en este computador. Si la pestaña se cierra sola, prueba en un equipo con más memoria.</p>
          )}
          <div className="acciones">
            <button type="button" className="boton" onClick={() => cancelar.current?.abort()}>Cancelar</button>
            <span className="tenue">No cierres ni recargues esta página hasta que termine.</span>
          </div>
        </div>
      )}

      {listos.length > 0 && !proyecto.es_plantilla && (
        <div className="acciones">
          <HacerConIa proyecto={proyecto} onActualizar={(p) => { onActualizar(p); void cargarComparacion(); }} tarea="bim" tareas={['bim']} />
          <span className="tenue">La IA propone vincular elementos del modelo con ítems; tú apruebas. Nunca cambia las cantidades del presupuesto.</span>
        </div>
      )}

      <div className="pestanas bim-secciones" role="tablist" aria-label="Secciones del modelo BIM">
        {SECCIONES.map((x) => (
          <button key={x.id} type="button" role="tab" aria-selected={seccion === x.id} className={seccion === x.id ? 'pestana activa' : 'pestana'} onClick={() => setSeccion(x.id)}>{x.titulo}</button>
        ))}
      </div>

      {error && <p className="mensaje error" role="alert">{error}</p>}

      {seccion === 'modelos' && (
        <>
          <div className="panel">
            <h3>Modelo BIM (IFC)</h3>
            <p className="tenue bim-nota">
              Trae las cantidades de un modelo IFC. <b>El archivo se lee en este computador y no se sube:</b> solo se envían los elementos y sus
              cantidades. Esas cantidades <b>no cambian el presupuesto</b>: sirven para compararlas con el B-1 en la sección «Comparar con el B-1».
            </p>
            <div className="acciones">
              <label className={importando ? 'boton primario bim-elegir deshabilitado' : 'boton primario bim-elegir'}>
                Elegir archivo .ifc…
                <input type="file" accept=".ifc" disabled={importando} onChange={(e) => void elegirArchivo(e)} data-testid="archivo-ifc" />
              </label>
            </div>
            {info && <p className="mensaje" role="status">{info}</p>}
          </div>

          {modelos === null ? <p className="tenue">Cargando…</p> : modelos.length === 0 ? (
            !progreso && <p className="tenue">Este proyecto todavía no tiene modelos. Elige un archivo .ifc para empezar.</p>
          ) : (
            <div className="tabla-caja">
              <table className="bim-tabla bim-lista">
                <thead><tr><th>Archivo</th><th>Esquema</th><th className="num">Elementos</th><th>Importado</th><th>Avisos</th><th /></tr></thead>
                <tbody>
                  {modelos.map((m) => {
                    const incompleto = m.estado !== 'listo';
                    const graves = m.avisos.filter((a) => a.nivel !== 'informacion').length;
                    return (
                      <tr key={m.id} className={m.id === seleccionado ? 'bim-fila-activa' : undefined}>
                        <td><strong>{m.archivo}</strong></td>
                        <td>{m.esquema ?? '—'}</td>
                        <td className="num">{formatoEntero.format(m.elementos)}</td>
                        <td className="tenue">{fecha(m.creado_en)}</td>
                        <td>
                          {incompleto ? <span className="bim-etiqueta error">Incompleto</span>
                            : graves > 0 ? <span className="bim-etiqueta aviso">{graves} {graves === 1 ? 'aviso' : 'avisos'}</span>
                            : <span className="bim-etiqueta ok">Sin avisos</span>}
                        </td>
                        <td className="acciones">
                          {!incompleto && (
                            <button type="button" className="boton chico" onClick={() => setSeleccionado(m.id === seleccionado ? null : m.id)}>
                              {m.id === seleccionado ? 'Ocultar' : 'Ver'}
                            </button>
                          )}
                          <button type="button" className="boton chico peligro" disabled={importando && incompleto} onClick={() => void quitar(m)}>Quitar</button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {abierto && abierto.estado === 'listo' && (
            <div className="panel bim-panel-detalle">
              <h3>{abierto.archivo}</h3>
              <p className="tenue bim-nota">
                {abierto.esquema ?? 'IFC'} · {formatoEntero.format(abierto.elementos)} elementos · unidad de longitud del archivo: {abierto.unidad_longitud ?? '—'}
                {' '}· leído {abierto.origen === 'navegador' ? 'en tu navegador' : 'en el servidor'}
              </p>
              <DetalleModeloBim key={abierto.id} proyectoId={pid} modelo={abierto} />
            </div>
          )}
        </>
      )}

      {seccion === 'comparar' && (
        <ComparacionBim
          proyecto={proyecto} comparacion={comparacion} modelos={listos} onCambio={cargarComparacion} onProyecto={onActualizar}
          onVincular={(item) => setVincular({ itemId: item.item_id })}
          onEditar={(v, item) => setVincular({ vinculo: { ...v, item_id: item.item_id } })}
        />
      )}

      {/* El visor se monta la primera vez y luego solo se oculta: así no hay que volver a cargar el modelo al cambiar de sección. */}
      {visorUsado && (
        <div hidden={seccion !== 'visor'}>
          <Suspense fallback={<p className="tenue">Cargando el visor 3D…</p>}>
          <VisorBim proyectoId={pid} modelos={listos} activo={seccion === 'visor'} version={comparacion}
                    onVincularSeleccion={(modeloId, globalIds) => { void cargarComparacion(); setVincular({ modeloId, filtro: { clases: [], tipos: [], niveles: [], materiales: [], global_ids: globalIds } }); }} />
          </Suspense>
        </div>
      )}

      {vincular && (
        <VincularBim
          proyectoId={pid} modelos={listos} items={items(comparacion)} inicial={vincular}
          onCerrar={() => setVincular(null)}
          onGuardado={() => { setVincular(null); void cargarComparacion(); }}
        />
      )}
    </section>
  );
}

const items = (c: ComparacionBimOut | null) => c?.items ?? [];
