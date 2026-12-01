import { useId, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ItemOut, ProyectoOut, RecursoBusquedaOut } from '../types';
import { resumenAgregado } from './BuscadorApu';
import { useBusqueda } from './useBusqueda';

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const bs = (v: string | null) => (v == null ? 'sin precio' : `Bs ${formato.format(Number(v))}`);
const num = (v: string | null) => (v == null ? '' : new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 }).format(Number(v)));
const ROTULO = { material: 'material', mano_obra: 'mano de obra', equipo: 'equipo' } as const;

interface Props {
  tipo: 'material' | 'mano_obra' | 'equipo';
  item: ItemOut;
  bibliotecaIds: number[];
  ocupado: boolean;
  version: string;
  onActualizar: (p: ProyectoOut) => void;
  onError: (mensaje: string) => void;
}

/** Buscador de materiales, mano de obra o equipo de las bibliotecas: escribe, ajusta la cantidad y añade (↑ ↓ Enter, Esc). */
export function BuscadorRecurso({ tipo, item, bibliotecaIds, ocupado, version, onActualizar, onError }: Props) {
  const [abierto, setAbierto] = useState(false);
  const [q, setQ] = useState('');
  const [activo, setActivo] = useState(0);
  const [cantidades, setCantidades] = useState<Record<number, string>>({});
  const [info, setInfo] = useState('');
  const [trabajando, setTrabajando] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);
  const idLista = useId();
  const { resultados, cargando, error } = useBusqueda<RecursoBusquedaOut>(
    (t) => api.buscarRecursos(item.id, t, tipo, bibliotecaIds), abierto ? q : '', 2, 200, version);

  if (!abierto) {
    return (
      <button type="button" className="enlace" disabled={bibliotecaIds.length === 0}
              title={bibliotecaIds.length === 0 ? 'Importa una biblioteca para buscar' : undefined}
              onClick={() => setAbierto(true)}>
        + Buscar {ROTULO[tipo]} en mis bibliotecas
      </button>
    );
  }

  const cantidadDe = (r: RecursoBusquedaOut) => cantidades[r.recurso_id] ?? num(r.cantidad_tipica);

  async function anadir(r: RecursoBusquedaOut) {
    try {
      setTrabajando(true); onError('');
      const c = cantidadDe(r).trim();
      const out = await api.agregarRecursoBiblioteca(item.id, { recurso_id: r.recurso_id, cantidad: c || null });
      onActualizar(out.proyecto);
      setInfo(`«${r.nombre}»: ${resumenAgregado(out).toLowerCase()}`);
      setQ(''); setActivo(0);
      entrada.current?.focus();
    } catch (e) {
      onError(mensajeDe(e));
    } finally {
      setTrabajando(false);
    }
  }

  const teclas = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { setAbierto(false); setQ(''); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); setActivo((a) => Math.min(a + 1, Math.max(resultados.length - 1, 0))); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActivo((a) => Math.max(a - 1, 0)); }
    else if (e.key === 'Enter' && resultados[activo]) { e.preventDefault(); void anadir(resultados[activo]); }
  };

  return (
    <div className="buscador buscador-rec" onKeyDown={teclas}>
      <div className="buscador-cab">
        <input ref={entrada} autoFocus type="search" className="buscador-entrada" value={q} role="combobox" aria-expanded={resultados.length > 0}
               aria-controls={idLista} aria-autocomplete="list"
               placeholder={`Buscar ${ROTULO[tipo]} en tus bibliotecas… (mínimo 2 letras)`} aria-label={`Buscar ${ROTULO[tipo]}`}
               onChange={(e) => { setQ(e.target.value); setActivo(0); setInfo(''); }} />
        <button type="button" className="boton" onClick={() => { setAbierto(false); setQ(''); }}>Listo</button>
      </div>
      {cargando && <p className="tenue">Buscando…</p>}
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {info && <p className="mensaje info buscador-info" role="status">{info}</p>}
      {!cargando && !error && q.trim().length >= 2 && resultados.length === 0 && (
        <p className="tenue">No hay {ROTULO[tipo]} con esas letras en tus bibliotecas. Puedes escribir uno propio abajo.</p>
      )}
      <ul className="res-lista res-recursos" id={idLista} role="listbox">
        {resultados.map((r, i) => (
          <li key={r.recurso_id} role="option" aria-selected={i === activo} className={i === activo ? 'res-fila activa' : 'res-fila'} onMouseEnter={() => setActivo(i)}>
            <div className="res-fila-texto">
              <strong>{r.nombre}</strong>
              {r.ya_en_item && <span className="chip req" title="El ítem ya tiene este recurso: se completa o se mejora esa línea.">ya está</span>}
              <div className="tenue">
                {r.unidad} · {bs(r.precio)} · {r.biblioteca} <span className="chip bib">#{r.prioridad}</span>
                {r.otras_bibliotecas > 0 && ` (+${r.otras_bibliotecas} más)`}
              </div>
            </div>
            <div className="res-fila-cant">
              <input className="mini corto" inputMode="decimal" aria-label={`Cantidad de ${r.nombre} por ${item.unidad}`} placeholder="Cantidad"
                     value={cantidadDe(r)} onChange={(e) => setCantidades({ ...cantidades, [r.recurso_id]: e.target.value })}
                     onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); void anadir(r); } }} />
              <button type="button" className="boton primario" disabled={ocupado || trabajando} onClick={() => void anadir(r)}>Añadir</button>
              <span className="tenue res-tipica">
                {r.cantidad_tipica
                  ? `típica ${num(r.cantidad_tipica)} por ${item.unidad} (${num(r.cantidad_minima)}–${num(r.cantidad_maxima)}; ${r.muestras} ${r.muestras === 1 ? 'APU' : 'APU'})`
                  : `sin cantidad de referencia por ${item.unidad}`}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
