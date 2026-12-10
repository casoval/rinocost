/** Cómo se presenta el estado de comparación de un ítem y la descripción de un filtro de vínculo (solo texto; la lógica vive en el servidor). */
import type { EstadoComparacion, FiltroBim } from '../types';

export const ESTADOS: Record<EstadoComparacion, { titulo: string; chip: string; ayuda: string }> = {
  coincide: { titulo: 'Coincide', chip: 'verde', ayuda: 'La cantidad del modelo está dentro del margen de la del B-1.' },
  difiere_poco: { titulo: 'Difiere poco', chip: 'amarillo', ayuda: 'La cantidad del modelo se aparta algo de la del B-1: conviene revisar.' },
  difiere_mucho: { titulo: 'Difiere mucho', chip: 'rojo', ayuda: 'La cantidad del modelo se aparta bastante de la del B-1: hay que revisar el modelo o el B-1.' },
  revisar: { titulo: 'Por revisar', chip: 'naranja', ayuda: 'No se pudo calcular: hay un vínculo con unidad incompatible o sin cantidades. No se compara.' },
  sin_b1: { titulo: 'B-1 sin cantidad', chip: 'vacio', ayuda: 'El ítem no tiene cantidad en el B-1, así que no hay con qué comparar.' },
  sin_vinculo: { titulo: 'Sin vincular', chip: '', ayuda: 'Ningún elemento del modelo está vinculado a este ítem.' },
};

/** Color (RGB 0-255) con el que el visor 3D pinta los elementos según el estado de su ítem. */
export const COLOR_ESTADO: Record<string, [number, number, number]> = {
  coincide: [46, 160, 67],
  difiere_poco: [235, 175, 30],
  difiere_mucho: [215, 58, 73],
  revisar: [240, 120, 40],
  sin_b1: [90, 140, 200],
};
export const COLOR_SIN_VINCULAR: [number, number, number] = [175, 178, 182];

const formato = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 4 });
export const numero = (n: number | null | undefined): string => (n === null || n === undefined ? '—' : formato.format(n));
/** «+2,5» / «−6» / «0» (con el signo, para que se vea si el modelo trae de más o de menos). */
export const conSigno = (n: number | null | undefined): string => (n === null || n === undefined ? '—' : `${n > 0 ? '+' : n < 0 ? '−' : ''}${formato.format(Math.abs(n))}`);
export const porcentaje = (n: number | null | undefined): string => (n === null || n === undefined ? '—' : `${conSigno(n)} %`);

/** «Clase IfcWall · Nivel Planta baja · 3 elementos elegidos». Para mostrar qué cubre un vínculo. */
export function resumenFiltro(f: FiltroBim): string {
  const partes: string[] = [];
  const lista = (rotulo: string, v: string[], vacio?: string) => {
    if (!v.length) return;
    partes.push(`${rotulo} ${v.map((x) => (x === '' ? vacio ?? '(ninguno)' : x)).join(', ')}`);
  };
  lista('Clase', f.clases);
  lista('Tipo', f.tipos, '(sin tipo)');
  lista('Nivel', f.niveles, '(sin nivel)');
  lista('Material', f.materiales);
  if (f.global_ids.length) partes.push(`${f.global_ids.length} ${f.global_ids.length === 1 ? 'elemento elegido' : 'elementos elegidos'} en el visor`);
  return partes.join(' · ') || 'Sin criterios';
}

export const filtroVacio = (): FiltroBim => ({ clases: [], tipos: [], niveles: [], materiales: [], global_ids: [] });
export const sinCriterios = (f: FiltroBim): boolean => !(f.clases.length || f.tipos.length || f.niveles.length || f.materiales.length || f.global_ids.length);
