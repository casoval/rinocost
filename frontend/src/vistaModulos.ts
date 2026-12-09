import { useState } from 'react';

/**
 * Cómo se ven los módulos del presupuesto (preferencia de la persona, se recuerda entre sesiones):
 *  - «lista»    todos los módulos uno bajo otro, en una sola tabla (como siempre)
 *  - «pestanas» un módulo a la vez; los módulos se eligen con pestañas en la barra inferior
 */
export type VistaModulos = 'lista' | 'pestanas';

const CLAVE = 'rinocost.modulos.vista';

export function leerVistaModulos(): VistaModulos {
  try { return localStorage.getItem(CLAVE) === 'pestanas' ? 'pestanas' : 'lista'; } catch { return 'lista'; }
}

export function useVistaModulos(): [VistaModulos, (v: VistaModulos) => void] {
  const [vista, setVista] = useState<VistaModulos>(leerVistaModulos);
  const elegir = (v: VistaModulos) => {
    try { localStorage.setItem(CLAVE, v); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
    setVista(v);
  };
  return [vista, elegir];
}
