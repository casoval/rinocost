import { useEffect, useState } from 'react';

/** Vista elegida por la persona: «auto» sigue al sistema (claro u oscuro), las otras la fijan. */
export type Tema = 'auto' | 'claro' | 'oscuro';

const CLAVE = 'rinocost.tema';
const CONSULTA_OSCURO = '(prefers-color-scheme: dark)';

export function leerTema(): Tema {
  try {
    const v = localStorage.getItem(CLAVE);
    return v === 'claro' || v === 'oscuro' ? v : 'auto';
  } catch {
    return 'auto'; // sin acceso al almacenamiento (modo privado, etc.): se sigue al sistema
  }
}

/** Escribe en <html data-tema="claro|oscuro">: el CSS se apoya solo en ese atributo. */
export function aplicarTema(t: Tema): void {
  const oscuro = t === 'oscuro' || (t === 'auto' && window.matchMedia(CONSULTA_OSCURO).matches);
  document.documentElement.dataset.tema = oscuro ? 'oscuro' : 'claro';
}

export function useTema(): [Tema, (t: Tema) => void] {
  const [tema, setTema] = useState<Tema>(leerTema);

  useEffect(() => {
    aplicarTema(tema);
    if (tema !== 'auto') return;
    const mq = window.matchMedia(CONSULTA_OSCURO);
    const alCambiar = () => aplicarTema('auto'); // el sistema cambió de claro a oscuro mientras la app está abierta
    mq.addEventListener('change', alCambiar);
    return () => mq.removeEventListener('change', alCambiar);
  }, [tema]);

  const elegir = (t: Tema) => {
    try { localStorage.setItem(CLAVE, t); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
    setTema(t);
  };
  return [tema, elegir];
}
