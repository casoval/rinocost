import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react';
import { api, mensajeDe } from '../api';
import { COLOR_ESTADO, COLOR_SIN_VINCULAR, ESTADOS, numero } from '../bim/estados';
import { nombreCantidad, textoUnidad } from '../bim/nombresCantidad';
import { cargarGeometria } from '../bim/visor/cargarGeometria';
import { colorDeClase } from '../bim/visor/colores';
import { EscenaBim, type ElementoVisor, type Pintor, type Vista } from '../bim/visor/EscenaBim';
import type { ComparacionBimOut, ElementosBimPagina, ModeloBimOut } from '../types';

interface Props {
  proyectoId: number;
  modelos: ModeloBimOut[]; // solo los listos
  /** true cuando la sección del visor está a la vista (si no, el lienzo mide 0 y hay que volver a ajustarlo al mostrarse). */
  activo: boolean;
  /** Cambia cada vez que se recalcula la comparación: así el modo «estado» se vuelve a pintar. */
  version: ComparacionBimOut | null;
  onVincularSeleccion: (modeloId: number, globalIds: string[]) => void;
}

type Modo = 'original' | 'clase' | 'estado';
type Fase = 'inactivo' | 'comprobando' | 'abriendo' | 'dibujando' | 'listo';
const MAX_DETALLE = 100;
const MAX_VINCULO = 5000;
const SIN_NIVEL = '(sin nivel)';
const formatoEntero = new Intl.NumberFormat('es-BO');
const css = ([r, g, b]: [number, number, number]) => `rgb(${r}, ${g}, ${b})`;

export function VisorBim({ proyectoId, modelos, activo, version, onVincularSeleccion }: Props) {
  const [modeloId, setModeloId] = useState(modelos[0]?.id ?? 0);
  const [fase, setFase] = useState<Fase>('inactivo');
  const [hechos, setHechos] = useState(0);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState('');
  const [sinForma, setSinForma] = useState(0);
  const [modo, setModo] = useState<Modo>('original');
  const [estados, setEstados] = useState<Map<string, string> | null>(null);
  const [clasesOcultas, setClasesOcultas] = useState<Set<string>>(new Set());
  const [nivelesOcultos, setNivelesOcultos] = useState<Set<string>>(new Set());
  const [aislados, setAislados] = useState<Set<number> | null>(null);
  const [seleccion, setSeleccion] = useState<number[]>([]);
  const [detalle, setDetalle] = useState<ElementosBimPagina | null>(null);
  const [version3d, setVersion3d] = useState(0); // sube cuando llegan elementos: refresca las listas de clases y niveles

  const contenedor = useRef<HTMLDivElement>(null);
  const escenaRef = useRef<EscenaBim | null>(null);
  const cancelar = useRef<AbortController | null>(null);
  const modelo = modelos.find((m) => m.id === modeloId) ?? null;
  const cargando = fase === 'comprobando' || fase === 'abriendo' || fase === 'dibujando';

  useEffect(() => { if (!modelos.some((m) => m.id === modeloId)) setModeloId(modelos[0]?.id ?? 0); }, [modelos, modeloId]);

  const soltarEscena = useCallback(() => {
    cancelar.current?.abort();
    escenaRef.current?.dispose();
    escenaRef.current = null;
    if (import.meta.env.DEV) delete (window as unknown as Record<string, unknown>).__bimVisor;
    setFase('inactivo'); setHechos(0); setTotal(0); setSeleccion([]); setAislados(null); setEstados(null); setDetalle(null);
    setClasesOcultas(new Set()); setNivelesOcultos(new Set()); setSinForma(0);
  }, []);

  // Al cambiar de modelo o salir, se suelta la escena (libera la memoria de la tarjeta gráfica).
  useEffect(() => () => soltarEscena(), [modeloId, soltarEscena]);

  // Un lienzo que estuvo oculto mide 0: al mostrarse hay que ajustarlo (y releer los colores del tema).
  useEffect(() => { if (activo) { escenaRef.current?.redimensionar(); escenaRef.current?.actualizarTema(); } }, [activo]);

  async function elegirArchivo(ev: ChangeEvent<HTMLInputElement>) {
    const archivo = ev.target.files?.[0];
    ev.target.value = '';
    if (!archivo || !modelo || !contenedor.current) return;
    if (!archivo.name.toLowerCase().endsWith('.ifc')) { setError('Elige un archivo con extensión .ifc.'); return; }
    soltarEscena();
    setError('');
    const escena = new EscenaBim(contenedor.current);
    escenaRef.current = escena;
    escena.alSeleccionar(setSeleccion);
    if (import.meta.env.DEV) (window as unknown as Record<string, unknown>).__bimVisor = { escena };
    const ac = new AbortController();
    cancelar.current = ac;
    let primero = true;
    try {
      const r = await cargarGeometria(archivo, modelo.huella, {
        alFase: (f, t) => { setFase(f); if (t) setTotal(t); },
        alBloque: (b, h) => { escena.agregarBloque(b); setHechos(h); setVersion3d((v) => v + 1); if (primero) { primero = false; escena.encuadrar('iso'); } },
      }, ac.signal);
      escena.encuadrar('iso');
      setSinForma(r.sinForma);
      setFase('listo');
    } catch (e) {
      if (ac.signal.aborted) return;
      escena.dispose();
      if (escenaRef.current === escena) escenaRef.current = null;
      setFase('inactivo');
      setError(mensajeDe(e));
    }
  }

  // --- Qué se ve y de qué color ---------------------------------------------------------------------------------------------

  const elementos: ElementoVisor[] = escenaRef.current?.elementos ?? [];
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const clases = useMemo(() => contar(elementos, (e) => e.clase), [version3d]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const niveles = useMemo(() => contar(elementos, (e) => e.nivel ?? SIN_NIVEL, true), [version3d]);

  useEffect(() => {
    escenaRef.current?.mostrarSolo((e) => !clasesOcultas.has(e.clase) && !nivelesOcultos.has(e.nivel ?? SIN_NIVEL) && (aislados === null || aislados.has(e.indice)));
  }, [clasesOcultas, nivelesOcultos, aislados, version3d]);

  useEffect(() => {
    if (modo !== 'estado' || !modeloId || fase === 'inactivo') return;
    api.estadosBim(proyectoId, modeloId).then((r) => {
      const m = new Map<string, string>();
      for (const [estado, gids] of Object.entries(r)) for (const g of gids) m.set(g, estado);
      setEstados(m);
    }).catch((e) => setError(mensajeDe(e)));
  }, [modo, proyectoId, modeloId, version, fase]);

  useEffect(() => {
    const pintor: Pintor = modo === 'clase' ? (e) => colorDeClase(e.clase)
      : modo === 'estado' ? (e) => { const s = estados?.get(e.gid); return s ? COLOR_ESTADO[s] ?? COLOR_SIN_VINCULAR : COLOR_SIN_VINCULAR; }
      : () => null;
    escenaRef.current?.pintar(pintor);
  }, [modo, estados, version3d]);

  // --- Lo que se eligió ------------------------------------------------------------------------------------------------------

  const gidsElegidos = useMemo(() => seleccion.map((i) => elementos[i]?.gid).filter(Boolean) as string[], [seleccion, elementos]);
  useEffect(() => {
    if (!gidsElegidos.length || !modeloId) { setDetalle(null); return; }
    const t = setTimeout(() => {
      api.elementosBim(proyectoId, modeloId, { global_ids: gidsElegidos.slice(0, MAX_DETALLE), limite: MAX_DETALLE }).then(setDetalle).catch((e) => setError(mensajeDe(e)));
    }, 200);
    return () => clearTimeout(t);
  }, [gidsElegidos, proyectoId, modeloId]);

  const sumas = useMemo(() => {
    const acc = new Map<string, { nombre: string; unidad: string; total: number; en: number }>();
    for (const e of detalle?.elementos ?? []) {
      const vistos = new Set<string>();
      for (const c of e.cantidades) {
        const k = `${c.nombre}|${c.unidad}`;
        if (vistos.has(k)) continue; // si un elemento trae la misma cantidad en dos conjuntos, cuenta una vez
        vistos.add(k);
        const a = acc.get(k) ?? { nombre: c.nombre, unidad: c.unidad, total: 0, en: 0 };
        a.total += c.valor; a.en += 1;
        acc.set(k, a);
      }
    }
    return [...acc.values()].sort((a, b) => b.en - a.en || a.nombre.localeCompare(b.nombre));
  }, [detalle]);

  const alternar = (s: Set<string>, v: string) => { const n = new Set(s); if (n.has(v)) n.delete(v); else n.add(v); return n; };
  const ver = (v: Vista) => escenaRef.current?.encuadrar(v);
  const listo = fase === 'listo';
  const resumenSeleccion = useMemo(() => contar(seleccion.map((i) => elementos[i]).filter(Boolean), (e) => e.clase), [seleccion, elementos]);
  const vinculados = estados ? [...estados.values()] : [];
  const leyenda = useMemo(() => {
    const cuenta = (e: string) => vinculados.filter((x) => x === e).length;
    return { vinculados: vinculados.length, porEstado: Object.keys(COLOR_ESTADO).map((e) => ({ estado: e, n: cuenta(e) })).filter((x) => x.n > 0) };
  }, [vinculados]);

  return (
    <div className="bim-visor">
      <p className="tenue bim-nota">
        Mira el modelo en 3D y toca los elementos para ver sus cantidades o vincularlos a un ítem. <b>El archivo se dibuja en este computador y no se sube.</b>{' '}
        Para esto hay que volver a elegir el mismo archivo .ifc que importaste (se comprueba que sea el mismo).
      </p>
      {modelos.length === 0 ? <p className="tenue">Primero importa un modelo en la sección «Modelos».</p> : (
        <>
          <div className="bim-barra-visor">
            {modelos.length > 1 && (
              <label>Modelo
                <select value={modeloId} disabled={cargando} onChange={(e) => setModeloId(Number(e.target.value))}>{modelos.map((m) => <option key={m.id} value={m.id}>{m.archivo}</option>)}</select>
              </label>
            )}
            <label className={cargando ? 'boton primario bim-elegir deshabilitado' : 'boton primario bim-elegir'}>
              {listo ? 'Elegir otro archivo…' : `Abrir ${modelo?.archivo ?? 'el modelo'}…`}
              <input type="file" accept=".ifc" disabled={cargando} onChange={(e) => void elegirArchivo(e)} data-testid="archivo-visor" />
            </label>
            {cargando && <button type="button" className="boton" onClick={() => { soltarEscena(); }}>Cancelar</button>}
            {listo && (
              <>
                <div className="acciones" role="group" aria-label="Vistas">
                  <button type="button" className="boton chico" onClick={() => ver('iso')}>Isométrica</button>
                  <button type="button" className="boton chico" onClick={() => ver('planta')}>Planta</button>
                  <button type="button" className="boton chico" onClick={() => ver('frente')}>Frente</button>
                </div>
                <label>Colorear por
                  <select value={modo} onChange={(e) => setModo(e.target.value as Modo)} data-testid="modo-color">
                    <option value="original">Colores del modelo</option>
                    <option value="clase">Clase de elemento</option>
                    <option value="estado">Estado de la comparación con el B-1</option>
                  </select>
                </label>
              </>
            )}
          </div>

          {cargando && (
            <p className="mensaje" role="status">
              {fase === 'comprobando' ? 'Comprobando que sea el mismo archivo…' : fase === 'abriendo' ? 'Leyendo el modelo en este computador…'
                : `Dibujando: ${formatoEntero.format(hechos)} de ${formatoEntero.format(total)} elementos…`}
            </p>
          )}
          {error && <p className="mensaje error" role="alert">{error}</p>}
          {listo && sinForma > 0 && <p className="tenue bim-nota">{formatoEntero.format(sinForma)} elementos del modelo no tienen forma 3D (por ejemplo, ítems solo con datos): no se ven aquí, pero sí están en la comparación.</p>}
        </>
      )}

      <div className="bim-visor-cuerpo" hidden={modelos.length === 0}>
        <aside className="bim-visor-lado" aria-label="Qué mostrar">
          {!listo ? <p className="tenue">Los filtros aparecen cuando se abre el modelo.</p> : (
            <>
              <div className="acciones">
                <button type="button" className="boton chico" onClick={() => { setClasesOcultas(new Set()); setNivelesOcultos(new Set()); setAislados(null); }}
                        disabled={!clasesOcultas.size && !nivelesOcultos.size && aislados === null}>Mostrar todo</button>
              </div>
              <fieldset className="bim-lista-filtro">
                <legend>Niveles</legend>
                <div className="bim-lista-caja">
                  {niveles.map(([n, cuantos]) => (
                    <label key={n} className="casilla"><input type="checkbox" checked={!nivelesOcultos.has(n)} onChange={() => setNivelesOcultos(alternar(nivelesOcultos, n))} /><span>{n} <small className="tenue">({cuantos})</small></span></label>
                  ))}
                </div>
              </fieldset>
              <fieldset className="bim-lista-filtro">
                <legend>Clases</legend>
                <div className="bim-lista-caja">
                  {clases.map(([c, cuantos]) => (
                    <label key={c} className="casilla">
                      <input type="checkbox" checked={!clasesOcultas.has(c)} onChange={() => setClasesOcultas(alternar(clasesOcultas, c))} />
                      <span><i className="bim-muestra" style={{ background: css(colorDeClase(c)) }} />{c} <small className="tenue">({cuantos})</small></span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </>
          )}
        </aside>

        <div className="bim-visor-lienzo-caja">
          <div ref={contenedor} className="bim-visor-lienzo" data-testid="visor-3d" />
          {!listo && !cargando && <div className="bim-visor-vacio"><p>{modelos.length ? 'Abre el archivo .ifc para verlo en 3D.' : ''}</p></div>}
          {listo && <p className="tenue bim-ayuda">Arrastra para girar · botón derecho para mover · rueda para acercar · toca un elemento para elegirlo (Ctrl o Mayús para sumar).</p>}
        </div>

        <aside className="bim-visor-lado" aria-label="Selección">
          <h4>Selección</h4>
          {!listo ? <p className="tenue">—</p> : seleccion.length === 0 ? <p className="tenue">Toca un elemento del modelo.</p> : (
            <div data-testid="seleccion">
              <p><b>{seleccion.length}</b> {seleccion.length === 1 ? 'elemento' : 'elementos'}{resumenSeleccion.length > 0 && <span className="tenue"> · {resumenSeleccion.map(([c, n]) => `${c} ${n}`).join(', ')}</span>}</p>
              <div className="acciones">
                <button type="button" className="boton chico" onClick={() => escenaRef.current?.encuadrar('iso', seleccion)}>Acercar</button>
                <button type="button" className="boton chico" onClick={() => setAislados(new Set(seleccion))}>Aislar</button>
                <button type="button" className="boton chico" onClick={() => escenaRef.current?.seleccionar([])}>Quitar</button>
              </div>
              {seleccion.length > MAX_DETALLE && <p className="tenue bim-nota">Se muestran los datos de los primeros {MAX_DETALLE}; las sumas son solo de ellos.</p>}
              {detalle && sumas.length > 0 && (
                <>
                  <h5>Suma de lo elegido</h5>
                  <ul className="bim-cants">
                    {sumas.map((s) => (
                      <li key={`${s.nombre}|${s.unidad}`} title={s.nombre}><span>{nombreCantidad(s.nombre)}</span> <b>{numero(Math.round(s.total * 10000) / 10000)} {textoUnidad(s.unidad)}</b>
                        {s.en < detalle.elementos.length && <small className="bim-parcial"> en {s.en} de {detalle.elementos.length}</small>}</li>
                    ))}
                  </ul>
                </>
              )}
              <ul className="bim-sel-lista">
                {(detalle?.elementos ?? []).slice(0, 12).map((e) => (
                  <li key={e.id}><b>{e.nombre ?? e.clase}</b><br /><span className="tenue">{e.clase}{e.tipo ? ` · ${e.tipo}` : ''}{e.nivel ? ` · ${e.nivel}` : ''}</span></li>
                ))}
                {(detalle?.elementos.length ?? 0) > 12 && <li className="tenue">… y {(detalle?.elementos.length ?? 0) - 12} más</li>}
              </ul>
              <button type="button" className="boton primario" disabled={seleccion.length > MAX_VINCULO} data-testid="vincular-seleccion"
                      onClick={() => onVincularSeleccion(modeloId, gidsElegidos)}>Vincular selección a un ítem…</button>
              {seleccion.length > MAX_VINCULO && <p className="tenue bim-nota">Son demasiados elementos sueltos; usa filtros por clase o nivel en el diálogo de vincular.</p>}
            </div>
          )}

          {listo && modo === 'estado' && (
            <div className="bim-leyenda" data-testid="leyenda-estado">
              <h5>Estado respecto al B-1</h5>
              {estados === null ? <p className="tenue">Calculando…</p> : (
                <ul>
                  {leyenda.porEstado.map(({ estado, n }) => (
                    <li key={estado}><i className="bim-muestra" style={{ background: css(COLOR_ESTADO[estado]) }} />{ESTADOS[estado as keyof typeof ESTADOS].titulo} <small className="tenue">({n})</small></li>
                  ))}
                  <li><i className="bim-muestra" style={{ background: css(COLOR_SIN_VINCULAR) }} />Sin vincular <small className="tenue">({formatoEntero.format(elementos.length - leyenda.vinculados)})</small></li>
                </ul>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

/** Cuenta elementos por una clave y devuelve [clave, cantidad] ordenado; con `natural`, «Nivel 2» va antes que «Nivel 10». */
function contar(lista: ElementoVisor[], clave: (e: ElementoVisor) => string, natural = false): [string, number][] {
  const m = new Map<string, number>();
  for (const e of lista) { const k = clave(e); m.set(k, (m.get(k) ?? 0) + 1); }
  return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0], 'es', { numeric: natural }));
}
