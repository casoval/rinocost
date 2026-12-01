import { useEffect, useState } from 'react';
import { api } from '../api';
import type { ApuLibreOut, BibliotecaOut } from '../types';
import { useBusqueda } from './useBusqueda';
import './nuevo.css';

const formato = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

interface Props {
  moduloNombre: string;
  bibliotecas: BibliotecaOut[];
  onCerrar: () => void;
  onAgregar: (items: { apu_id: number; cantidad: string }[]) => Promise<void>;
}

/** Ventana para buscar ítems en las bibliotecas y traerlos al módulo, cada uno con su cantidad. */
export function TraerDeBiblioteca({ moduloNombre, bibliotecas, onCerrar, onAgregar }: Props) {
  const [texto, setTexto] = useState('');
  const [bibliotecaSel, setBibliotecaSel] = useState<number | 'todas'>('todas');
  const [elegidos, setElegidos] = useState<Map<number, string>>(new Map()); // apu_id -> cantidad escrita
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');

  const ids = bibliotecaSel === 'todas' ? bibliotecas.map((b) => b.id) : [bibliotecaSel];
  const { resultados, cargando, error: errorBusqueda } = useBusqueda<ApuLibreOut>(
    (t) => api.buscarApusBiblioteca(t, ids), texto, 0, 250, ids.join(','),
  );

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', tecla);
    const antes = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', tecla); document.body.style.overflow = antes; };
  }, [onCerrar]);

  function alternar(id: number) {
    setElegidos((prev) => {
      const sig = new Map(prev);
      if (!sig.delete(id)) sig.set(id, '');
      return sig;
    });
  }

  async function agregar() {
    try {
      setError('');
      setEnviando(true);
      await onAgregar([...elegidos].map(([apu_id, cantidad]) => ({ apu_id, cantidad })));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo agregar.');
      setEnviando(false);
    }
  }

  return (
    <div className="traer-fondo" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onCerrar(); }}>
      <div className="traer-ventana" role="dialog" aria-modal="true" aria-label="Traer ítems de las bibliotecas">
        <header className="traer-cab">
          <div>
            <strong>Traer ítems de tus bibliotecas</strong>
            <p className="tenue">Al módulo «{moduloNombre}». Cada ítem llega con su análisis de precios copiado: editarlo no cambia la biblioteca.</p>
          </div>
          <button type="button" className="boton" onClick={onCerrar}>Cerrar ✕</button>
        </header>

        <div className="traer-cuerpo">
          {bibliotecas.length === 0 ? (
            <p className="tenue">Aún no tienes bibliotecas. Créalas o impórtalas en el menú «Bibliotecas».</p>
          ) : (
            <>
              <div className="acciones">
                <input type="search" className="campo" style={{ flex: '1 1 240px' }} value={texto} autoFocus
                       onChange={(e) => setTexto(e.target.value)} placeholder="Buscar ítem (ej.: muro de ladrillo)" aria-label="Buscar ítem en las bibliotecas" />
                <select value={bibliotecaSel} aria-label="Biblioteca"
                        onChange={(e) => setBibliotecaSel(e.target.value === 'todas' ? 'todas' : Number(e.target.value))}>
                  <option value="todas">Todas las bibliotecas</option>
                  {bibliotecas.map((b) => <option key={b.id} value={b.id}>{b.nombre}</option>)}
                </select>
              </div>
              {errorBusqueda && <p className="mensaje error" role="alert">{errorBusqueda}</p>}
              {cargando && <p className="tenue">Buscando…</p>}
              {!cargando && !errorBusqueda && resultados.length === 0 && (
                <p className="tenue">{texto.trim() ? 'Ningún ítem coincide con lo escrito.' : 'Tus bibliotecas aún no tienen ítems.'}</p>
              )}
              <ul className="traer-lista">
                {resultados.map((a) => {
                  const marcado = elegidos.has(a.apu_id);
                  return (
                    <li key={a.apu_id} className={marcado ? 'traer-fila elegido' : 'traer-fila'}>
                      <input type="checkbox" checked={marcado} onChange={() => alternar(a.apu_id)} aria-label={`Elegir ${a.nombre}`} />
                      <span className="nombre">
                        <span>{a.nombre}</span>
                        <span className="tenue">
                          {a.unidad || 'sin unidad'} · {a.biblioteca} · {a.lineas} {a.lineas === 1 ? 'línea' : 'líneas'}
                          {a.costo != null && ` · costo directo Bs ${formato.format(Number(a.costo))}`}
                        </span>
                      </span>
                      {marcado ? (
                        <input className="campo-num" inputMode="decimal" value={elegidos.get(a.apu_id) ?? ''} placeholder="Cantidad"
                               aria-label={`Cantidad de ${a.nombre}`}
                               onChange={(e) => setElegidos((prev) => new Map(prev).set(a.apu_id, e.target.value))} />
                      ) : <span />}
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>

        <footer className="traer-pie">
          <span className="tenue">
            {error ? <span className="mensaje error" role="alert">{error}</span>
              : elegidos.size === 0 ? 'Marca los ítems que quieres traer. La cantidad se puede completar después.'
              : `${elegidos.size} ${elegidos.size === 1 ? 'ítem elegido' : 'ítems elegidos'}`}
          </span>
          <button type="button" className="boton primario" disabled={elegidos.size === 0 || enviando} onClick={() => void agregar()}>
            {enviando ? 'Agregando…' : 'Agregar al módulo'}
          </button>
        </footer>
      </div>
    </div>
  );
}
