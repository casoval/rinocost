import { useEffect, useMemo, useState } from 'react';
import { api, mensajeDe } from '../api';
import { ESTADOS, conSigno, numero, porcentaje, resumenFiltro } from '../bim/estados';
import { nombreCantidad } from '../bim/nombresCantidad';
import type { CoberturaBim, ComparacionBimOut, EstadoComparacion, ItemComparacionBim, ModeloBimOut, ProyectoOut, VinculoBimOut } from '../types';
import { confirmar } from '../avisos';

interface Props {
  proyecto: ProyectoOut;
  comparacion: ComparacionBimOut | null;
  modelos: ModeloBimOut[]; // solo los listos
  /** Se llama tras cualquier cambio (quitar un vínculo, usar la cantidad del modelo) para volver a calcular. */
  onCambio: () => Promise<void>;
  onProyecto: (p: ProyectoOut) => void;
  onVincular: (item: ItemComparacionBim) => void;
  onEditar: (v: VinculoBimOut, item: ItemComparacionBim) => void;
}

type Filtro = 'todos' | 'vinculados' | EstadoComparacion;

const TARJETAS: { estado: EstadoComparacion; clase: string }[] = [
  { estado: 'coincide', clase: 'verde' },
  { estado: 'difiere_poco', clase: 'amarillo' },
  { estado: 'difiere_mucho', clase: 'rojo' },
  { estado: 'revisar', clase: 'naranja' },
  { estado: 'sin_b1', clase: 'sin' },
  { estado: 'sin_vinculo', clase: 'sin' },
];

export function ComparacionBim({ proyecto, comparacion, modelos, onCambio, onProyecto, onVincular, onEditar }: Props) {
  const [filtro, setFiltro] = useState<Filtro>('todos');
  const [texto, setTexto] = useState('');
  const [abiertos, setAbiertos] = useState<Set<number>>(new Set());
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [trabajando, setTrabajando] = useState(false);

  const visibles = useMemo(() => {
    const q = texto.trim().toLowerCase();
    return (comparacion?.items ?? []).filter((i) =>
      (filtro === 'todos' || (filtro === 'vinculados' ? i.estado !== 'sin_vinculo' : i.estado === filtro)) &&
      (!q || `${i.numero} ${i.descripcion} ${i.modulo}`.toLowerCase().includes(q)));
  }, [comparacion, filtro, texto]);

  const alternar = (id: number) => setAbiertos((a) => { const n = new Set(a); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  async function quitar(v: VinculoBimOut, item: ItemComparacionBim) {
    if (!(await confirmar({ titulo: 'Quitar el vínculo', mensaje: `¿Quitar este vínculo del ítem «${item.descripcion}»? Los elementos del modelo no se tocan.`, peligro: true, aceptar: 'Quitar' }))) return;
    setTrabajando(true);
    setError('');
    setInfo('');
    try {
      await api.borrarVinculoBim(proyecto.id, v.id);
      await onCambio();
    } catch (e) { setError(mensajeDe(e)); } finally { setTrabajando(false); }
  }

  async function usarCantidad(item: ItemComparacionBim) {
    const nueva = item.cantidad_modelo;
    if (nueva === null) return;
    const antes = item.cantidad_b1 === null ? 'sin cantidad' : `${numero(item.cantidad_b1)} ${item.unidad}`;
    if (!(await confirmar({ titulo: 'Cambiar la cantidad', mensaje: `Se cambiará la cantidad del ítem «${item.descripcion}» de ${antes} a ${numero(nueva)} ${item.unidad} (la que sale del modelo).\n\nEsto afecta el presupuesto. ¿Continuar?`, aceptar: 'Cambiar cantidad' }))) return;
    setTrabajando(true);
    setError('');
    setInfo('');
    try {
      await api.aplicarCantidadBim(proyecto.id, item.item_id);
      onProyecto(await api.obtener(proyecto.id));
      await onCambio();
      setInfo(`Cantidad del ítem «${item.descripcion}» actualizada a ${numero(nueva)} ${item.unidad}.`);
    } catch (e) { setError(mensajeDe(e)); } finally { setTrabajando(false); }
  }

  if (modelos.length === 0) {
    return <p className="tenue">Primero importa un modelo en la sección «Modelos»: sin modelo no hay con qué comparar.</p>;
  }
  if (comparacion === null) return <p className="tenue">Calculando la comparación…</p>;
  if (comparacion.items.length === 0) return <p className="tenue">Este proyecto todavía no tiene ítems. Cuando los tenga, aquí podrás vincularlos con los elementos del modelo.</p>;

  const r = comparacion.resumen;
  const u = comparacion.umbrales;
  let moduloActual = '';
  return (
    <div className="bim-comparacion">
      <p className="tenue bim-nota">
        Compara la cantidad del <b>B-1</b> con la que sale de los elementos del modelo que vincules a cada ítem. <b>Coincide</b> si la diferencia es de
        hasta {numero(u.coincide)} %; <b>difiere poco</b> hasta {numero(u.poco)} %; más que eso, <b>difiere mucho</b>. El B-1 manda: nunca se modifica.
      </p>
      <div className="semaforo-resumen" aria-label="Resumen de la comparación">
        {TARJETAS.map(({ estado, clase }) => (
          <button key={estado} type="button" className={`tarjeta-sem ${clase}${filtro === estado ? ' elegida' : ''}`} title={ESTADOS[estado].ayuda}
                  onClick={() => setFiltro(filtro === estado ? 'todos' : estado)} aria-pressed={filtro === estado}>
            <strong>{r[estado]}</strong><span>{ESTADOS[estado].titulo}</span>
          </button>
        ))}
      </div>

      <div className="bim-filtros">
        <label>Mostrar
          <select value={filtro} onChange={(e) => setFiltro(e.target.value as Filtro)}>
            <option value="todos">Todos los ítems ({r.items})</option>
            <option value="vinculados">Solo vinculados ({r.vinculados})</option>
            {TARJETAS.map(({ estado }) => <option key={estado} value={estado}>{ESTADOS[estado].titulo} ({r[estado]})</option>)}
          </select>
        </label>
        <label>Buscar
          <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="número o descripción" />
        </label>
      </div>

      {error && <p className="mensaje error" role="alert">{error}</p>}
      {info && <p className="mensaje" role="status">{info}</p>}

      {visibles.length === 0 ? <p className="tenue">Ningún ítem coincide con ese filtro.</p> : (
        <div className="tabla-caja">
          <table className="bim-tabla bim-comp">
            <thead>
              <tr><th>N.º</th><th>Descripción</th><th>Unidad</th><th className="num">B-1</th><th className="num">Modelo</th><th className="num">Diferencia</th><th className="num">%</th><th>Estado</th><th /></tr>
            </thead>
            <tbody>
              {visibles.map((i) => {
                const filas = [];
                if (i.modulo !== moduloActual) {
                  moduloActual = i.modulo;
                  filas.push(<tr key={`m-${i.item_id}`} className="bim-modulo"><td colSpan={9}>{i.modulo}</td></tr>);
                }
                const e = ESTADOS[i.estado];
                const abierto = abiertos.has(i.item_id);
                const puedeUsar = !i.bloqueado && i.cantidad_modelo !== null && i.estado !== 'revisar' && i.estado !== 'sin_vinculo' && i.cantidad_modelo !== i.cantidad_b1;
                filas.push(
                  <tr key={i.item_id} data-testid={`fila-item-${i.item_id}`}>
                    <td>{i.numero}</td>
                    <td>
                      {i.vinculos.length > 0 ? (
                        <button type="button" className="bim-enlace" aria-expanded={abierto} onClick={() => alternar(i.item_id)}>{abierto ? '▾' : '▸'} {i.descripcion}</button>
                      ) : i.descripcion}
                      {i.bloqueado && <span className="chip" title="Viene del B-1: su cantidad no se modifica">B-1</span>}
                    </td>
                    <td>{i.unidad}</td>
                    <td className="num">{numero(i.cantidad_b1)}</td>
                    <td className="num"><b>{numero(i.cantidad_modelo)}</b></td>
                    <td className="num">{conSigno(i.diferencia)}</td>
                    <td className="num">{porcentaje(i.porcentaje)}</td>
                    <td><span className={`chip ${e.chip}`} title={e.ayuda}>{e.titulo}</span></td>
                    <td className="acciones">
                      <button type="button" className="boton chico" disabled={trabajando} onClick={() => onVincular(i)}>{i.vinculos.length ? '＋ Vínculo' : 'Vincular…'}</button>
                      {puedeUsar && <button type="button" className="boton chico" disabled={trabajando} onClick={() => void usarCantidad(i)} title="Cambia la cantidad de este ítem por la del modelo">Usar la del modelo</button>}
                    </td>
                  </tr>,
                );
                if (abierto) {
                  filas.push(
                    <tr key={`v-${i.item_id}`} className="bim-vinculos-fila">
                      <td />
                      <td colSpan={8}>
                        <ul className="bim-vinculos">
                          {i.vinculos.map((v) => (
                            <li key={v.id}>
                              <div>
                                <b>{v.cantidad === null ? 'sin calcular' : `${numero(v.cantidad)} ${i.unidad}`}</b>{' '}
                                <span className="tenue">= {v.nombre === '__elementos__' ? 'conteo de elementos' : nombreCantidad(v.nombre)}{v.factor !== 1 ? ` × ${numero(v.factor)}` : ''} · {v.modelo}</span>
                                <div className="tenue">{resumenFiltro(v.filtro)} · {v.elementos} {v.elementos === 1 ? 'elemento' : 'elementos'}</div>
                                {v.nota && <div className="tenue">Nota: {v.nota}</div>}
                                {v.aviso && <div className="bim-parcial">{v.aviso}</div>}
                              </div>
                              <div className="acciones">
                                <button type="button" className="boton chico" onClick={() => onEditar(v, i)}>Editar</button>
                                <button type="button" className="boton chico peligro" disabled={trabajando} onClick={() => void quitar(v, i)}>Quitar</button>
                              </div>
                            </li>
                          ))}
                        </ul>
                      </td>
                    </tr>,
                  );
                }
                return filas;
              })}
            </tbody>
          </table>
        </div>
      )}

      <Cobertura proyectoId={proyecto.id} modelos={modelos} version={comparacion} />
    </div>
  );
}

/** Qué elementos del modelo no están vinculados a ningún ítem: sirve para no olvidar partidas. */
function Cobertura({ proyectoId, modelos, version }: { proyectoId: number; modelos: ModeloBimOut[]; version: unknown }) {
  const [modeloId, setModeloId] = useState(modelos[0]?.id ?? 0);
  const [datos, setDatos] = useState<CoberturaBim | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!modelos.some((m) => m.id === modeloId)) setModeloId(modelos[0]?.id ?? 0);
  }, [modelos, modeloId]);
  useEffect(() => {
    if (!modeloId) return;
    setError('');
    api.coberturaBim(proyectoId, modeloId).then(setDatos).catch((e) => setError(mensajeDe(e)));
  }, [proyectoId, modeloId, version]);
  if (!modeloId) return null;
  const pct = datos && datos.total ? Math.round((datos.vinculados / datos.total) * 100) : 0;
  return (
    <details className="panel bim-cobertura" open>
      <summary><b>¿Qué falta vincular?</b> {datos && <span className="tenue">— {datos.vinculados} de {datos.total} elementos vinculados ({pct} %)</span>}</summary>
      {modelos.length > 1 && (
        <label className="campo-linea">Modelo
          <select value={modeloId} onChange={(e) => setModeloId(Number(e.target.value))}>{modelos.map((m) => <option key={m.id} value={m.id}>{m.archivo}</option>)}</select>
        </label>
      )}
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {datos && (datos.sin_vincular === 0 ? <p className="bim-ok"><b className="ok">Todos los elementos del modelo están vinculados.</b></p> : (
        <>
          <p className="tenue bim-nota">Un elemento puede estar en varios ítems (por ejemplo el muro y su revoque). Aquí cuenta como vinculado si está al menos en uno. Si falta algo importante, es una partida que tal vez no está en el presupuesto.</p>
          <div className="tabla-caja">
            <table className="bim-tabla">
              <thead><tr><th>Clase</th><th className="num">Elementos</th><th className="num">Vinculados</th><th className="num">Sin vincular</th></tr></thead>
              <tbody>
                {datos.clases.map((c) => (
                  <tr key={c.clase}><td>{c.clase}</td><td className="num">{c.total}</td><td className="num">{c.vinculados}</td>
                    <td className="num">{c.sin_vincular > 0 ? <b className="bim-parcial">{c.sin_vincular}</b> : 0}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ))}
    </details>
  );
}
