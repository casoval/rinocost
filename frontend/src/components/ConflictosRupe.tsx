import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ProyectoOut, RupeProblema } from '../types';

interface Props {
  proyecto: ProyectoOut;
  onActualizar: (p: ProyectoOut) => void;
}

interface PrecioEnConflicto { precio: string; items: number[] }

const coma = (precio: string) => String(Number(precio)).replace('.', ',');
const lista = (n: number[]) => `${n.slice(0, 6).join(', ')}${n.length > 6 ? '…' : ''}`;

/** Aviso permanente de una propuesta virtual: recursos que el RUPE rechazaría (mismo recurso con varios precios, o repetido en
 *  varias unidades). La app acepta varios precios para un mismo recurso, pero en una licitación debe ser uno solo; aquí se ve
 *  y se corrige con un clic (el precio elegido se aplica a todos los ítems que usan el recurso). */
export function ConflictosRupe({ proyecto, onActualizar }: Props) {
  const [problemas, setProblemas] = useState<RupeProblema[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let vigente = true;
    api.rupeVerificacion(proyecto.id)
      .then((v) => { if (vigente) setProblemas(v.problemas.filter((p) => p.codigo === 'precio_distinto' || p.codigo === 'recurso_repetido')); })
      .catch(() => { if (vigente) setProblemas([]); });
    return () => { vigente = false; };
  }, [proyecto]);  // cada cambio del proyecto devuelve un objeto nuevo: se vuelve a revisar

  async function unificar(clave: string, precio: string) {
    try {
      setOcupado(true);
      setError('');
      onActualizar(await api.fijarPrecioRecurso(proyecto.id, clave, coma(precio)));
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  if (problemas.length === 0) return null;
  return (
    <section className="panel" role="alert" aria-label="Recursos en conflicto para el RUPE" style={{ borderLeft: '4px solid #c0392b' }}>
      <strong>⛔ {problemas.length} recurso(s) en conflicto: el RUPE no aceptará la propuesta así</strong>
      <p className="tenue">En una licitación cada recurso va una sola vez y con un solo precio en todos los ítems. Elige el precio que vale para todos.</p>
      <ul style={{ margin: 0, paddingLeft: 18 }}>
        {problemas.map((p, i) => {
          const d = p.datos as { clave?: string; nombre: string; unidad?: string; precios?: PrecioEnConflicto[]; unidades?: string[]; items?: number[] } | null;
          return (
            <li key={i} style={{ marginBottom: 8 }}>
              {p.codigo === 'precio_distinto' && d?.precios && d.clave ? (
                <>
                  <b>{d.nombre}</b> ({d.unidad}) tiene {d.precios.length} precios:
                  <div className="acciones" style={{ marginTop: 4 }}>
                    {d.precios.map((x) => (
                      <button key={x.precio} type="button" className="boton" disabled={ocupado} onClick={() => void unificar(d.clave as string, x.precio)}
                              title={`Aplicar este precio a todos los ítems que usan «${d.nombre}»`}>
                        Usar Bs {Number(x.precio).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 5 })} en todos <span className="tenue">(hoy en ítem {lista(x.items)})</span>
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <>
                  <b>{d?.nombre}</b> está repetido en {d?.unidades?.length} unidades ({d?.unidades?.join(', ')}), en los ítems {lista(d?.items ?? [])}.
                  <span className="tenue"> Cambia la unidad en esos ítems para que sea la misma.</span>
                </>
              )}
            </li>
          );
        })}
      </ul>
      {error && <p className="mensaje error">{error}</p>}
    </section>
  );
}
