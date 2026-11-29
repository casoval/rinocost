import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { EquivalenciaRecursoOut, TipoRecurso } from '../types';

const TIPOS: { id: TipoRecurso; rotulo: string }[] = [
  { id: 'mano_obra', rotulo: 'Mano de obra' },
  { id: 'material', rotulo: 'Material' },
  { id: 'equipo', rotulo: 'Equipo' },
];

/** Nombres de recurso que son lo mismo (p. ej. «Plomero» y «Plomero certificado»). Valen en los dos sentidos. */
export function EquivalenciasRecursos() {
  const [lista, setLista] = useState<EquivalenciaRecursoOut[]>([]);
  const [tipo, setTipo] = useState<TipoRecurso>('mano_obra');
  const [a, setA] = useState('');
  const [b, setB] = useState('');
  const [error, setError] = useState('');

  const recargar = () => api.equivalencias().then(setLista).catch((e) => setError(mensajeDe(e)));
  useEffect(() => { void recargar(); }, []);

  async function agregar() {
    try {
      setError('');
      await api.agregarEquivalencia({ tipo, nombre_a: a.trim(), nombre_b: b.trim() });
      setA(''); setB('');
      await recargar();
    } catch (e) {
      setError(mensajeDe(e));
    }
  }

  async function borrar(id: number) {
    try {
      setError('');
      await api.borrarEquivalencia(id);
      await recargar();
    } catch (e) {
      setError(mensajeDe(e));
    }
  }

  return (
    <section aria-labelledby="t-eq" className="panel">
      <h3 id="t-eq">Equivalencias de recursos</h3>
      <p className="tenue nota">
        Cuando el pliego pide «Plomero» y tu biblioteca tiene «PLOMERO CERTIFICADO», son lo mismo: dilo aquí y el método automático
        tomará su precio y su cantidad (marcados como «equivalente»). Vale en los dos sentidos.
      </p>
      <form className="acciones" onSubmit={(e) => { e.preventDefault(); if (a.trim() && b.trim()) void agregar(); }}>
        <select aria-label="Tipo de recurso" value={tipo} onChange={(e) => setTipo(e.target.value as TipoRecurso)}>
          {TIPOS.map((t) => <option key={t.id} value={t.id}>{t.rotulo}</option>)}
        </select>
        <input className="campo" aria-label="Primer nombre" placeholder="Plomero" value={a} onChange={(e) => setA(e.target.value)} />
        <span aria-hidden="true">=</span>
        <input className="campo" aria-label="Segundo nombre" placeholder="Plomero certificado" value={b} onChange={(e) => setB(e.target.value)} />
        <button type="submit" className="boton primario" disabled={!a.trim() || !b.trim()}>Agregar</button>
      </form>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {lista.length === 0 ? (
        <p className="tenue">Aún no hay equivalencias.</p>
      ) : (
        <ul className="lista-tarjetas">
          {lista.map((e) => (
            <li key={e.id} className="fila-biblioteca">
              <span>
                <strong>{e.nombre_a}</strong> = <strong>{e.nombre_b}</strong>{' '}
                <span className="tenue">{TIPOS.find((t) => t.id === e.tipo)?.rotulo ?? e.tipo}</span>
              </span>
              <button type="button" className="quitar" aria-label={`Quitar la equivalencia ${e.nombre_a} = ${e.nombre_b}`} onClick={() => void borrar(e.id)}>×</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
