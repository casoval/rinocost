import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { BibliotecaOut, ResultadoBusqueda, TipoBusqueda } from '../types';
import { importe } from '../moneda';

const QUE: Record<TipoBusqueda, string> = { item: 'ítems', material: 'materiales', mano_obra: 'mano de obra', equipo: 'equipo' };
const bs = (t: string | null) => importe(t, 'sin precio');

interface Props {
  bid: number;                                  // la biblioteca que se está editando (a la que se trae)
  tipo: TipoBusqueda;                           // lo que se busca: depende de la pestaña
  bibliotecas: BibliotecaOut[];
  onCambio: () => void;                         // se trajo algo: recargar
  onMensaje: (texto: string, error?: boolean) => void;
  onIr: (r: ResultadoBusqueda) => void;         // abrir el resultado donde está
}

/** Buscador chico de cada pestaña: busca ítems o recursos en todas las bibliotecas o en una, y permite traer el resultado. */
export function BuscadorBiblioteca({ bid, tipo, bibliotecas, onCambio, onMensaje, onIr }: Props) {
  const [q, setQ] = useState('');
  const [alcance, setAlcance] = useState('todas');
  const [resultados, setResultados] = useState<ResultadoBusqueda[]>([]);
  const [buscado, setBuscado] = useState(false);
  const [version, setVersion] = useState(0);     // sube al traer algo: se vuelve a buscar para actualizar «ya la tienes»
  const [trayendo, setTrayendo] = useState<number | null>(null);
  const activo = q.trim().length >= 2;

  useEffect(() => {
    if (!activo) { setResultados([]); setBuscado(false); return; }
    let vigente = true;
    const t = window.setTimeout(() => {
      api.edBuscar(bid, q.trim(), tipo, alcance)
        .then((r) => { if (vigente) { setResultados(r); setBuscado(true); } })
        .catch((e) => { if (vigente) onMensaje(mensajeDe(e), true); });
    }, 250);
    return () => { vigente = false; window.clearTimeout(t); };
  }, [q, alcance, tipo, bid, version]);

  async function traer(r: ResultadoBusqueda) {
    setTrayendo(r.id);
    try {
      if (r.tipo === 'item') {
        const x = await api.edCopiarItems(bid, [r.id]);
        onMensaje(x.agregados > 0 ? `«${r.nombre}» traído desde «${r.biblioteca_nombre}».` : (x.omitidos[0] ?? 'No se trajo nada.'), x.agregados === 0);
      } else {
        await api.edCopiarRecurso(bid, r.id);
        onMensaje(`«${r.nombre}» traído desde «${r.biblioteca_nombre}».`);
      }
      setVersion((v) => v + 1);
      onCambio();
    } catch (e) { onMensaje(mensajeDe(e), true); } finally { setTrayendo(null); }
  }

  return (
    <div className="buscador" role="search" aria-label={`Buscador de ${QUE[tipo]}`}>
      <div className="buscador-fila">
        <label className="buscador-campo">
          <span aria-hidden="true">🔎</span>
          <input type="search" className="campo" aria-label={`Buscar ${QUE[tipo]} en las bibliotecas`} placeholder={`Buscar ${QUE[tipo]} en las bibliotecas…`}
            value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label className="buscador-alcance">
          <span>en</span>
          <select aria-label="Dónde buscar" value={alcance} onChange={(e) => setAlcance(e.target.value)}>
            <option value="todas">Todas las bibliotecas</option>
            {bibliotecas.map((b) => <option key={b.id} value={String(b.id)}>{b.nombre}{b.id === bid ? ' (esta)' : ''}</option>)}
          </select>
        </label>
      </div>
      {q.trim().length === 1 && <p className="tenue">Escribe al menos 2 letras.</p>}
      {activo && (
        <div className="buscador-resultados" aria-live="polite">
          {buscado && resultados.length === 0 && <p className="tenue">No hay {QUE[tipo]} con «{q.trim()}» {alcance === 'todas' ? 'en ninguna biblioteca' : 'en esa biblioteca'}.</p>}
          {resultados.length > 0 && (
            <ul>
              {resultados.map((r) => (
                <li key={`${r.tipo}-${r.id}`} className="res-fila">
                  <span className="res-info">
                    <strong>{r.nombre}</strong>
                    <span className="tenue">{r.unidad || 'sin unidad'} · {bs(r.valor)} · {r.detalle}</span>
                  </span>
                  <span className="chip-biblioteca" title="Biblioteca donde está">{r.biblioteca_nombre}{r.es_de_esta ? ' (esta)' : ''}</span>
                  <button type="button" className="boton chico" onClick={() => { onIr(r); setQ(''); }}>{r.tipo === 'item' ? 'Abrir ítem' : 'Ir al recurso'} →</button>
                  {r.es_de_esta
                    ? <span className="ya-esta">Ya es de esta biblioteca</span>
                    : r.ya_esta
                      ? <span className="ya-esta" title="Tienes uno con el mismo nombre y unidad">Ya tienes uno igual</span>
                      : <button type="button" className="boton chico primario" disabled={trayendo === r.id} onClick={() => void traer(r)}>Traer a esta biblioteca</button>}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
