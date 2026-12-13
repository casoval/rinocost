import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ContenidoBiblioteca, ContenidoProyecto, TipoPublicacion } from '../tiposComunidad';
import { ContenidoBib, ContenidoProy } from './ContenidoCompartido';

interface Props {
  tipo: TipoPublicacion;
  objetoId: number;
  /** null = todo. */
  valor: number[] | null;
  onCambio: (ids: number[] | null) => void;
}

/** «¿Qué compartes?»: todo, o solo los ítems que se marquen. */
export function SelectorCompartir({ tipo, objetoId, valor, onCambio }: Props) {
  const [contenido, setContenido] = useState<ContenidoBiblioteca | ContenidoProyecto | null>(null);
  const [filtro, setFiltro] = useState('');
  const [error, setError] = useState('');
  const algunos = valor !== null;
  useEffect(() => {
    if (!algunos || contenido) return;
    api.comunidadContenidoPropio(tipo, objetoId).then(setContenido).catch((e) => setError(mensajeDe(e)));
  }, [algunos, contenido, tipo, objetoId]);

  const marcados = new Set(valor ?? []);
  const marcar = (ids: number[], poner: boolean) => {
    const n = new Set(marcados);
    ids.forEach((i) => (poner ? n.add(i) : n.delete(i)));
    onCambio([...n]);
  };

  return (
    <fieldset className="form-pub-vis">
      <legend>¿Qué compartes?</legend>
      <label className={algunos ? 'opcion-vis' : 'opcion-vis activa'}>
        <input type="radio" name="alcance" checked={!algunos} onChange={() => onCambio(null)} />
        <span><strong>Todo</strong><small>También lo que agregues después.</small></span>
      </label>
      <label className={algunos ? 'opcion-vis activa' : 'opcion-vis'}>
        <input type="radio" name="alcance" checked={algunos} onChange={() => onCambio([])} />
        <span><strong>Solo algunos ítems</strong><small>Los demás no se ven ni se pueden traer. Lo que agregues después no se comparte solo.</small></span>
      </label>
      {algunos && error && <p className="mensaje error" role="alert">{error}</p>}
      {algunos && !contenido && !error && <p className="tenue" role="status">Cargando tus ítems…</p>}
      {algunos && contenido && (
        <div className="selector-compartir">
          <p role="status"><strong>{marcados.size}</strong> ítem(s) marcados{marcados.size === 0 ? ': marca al menos uno.' : '.'}</p>
          {tipo === 'biblioteca'
            ? <ContenidoBib c={contenido as ContenidoBiblioteca} moneda={null} items={marcados} filtro={filtro} setFiltro={setFiltro} puedeElegir verbo="Compartir" marcar={marcar} />
            : <ContenidoProy c={contenido as ContenidoProyecto} items={marcados} modulos={new Set()} filtro={filtro} setFiltro={setFiltro} puedeElegir verbo="Compartir" marcarItems={marcar} />}
        </div>
      )}
    </fieldset>
  );
}
