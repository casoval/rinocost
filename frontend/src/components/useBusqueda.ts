import { useEffect, useState } from 'react';
import { mensajeDe } from '../api';

/** Búsqueda mientras se escribe: espera un momento tras la última tecla, descarta respuestas viejas y se repite si cambia `version`. */
export function useBusqueda<T>(buscar: (texto: string) => Promise<T[]>, texto: string, minimo = 0, espera = 250, version: string = '') {
  const [resultados, setResultados] = useState<T[]>([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const t = texto.trim();
    if (t.length < minimo) {
      setResultados([]); setCargando(false); setError('');
      return;
    }
    let vivo = true;
    setCargando(true);
    const id = window.setTimeout(() => {
      buscar(t)
        .then((r) => { if (vivo) { setResultados(r); setError(''); } })
        .catch((e) => { if (vivo) setError(mensajeDe(e)); })
        .finally(() => { if (vivo) setCargando(false); });
    }, espera);
    return () => { vivo = false; window.clearTimeout(id); };
    // `buscar` cambia en cada render: lo que debe repetir la búsqueda es el texto o la versión de los datos
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [texto, minimo, espera, version]);

  return { resultados, cargando, error };
}
