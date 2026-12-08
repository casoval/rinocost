import { useEffect, useState } from 'react';

/**
 * Disposición del menú, independiente de la apariencia y del estilo. Son tres decisiones separadas:
 *  - modo:     «fijo» (siempre visible, bloqueado) u «auto» (oculto; aparece al acercar el mouse al borde)
 *  - tamaño:   «expandida» (con textos) o «iconos» (muy delgada, solo símbolos). Vale para fijo y para oculto.
 *  - posición: «izquierda» (barra vertical) o «arriba» (barra horizontal)
 *  - cinta:    solo con la barra arriba: pestañas arriba y, debajo, los botones con ícono de la pestaña elegida (como Word o Excel)
 */
export type PosicionMenu = 'izquierda' | 'arriba';
export type ModoMenu = 'fijo' | 'auto';
export type TamanoMenu = 'expandida' | 'iconos';

const CLAVE_POS = 'rinocost.menu.posicion';
const CLAVE_MODO = 'rinocost.menu.modo';
const CLAVE_TAM = 'rinocost.menu.tam';
const CLAVE_CINTA = 'rinocost.menu.cinta';

function leer(clave: string): string | null {
  try { return localStorage.getItem(clave); } catch { return null; }
}

export function leerPosicion(): PosicionMenu {
  return leer(CLAVE_POS) === 'izquierda' ? 'izquierda' : 'arriba'; // predeterminado: barra arriba, fija, expandida y simple
}

export function leerModo(): ModoMenu {
  return leer(CLAVE_MODO) === 'auto' ? 'auto' : 'fijo';
}

export function leerTamano(): TamanoMenu {
  const t = leer(CLAVE_TAM);
  if (t === 'iconos' || t === 'expandida') return t;
  return leer(CLAVE_MODO) === 'iconos' ? 'iconos' : 'expandida'; // versión anterior: «iconos» era un modo
}

export function leerCinta(): boolean {
  return leer(CLAVE_CINTA) === 'si';
}

/** Escribe en <html data-menu-pos data-menu-modo data-menu-tam data-menu-cinta>: el CSS se apoya solo en esos atributos. */
export function aplicarDisposicion(pos: PosicionMenu, modo: ModoMenu, tam: TamanoMenu, cinta: boolean): void {
  const d = document.documentElement.dataset;
  d.menuPos = pos;
  d.menuModo = modo;
  d.menuTam = tam;
  d.menuCinta = cinta && pos === 'arriba' ? 'si' : 'no';
}

export function useDisposicionMenu() {
  const [posicion, setPosicion] = useState<PosicionMenu>(leerPosicion);
  const [modo, setModo] = useState<ModoMenu>(leerModo);
  const [tamano, setTamano] = useState<TamanoMenu>(leerTamano);
  const [cinta, setCinta] = useState<boolean>(leerCinta);

  useEffect(() => { aplicarDisposicion(posicion, modo, tamano, cinta); }, [posicion, modo, tamano, cinta]);

  const guardar = (clave: string, valor: string) => {
    try { localStorage.setItem(clave, valor); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
  };
  return {
    posicion, modo, tamano, cinta,
    elegirPosicion: (p: PosicionMenu) => { guardar(CLAVE_POS, p); setPosicion(p); },
    elegirModo: (m: ModoMenu) => { guardar(CLAVE_MODO, m); setModo(m); },
    elegirTamano: (t: TamanoMenu) => { guardar(CLAVE_TAM, t); setTamano(t); },
    elegirCinta: (c: boolean) => { guardar(CLAVE_CINTA, c ? 'si' : 'no'); setCinta(c); },
  };
}
