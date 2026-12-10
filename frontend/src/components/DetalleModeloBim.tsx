import { useEffect, useMemo, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { nombreCantidad, textoCantidad } from '../bim/nombresCantidad';
import type { AvisoBim, ElementosBimPagina, ModeloBimOut, ResumenBimGrupo } from '../types';

const POR_PAGINA = 100;
const GRUPOS_INICIALES = 200;
const formatoEntero = new Intl.NumberFormat('es-BO');

/** Los avisos de un modelo, con el mismo aspecto que los del proyecto. Nunca se ocultan: lo dudoso se dice. */
export function AvisosBim({ avisos }: { avisos: AvisoBim[] }) {
  if (avisos.length === 0) return <p className="bim-ok"><b className="ok">Sin avisos.</b> Todos los elementos traen cantidades y nivel.</p>;
  return (
    <ul className="alertas">
      {avisos.map((a, i) => (
        <li key={i} className={a.nivel === 'informacion' ? 'info' : a.nivel}>
          <b>{a.nivel === 'error' ? 'Error' : a.nivel === 'advertencia' ? 'Advertencia' : 'Información'}:</b> {a.mensaje}
        </li>
      ))}
    </ul>
  );
}

interface Props {
  proyectoId: number;
  modelo: ModeloBimOut;
}

type Vista = 'resumen' | 'elementos';

export function DetalleModeloBim({ proyectoId, modelo }: Props) {
  const [vista, setVista] = useState<Vista>('resumen');
  const [resumen, setResumen] = useState<ResumenBimGrupo[] | null>(null);
  const [error, setError] = useState('');
  const [clase, setClase] = useState('');
  const [nivel, setNivel] = useState('');
  const [texto, setTexto] = useState('');
  const [buscar, setBuscar] = useState(''); // el texto, ya con una pausa para no consultar en cada tecla
  const [verTodos, setVerTodos] = useState(false);
  const [pagina, setPagina] = useState<ElementosBimPagina | null>(null);
  const [desde, setDesde] = useState(0);
  const [cargando, setCargando] = useState(false);
  const peticion = useRef(0);

  useEffect(() => {
    setResumen(null);
    setError('');
    api.resumenBim(proyectoId, modelo.id).then(setResumen).catch((e) => { setError(mensajeDe(e)); setResumen([]); });
  }, [proyectoId, modelo.id]);

  useEffect(() => {
    const t = setTimeout(() => { setBuscar(texto.trim()); setDesde(0); }, 350);
    return () => clearTimeout(t);
  }, [texto]);

  useEffect(() => {
    if (vista !== 'elementos') return;
    const n = ++peticion.current; // si llega tarde la respuesta de una consulta vieja, se descarta
    setCargando(true);
    api.elementosBim(proyectoId, modelo.id, { clase, nivel, buscar, limite: POR_PAGINA, desde })
      .then((p) => { if (n === peticion.current) { setPagina(p); setError(''); } })
      .catch((e) => { if (n === peticion.current) setError(mensajeDe(e)); })
      .finally(() => { if (n === peticion.current) setCargando(false); });
  }, [vista, proyectoId, modelo.id, clase, nivel, buscar, desde]);

  const clases = useMemo(() => [...new Set((resumen ?? []).map((g) => g.clase))].sort(), [resumen]);
  const niveles = useMemo(() => [...new Set((resumen ?? []).map((g) => g.nivel).filter((n): n is string => !!n))].sort((a, b) => a.localeCompare(b, 'es', { numeric: true })), [resumen]);

  const grupos = useMemo(() => {
    const q = texto.trim().toLowerCase();
    return (resumen ?? []).filter((g) =>
      (!clase || g.clase === clase) && (!nivel || g.nivel === nivel) &&
      (!q || `${g.clase} ${g.tipo ?? ''} ${g.nivel ?? ''}`.toLowerCase().includes(q)));
  }, [resumen, clase, nivel, texto]);

  const cambiarFiltro = (poner: (v: string) => void) => (e: { target: { value: string } }) => { poner(e.target.value); setDesde(0); };
  const hayFiltro = !!(clase || nivel || texto);

  return (
    <div className="bim-detalle">
      <AvisosBim avisos={modelo.avisos} />

      <div className="bim-filtros">
        <div className="pestanas bim-vistas" role="tablist" aria-label="Vista del modelo">
          <button type="button" role="tab" aria-selected={vista === 'resumen'} className={vista === 'resumen' ? 'pestana activa' : 'pestana'} onClick={() => setVista('resumen')}>Resumen de cantidades</button>
          <button type="button" role="tab" aria-selected={vista === 'elementos'} className={vista === 'elementos' ? 'pestana activa' : 'pestana'} onClick={() => setVista('elementos')}>Elementos</button>
        </div>
        <label>Clase
          <select value={clase} onChange={cambiarFiltro(setClase)}>
            <option value="">Todas</option>
            {clases.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label>Nivel
          <select value={nivel} onChange={cambiarFiltro(setNivel)}>
            <option value="">Todos</option>
            {niveles.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <label>Buscar
          <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder={vista === 'resumen' ? 'clase, tipo o nivel' : 'nombre, tipo o GlobalId'} />
        </label>
        {hayFiltro && <button type="button" className="boton chico" onClick={() => { setClase(''); setNivel(''); setTexto(''); setBuscar(''); setDesde(0); }}>Quitar filtros</button>}
      </div>

      {error && <p className="mensaje error" role="alert">{error}</p>}

      {vista === 'resumen' && (
        resumen === null ? <p className="tenue">Cargando…</p> : grupos.length === 0 ? (
          <p className="tenue">{hayFiltro ? 'Nada coincide con esos filtros.' : 'El modelo no tiene elementos con cantidades que resumir.'}</p>
        ) : (
          <>
            <p className="tenue bim-nota">
              Suma de lo que declara el archivo, por clase, tipo y nivel. Pasa el mouse sobre una cantidad para ver su nombre original en el IFC.
              Estas cantidades <b>no cambian el presupuesto</b>: sirven para compararlas con el B-1.
            </p>
            <div className="tabla-caja">
              <table className="bim-tabla">
                <thead><tr><th>Clase</th><th>Tipo</th><th>Nivel</th><th className="num">Elementos</th><th>Cantidades del modelo</th></tr></thead>
                <tbody>
                  {(verTodos ? grupos : grupos.slice(0, GRUPOS_INICIALES)).map((g) => (
                    <tr key={`${g.clase}|${g.tipo}|${g.nivel}`}>
                      <td>{g.clase}</td>
                      <td>{g.tipo ?? <span className="tenue">—</span>}</td>
                      <td>{g.nivel ?? <span className="tenue">—</span>}</td>
                      <td className="num">{formatoEntero.format(g.elementos)}</td>
                      <td>
                        {g.cantidades.length === 0 ? <span className="bim-sin">Sin cantidades en el archivo</span> : (
                          <ul className="bim-cants">
                            {g.cantidades.map((q) => (
                              <li key={`${q.conjunto}|${q.nombre}`} title={`${q.conjunto} · ${q.nombre}\nPresente en ${q.en_elementos} de ${g.elementos} elementos`}>
                                <span>{nombreCantidad(q.nombre)}</span> <b>{textoCantidad(q.total, q.unidad)}</b>
                                {q.en_elementos < g.elementos && <small className="bim-parcial"> en {q.en_elementos} de {g.elementos}</small>}
                              </li>
                            ))}
                          </ul>
                        )}
                        {g.cantidades.length > 0 && g.sin_cantidades > 0 && <small className="bim-parcial">{g.sin_cantidades} sin ninguna cantidad</small>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!verTodos && grupos.length > GRUPOS_INICIALES && (
              <p><button type="button" className="boton" onClick={() => setVerTodos(true)}>Mostrar los {formatoEntero.format(grupos.length)} grupos (hay {formatoEntero.format(grupos.length - GRUPOS_INICIALES)} más)</button></p>
            )}
          </>
        )
      )}

      {vista === 'elementos' && (
        pagina === null ? <p className="tenue">Cargando…</p> : pagina.total === 0 ? (
          <p className="tenue">{hayFiltro ? 'Nada coincide con esos filtros.' : 'El modelo no tiene elementos.'}</p>
        ) : (
          <>
            <div className="bim-paginas">
              <span className="tenue">{formatoEntero.format(desde + 1)}–{formatoEntero.format(Math.min(desde + POR_PAGINA, pagina.total))} de {formatoEntero.format(pagina.total)} elementos{cargando ? ' · actualizando…' : ''}</span>
              <div className="acciones">
                <button type="button" className="boton chico" disabled={desde === 0 || cargando} onClick={() => setDesde(Math.max(0, desde - POR_PAGINA))}>← Anterior</button>
                <button type="button" className="boton chico" disabled={desde + POR_PAGINA >= pagina.total || cargando} onClick={() => setDesde(desde + POR_PAGINA)}>Siguiente →</button>
              </div>
            </div>
            <div className="tabla-caja">
              <table className="bim-tabla">
                <thead><tr><th>Clase</th><th>Nombre</th><th>Tipo</th><th>Nivel</th><th>Material</th><th>Cantidades</th><th>GlobalId</th></tr></thead>
                <tbody>
                  {pagina.elementos.map((e) => (
                    <tr key={e.id}>
                      <td>{e.clase}</td>
                      <td>{e.nombre ?? <span className="tenue">—</span>}</td>
                      <td>{e.tipo ?? <span className="tenue">—</span>}</td>
                      <td>{e.nivel ?? <span className="tenue">—</span>}</td>
                      <td>{e.materiales.length ? e.materiales.join(', ') : <span className="tenue">—</span>}</td>
                      <td>
                        {e.cantidades.length === 0 ? <span className="bim-sin">Sin cantidades</span> : (
                          <ul className="bim-cants">
                            {e.cantidades.map((q) => (
                              <li key={`${q.conjunto}|${q.nombre}`} title={`${q.conjunto} · ${q.nombre}`}>
                                <span>{nombreCantidad(q.nombre)}</span> <b>{textoCantidad(q.valor, q.unidad)}</b>
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                      <td><code className="bim-guid">{e.global_id}</code></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )
      )}
    </div>
  );
}
