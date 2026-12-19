import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ModoRecursos, PreguntaOut, PreguntasOut, ProyectoOut } from '../types';
import { ChipSemaforo } from './Semaforo';
import { useBusqueda } from './useBusqueda';
import './preguntas.css';
import { confirmar } from '../avisos';
import { importe, monedaDeEntrada, simbolo } from '../moneda';

const ROTULO = { apu: 'Ítem', recurso: 'Recurso', precio: 'Precio', cantidad: 'Cantidad' } as const;
const formato = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });
const num = (v: string | null) => (v == null ? '' : formato.format(Number(v)));

interface Props {
  proyectoId: number;
  bibliotecaIds: number[];
  modo: ModoRecursos;
  ocupado: boolean;
  version: string;
  onActualizar: (p: ProyectoOut) => void;
  onInfo: (mensaje: string) => void;
  onError: (mensaje: string) => void;
}

/** Buscar otro recurso de las bibliotecas para responder una pregunta de recurso. */
function BuscarOtro({ q, bibliotecaIds, onElegir }: { q: PreguntaOut; bibliotecaIds: number[]; onElegir: (opcion: string) => void }) {
  const [texto, setTexto] = useState('');
  const { resultados, cargando } = useBusqueda(
    (t) => api.buscarRecursos(q.items[0].id, t, q.recurso_tipo ?? 'material', bibliotecaIds), texto, 2, 200, q.id);
  return (
    <div className="pregunta-buscar">
      <input type="search" className="buscador-entrada" value={texto} onChange={(e) => setTexto(e.target.value)}
             placeholder="Buscar otro recurso en tus bibliotecas… (mínimo 2 letras)" aria-label="Buscar otro recurso" />
      {cargando && <span className="tenue">Buscando…</span>}
      {resultados.length > 0 && (
        <ul className="res-lista res-recursos">
          {resultados.map((r) => (
            <li key={r.recurso_id} className="res-fila">
              <div className="res-fila-texto">
                <strong>{r.nombre}</strong>
                <div className="tenue">{r.unidad} · {r.precio ? importe(r.precio) : 'sin precio'} · {r.biblioteca} <span className="chip bib">#{r.prioridad}</span></div>
              </div>
              <button type="button" className="boton" onClick={() => onElegir(`rec:${r.recurso_id}`)}>Es este</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Cola de preguntas del modo semiautomático: todo lo que no es dato confiable, de mayor a menor impacto. */
export function Preguntas({ proyectoId, bibliotecaIds, modo, ocupado, version, onActualizar, onInfo, onError }: Props) {
  const [datos, setDatos] = useState<PreguntasOut | null>(null);
  const [cargando, setCargando] = useState(true);
  const [recarga, setRecarga] = useState(0);
  const [trabajando, setTrabajando] = useState(false);
  const [abierta, setAbierta] = useState<string | null>(null);
  const [precios, setPrecios] = useState<Record<string, string>>({});
  const [cantidades, setCantidades] = useState<Record<string, Record<number, string>>>({});
  const clave = bibliotecaIds.join(',');

  useEffect(() => {
    let vivo = true;
    setCargando(true);
    api.preguntas(proyectoId, bibliotecaIds)
      .then((d) => { if (vivo) setDatos(d); })
      .catch((e) => { if (vivo) onError(mensajeDe(e)); })
      .finally(() => { if (vivo) setCargando(false); });
    return () => { vivo = false; };
    // onError y bibliotecaIds cambian de identidad en cada render: la clave y la versión bastan
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proyectoId, version, recarga, clave]);

  const preguntas = datos?.preguntas ?? [];
  const activa = abierta ?? preguntas[0]?.id ?? null;

  async function trabajar(accion: () => Promise<void>) {
    try { setTrabajando(true); onError(''); await accion(); } catch (e) { onError(mensajeDe(e)); } finally { setTrabajando(false); }
  }
  const enviar = (q: PreguntaOut, c: { opcion?: string; valor?: string; valores?: Record<number, string> }) => trabajar(async () => {
    const r = await api.responderPregunta(proyectoId, { id: q.id, ...c, moneda: c.valor ? monedaDeEntrada() : undefined, modo, biblioteca_ids: bibliotecaIds.length ? bibliotecaIds : null });
    onActualizar(r.proyecto);
    setAbierta(null);
    setRecarga((n) => n + 1);
    onInfo(r.restantes === 0 ? 'Respondida. ¡No quedan preguntas!' : `Respondida. Quedan ${r.restantes}.`);
  });
  const omitir = (q: PreguntaOut) => trabajar(async () => {
    await api.omitirPregunta(proyectoId, q.id);
    setAbierta(null);
    setRecarga((n) => n + 1);
  });
  const restaurar = () => trabajar(async () => { await api.restaurarPreguntas(proyectoId); setRecarga((n) => n + 1); });
  const resolverResto = async () => {
    if (!(await confirmar({ titulo: 'Estimar lo que falta', mensaje: 'Se estimará lo que siga sin cantidad o precio, marcado en naranja o rojo. Lo que ya respondiste no se toca. ¿Continuar?', aceptar: 'Estimar' }))) return;
    void trabajar(async () => {
      const r = await api.completarConEstimaciones(proyectoId, bibliotecaIds);
      onActualizar(r.proyecto);
      setRecarga((n) => n + 1);
      onInfo(`Se estimaron ${r.lineas} líneas en ${r.items} ítems` +
        (r.sin_base ? ` · ${r.sin_base} líneas siguen pendientes porque tus bibliotecas no dan base para estimarlas` : '') +
        (r.sin_precio ? ` · ítems sin precio: ${r.sin_precio}` : '') + '.');
    });
  };

  const teclas = (e: React.KeyboardEvent) => {
    const tag = (e.target as HTMLElement).tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || e.ctrlKey || e.metaKey || e.altKey) return;
    const q = preguntas.find((p) => p.id === activa);
    if (!q || trabajando) return;
    if (/^[1-9]$/.test(e.key) && q.opciones[Number(e.key) - 1]) { e.preventDefault(); void enviar(q, { opcion: q.opciones[Number(e.key) - 1].id }); }
    else if (e.key.toLowerCase() === 's') { e.preventDefault(); void omitir(q); }
  };

  return (
    <section className="panel preguntas" aria-labelledby="t-preguntas" onKeyDown={teclas}>
      <div className="preguntas-cab">
        <h3 id="t-preguntas">
          Preguntas del modo semi{datos ? `: ${datos.total} ${datos.total === 1 ? 'pendiente' : 'pendientes'}` : ''}
        </h3>
        {datos && datos.total > 0 && <span className="tenue">Afectan unos {importe(datos.impacto_total)} del presupuesto</span>}
      </div>
      <p className="tenue nota">
        Todo lo que no es dato confiable, de mayor a menor impacto. Lo que respondes queda en verde, se recuerda para tus próximos
        proyectos y el modo automático no lo pisa. Atajos: <kbd>1</kbd>–<kbd>9</kbd> elige una opción, <kbd>S</kbd> omite.
      </p>
      <div className="acciones">
        <button type="button" className="boton" disabled={ocupado || trabajando} onClick={resolverResto}
                title="Estima lo que siga pendiente (naranja o rojo) sin tocar lo que respondiste">
          Resolver el resto en automático
        </button>
        {datos && datos.omitidas > 0 && (
          <button type="button" className="boton" disabled={ocupado || trabajando} onClick={() => void restaurar()}>
            Volver a mostrar las omitidas ({datos.omitidas})
          </button>
        )}
      </div>
      {cargando && !datos && <p className="tenue">Buscando qué preguntar…</p>}
      {datos && datos.total === 0 && (
        <p className="mensaje info" role="status">
          No quedan preguntas: todo lo del presupuesto es dato confiable o lo decidiste tú.
          {datos.omitidas > 0 && ` Hay ${datos.omitidas} omitidas.`}
        </p>
      )}
      <ol className="pregunta-lista">
        {preguntas.map((q) => {
          const abierto = activa === q.id;
          return (
            <li key={q.id} className={abierto ? 'pregunta abierta' : 'pregunta'}>
              <button type="button" className="pregunta-cab-btn" aria-expanded={abierto} onClick={() => setAbierta(abierto ? '' : q.id)}>
                <span className={`chip tipo-${q.tipo}`}>{ROTULO[q.tipo]}</span>
                <span className="pregunta-titulo">{q.titulo}</span>
                <span className="tenue pregunta-impacto">Afecta {importe(q.impacto)}</span>
              </button>
              {abierto && (
                <div className="pregunta-cuerpo">
                  <p className="tenue">{q.contexto}</p>
                  <p className="tenue">
                    {q.n_items === 1 ? 'Ítem ' : 'Ítems '}{q.items.map((i) => i.numero).join(', ')}
                    {q.n_items > q.items.length ? ` y ${q.n_items - q.items.length} más` : ''}
                  </p>

                  {q.tipo === 'cantidad' ? (
                    <>
                      <table className="tabla-apu pregunta-tabla">
                        <thead><tr><th>Recurso</th><th>Unidad</th><th className="num">Cantidad</th><th>Referencia</th></tr></thead>
                        <tbody>
                          {q.lineas.map((l) => (
                            <tr key={l.linea_id}>
                              <td>{l.descripcion} <ChipSemaforo valor={l.semaforo} /></td>
                              <td>{l.unidad}</td>
                              <td className="num">
                                <input className="mini corto" inputMode="decimal" aria-label={`Cantidad de ${l.descripcion}`} placeholder="—"
                                       value={cantidades[q.id]?.[l.linea_id] ?? num(l.actual ?? l.propuesta)}
                                       onChange={(e) => setCantidades({ ...cantidades, [q.id]: { ...cantidades[q.id], [l.linea_id]: e.target.value } })} />
                              </td>
                              <td className="tenue">
                                {l.minimo && l.maximo ? `rango ${num(l.minimo)}–${num(l.maximo)}. ` : ''}{l.nota}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      <div className="acciones">
                        <button type="button" className="boton primario" disabled={ocupado || trabajando} onClick={() => {
                          const v: Record<number, string> = {};
                          q.lineas.forEach((l) => { const t = (cantidades[q.id]?.[l.linea_id] ?? num(l.actual ?? l.propuesta)).trim(); if (t) v[l.linea_id] = t; });
                          void enviar(q, { valores: v });
                        }}>Guardar estas cantidades</button>
                      </div>
                    </>
                  ) : (
                    q.opciones.length > 0 && (
                      <ul className="opciones">
                        {q.opciones.map((o, i) => (
                          <li key={o.id}>
                            <button type="button" className={o.recomendada ? 'pregunta-opcion recomendada' : 'pregunta-opcion'} disabled={ocupado || trabajando}
                                    onClick={() => void enviar(q, { opcion: o.id })}>
                              <span className="opcion-num" aria-hidden="true">{i + 1}</span>
                              <span className="opcion-texto">
                                <strong>{o.etiqueta}</strong>
                                {o.recomendada && <span className="chip alta">recomendada</span>}
                                <ChipSemaforo valor={o.semaforo} />
                                {o.detalle && <span className="tenue">{o.detalle}</span>}
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    )
                  )}

                  {q.tipo === 'recurso' && q.recurso_tipo && (
                    <BuscarOtro q={q} bibliotecaIds={bibliotecaIds} onElegir={(opcion) => void enviar(q, { opcion })} />
                  )}
                  {q.pide_valor && (
                    <div className="acciones pregunta-valor">
                      <label className="campo">{q.tipo === 'recurso' ? `No está en mis bibliotecas: precio (${simbolo()})` : `O escribe el precio (${simbolo()})`}
                        <input className="mini" inputMode="decimal" value={precios[q.id] ?? ''} placeholder="0,00"
                               onChange={(e) => setPrecios({ ...precios, [q.id]: e.target.value })}
                               onKeyDown={(e) => { if (e.key === 'Enter' && (precios[q.id] ?? '').trim()) { e.preventDefault(); void enviar(q, { valor: precios[q.id] }); } }} />
                      </label>
                      <button type="button" className="boton primario" disabled={ocupado || trabajando || !(precios[q.id] ?? '').trim()}
                              onClick={() => void enviar(q, { valor: precios[q.id] })}>Aplicar a todos</button>
                    </div>
                  )}
                  <div className="acciones">
                    <button type="button" className="enlace" disabled={ocupado || trabajando} onClick={() => void omitir(q)}>Omitir por ahora (S)</button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
