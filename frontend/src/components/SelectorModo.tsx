import { useCallback, useState } from 'react';

export type ModoModelo = 'simple' | 'experto';
const CLAVE = 'rinocost.modelos.modo';

/** El modo elegido se recuerda en este navegador (si no se puede guardar, simplemente vale para esta visita). */
export function useModoModelo(): [ModoModelo, (m: ModoModelo) => void] {
  const [modo, setModo] = useState<ModoModelo>(() => {
    try { return localStorage.getItem(CLAVE) === 'experto' ? 'experto' : 'simple'; } catch { return 'simple'; }
  });
  const cambiar = useCallback((m: ModoModelo) => { setModo(m); try { localStorage.setItem(CLAVE, m); } catch { /* sin almacenamiento */ } }, []);
  return [modo, cambiar];
}

/** Interruptor «Simple | Experto». */
export function SelectorModo({ modo, onModo }: { modo: ModoModelo; onModo: (m: ModoModelo) => void }) {
  const op = (m: ModoModelo, texto: string, ayuda: string) => (
    <button type="button" role="radio" aria-checked={modo === m} title={ayuda} className={modo === m ? 'modo-op activo' : 'modo-op'} onClick={() => onModo(m)}>{texto}</button>
  );
  return (
    <div className="modo-sw" role="radiogroup" aria-label="Forma de ver los modelos">
      {op('simple', 'Simple', 'Solo nombre y porcentaje')}
      {op('experto', 'Experto', 'Letras, fórmulas, costos de ejemplo y todas las opciones')}
    </div>
  );
}
