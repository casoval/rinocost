import { useEffect, useState, type FormEvent } from 'react';
import { api, mensajeDe } from '../api';
import type { ConjuntoColumnas, ProyectoOut } from '../types';
import { Ventana } from './Ventana';

interface Props {
  proyectoId: number;
  hayColumnas: boolean;
  onAplicado: (p: ProyectoOut, aviso: string) => void;
  onCerrar: () => void;
}

/** Guardar las columnas de este proyecto como conjunto, o traer las de un conjunto guardado. */
export function VentanaConjuntos({ proyectoId, hayColumnas, onAplicado, onCerrar }: Props) {
  const [lista, setLista] = useState<ConjuntoColumnas[] | null>(null);
  const [nombre, setNombre] = useState('');
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);

  async function hacer(f: () => Promise<void>) {
    try {
      setError('');
      setOcupado(true);
      await f();
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }
  const cargar = async () => setLista(await api.conjuntos());
  useEffect(() => { void hacer(cargar); }, []);

  const guardar = (e: FormEvent) => {
    e.preventDefault();
    void hacer(async () => {
      await api.guardarConjunto(nombre, proyectoId);
      setNombre('');
      await cargar();
    });
  };
  const aplicar = (c: ConjuntoColumnas) => hacer(async () => {
    const r = await api.aplicarConjunto(c.id, proyectoId);
    const n = r.agregadas.length;
    onAplicado(r.proyecto, [n ? `Se agregaron ${n} ${n === 1 ? 'columna' : 'columnas'} de «${c.nombre}».` : `No se agregó ninguna columna de «${c.nombre}».`, ...r.avisos].join(' '));
  });
  const borrar = (c: ConjuntoColumnas) => {
    if (window.confirm(`¿Borrar el conjunto “${c.nombre}”? Los proyectos que ya lo usaron no cambian.`)) {
      void hacer(async () => { await api.borrarConjunto(c.id); await cargar(); });
    }
  };

  return (
    <Ventana titulo="Conjuntos de columnas" navegar={false} onCerrar={onCerrar} pie={<button type="button" className="boton" onClick={onCerrar}>Cerrar</button>}>
      <div className="form-columna">
        <p className="tenue">Un conjunto guarda qué columnas tienes, con sus fórmulas y colores. No guarda los valores.</p>
        {hayColumnas && (
          <form className="conjunto-nuevo" onSubmit={guardar}>
            <input className="campo" value={nombre} maxLength={80} placeholder="Ej.: Licitaciones" aria-label="Nombre del conjunto nuevo" onChange={(e) => setNombre(e.target.value)} />
            <button type="submit" className="boton primario" disabled={ocupado || !nombre.trim()}>Guardar las columnas actuales</button>
          </form>
        )}
        {lista?.length === 0 && <p className="tenue">Todavía no has guardado ningún conjunto.</p>}
        {lista?.map((c) => (
          <div className="conjunto" key={c.id}>
            <div><strong>{c.nombre}</strong><span className="tenue nota">{c.columnas.join(', ')}</span></div>
            <button type="button" className="boton chico" disabled={ocupado} aria-label={`Usar ${c.nombre}`} onClick={() => void aplicar(c)}>Usar aquí</button>
            <button type="button" className="boton chico peligro" disabled={ocupado} aria-label={`Borrar ${c.nombre}`} onClick={() => borrar(c)}>Borrar</button>
          </div>
        ))}
        {error && <p className="mensaje error" role="alert">{error}</p>}
      </div>
    </Ventana>
  );
}
