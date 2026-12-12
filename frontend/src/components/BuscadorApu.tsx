import { useState } from 'react';
import { api, mensajeDe } from '../api';
import type { AgregarOut, ApuBusquedaOut, ItemOut, ModoRecursos, ProyectoOut } from '../types';
import { useBusqueda } from './useBusqueda';
import { confirmar } from '../avisos';

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const bs = (v: string | null) => (v == null ? '—' : formato.format(Number(v)));
const num = (v: string | null) => (v == null ? '—' : new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 }).format(Number(v)));
const TIPO = { material: 'Material', mano_obra: 'Mano de obra', equipo: 'Equipo' } as const;

export function resumenAgregado(r: AgregarOut): string {
  const partes = [];
  if (r.agregadas) partes.push(`añadidos ${r.agregadas}`);
  if (r.completadas) partes.push(`completados ${r.completadas} que ya estaban`);
  if (r.omitidas) partes.push(`${r.omitidas} ya estaban con datos`);
  const base = partes.length ? partes.join(' · ') : 'no hubo cambios';
  return `${base.charAt(0).toUpperCase()}${base.slice(1)}.${r.avisos.length ? ` ${r.avisos.join(' ')}` : ''}`;
}

interface Props {
  item: ItemOut;
  modo: ModoRecursos;
  bibliotecaIds: number[];
  ocupado: boolean;
  version: string;
  onActualizar: (p: ProyectoOut) => void;
  onError: (mensaje: string) => void;
  onCerrar: () => void;
}

/** Busca en las bibliotecas un ítem parecido y deja elegir qué recursos añadir (o usarlo completo). */
export function BuscadorApu({ item, modo, bibliotecaIds, ocupado, version, onActualizar, onError, onCerrar }: Props) {
  const [q, setQ] = useState('');
  const [abierto, setAbierto] = useState<number | null>(null); // -1 = todos cerrados
  const [marcas, setMarcas] = useState<Record<number, boolean>>({});
  const [info, setInfo] = useState('');
  const [trabajando, setTrabajando] = useState(false);
  const { resultados, cargando, error } = useBusqueda<ApuBusquedaOut>(
    (t) => api.buscarApus(item.id, t, bibliotecaIds), q, 0, 250, version);

  const efectivo = abierto ?? resultados[0]?.apu_id ?? null;
  const marcada = (l: ApuBusquedaOut['lineas'][number]) => marcas[l.id] ?? l.accion !== 'sin_cambios';

  async function trabajar(accion: () => Promise<void>) {
    try { setTrabajando(true); onError(''); await accion(); } catch (e) { onError(mensajeDe(e)); } finally { setTrabajando(false); }
  }
  const anadir = (r: ApuBusquedaOut) => trabajar(async () => {
    const ids = r.lineas.filter(marcada).map((l) => l.id);
    if (ids.length === 0) return;
    const out = await api.agregarDesdeApu(item.id, { apu_id: r.apu_id, linea_ids: ids });
    onActualizar(out.proyecto);
    setInfo(resumenAgregado(out));
  });
  const usarCompleto = async (r: ApuBusquedaOut) => {
    if ((item.apu?.lineas.length ?? 0) > 0 && !(await confirmar({ titulo: 'Reemplazar el APU', mensaje: 'Esto reemplaza el APU actual del ítem por una copia de «' + r.nombre + '». ¿Continuar?', aceptar: 'Reemplazar', peligro: true }))) return;
    void trabajar(async () => {
      onActualizar(await api.vincular(item.id, { apu_id: r.apu_id, modo, recordar: true, confianza: r.confianza }));
      onCerrar();
    });
  };

  return (
    <div className="buscador buscador-apu" role="region" aria-label="Buscar en tus bibliotecas" onKeyDown={(e) => { if (e.key === 'Escape') onCerrar(); }}>
      <div className="buscador-cab">
        <input type="search" autoFocus value={q} onChange={(e) => setQ(e.target.value)} className="buscador-entrada"
               placeholder="Buscar un ítem parecido en tus bibliotecas… (ej. contrapiso, piso cerámica)" aria-label="Buscar un ítem en tus bibliotecas" />
        <button type="button" className="boton" onClick={onCerrar}>Cerrar</button>
      </div>
      <p className="tenue buscador-ayuda">
        {q.trim() ? 'Resultados de tu búsqueda' : 'Los más parecidos a este ítem'}: entre los que se parecen igual va primero el más completo y el de la biblioteca de menor número de prioridad.
      </p>
      {cargando && <p className="tenue">Buscando…</p>}
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {info && <p className="mensaje info buscador-info" role="status">{info}</p>}
      {!cargando && !error && resultados.length === 0 && (
        <p className="tenue">{q.trim() ? 'No hay nada con esas palabras en tus bibliotecas.' : 'No hay ítems parecidos en tus bibliotecas. Escribe otra palabra para buscar.'}</p>
      )}
      <ul className="res-lista">
        {resultados.map((r) => {
          const abierta = efectivo === r.apu_id;
          const elegidas = r.lineas.filter(marcada).length;
          return (
            <li key={r.apu_id} className={abierta ? 'res-card abierta' : 'res-card'}>
              <button type="button" className="res-cab" aria-expanded={abierta} onClick={() => setAbierto(abierta ? -1 : r.apu_id)}>
                <span className="res-nombre">{r.nombre}</span>
                <span className="res-chips">
                  <span className="chip bib" title="Biblioteca y su número de prioridad (1 = la primera)">{r.biblioteca} · #{r.prioridad}</span>
                  <span className={`chip ${r.compatible_unidad ? 'alta' : 'baja'}`} title={r.compatible_unidad ? 'Misma unidad que el ítem' : `El ítem está en ${item.unidad}`}>
                    {r.unidad || 'sin unidad'}{!r.compatible_unidad && ` ≠ ${item.unidad}`}
                  </span>
                  {r.pedidos > 0 && (
                    <span className={`chip ${r.cubiertos === r.pedidos ? 'alta' : r.cubiertos > 0 ? 'media' : 'baja'}`} title="Recursos que pide el pliego y este ítem trae">
                      {r.cubiertos}/{r.pedidos} del pliego
                    </span>
                  )}
                  <span className="chip" title="Líneas con cantidad y precio">{Math.round(r.completitud * 100)} % completo</span>
                  {r.costo && <span className="tenue res-costo">Bs {bs(r.costo)}</span>}
                </span>
              </button>
              {abierta && (
                <div className="res-detalle">
                  {r.criterios.length > 0 && <ul className="res-criterios">{r.criterios.map((c, i) => <li key={i}>{c}</li>)}</ul>}
                  <table className="tabla-apu res-tabla">
                    <thead>
                      <tr><th><span className="solo-lector">Añadir</span></th><th>Recurso</th><th>Unidad</th><th className="num">Cantidad</th><th className="num">Precio (Bs)</th></tr>
                    </thead>
                    <tbody>
                      {r.lineas.map((l) => (
                        <tr key={l.id} className={l.ya_en_item ? 'ya' : ''}>
                          <td><input type="checkbox" checked={marcada(l)} aria-label={`Añadir ${l.descripcion}`}
                                     onChange={(e) => setMarcas({ ...marcas, [l.id]: e.target.checked })} /></td>
                          <td>{l.descripcion} <span className="tenue">({TIPO[l.tipo].toLowerCase()})</span>
                            {l.accion === 'completar' && <span className="chip media" title={l.nota ?? ''}>completa la que ya está</span>}
                            {l.accion === 'sin_cambios' && <span className="chip req" title={l.nota ?? ''}>ya está</span>}
                            {l.ya_en_item && l.nota && <div className="tenue res-nota">{l.nota}</div>}</td>
                          <td>{l.unidad}</td>
                          <td className="num">{num(l.cantidad)}</td>
                          <td className="num">{bs(l.precio_unitario)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <div className="acciones">
                    <button type="button" className="boton primario" disabled={ocupado || trabajando || elegidas === 0} onClick={() => void anadir(r)}>
                      Añadir o completar {elegidas} {elegidas === 1 ? 'recurso' : 'recursos'}
                    </button>
                    <button type="button" className="boton" disabled={ocupado || trabajando} onClick={() => usarCompleto(r)}
                            title="Reemplaza el APU del ítem por una copia de este ítem de la biblioteca, según el modo de recursos elegido">
                      Usar este ítem completo
                    </button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
