import { useEffect, useState } from 'react';

/** Rutas por «#» (sin librería): sirven igual en el sitio público y dentro de la app, y se pueden compartir como enlace. */
export type Ruta =
  | { pantalla: 'inicio' }
  | { pantalla: 'comunidad' }
  | { pantalla: 'foro' }
  | { pantalla: 'foro-nuevo' }
  | { pantalla: 'tema'; id: number }
  | { pantalla: 'publicacion'; id: number }
  | { pantalla: 'perfil'; id: number }
  | { pantalla: 'mias' }
  | { pantalla: 'miperfil' }
  | { pantalla: 'entrar' }
  | { pantalla: 'registro' };

export const enlaces = {
  inicio: '#/',
  comunidad: '#/comunidad',
  foro: '#/foro',
  foroNuevo: '#/foro/nuevo',
  tema: (id: number) => `#/foro/t/${id}`,
  mias: '#/mias',
  miperfil: '#/mi-perfil',
  entrar: '#/entrar',
  registro: '#/registro',
  publicacion: (id: number) => `#/p/${id}`,
  perfil: (id: number) => `#/u/${id}`,
};

export function leerRuta(hash: string = window.location.hash): Ruta {
  const limpio = hash.replace(/^#\/?/, '').split('?')[0]!.replace(/\/+$/, '');
  const [a, b, c] = limpio.split('/');
  const id = Number(b);
  const idOk = Number.isInteger(id) && id > 0;
  if (a === 'comunidad') return { pantalla: 'comunidad' };
  if (a === 'foro') {
    const idTema = Number(c);
    if (b === 't' && Number.isInteger(idTema) && idTema > 0) return { pantalla: 'tema', id: idTema };
    return b === 'nuevo' ? { pantalla: 'foro-nuevo' } : { pantalla: 'foro' };
  }
  if (a === 'mias') return { pantalla: 'mias' };
  if (a === 'mi-perfil') return { pantalla: 'miperfil' };
  if (a === 'p' && idOk) return { pantalla: 'publicacion', id };
  if (a === 'u' && idOk) return { pantalla: 'perfil', id };
  if (a === 'entrar') return { pantalla: 'entrar' };
  if (a === 'registro') return { pantalla: 'registro' };
  return { pantalla: 'inicio' };
}

/** ¿Es una ruta de la comunidad (la que, con sesión, se muestra dentro de la app)? */
export const esRutaComunidad = (r: Ruta) => r.pantalla === 'comunidad' || r.pantalla === 'foro' || r.pantalla === 'foro-nuevo' || r.pantalla === 'tema' || r.pantalla === 'publicacion' || r.pantalla === 'perfil' || r.pantalla === 'mias' || r.pantalla === 'miperfil';

export function useRuta(): Ruta {
  const [ruta, setRuta] = useState<Ruta>(() => leerRuta());
  useEffect(() => {
    const alCambiar = () => setRuta(leerRuta());
    window.addEventListener('hashchange', alCambiar);
    return () => window.removeEventListener('hashchange', alCambiar);
  }, []);
  return ruta;
}

const CLAVE_VOLVER = 'rinocost:volver';

/** Antes de ir a iniciar sesión: recuerda dónde estaba la persona para devolverla ahí al entrar. */
export function recordarDestino(): void {
  try { sessionStorage.setItem(CLAVE_VOLVER, window.location.hash); } catch { /* sin almacenamiento: no pasa nada */ }
}

/** Al entrar: devuelve (una sola vez) el destino recordado, si era una ruta de la comunidad. */
export function tomarDestino(): string | null {
  try {
    const h = sessionStorage.getItem(CLAVE_VOLVER);
    sessionStorage.removeItem(CLAVE_VOLVER);
    return h && esRutaComunidad(leerRuta(h)) ? h : null;
  } catch { return null; }
}
