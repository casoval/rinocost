import { AreaNombre } from './AreaNombre';
import { CampoFecha } from './CampoFecha';
import { meses } from '../fechas';
import { Fragment, useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { api, mensajeDe, urlExportarBiblioteca, URL_PLANTILLA } from '../api';
import type { ApuBibDetalleOut, ApuResumenOut, BibliotecaOut, GrupoOut, ItemUsoOut, LineaBibOut, ModeloCostos, RecursoBibOut, ResultadoBusqueda, TipoBusqueda, TipoRecurso, UnidadOut } from '../types';
import { CalculoItem } from './CalculoItem';
import { BuscadorBiblioteca } from './BuscadorBiblioteca';
import { IntercambioBiblioteca } from './IntercambioBiblioteca';
import { importe, monedaDeEntrada, nombreMoneda, textoEditable } from '../moneda';
import { Monto, SegundaMoneda } from './Monto';
import './bibliotecas.css';
import { Ventana } from './Ventana';
import { confirmar, pedirTexto } from '../avisos';

const TIPOS: { id: TipoRecurso; plural: string; singular: string }[] = [
  { id: 'material', plural: 'Materiales', singular: 'material' },
  { id: 'mano_obra', plural: 'Mano de obra', singular: 'mano de obra' },
  { id: 'equipo', plural: 'Equipo', singular: 'equipo' },
];
const CLAVE_MODELO = 'rinocost.biblioteca.modelo';
/** Lo último que eligió la persona (solo una comodidad: si el navegador no deja guardar, no pasa nada). */
const modeloGuardado = () => { try { return window.localStorage.getItem(CLAVE_MODELO) ?? ''; } catch { return ''; } };
const guardarModelo = (v: string) => { try { window.localStorage.setItem(CLAVE_MODELO, v); } catch { /* sin almacenamiento */ } };
const ORIGENES = ['manual', 'medido', 'calculado', 'similar', 'comunitario', 'referencial', 'biblioteca'];
// Se dibujan pocas filas a la vez: cada fila trae varios campos editables y dibujar cientos de golpe se siente pesado.
const LOTE_ITEMS = 40;
const PASO_MAS = 100;  // no hay «Mostrar todos»: dibujar miles de filas a la vez cuelga el navegador
const MAX_USOS = 200;
const LOTE_RECURSOS = 40;
const MAX_SUGERENCIAS = 50;
const PAGINA_ITEMS = 500;  // los ítems llegan por páginas: la primera se ve enseguida y el resto sigue en segundo plano
type CambiosRecurso = Parameters<typeof api.edCambiarRecurso>[1];
/** Un precio de la biblioteca (en bolivianos) tal como se edita en la moneda que ve la persona: lo que escribe se interpreta en esa moneda. */
const enMoneda = (t: string | null): string => (t == null ? '' : monedaDeEntrada() ? textoEditable(t).replace(',', '.') : t);

/** Campo de texto/número que guarda al salir (blur) solo si cambió. */
function Campo({ valor, onGuardar, etiqueta, num, ancho, lista, placeholder, largo }: {
  valor: string; onGuardar: (v: string) => void; etiqueta: string; num?: boolean; ancho?: string; lista?: string; placeholder?: string; largo?: boolean;
}) {
  const [v, setV] = useState(valor);
  useEffect(() => setV(valor), [valor]);
  if (largo) return (
    <AreaNombre aria-label={etiqueta} value={v} className="campo area-nombre" onChange={(e) => setV(e.target.value)}
      onBlur={() => { if (v.trim() !== valor.trim()) onGuardar(v.trim()); }} />
  );
  return (
    <input aria-label={etiqueta} value={v} list={lista} placeholder={placeholder} inputMode={num ? 'decimal' : undefined}
      className={num ? 'campo-num' : 'campo'} style={ancho ? { width: ancho } : undefined}
      onChange={(e) => setV(num ? e.target.value.replace(',', '.') : e.target.value)}
      onBlur={() => { if (v.trim() !== valor.trim()) onGuardar(v.trim()); }}
      onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
  );
}

interface Props { biblioteca: BibliotecaOut; bibliotecas: BibliotecaOut[]; modelos: ModeloCostos[]; onVolver: () => void; onCambio: () => void;
  /** false mientras se está en otra vista: el editor sigue montado (con sus ítems ya cargados) pero oculto. */
  activo?: boolean;
  destino?: Destino | null; onDestinoUsado?: () => void; onIrBiblioteca?: (bibliotecaId: number, d: Destino) => void }

export type Destino = { tipo: TipoBusqueda; id: number };

export function EditorBiblioteca({ biblioteca, bibliotecas, modelos, onVolver, onCambio, activo = true, destino, onDestinoUsado, onIrBiblioteca }: Props) {
  const bid = biblioteca.id;
  const otras = bibliotecas.filter((b) => b.id !== bid);
  const opcionesModelo = modelos.filter((m) => m.clave && m.clave !== 'predefinido:costo_directo');
  const [modeloClave, setModeloClave] = useState(() => { const g = modeloGuardado(); return opcionesModelo.some((m) => m.clave === g) ? g : ''; });
  const modeloActual = opcionesModelo.find((m) => m.clave === modeloClave);
  const [intercambio, setIntercambio] = useState(false);
  const [pestana, setPestana] = useState<'items' | TipoRecurso>('items');
  const [grupos, setGrupos] = useState<GrupoOut[]>([]);
  const [apus, setApus] = useState<ApuResumenOut[]>([]);
  const [recursos, setRecursos] = useState<RecursoBibOut[]>([]);
  const [unidades, setUnidades] = useState<UnidadOut[]>([]);
  const [grupoSel, setGrupoSel] = useState<number | 'todos' | 'sin'>('todos');
  const [abiertos, setAbiertos] = useState<number[]>([]);          // ítems desplegados en la lista (puede haber varios)
  const [ventanaId, setVentanaId] = useState<number | null>(null);  // ítem abierto en la ventana
  const [detalles, setDetalles] = useState<Record<number, ApuBibDetalleOut>>({});  // una sola copia por ítem: fila y ventana siempre coinciden
  const [buscar, setBuscar] = useState('');
  const [soloSinUnidad, setSoloSinUnidad] = useState(false);
  const [limite, setLimite] = useState(LOTE_ITEMS);  // cuántos ítems se dibujan; «Mostrar más» los amplía
  const [msg, setMsg] = useState<{ texto: string; error: boolean }>({ texto: '', error: false });

  const avisar = (texto: string, error = false) => setMsg({ texto, error });
  const fallo = (e: unknown) => avisar(mensajeDe(e), true);

  const [cargando, setCargando] = useState(false);
  const carga = useRef(0);  // número de la carga en curso: una nueva (u otro modelo) descarta la anterior
  const tocados = useRef(new Map<number, ApuResumenOut | null>());  // cambiados o borrados (null) mientras se cargaba
  const hayItems = useRef(false);

  const cargarItems = useCallback(async () => {
    const turno = ++carga.current;
    tocados.current.clear();
    const progresivo = !hayItems.current;  // la primera vez se va mostrando; después se reemplaza al final, sin parpadeo
    const conCambios = (l: ApuResumenOut[]) => l.flatMap((a) => { const t = tocados.current.get(a.id); return t === null ? [] : [t ?? a]; });
    setCargando(true);
    try {
      let todos: ApuResumenOut[] = [];
      for (let despues: number | undefined; ;) {
        const pagina = await api.edApusDe(bid, modeloClave || undefined, { despues, limite: PAGINA_ITEMS });
        if (carga.current !== turno) return;
        todos = todos.concat(pagina);
        if (pagina.length < PAGINA_ITEMS) break;
        despues = pagina[pagina.length - 1].id;
        if (progresivo) { hayItems.current = true; setApus(conCambios(todos)); }
      }
      const vistos = new Set(todos.map((a) => a.id));
      const nuevos = [...tocados.current.values()].filter((a): a is ApuResumenOut => a != null && !vistos.has(a.id));
      hayItems.current = true;
      setApus([...conCambios(todos), ...nuevos]);
    } finally {
      if (carga.current === turno) setCargando(false);
    }
  }, [bid, modeloClave]);
  useEffect(() => () => { carga.current++; }, []);  // al salir se dejan de pedir páginas

  const cargarGrupos = () => api.edGrupos(bid).then(setGrupos).catch(fallo);
  const cargarRecursos = () => api.edRecursosDe(bid).then(setRecursos).catch(fallo);
  const cargarUnidades = () => api.edUnidades().then(setUnidades).catch(fallo);
  /** Todo de nuevo: solo para lo que cambia muchas cosas a la vez (traer de un Excel o de otra biblioteca). */
  const recargar = async () => { await Promise.all([cargarGrupos(), cargarRecursos(), cargarUnidades(), cargarItems()]); };
  useEffect(() => { void cargarGrupos(); void cargarRecursos(); void cargarUnidades(); }, [bid]);
  useEffect(() => { cargarItems().catch(fallo); }, [cargarItems]);

  // Al volver desde otra vista no se vuelve a cargar todo: se recupera el scroll y, solo si pasó un rato fuera
  // (por si se cambió algo desde un proyecto), se refresca en silencio (cargarItems ya reemplaza sin parpadeo).
  const fuera = useRef<{ desde: number; scroll: number } | null>(null);
  useEffect(() => {
    if (!activo) { fuera.current = { desde: Date.now(), scroll: window.scrollY }; return; }
    const f = fuera.current;
    if (!f) return;
    fuera.current = null;
    requestAnimationFrame(() => window.scrollTo(0, f.scroll));
    if (Date.now() - f.desde > 120_000) cargarItems().catch(fallo);
  }, [activo]);  // eslint-disable-line react-hooks/exhaustive-deps

  /** Vuelve a pedir SOLO esos ítems y los pone en su sitio en la lista (o al final, si son nuevos). */
  async function refrescarItems(filtro: { ids?: number[]; recurso_id?: number }) {
    try {
      const nuevos = await api.edApusDe(bid, modeloClave || undefined, filtro);
      const porId = new Map(nuevos.map((a) => [a.id, a]));
      nuevos.forEach((a) => tocados.current.set(a.id, a));
      setApus((previos) => {
        const vistos = new Set(previos.map((a) => a.id));
        return [...previos.map((a) => porId.get(a.id) ?? a), ...(filtro.ids ? nuevos.filter((a) => !vistos.has(a.id)) : [])];
      });
    } catch (e) { fallo(e); }
  }

  useEffect(() => {
    // La ventana ampliada también se abre desde las pestañas de recursos («Se usa en»): ahí solo hace falta ese ítem.
    if (pestana !== 'items' && ventanaId == null) { setDetalles({}); return; }  // al volver de editar recursos se vuelven a leer
    const ids = pestana === 'items' ? (ventanaId != null ? [...abiertos, ventanaId] : abiertos) : [ventanaId!];
    for (const id of ids) {
      if (!detalles[id]) api.edDetalleItem(id).then((d) => setDetalles((p) => ({ ...p, [d.id]: d }))).catch(fallo);
    }
  }, [abiertos, ventanaId, pestana]);

  const unidadesDe = useMemo(() => {
    const m: Record<string, string[]> = { material: [], mano_obra: [], equipo: [], item: [] };
    unidades.forEach((u) => (m[u.tipo] ??= []).push(u.simbolo));
    return m;
  }, [unidades]);

  async function tras<T>(accion: Promise<T>) {
    try { return await accion; } catch (e) { fallo(e); return undefined; }
  }
  /** Un ítem cambió: se actualiza su fila y solo lo que ese cambio puede afectar. */
  function itemCambiado(d: ApuBibDetalleOut, afecta: { recursos?: boolean; grupos?: boolean; unidades?: boolean } = {}) {
    void refrescarItems({ ids: [d.id] });
    if (afecta.recursos) { void cargarRecursos(); onCambio(); }
    else setRecursos((rs) => rs.map((r) => (r.en_items.some((i) => i.id === d.id) ? { ...r, en_items: r.en_items.map((i) => (i.id === d.id ? { ...i, nombre: d.nombre } : i)) } : r)));
    if (afecta.grupos) void cargarGrupos();
    if (afecta.unidades || afecta.recursos) void cargarUnidades();
  }
  function itemBorrado(id: number) {
    tocados.current.set(id, null);
    setApus((l) => l.filter((a) => a.id !== id));
    void cargarRecursos(); void cargarGrupos(); onCambio();
  }
  async function crearRecurso(d: Parameters<typeof api.edCrearRecurso>[1]) {
    const nuevo = await api.edCrearRecurso(bid, d);
    setRecursos((rs) => [...rs, nuevo].sort((x, y) => x.nombre.localeCompare(y.nombre, 'es')));
    void cargarUnidades(); onCambio();
  }
  async function cambiarRecurso(id: number, cambios: CambiosRecurso) {
    const r = await api.edCambiarRecurso(id, cambios);
    // la respuesta no trae «se usa en»: se conserva lo que ya había
    setRecursos((rs) => rs.map((x) => (x.id === id ? { ...r, usos: x.usos, en_items: x.en_items, en_items_total: x.en_items_total } : x)));
    if ('unidad' in cambios) void cargarUnidades();
    if ('nombre' in cambios || 'unidad' in cambios || 'precio_referencia' in cambios) {  // se propaga a las líneas
      setDetalles({});
      await refrescarItems({ recurso_id: id });
    }
  }
  async function borrarRecurso(id: number, forzar: boolean) {
    await api.edBorrarRecurso(id, forzar);
    setRecursos((rs) => rs.filter((x) => x.id !== id));
    setDetalles({});  // las líneas quedan con su texto y precio: los costos de la lista no cambian
    onCambio();
  }
  const aplicarItem = (d: ApuBibDetalleOut | undefined, avisos = true) => {
    if (!d) return;
    setDetalles((p) => ({ ...p, [d.id]: d }));
    if (avisos && d.avisos.length) avisar(d.avisos.join(' ')); else if (avisos) setMsg({ texto: '', error: false });
  };

  const hijos = (padre: number | null) => grupos.filter((g) => g.padre_id === padre);
  const filas: { g: GrupoOut; nivel: number }[] = [];
  const recorrer = (padre: number | null, nivel: number) => hijos(padre).forEach((g) => { filas.push({ g, nivel }); recorrer(g.id, nivel + 1); });
  recorrer(null, 0);

  // el texto del filtro se aplica «diferido»: el campo responde al instante y la lista se actualiza después
  const q = useDeferredValue(buscar.trim().toLowerCase());
  const visibles = useMemo(() => apus.filter((a) =>
    (grupoSel === 'todos' || (grupoSel === 'sin' ? a.grupo_id == null : a.grupo_id === grupoSel)) &&
    (!soloSinUnidad || !a.unidad) && (!q || a.nombre.toLowerCase().includes(q) || (a.codigo ?? '').toLowerCase().includes(q))),
    [apus, grupoSel, soloSinUnidad, q]);

  useEffect(() => setLimite(LOTE_ITEMS), [buscar, grupoSel, soloSinUnidad]);  // al cambiar el filtro se vuelve al primer lote

  /** Desde la pestaña de recursos («Se usa en»): abre el ítem en la ventana ampliada, sin cambiar de pestaña ni recorrer la lista. */
  const irAItem = (id: number) => setVentanaId(id);
  const [foco, setFoco] = useState<number | null>(null);  // recurso al que se llegó desde el buscador
  const abrirDestino = (d: Destino) => {
    if (d.tipo === 'item') { setPestana('items'); setVentanaId(d.id); }
    else { setPestana(d.tipo); setFoco(d.id); }
  };
  useEffect(() => { if (destino) { abrirDestino(destino); onDestinoUsado?.(); } }, [destino]);  // eslint-disable-line react-hooks/exhaustive-deps
  const irResultado = (r: ResultadoBusqueda) => {
    const d = { tipo: r.tipo as TipoBusqueda, id: r.id };
    if (r.es_de_esta) abrirDestino(d); else onIrBiblioteca?.(r.biblioteca_id, d);
  };
  const alternar = (id: number) => setAbiertos((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]));
  const cerrarItem = (id: number) => { setAbiertos((a) => a.filter((x) => x !== id)); setVentanaId((v) => (v === id ? null : v)); };
  const posVentana = ventanaId == null ? -1 : visibles.findIndex((a) => a.id === ventanaId);
  const irVentana = (delta: number) => { const n = visibles[posVentana + delta]; if (n) setVentanaId(n.id); };
  const editorDe = (id: number) => {
    const d = detalles[id];
    if (!d) return <p className="tenue">Cargando…</p>;
    return (
      <EditorItem key={d.id} item={d} grupos={grupos} filas={filas} recursos={recursos} unidadesDe={unidadesDe} otras={otras}
        modelo={modeloActual ? { clave: modeloActual.clave!, nombre: modeloActual.nombre } : null} numero={numero.get(d.id)}
        onMensaje={avisar}
        onItem={aplicarItem} onCambiado={itemCambiado} onError={fallo}
        onBorrado={() => { cerrarItem(d.id); itemBorrado(d.id); }}
        onDuplicado={(n) => { setAbiertos((a) => [...a, n.id]); itemCambiado(n, { recursos: true, grupos: true }); }} />
    );
  };

  async function nuevoGrupo(padre: number | null) {
    const nombre = await pedirTexto({ titulo: padre == null ? 'Nuevo grupo' : 'Nuevo subgrupo', etiqueta: padre == null ? 'Nombre del grupo' : 'Nombre del subgrupo', ejemplo: padre == null ? 'p. ej. Obra gruesa' : undefined, aceptar: 'Crear' });
    if (nombre && await tras(api.edCrearGrupo(bid, nombre, padre))) void cargarGrupos();
  }
  async function nuevoItem() {
    const nombre = await pedirTexto({ titulo: 'Nuevo ítem', etiqueta: 'Nombre del ítem', aceptar: 'Crear' });
    if (!nombre) return;
    const d = await tras(api.edCrearItem(bid, { nombre, unidad: '', grupo_id: typeof grupoSel === 'number' ? grupoSel : null }));
    if (d) { itemCambiado(d, { grupos: true }); onCambio(); setAbiertos((a) => [...a, d.id]); setPestana('items'); avisar('Ítem creado. Elige su unidad y agrega materiales, mano de obra y equipo.'); }
  }
  async function renombrarBiblioteca() {
    const nombre = await pedirTexto({ titulo: 'Renombrar la biblioteca', etiqueta: 'Nuevo nombre', valor: biblioteca.nombre, aceptar: 'Guardar' });
    if (nombre && nombre !== biblioteca.nombre) { try { await api.edRenombrarBiblioteca(bid, nombre); biblioteca.nombre = nombre; onCambio(); setMsg({ texto: '', error: false }); } catch (e) { fallo(e); } }
  }

  const numero = useMemo(() => new Map(apus.map((a, i) => [a.id, i + 1])), [apus]);
  const cambiarModelo = (v: string) => { setModeloClave(v); guardarModelo(v); };
  const recursosDe = useMemo(() => {
    const m: Record<TipoRecurso, RecursoBibOut[]> = { material: [], mano_obra: [], equipo: [] };
    recursos.forEach((r) => m[r.tipo].push(r));
    return m;
  }, [recursos]);
  const conteo = (t: TipoRecurso) => recursosDe[t].length;

  return (
    <section aria-labelledby="t-ed" className="pantalla-bib editor-bib">
      <p><button type="button" className="boton" onClick={onVolver}>← Mis bibliotecas</button></p>
      <header className="cab-editor">
        <div>
          <h2 id="t-ed">{biblioteca.nombre}</h2>
          <p className="tenue">
            Cada ítem tiene solo <span className="pastilla t-material">materiales</span> <span className="pastilla t-mano_obra">mano de obra</span> y{' '}
            <span className="pastilla t-equipo">equipo</span>. Cargas sociales, impuestos, gastos generales y utilidad los pone el modelo de cálculo.
          </p>
        </div>
        <div className="acciones">
          <button type="button" className="boton" onClick={() => void renombrarBiblioteca()}>Renombrar</button>
          <a className="boton" href={URL_PLANTILLA} download>Formato de importación</a>
          <a className="boton" href={urlExportarBiblioteca(bid, modeloClave)} download title="Descarga un Excel que puedes importar en otra base">Exportar a Excel</a>
          <button type="button" className={intercambio ? 'boton primario' : 'boton'} aria-expanded={intercambio} onClick={() => setIntercambio((v) => !v)}>⇄ Traer y llevar</button>
        </div>
      </header>
      {msg.texto && <p className={msg.error ? 'mensaje error' : 'mensaje'} role={msg.error ? 'alert' : 'status'}>{msg.texto}</p>}
      {intercambio && (
        <IntercambioBiblioteca bid={bid} nombre={biblioteca.nombre} onCerrar={() => setIntercambio(false)} onMensaje={avisar}
          onCambio={() => { void recargar().then(onCambio); }} />
      )}

      <div className="pestanas" role="tablist">
        <button type="button" role="tab" aria-selected={pestana === 'items'} className={pestana === 'items' ? 'pestana t-item activa' : 'pestana t-item'} onClick={() => setPestana('items')}>
          <span className="punto" aria-hidden="true" />Ítems <span className="cuenta">{apus.length}</span>
        </button>
        {TIPOS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={pestana === t.id} className={pestana === t.id ? `pestana t-${t.id} activa` : `pestana t-${t.id}`} onClick={() => { setFoco(null); setPestana(t.id); }}>
            <span className="punto" aria-hidden="true" />{t.plural} <span className="cuenta">{conteo(t.id)}</span>
          </button>
        ))}
      </div>

      {pestana === 'items' ? (
        <div className="editor-rejilla">
          <aside className="panel-grupos" aria-label="Grupos">
            <h3>Grupos</h3>
            <ul className="lista-simple">
              <li><button type="button" className={grupoSel === 'todos' ? 'opcion activa' : 'opcion'} onClick={() => setGrupoSel('todos')}>Todos ({apus.length})</button></li>
              <li><button type="button" className={grupoSel === 'sin' ? 'opcion activa' : 'opcion'} onClick={() => setGrupoSel('sin')}>Sin grupo ({apus.filter((a) => a.grupo_id == null).length})</button></li>
              {filas.map(({ g, nivel }) => (
                <li key={g.id} style={{ paddingLeft: nivel * 14 }}>
                  <button type="button" className={grupoSel === g.id ? 'opcion activa' : 'opcion'} onClick={() => setGrupoSel(g.id)}>{g.nombre} ({g.items})</button>
                </li>
              ))}
            </ul>
            <p className="acciones">
              <button type="button" className="boton chico" onClick={() => void nuevoGrupo(null)}>+ Grupo</button>
              {typeof grupoSel === 'number' && (<>
                <button type="button" className="boton chico" onClick={() => void nuevoGrupo(grupoSel)}>+ Subgrupo</button>
                <button type="button" className="boton chico" onClick={async () => { const g = grupos.find((x) => x.id === grupoSel); const n = await pedirTexto({ titulo: 'Renombrar el grupo', etiqueta: 'Nuevo nombre', valor: g?.nombre ?? '', aceptar: 'Guardar' }); if (n) void tras(api.edCambiarGrupo(grupoSel, { nombre: n })).then(cargarGrupos); }}>Renombrar</button>
                <button type="button" className="boton chico peligro" onClick={async () => { if (await confirmar({ titulo: 'Borrar el grupo', mensaje: '¿Borrar este grupo? Sus ítems no se borran: quedan «sin grupo».', peligro: true, aceptar: 'Borrar' })) { void tras(api.edBorrarGrupo(grupoSel)).then(() => { void cargarGrupos(); void cargarItems().catch(fallo); }); setGrupoSel('todos'); } }}>Borrar</button>
              </>)}
            </p>
          </aside>

          <div>
            <BuscadorBiblioteca bid={bid} tipo="item" onIr={irResultado} bibliotecas={bibliotecas} onMensaje={avisar} onCambio={() => { void recargar().then(onCambio); }} />
            <div className="barra-costo">
              <label className="selector-costo">
                <span>Ver el costo</span>
                <select aria-label="Cómo mostrar el costo de los ítems" value={modeloClave} onChange={(e) => cambiarModelo(e.target.value)}>
                  <option value="">Solo costo directo (sin indirectos)</option>
                  {opcionesModelo.map((m) => <option key={m.clave} value={m.clave}>Con cálculo: {m.nombre}</option>)}
                </select>
              </label>
              <p className="tenue">
                {modeloActual
                  ? <>Se muestra el <strong>precio</strong> de cada ítem aplicando «{modeloActual.nombre}» (cargas sociales, gastos generales, utilidad, IT…). Abre un ítem para ver el cálculo paso a paso.</>
                  : <>Se muestra el <strong>costo directo</strong> (materiales + mano de obra + equipo). Elige un cálculo para ver cuánto quedaría con indirectos.</>}
              </p>
            </div>
            <div className="acciones barra-lista">
              <input className="campo" aria-label="Filtrar los ítems de esta biblioteca" placeholder="Filtrar los ítems de esta biblioteca por nombre o código…" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
              <label className="casilla-inline"><input type="checkbox" checked={soloSinUnidad} onChange={(e) => setSoloSinUnidad(e.target.checked)} /> Solo sin unidad ({apus.filter((a) => !a.unidad).length})</label>
              <button type="button" className="boton primario" onClick={() => void nuevoItem()}>+ Nuevo ítem</button>
            </div>
            {cargando && <p className="tenue" role="status">Cargando ítems… {apus.length > 0 && apus.length < biblioteca.total_apus ? `${apus.length} de ${biblioteca.total_apus}` : ''}</p>}
            <ul className="lista-items">
              {!cargando && visibles.length === 0 && <li className="tenue">No hay ítems aquí. Crea uno con «Nuevo ítem» o tráelos con «Traer y llevar».</li>}
              {visibles.slice(0, limite).map((a) => {
                const abierto = abiertos.includes(a.id);
                return (
                  <li key={a.id} id={`item-bib-${a.id}`} className={abierto ? 'item-fila abierto' : 'item-fila'}>
                    <div className="item-cab">
                      <button type="button" className="item-nombre" aria-expanded={abierto} onClick={() => alternar(a.id)}>
                        <span className="flecha" aria-hidden="true">{abierto ? '▾' : '▸'}</span>
                        <span className="num-item" title={`Ítem n.º ${numero.get(a.id)} de la biblioteca`}>{numero.get(a.id)}</span>
                        <span className="item-texto">
                          <strong>{a.nombre}</strong>
                          <span className="tenue">{a.codigo ? `${a.codigo} · ` : ''}{a.unidad ? <span className="chip-unidad">{a.unidad}</span> : <span className="sin-unidad">sin unidad</span>} · {a.lineas} {a.lineas === 1 ? 'línea' : 'líneas'}</span>
                        </span>
                      </button>
                      <div className="costos-fila">
                        <span className="costo"><small>Costo directo</small><strong>{importe(a.costo)}</strong></span>
                        {modeloActual && (
                          <span className="costo precio" title={`Con «${modeloActual.nombre}»`}>
                            <small>Precio</small><strong>{importe(a.precio)}</strong>
                          </span>
                        )}
                      </div>
                      <button type="button" className="boton chico" aria-label={`Abrir ${a.nombre} en una ventana`} title="Abrir en una ventana grande" onClick={() => setVentanaId(a.id)}>Ampliar ⤢</button>
                    </div>
                    {abierto && <div className="item-cuerpo">{editorDe(a.id)}</div>}
                  </li>
                );
              })}
              {visibles.length > limite && (
                <li className="tenue">
                  Se muestran {limite} de {visibles.length}.{' '}
                  <button type="button" className="boton chico" onClick={() => setLimite((l) => l + PASO_MAS)}>Mostrar {Math.min(PASO_MAS, visibles.length - limite)} más</button> Para encontrar uno, usa el buscador.
                </li>
              )}
            </ul>
            {abiertos.length > 1 && <p><button type="button" className="boton chico" onClick={() => setAbiertos([])}>Cerrar los {abiertos.length} desplegados</button></p>}
          </div>
        </div>
      ) : (
        <PestanaRecursos key={pestana} foco={foco} onQuitarFoco={() => setFoco(null)} onIr={irResultado} bid={bid} tipo={pestana} recursos={recursosDe[pestana]} unidades={unidadesDe[pestana] ?? []} otras={otras} bibliotecas={bibliotecas} numeros={numero} onIrAItem={irAItem}
          onCambio={() => { void recargar().then(onCambio); }} onCrear={crearRecurso} onCambiar={cambiarRecurso} onBorrar={borrarRecurso} onMensaje={avisar} onError={fallo} />
      )}
      {ventanaId != null && (
        <Ventana titulo={detalles[ventanaId]?.nombre ?? 'Cargando…'} posicion={posVentana >= 0 ? `Ítem ${posVentana + 1} de ${visibles.length}` : ''}
          onCerrar={() => setVentanaId(null)}
          onAnterior={posVentana > 0 ? () => irVentana(-1) : undefined}
          onSiguiente={posVentana >= 0 && posVentana < visibles.length - 1 ? () => irVentana(1) : undefined}>
          {editorDe(ventanaId)}
        </Ventana>
      )}
      {TIPOS.concat([{ id: 'item' as TipoRecurso, plural: '', singular: '' }]).map((t) => (
        <datalist key={t.id} id={`u-${t.id}`}>{(unidadesDe[t.id] ?? []).map((u) => <option key={u} value={u} />)}</datalist>
      ))}
    </section>
  );
}

function EditorItem({ item, grupos, filas, recursos, unidadesDe, otras, modelo, numero, onMensaje, onItem, onCambiado, onError, onBorrado, onDuplicado }: {
  item: ApuBibDetalleOut; grupos: GrupoOut[]; filas: { g: GrupoOut; nivel: number }[]; recursos: RecursoBibOut[]; unidadesDe: Record<string, string[]>;
  otras: BibliotecaOut[]; modelo: { clave: string; nombre: string } | null; numero?: number; onMensaje: (t: string, error?: boolean) => void;
  onItem: (d: ApuBibDetalleOut | undefined, avisos?: boolean) => void; onError: (e: unknown) => void;
  onCambiado: (d: ApuBibDetalleOut, afecta?: { recursos?: boolean; grupos?: boolean; unidades?: boolean }) => void;
  onBorrado: () => void; onDuplicado: (d: ApuBibDetalleOut) => void;
}) {
  const [destino, setDestino] = useState('');
  const [verCalculo, setVerCalculo] = useState(true);
  const guardar = async (c: { nombre?: string; unidad?: string; grupo_id?: number | null; codigo?: string; fecha?: string | null }) => {
    try { const d = await api.edCambiarItem(item.id, c); onItem(d, false); onCambiado(d, { grupos: 'grupo_id' in c, unidades: 'unidad' in c }); } catch (e) { onError(e); }
  };
  // `recursos`: al agregar o quitar una línea cambia «se usa en» (y puede nacer un recurso); al editar cantidades o precios, no
  const linea = async (f: () => Promise<ApuBibDetalleOut>, avisos = false, recursos = false) => { try { const d = await f(); onItem(d, avisos); onCambiado(d, { recursos }); } catch (e) { onError(e); } };
  async function copiarA() {
    const b = otras.find((x) => String(x.id) === destino);
    if (!b) return;
    try {
      const r = await api.edCopiarItems(b.id, [item.id]);
      onMensaje(r.agregados > 0 ? `«${item.nombre}» copiado a «${b.nombre}».` : (r.omitidos[0] ?? 'No se copió nada.'), r.agregados === 0);
      setDestino('');
    } catch (e) { onError(e); }
  }
  // cambia cuando se edita una línea: el cálculo con el modelo se vuelve a pedir
  const firma = item.lineas.map((l) => `${l.id}:${l.cantidad}:${l.precio_unitario}`).join('|');
  void grupos;
  return (
    <article className="tarjeta editor-item" aria-label={`Ítem ${item.nombre}`}>
      <div className="fila-campos">
        <label>Nombre<Campo valor={item.nombre} largo etiqueta="Nombre del ítem" ancho="100%" onGuardar={(v) => v && void guardar({ nombre: v })} /></label>
        <label>Unidad del ítem<Campo valor={item.unidad} etiqueta="Unidad del ítem" lista="u-item" ancho="9em" placeholder="m2, m3, Pza…" onGuardar={(v) => void guardar({ unidad: v })} /></label>
        <label>Fecha<CampoFecha className="campo" etiqueta="Fecha" key={item.id} valor={item.fecha ?? ''} alConfirmar={(v) => void guardar({ fecha: v || null })} /></label>
        <label>Código<Campo valor={item.codigo ?? ''} etiqueta="Código" ancho="8em" onGuardar={(v) => void guardar({ codigo: v })} /></label>
        <label>Grupo
          <select aria-label="Grupo del ítem" value={item.grupo_id ?? ''} onChange={(e) => void guardar({ grupo_id: e.target.value === '' ? null : Number(e.target.value) })}>
            <option value="">— sin grupo —</option>
            {filas.map(({ g, nivel }) => <option key={g.id} value={g.id}>{' '.repeat(nivel * 3)}{g.nombre}</option>)}
          </select>
        </label>
      </div>
      {!item.unidad && <p className="aviso-rango" role="status">Este ítem no tiene unidad: elígela o escríbela (puede ser cualquiera).</p>}

      {TIPOS.map((t) => {
        const ls = item.lineas.filter((l) => l.tipo === t.id);
        return (
          <div key={t.id} className={`bloque-tipo t-${t.id}`}>
            <h4><span className="punto" aria-hidden="true" />{t.plural}<span className="cuenta">{ls.length}</span></h4>
            {ls.length > 0 && (
              <div className="tabla-caja"><table className="tabla-apu">
                <thead><tr><th className="n">N°</th><th>Descripción</th><th>Unidad</th><th className="num">Cantidad</th><th className="num">Precio</th><th className="num">Importe</th><th>Origen</th><th /></tr></thead>
                <tbody>
                  {ls.map((l: LineaBibOut, i) => (
                    <tr key={l.id}>
                      <td className="n">{i + 1}</td><td>{l.descripcion}</td><td>{l.unidad}</td>
                      <td className="num"><Campo num valor={l.cantidad ?? ''} etiqueta={`Cantidad de ${l.descripcion}`} ancho="6.5em" onGuardar={(v) => void linea(() => api.edCambiarLinea(l.id, { cantidad: v === '' ? null : v }))} /></td>
                      <td className="num"><Campo num valor={enMoneda(l.precio_unitario)} etiqueta={`Precio de ${l.descripcion}`} ancho="6.5em" onGuardar={(v) => void linea(() => api.edCambiarLinea(l.id, { precio_unitario: v === '' ? null : v, moneda: v === '' ? undefined : monedaDeEntrada() }))} /><SegundaMoneda v={l.precio_unitario} /></td>
                      <td className="num"><Monto v={l.importe} /></td>
                      <td><select aria-label={`Origen del rendimiento de ${l.descripcion}`} value={l.origen_rendimiento} onChange={(e) => void linea(() => api.edCambiarLinea(l.id, { origen_rendimiento: e.target.value }))}>
                        {[...new Set([l.origen_rendimiento, ...ORIGENES])].map((o) => <option key={o} value={o}>{o}</option>)}</select></td>
                      <td><button type="button" className="quitar" aria-label={`Quitar ${l.descripcion}`} onClick={() => void linea(() => api.edBorrarLinea(l.id), false, true)}>×</button></td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            )}
            <NuevaLinea tipo={t.id} etiqueta={t.singular} recursos={recursos.filter((r) => r.tipo === t.id)} unidades={unidadesDe[t.id] ?? []}
              onAgregar={(l) => void linea(() => api.edAgregarLinea(item.id, l), true, true)} />
          </div>
        );
      })}

      <div className="resumen-costo">
        <p className="total-item">
          <span>Costo directo{numero ? ` · ítem ${numero}` : ''}</span>
          <strong>{importe(item.costo_directo)}</strong>
          {item.costo_directo == null && <span className="tenue"> faltan cantidades o precios: no se inventa</span>}
        </p>
        {modelo ? (
          <>
            <button type="button" className="enlace" aria-expanded={verCalculo} onClick={() => setVerCalculo((v) => !v)}>
              {verCalculo ? '▾ Ocultar' : '▸ Ver'} el cálculo con «{modelo.nombre}»
            </button>
            {verCalculo && <CalculoItem itemId={item.id} modelo={modelo.clave} firma={firma} />}
          </>
        ) : (
          <p className="tenue">¿Cuánto costaría con indirectos? En la pestaña Ítems, en «Ver el costo», elige un cálculo y aquí aparece paso a paso.</p>
        )}
      </div>

      <div className="acciones pie-item">
        <button type="button" className="boton" onClick={() => { void api.edDuplicarItem(item.id).then(onDuplicado).catch(onError); }}>Duplicar ítem</button>
        {otras.length > 0 && (
          <span className="llevar-a">
            <select aria-label="Copiar este ítem a otra biblioteca" value={destino} onChange={(e) => setDestino(e.target.value)}>
              <option value="">Copiar a otra biblioteca…</option>
              {otras.map((b) => <option key={b.id} value={b.id}>{b.nombre}</option>)}
            </select>
            <button type="button" className="boton" disabled={!destino} onClick={() => void copiarA()}>Copiar</button>
          </span>
        )}
        <button type="button" className="boton peligro-suave" onClick={async () => { if (await confirmar({ titulo: 'Borrar el ítem', mensaje: `¿Borrar «${item.nombre}»?`, peligro: true, aceptar: 'Borrar' })) void api.edBorrarItem(item.id).then(onBorrado).catch(onError); }}>Borrar ítem</button>
      </div>
    </article>
  );
}

function NuevaLinea({ tipo, etiqueta, recursos, unidades, onAgregar }: {
  tipo: TipoRecurso; etiqueta: string; recursos: RecursoBibOut[]; unidades: string[]; onAgregar: (l: { recurso_id?: number; tipo?: TipoRecurso; nombre?: string; unidad?: string; cantidad?: string | null; precio_unitario?: string | null; moneda?: string }) => void;
}) {
  const [nombre, setNombre] = useState('');
  const [unidad, setUnidad] = useState('');
  const [cantidad, setCantidad] = useState('');
  const [precio, setPrecio] = useState('');
  const [precioSugerido, setPrecioSugerido] = useState(''); // el que se rellenó solo al elegir un recurso de la biblioteca
  const existente = recursos.find((r) => r.nombre.toLowerCase() === nombre.trim().toLowerCase() && (!unidad || r.unidad.toLowerCase() === unidad.trim().toLowerCase()))
    ?? recursos.find((r) => r.nombre.toLowerCase() === nombre.trim().toLowerCase());
  const elegirNombre = (v: string) => {
    setNombre(v);
    const r = recursos.find((x) => x.nombre.toLowerCase() === v.trim().toLowerCase());
    if (r) { setUnidad(r.unidad); const p = enMoneda(r.precio_referencia); setPrecio(p); setPrecioSugerido(p); }
  };
  const lista = `rec-${tipo}`;
  // Solo se ofrecen las primeras coincidencias: miles de <option> por cada ítem abierto vuelven pesada la pantalla.
  const sugerencias = useMemo(() => {
    const t = nombre.trim().toLowerCase();
    return (t ? recursos.filter((r) => r.nombre.toLowerCase().includes(t)) : recursos).slice(0, MAX_SUGERENCIAS);
  }, [recursos, nombre]);
  const puede = nombre.trim() !== '' && (existente != null || unidad.trim() !== '');
  function agregar() {
    // Si el precio es el que se rellenó solo, no se manda: el servidor usa el del recurso (con su moneda de origen) y no se redondea de más.
    const escrito = precio && precio !== precioSugerido ? precio : null;
    const moneda = escrito ? monedaDeEntrada() : undefined;
    onAgregar(existente && (!unidad || existente.unidad.toLowerCase() === unidad.trim().toLowerCase())
      ? { recurso_id: existente.id, cantidad: cantidad || null, precio_unitario: escrito, moneda }
      : { tipo, nombre: nombre.trim(), unidad: unidad.trim(), cantidad: cantidad || null, precio_unitario: precio || null, moneda: precio ? monedaDeEntrada() : undefined });
    setNombre(''); setUnidad(''); setCantidad(''); setPrecio(''); setPrecioSugerido('');
  }
  return (
    <div className="nueva-linea">
      <datalist id={lista}>{sugerencias.map((r) => <option key={r.id} value={r.nombre}>{r.unidad}</option>)}</datalist>
      <input className="campo" list={lista} aria-label={`Agregar ${etiqueta}: nombre`} placeholder={`Agregar ${etiqueta}: elige de tu biblioteca o escribe uno nuevo`} value={nombre} onChange={(e) => elegirNombre(e.target.value)} />
      <input className="campo" list={`u-${tipo}`} aria-label="Unidad" placeholder="Unidad" style={{ width: '7em' }} value={unidad} onChange={(e) => setUnidad(e.target.value)} />
      <input className="campo-num" inputMode="decimal" aria-label="Cantidad por unidad del ítem" placeholder="Cantidad" style={{ width: '6.5em' }} value={cantidad} onChange={(e) => setCantidad(e.target.value.replace(',', '.'))} />
      <input className="campo-num" inputMode="decimal" aria-label="Precio unitario" placeholder="Precio" style={{ width: '6.5em' }} value={precio} onChange={(e) => setPrecio(e.target.value.replace(',', '.'))} />
      <button type="button" className="boton" disabled={!puede} onClick={agregar}>+ Agregar</button>
      {nombre.trim() !== '' && !existente && <span className="tenue"> Nuevo: se guardará en tu biblioteca de {etiqueta}.</span>}
      {unidades.length === 0 && null}
    </div>
  );
}

function PestanaRecursos({ bid, tipo, recursos, unidades, otras, bibliotecas, numeros, onIrAItem, onCambio, onCrear, onCambiar, onBorrar, onMensaje, onError, foco, onQuitarFoco, onIr }: {
  foco: number | null; onQuitarFoco: () => void; onIr: (r: ResultadoBusqueda) => void;
  bid: number; tipo: TipoRecurso; recursos: RecursoBibOut[]; unidades: string[]; otras: BibliotecaOut[]; bibliotecas: BibliotecaOut[]; numeros: Map<number, number>; onIrAItem: (id: number) => void; onCambio: () => void; onMensaje: (t: string, error?: boolean) => void; onError: (e: unknown) => void;
  onCrear: (d: Parameters<typeof api.edCrearRecurso>[1]) => Promise<void>; onCambiar: (id: number, c: CambiosRecurso) => Promise<void>; onBorrar: (id: number, forzar: boolean) => Promise<void>;
}) {
  const t = TIPOS.find((x) => x.id === tipo)!;
  const [nombre, setNombre] = useState('');
  const [unidad, setUnidad] = useState('');
  const [precio, setPrecio] = useState('');
  const [filtro, setFiltro] = useState('');
  const [limite, setLimite] = useState(LOTE_RECURSOS);
  const [marcados, setMarcados] = useState<number[]>([]);
  const [destino, setDestino] = useState('');
  const [desplegado, setDesplegado] = useState<number | null>(null);  // recurso cuya lista completa de ítems está abierta
  useEffect(() => setLimite(LOTE_RECURSOS), [filtro]);
  void unidades;
  const ok = async (f: Promise<unknown>, texto?: string) => { try { await f; if (texto) onMensaje(texto); } catch (e) { onError(e); } };
  const f = useDeferredValue(filtro.trim().toLowerCase());
  const [antiguedad, setAntiguedad] = useState('');
  const [grupo, setGrupo] = useState<string | null>(null);  // null = todos, '' = sin grupo
  const [uni, setUni] = useState('');
  const grupos = useMemo(() => {
    const m = new Map<string, number>();
    recursos.forEach((r) => m.set(r.grupo ?? '', (m.get(r.grupo ?? '') ?? 0) + 1));
    return [...m].sort((a, b) => a[0].localeCompare(b[0], 'es'));
  }, [recursos]);
  const lista = useMemo(() => recursos.filter((r) => foco != null ? r.id === foco :
    (!f || `${r.nombre} ${r.codigo ?? ''} ${r.grupo ?? ''}`.toLowerCase().includes(f))
    && (grupo === null || (r.grupo ?? '') === grupo) && (!uni || r.unidad === uni)
    && (!antiguedad || (antiguedad === 'sin' ? !r.fecha_cotizacion : !!r.fecha_cotizacion && meses(r.fecha_cotizacion) >= Number(antiguedad)))),
    [recursos, f, antiguedad, grupo, uni, foco]);
  useEffect(() => setLimite(LOTE_RECURSOS), [grupo, uni, antiguedad]);
  const alternar = (id: number) => setMarcados((m) => (m.includes(id) ? m.filter((x) => x !== id) : [...m, id]));
  async function llevar() {
    const b = otras.find((x) => String(x.id) === destino);
    if (!b || marcados.length === 0) return;
    try {
      for (const id of marcados) await api.edCopiarRecurso(b.id, id);  // uno por uno: los que ya existen allí se reutilizan
      onMensaje(`${marcados.length} ${t.plural.toLowerCase()} llevado(s) a «${b.nombre}».`);
      setMarcados([]); setDestino('');
    } catch (e) { onError(e); }
  }
  return (
    <div className={`pestana-recursos t-${tipo}`}>
      <p className="tenue">
        Tu biblioteca de {t.plural.toLowerCase()}. Se alimenta sola cuando escribes uno nuevo dentro de un ítem, y también puedes crearlos aquí. «Se usa en» te dice de qué ítems viene cada uno.
        Cambiar el nombre, la unidad o el precio actualiza los ítems de esta biblioteca que lo usan (los proyectos ya creados conservan su copia).
      </p>
      {monedaDeEntrada() && (
        <p className="tenue">
          Estás viendo y escribiendo precios en <strong>{nombreMoneda()}</strong>: se guardan en bolivianos con tu cambio de hoy.{' '}
          <button type="button" className="enlace" title={`Vuelve a calcular, con tu cambio de hoy, lo que escribiste en ${monedaDeEntrada()} (lo escrito en bolivianos no se toca)`}
                  onClick={() => void (async () => {
                    try {
                      const r = await api.edActualizarCambio(bid, monedaDeEntrada()!);
                      onCambio();
                      onMensaje(r.recursos + r.lineas === 0 ? `No hay precios escritos en ${r.moneda} en esta biblioteca.` : `Se recalcularon ${r.recursos} recursos y ${r.lineas} líneas al cambio de hoy (Bs ${r.cambio}).`);
                    } catch (e) { onError(e); }
                  })()}>
            Recalcular lo que escribí en {monedaDeEntrada()} al cambio de hoy
          </button>
        </p>
      )}
      <BuscadorBiblioteca bid={bid} tipo={tipo} onIr={onIr} bibliotecas={bibliotecas} onMensaje={onMensaje} onCambio={onCambio} />
      <form className="nueva-linea" onSubmit={(e) => { e.preventDefault(); if (nombre.trim() && unidad.trim()) { void ok(onCrear({ tipo, nombre: nombre.trim(), unidad: unidad.trim(), precio_referencia: precio || null, moneda: precio ? monedaDeEntrada() : undefined }), `«${nombre.trim()}» agregado.`); setNombre(''); setUnidad(''); setPrecio(''); } }}>
        <input className="campo" aria-label={`Nombre del ${t.singular}`} placeholder={`Nuevo ${t.singular}`} value={nombre} onChange={(e) => setNombre(e.target.value)} />
        <input className="campo" list={`u-${tipo}`} aria-label="Unidad" placeholder="Unidad (elige o escribe)" style={{ width: '14em' }} value={unidad} onChange={(e) => setUnidad(e.target.value)} />
        <input className="campo-num" inputMode="decimal" aria-label="Precio de referencia" placeholder="Precio (opcional)" style={{ width: '11em' }} value={precio} onChange={(e) => setPrecio(e.target.value.replace(',', '.'))} />
        <button type="submit" className="boton primario" disabled={!nombre.trim() || !unidad.trim()}>+ Agregar</button>
      </form>
      <div className="editor-rejilla">
      <aside className="panel-grupos grupos-recursos" aria-label={`Grupos de ${t.plural.toLowerCase()}`}>
        <h3>Grupos</h3>
        <ul className="lista-simple">
          <li><button type="button" className={grupo === null ? 'opcion activa' : 'opcion'} onClick={() => { onQuitarFoco(); setGrupo(null); }}>Todos ({recursos.length})</button></li>
          {grupos.map(([g, n]) => (
            <li key={g}><button type="button" className={grupo === g ? 'opcion activa' : 'opcion'} onClick={() => { onQuitarFoco(); setGrupo(g); }}>{g || 'Sin grupo'} ({n})</button></li>
          ))}
        </ul>
      </aside>
      <div style={{ minWidth: 0 }}>
      {foco != null && <p className="mensaje" role="status">Mostrando solo el recurso que buscaste. <button type="button" className="boton chico" onClick={onQuitarFoco}>Ver todos</button></p>}
      <div className="acciones barra-lista">
        <select className="campo" aria-label="Filtrar por unidad" value={uni} onChange={(e) => setUni(e.target.value)}>
          <option value="">Todas las unidades</option>
          {[...new Set(recursos.map((r) => r.unidad))].sort().map((u) => <option key={u} value={u}>{u}</option>)}
        </select>
        <input className="campo" aria-label="Filtrar" placeholder={`Filtrar ${t.plural.toLowerCase()}…`} value={filtro} onChange={(e) => setFiltro(e.target.value)} />
        {otras.length > 0 && (
          <span className="llevar-a">
            <select aria-label="Llevar los marcados a otra biblioteca" value={destino} onChange={(e) => setDestino(e.target.value)}>
              <option value="">Llevar marcados a…</option>
              {otras.map((b) => <option key={b.id} value={b.id}>{b.nombre}</option>)}
            </select>
            <button type="button" className="boton" disabled={!destino || marcados.length === 0} onClick={() => void llevar()}>
              {marcados.length === 0 ? 'Llevar' : `Llevar ${marcados.length}`}
            </button>
          </span>
        )}
      </div>
      <select className="campo" value={antiguedad} onChange={(e) => setAntiguedad(e.target.value)} aria-label="Filtrar por antigüedad del precio">
        <option value="">Cualquier fecha</option>
        <option value="3">Cotizados hace 3 meses o más</option>
        <option value="6">Hace 6 meses o más</option>
        <option value="12">Hace 12 meses o más</option>
        <option value="sin">Sin fecha</option>
      </select>
      <datalist id={`g-${tipo}`}>{[...new Set(recursos.map((r) => r.grupo).filter(Boolean))].map((g) => <option key={g} value={g!} />)}</datalist>
      <div className="tabla-caja"><table className="tabla-apu tabla-recursos">
        <thead><tr><th className="n" /><th className="n">N°</th><th>Código</th><th className="col-nombre">Nombre</th><th>Grupo</th><th>Unidad</th><th className="num">Precio ref.</th><th>Cotizado</th><th title="Los ítems de esta biblioteca donde se usa. Toca uno para abrirlo.">Se usa en (ítems)</th><th /></tr></thead>
        <tbody>
          {lista.length === 0 && <tr><td colSpan={10} className="tenue">{recursos.length ? 'Ningún recurso coincide con los filtros.' : `Aún no hay ${t.plural.toLowerCase()} aquí.`}</td></tr>}
          {lista.slice(0, limite).map((r, i) => (
            <Fragment key={r.id}>
            <tr className={desplegado === r.id ? 'fila-abierta' : undefined}>
              <td className="n"><input type="checkbox" aria-label={`Marcar ${r.nombre}`} checked={marcados.includes(r.id)} onChange={() => alternar(r.id)} /></td>
              <td className="n">{i + 1}</td>
              <td><Campo valor={r.codigo ?? ''} etiqueta={`Código de ${r.nombre}`} ancho="6em" onGuardar={(v) => void ok(onCambiar(r.id, { codigo: v }))} /></td>
              <td><Campo valor={r.nombre} largo etiqueta={`Nombre de ${r.nombre}`} ancho="100%" onGuardar={(v) => v && void ok(onCambiar(r.id, { nombre: v }))} /></td>
              <td><Campo valor={r.grupo ?? ''} etiqueta={`Grupo de ${r.nombre}`} lista={`g-${tipo}`} ancho="9em" onGuardar={(v) => void ok(onCambiar(r.id, { grupo: v }))} /></td>
              <td><Campo valor={r.unidad} etiqueta={`Unidad de ${r.nombre}`} lista={`u-${tipo}`} ancho="8em" onGuardar={(v) => v && void ok(onCambiar(r.id, { unidad: v }))} /></td>
              <td className="num"><Campo num valor={enMoneda(r.precio_referencia)} etiqueta={`Precio de ${r.nombre}`} ancho="7em" onGuardar={(v) => void ok(onCambiar(r.id, { precio_referencia: v === '' ? null : v, moneda: v === '' ? undefined : monedaDeEntrada() }))} /><SegundaMoneda v={r.precio_referencia} /></td>
              <td><CampoFecha className="campo" etiqueta={`Fecha de cotización de ${r.nombre}`} key={r.fecha_cotizacion} valor={r.fecha_cotizacion ?? ''} alConfirmar={(v) => void ok(onCambiar(r.id, { fecha_cotizacion: v || null }))} /></td>
              <td className="col-usos"><SeUsaEn r={r} numeros={numeros} onIr={onIrAItem} abierto={desplegado === r.id} onAlternar={() => setDesplegado((d) => (d === r.id ? null : r.id))} /></td>
              <td><button type="button" className="quitar" aria-label={`Borrar ${r.nombre}`} onClick={async () => {
                if (r.usos === 0 || await confirmar({ titulo: 'Borrar el recurso', mensaje: `«${r.nombre}» se usa en ${r.usos} línea(s). Si lo borras, esas líneas conservan su texto pero dejan de estar ligadas al recurso. ¿Borrar?`, peligro: true, aceptar: 'Borrar' })) void ok(onBorrar(r.id, r.usos > 0));
              }}>×</button></td>
            </tr>
            {desplegado === r.id && (
              <tr className="fila-usos"><td colSpan={10}><ItemsDeRecurso r={r} numeros={numeros} onIr={onIrAItem} onCerrar={() => setDesplegado(null)} onError={onError} /></td></tr>
            )}
            </Fragment>
          ))}
        </tbody>
      </table></div>
      {lista.length > limite && (
        <p className="tenue">
          Se muestran {limite} de {lista.length}.{' '}
          <button type="button" className="boton chico" onClick={() => setLimite((l) => l + PASO_MAS)}>Mostrar {Math.min(PASO_MAS, lista.length - limite)} más</button> Para encontrar uno, usa el buscador.
        </p>
      )}
      </div>
      </div>
    </div>
  );
}

/** Vista rápida de dónde se usa un recurso: los primeros ítems y un botón para ver TODOS (cuando son muchos). */
function SeUsaEn({ r, numeros, onIr, abierto, onAlternar }: {
  r: RecursoBibOut; numeros: Map<number, number>; onIr: (id: number) => void; abierto: boolean; onAlternar: () => void;
}) {
  if (r.en_items_total === 0) return <span className="sin-uso" title="Ningún ítem de esta biblioteca lo usa todavía">Sin usar en ítems</span>;
  const rapidos = r.en_items.slice(0, 3);
  const faltan = r.en_items_total - rapidos.length;
  return (
    <div className="se-usa-en">
      {rapidos.map((i) => (
        <button key={i.id} type="button" className="chip-item" title={`Ver el ítem «${i.nombre}» en una ventana`} onClick={() => onIr(i.id)}>
          <span className="n">{numeros.get(i.id) ?? '·'}</span><span className="nom">{i.nombre}</span>
        </button>
      ))}
      <button type="button" className={abierto ? 'boton chico activo' : 'boton chico'} aria-expanded={abierto} onClick={onAlternar}
        title="Ver la lista completa de ítems que lo usan, con la cantidad de cada uno">
        {abierto ? '▾ Ocultar la lista' : faltan > 0 ? `▸ Ver los ${r.en_items_total} ítems` : '▸ Ver detalle'}
      </button>
    </div>
  );
}

/** Lista completa (sin límite) de ítems que usan un recurso: con filtro, scroll y la cantidad que lleva cada uno. Tocar uno lo abre en la ventana. */
function ItemsDeRecurso({ r, numeros, onIr, onCerrar, onError }: {
  r: RecursoBibOut; numeros: Map<number, number>; onIr: (id: number) => void; onCerrar: () => void; onError: (e: unknown) => void;
}) {
  const [items, setItems] = useState<ItemUsoOut[] | null>(null);
  const [q, setQ] = useState('');
  useEffect(() => {
    let vigente = true;
    setItems(null);
    api.edItemsDeRecurso(r.id).then((d) => { if (vigente) setItems(d); }).catch((e) => { if (vigente) onError(e); });
    return () => { vigente = false; };
  }, [r.id, r.en_items_total]);  // si cambia cuántos ítems lo usan, se vuelve a pedir
  const qn = q.trim().toLowerCase();
  const visibles = (items ?? []).filter((i) => !qn || i.nombre.toLowerCase().includes(qn) || (i.codigo ?? '').toLowerCase().includes(qn));
  const cant = (c: string | null) => (c == null ? 'sin cantidad' : `${Number(c).toLocaleString('es-BO', { maximumFractionDigits: 4 })} ${r.unidad}`);
  return (
    <div className="panel-usos">
      <div className="panel-usos-cab">
        <strong>Ítems que usan «{r.nombre}»</strong>
        <span className="cuenta">{items == null ? '…' : items.length}</span>
        {items != null && items.length > 8 && (
          <input type="search" className="campo" aria-label={`Filtrar los ítems que usan ${r.nombre}`} placeholder="Filtrar estos ítems…" value={q} onChange={(e) => setQ(e.target.value)} />
        )}
        <button type="button" className="boton chico" onClick={onCerrar}>Cerrar ✕</button>
      </div>
      {items == null ? <p className="tenue">Cargando…</p> : (
        <>
          {qn && <p className="tenue">{visibles.length} de {items.length} ítems.</p>}
          {visibles.length > MAX_USOS && <p className="tenue">Se muestran los primeros {MAX_USOS}. Usa el filtro para encontrar los demás.</p>}
          {visibles.length === 0 ? <p className="tenue">Ningún ítem coincide.</p> : (
            <ul className="lista-usos">
              {visibles.slice(0, MAX_USOS).map((i) => (
                <li key={i.id}>
                  <button type="button" className="fila-uso" title="Abrir el ítem en una ventana" onClick={() => onIr(i.id)}>
                    <span className="n">{numeros.get(i.id) ?? '·'}</span>
                    <span className="nom">{i.nombre}</span>
                    <span className="cant">{cant(i.cantidad)}{i.unidad ? ` por ${i.unidad}` : ''}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
