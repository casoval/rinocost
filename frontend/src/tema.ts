import { useEffect, useState } from 'react';

/**
 * Apariencia elegida por la persona:
 *  - «auto»    combinado y predeterminado: menú oscuro, contenido claro y toques oscuros
 *  - «claro»   todo claro
 *  - «oscuro»  todo oscuro
 *  - «sistema» igual que el dispositivo (claro u oscuro, y cambia con él)
 */
export type Tema = 'auto' | 'claro' | 'oscuro' | 'sistema';

const CLAVE = 'rinocost.tema';
const CONSULTA_OSCURO = '(prefers-color-scheme: dark)';

export function leerTema(): Tema {
  try {
    const v = localStorage.getItem(CLAVE);
    return v === 'claro' || v === 'oscuro' || v === 'sistema' ? v : 'auto';
  } catch {
    return 'auto'; // sin acceso al almacenamiento (modo privado, etc.): se sigue al sistema
  }
}

/** Escribe en <html data-tema="mixto|claro|oscuro">: el CSS se apoya solo en ese atributo. */
export function aplicarTema(t: Tema): void {
  let vista: 'mixto' | 'claro' | 'oscuro';
  if (t === 'auto') vista = 'mixto';
  else if (t === 'sistema') vista = window.matchMedia(CONSULTA_OSCURO).matches ? 'oscuro' : 'claro';
  else vista = t;
  document.documentElement.dataset.tema = vista;
}

export function useTema(): [Tema, (t: Tema) => void] {
  const [tema, setTema] = useState<Tema>(leerTema);

  useEffect(() => {
    aplicarTema(tema);
    if (tema !== 'sistema') return;
    const mq = window.matchMedia(CONSULTA_OSCURO);
    const alCambiar = () => aplicarTema('sistema'); // el dispositivo cambió de claro a oscuro mientras la app está abierta
    mq.addEventListener('change', alCambiar);
    return () => mq.removeEventListener('change', alCambiar);
  }, [tema]);

  const elegir = (t: Tema) => {
    try { localStorage.setItem(CLAVE, t); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
    setTema(t);
  };
  return [tema, elegir];
}

/** Estilo visual: «clasico» (azul, sobrio) o «moderno» (negro y naranja, más llamativo). Es independiente de la apariencia clara/oscura. */
export type Estilo = 'clasico' | 'moderno';

const CLAVE_ESTILO = 'rinocost.estilo';

export function leerEstilo(): Estilo {
  try {
    return localStorage.getItem(CLAVE_ESTILO) === 'moderno' ? 'moderno' : 'clasico';
  } catch {
    return 'clasico';
  }
}

/** Escribe en <html data-estilo="clasico|moderno">. */
export function aplicarEstilo(e: Estilo): void {
  document.documentElement.dataset.estilo = e;
}

export function useEstilo(): [Estilo, (e: Estilo) => void] {
  const [estilo, setEstilo] = useState<Estilo>(leerEstilo);
  useEffect(() => { aplicarEstilo(estilo); }, [estilo]);
  const elegir = (e: Estilo) => {
    try { localStorage.setItem(CLAVE_ESTILO, e); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
    setEstilo(e);
  };
  return [estilo, elegir];
}
