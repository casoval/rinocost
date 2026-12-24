// Preferencias de comodidad de la tabla (hasta qué columna se inmoviliza y alto de las filas). Son de quien mira: se guardan en este navegador.

export type Densidad = 'compacta' | 'normal' | 'amplia';
export interface Comodidad { hasta: string | null; densidad: Densidad }
export const SIN_PREFERENCIAS: Comodidad = { hasta: null, densidad: 'normal' };

const clave = (proyectoId: number) => `rinocost.tabla.${proyectoId}`;

export function leerComodidad(proyectoId: number): Comodidad {
  try {
    const v = JSON.parse(localStorage.getItem(clave(proyectoId)) ?? '{}') as Partial<Comodidad>;
    return { hasta: typeof v.hasta === 'string' ? v.hasta : null, densidad: v.densidad === 'compacta' || v.densidad === 'amplia' ? v.densidad : 'normal' };
  } catch { return SIN_PREFERENCIAS; }
}

export function guardarComodidad(proyectoId: number, c: Comodidad): void {
  try { localStorage.setItem(clave(proyectoId), JSON.stringify(c)); } catch { /* ventana privada: vale solo mientras dure */ }
}

/** CSS que deja fijas las primeras columnas hasta la elegida. `anchos` son los medidos en el encabezado; no se fija más del 70 % del ancho visible
 *  (si no, no quedaría dónde desplazar). Devuelve '' si no hay nada que fijar. */
export function cssInmovil(anchos: number[], disponible: number): string {
  let izquierda = 0;
  const reglas: string[] = [];
  for (let k = 0; k < anchos.length; k++) {
    if (izquierda + anchos[k] > disponible * 0.7) break;
    const n = k + 1;
    const fila = '.tabla-inmovil > tbody > tr:not(.modulo):not(.detalle):not(.formulario-fila):not(.mas-filas)';
    reglas.push(`.tabla-inmovil > thead > tr > th:nth-child(${n}), ${fila} > td:nth-child(${n}) { position:sticky !important; left:${izquierda}px !important; }`,
      `.tabla-inmovil > thead > tr > th:nth-child(${n}) { z-index:3; }`,
      `${fila} > td:nth-child(${n}) { z-index:2; background:var(--superficie); }`);
    izquierda += anchos[k];
  }
  return reglas.length ? `@media (min-width: 761px) {\n${reglas.join('\n')}\n}` : '';
}
