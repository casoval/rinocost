import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ConfirmacionOut } from '../types';
import { importe } from '../moneda';

const formato = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });

/** Lo que confirmaste respondiendo preguntas del modo semi: se recuerda para todos los proyectos. Aquí se puede revisar y borrar. */
export function Confirmaciones() {
  const [lista, setLista] = useState<ConfirmacionOut[]>([]);
  const [error, setError] = useState('');
  const recargar = () => api.confirmaciones().then(setLista).catch((e) => setError(mensajeDe(e)));
  useEffect(() => { void recargar(); }, []);

  async function borrar(id: number) {
    try { setError(''); await api.borrarConfirmacion(id); await recargar(); } catch (e) { setError(mensajeDe(e)); }
  }

  return (
    <section aria-labelledby="t-conf" className="panel">
      <h3 id="t-conf">Lo que has confirmado</h3>
      <p className="tenue nota">
        Precios y cantidades que confirmaste en el modo semi. Se reutilizan en todos tus proyectos como datos confiables (verde) y ya no
        se vuelven a preguntar. Si un valor cambió, bórralo y se volverá a preguntar.
      </p>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {lista.length === 0 ? (
        <p className="tenue">Aún no has confirmado nada.</p>
      ) : (
        <ul className="lista-tarjetas">
          {lista.map((c) => (
            <li key={c.id} className="fila-biblioteca">
              <span>
                <strong>{c.nombre}</strong>{' '}
                {c.dato === 'precio'
                  ? <>cuesta <strong>{importe(c.valor)}</strong>{c.unidad ? ` por ${c.unidad}` : ''}</>
                  : <>usa <strong>{formato.format(Number(c.valor))} {c.unidad ?? ''}</strong> en «{c.contexto}»</>}
              </span>
              <button type="button" className="quitar" aria-label={`Borrar lo confirmado de ${c.nombre}`} onClick={() => void borrar(c.id)}>×</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
