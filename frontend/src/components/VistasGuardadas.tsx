import { useEffect, useState, type FormEvent } from 'react';
import { api, mensajeDe } from '../api';
import type { ColumnaOut, VistaColumna, VistaGuardada } from '../types';
import { Ventana } from './Ventana';

interface Props {
  proyectoId: number;
  onAplicada: (r: { vista_columnas: VistaColumna[]; columnas: ColumnaOut[] }, aviso: string) => void;
  onCerrar: () => void;
}

/** Guardar cómo se ve la tabla (columnas, orden y ancho) con un nombre, y ponerlo en este o en cualquier otro proyecto. */
export function VentanaVistas({ proyectoId, onAplicada, onCerrar }: Props) {
  const [lista, setLista] = useState<VistaGuardada[] | null>(null);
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
  const cargar = async () => setLista(await api.vistasGuardadas());
  useEffect(() => { void hacer(cargar); }, []);

  const repetida = lista?.some((v) => v.nombre.toLowerCase() === nombre.trim().toLowerCase());
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    void hacer(async () => {
      await api.guardarVistaConNombre(nombre, proyectoId);
      setNombre('');
      await cargar();
    });
  };
  const aplicar = (v: VistaGuardada) => hacer(async () => {
    const r = await api.aplicarVistaGuardada(v.id, proyectoId);
    onAplicada(r, [`Se puso la vista «${v.nombre}».`, ...r.avisos].join(' '));
  });
  const borrar = (v: VistaGuardada) => {
    if (window.confirm(`¿Borrar la vista “${v.nombre}”? Los proyectos no cambian.`)) {
      void hacer(async () => { await api.borrarVistaGuardada(v.id); await cargar(); });
    }
  };

  return (
    <Ventana titulo="Vistas guardadas" navegar={false} onCerrar={onCerrar} pie={<button type="button" className="boton" onClick={onCerrar}>Cerrar</button>}>
      <div className="form-columna">
        <p className="tenue">Una vista guarda qué columnas se ven, en qué orden y con qué ancho. Sirve en cualquiera de tus proyectos y no crea ni borra columnas.</p>
        <form className="conjunto-nuevo" onSubmit={guardar}>
          <input className="campo" value={nombre} maxLength={80} placeholder="Ej.: Cliente, Costos, Obra" aria-label="Nombre de la vista" onChange={(e) => setNombre(e.target.value)} />
          <button type="submit" className="boton primario" disabled={ocupado || !nombre.trim()}>{repetida ? 'Reemplazar con la actual' : 'Guardar la vista actual'}</button>
        </form>
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {lista?.length === 0 && <p className="tenue">Todavía no guardaste ninguna vista.</p>}
        {lista?.map((v) => (
          <div key={v.id} className="conjunto">
            <div><strong>{v.nombre}</strong></div>
            <button type="button" className="boton chico" disabled={ocupado} onClick={() => void aplicar(v)}>Usar aquí</button>
            <button type="button" className="boton chico peligro" disabled={ocupado} onClick={() => borrar(v)}>Borrar</button>
          </div>
        ))}
      </div>
    </Ventana>
  );
}
